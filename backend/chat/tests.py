from unittest.mock import patch

from django.test import override_settings
from rest_framework.test import APITestCase

from .services import ChatServiceError, generate_reply, select_recent_context
from .models import Conversation, Message
from django.contrib.auth.models import User


class GeminiServiceTests(APITestCase):
    @patch("chat.services.genai.Client")
    def test_generates_and_trims_reply(self, client_factory):
        client_factory.return_value.models.generate_content.return_value.text = "  Hello from Gemini  "
        self.assertEqual(generate_reply("Hello", "test-key", "test-model"), "Hello from Gemini")
        client_factory.assert_called_once_with(api_key="test-key", http_options={"timeout": 30000})
        from google.genai import types
        self.assertEqual(types.HttpOptions(**client_factory.call_args.kwargs["http_options"]).timeout, 30000)
        call = client_factory.return_value.models.generate_content.call_args
        self.assertEqual(call.kwargs["model"], "test-model")
        contents = call.kwargs["contents"]
        self.assertEqual([(item.role, item.parts[0].text) for item in contents], [("user", "Hello")])

    @patch("chat.services.genai.Client")
    def test_gemini_contents_keep_history_roles_order_and_single_current_message(self, client_factory):
        client_factory.return_value.models.generate_content.return_value.text = "Follow-up understood"
        history = [
            {"role": "user", "content": "Explain Python loops."},
            {"role": "assistant", "content": "A loop repeats instructions."},
        ]

        generate_reply("Give me an example.", "test-key", "test-model", history=history)

        contents = client_factory.return_value.models.generate_content.call_args.kwargs["contents"]
        self.assertEqual([(item.role, item.parts[0].text) for item in contents], [
            ("user", "Explain Python loops."),
            ("model", "A loop repeats instructions."),
            ("user", "Give me an example."),
        ])
        self.assertEqual(sum(part.text == "Give me an example." for item in contents for part in item.parts), 1)

    @patch("chat.services.genai.Client")
    def test_long_current_message_is_never_truncated_and_uses_no_history_if_over_budget(self, client_factory):
        client_factory.return_value.models.generate_content.return_value.text = "Reply"
        message = "follow-up " * 1200
        history = [{"role": "user", "content": "Earlier context"}, {"role": "assistant", "content": "Earlier answer"}]

        with self.settings(GEMINI_CONTEXT_TOKEN_BUDGET=100):
            generate_reply(message, "test-key", "test-model", history=history)

        contents = client_factory.return_value.models.generate_content.call_args.kwargs["contents"]
        self.assertEqual(len(contents), 1)
        self.assertEqual(contents[0].parts[0].text, message)

    @override_settings(GEMINI_CONTEXT_TOKEN_BUDGET=160, GEMINI_CONTEXT_MAX_MESSAGES=24)
    def test_context_budget_keeps_newest_complete_turns_in_chronological_order(self):
        history = []
        for index in range(4):
            history.extend([
                {"role": "user", "content": f"Question {index}: " + "q" * 80},
                {"role": "assistant", "content": f"Answer {index}: " + "a" * 80},
            ])

        selected = select_recent_context(history, "next", token_budget=160)

        self.assertEqual([item["role"] for item in selected], ["user", "assistant", "user", "assistant"])
        self.assertIn("Question 2", selected[0]["content"])
        self.assertIn("Answer 3", selected[-1]["content"])

    def test_context_message_limit_is_applied(self):
        history = []
        for index in range(3):
            history.extend([
                {"role": "user", "content": f"Question {index}"},
                {"role": "assistant", "content": f"Answer {index}"},
            ])
        with self.settings(GEMINI_CONTEXT_MAX_MESSAGES=2, GEMINI_CONTEXT_TOKEN_BUDGET=6000):
            selected = select_recent_context(history, "next")
        self.assertEqual([item["content"] for item in selected], ["Question 2", "Answer 2"])

    def assert_provider_failure(self, provider_exception, expected_status):
        with patch("chat.services.genai.Client") as client_factory:
            generation = client_factory.return_value.models.generate_content
            generation.side_effect = provider_exception
            with self.assertLogs("chat.services", level="WARNING") as captured_logs:
                with self.assertRaises(ChatServiceError) as caught:
                    generate_reply("private prompt", "private-test-key", "test-model")

        self.assertEqual(caught.exception.status_code, expected_status)
        self.assertEqual(generation.call_count, 1, "non-transient provider errors must not be retried")
        safe_log = "\n".join(captured_logs.output)
        self.assertNotIn("private-test-key", safe_log)
        self.assertNotIn("private prompt", safe_log)
        self.assertNotIn("private provider diagnostic", safe_log)

    def test_invalid_key_is_mapped_to_safe_provider_error(self):
        from google.genai import errors

        error = errors.ClientError(401, {"message": "private provider diagnostic"})
        self.assert_provider_failure(error, 502)

    def test_quota_maps_to_service_unavailable(self):
        from google.genai import errors

        error = errors.ClientError(429, {"message": "quota exceeded private provider diagnostic"})
        self.assert_provider_failure(error, 503)

    def test_rate_limit_maps_to_too_many_requests(self):
        from google.genai import errors

        error = errors.ClientError(429, {"message": "rate limit private provider diagnostic"})
        self.assert_provider_failure(error, 429)

    def test_timeout_maps_to_gateway_timeout(self):
        self.assert_provider_failure(TimeoutError("private provider diagnostic"), 504)

    @patch("chat.services.time.sleep")
    @patch("chat.services.genai.Client")
    def test_temporary_504_recovers_on_second_attempt(self, client_factory, sleep):
        from google.genai import errors

        generation = client_factory.return_value.models.generate_content
        generation.side_effect = [errors.ServerError(504, {"message": "private diagnostic"}), type("Result", (), {"text": "Recovered"})()]

        self.assertEqual(generate_reply("Hello", "test-key", "test-model"), "Recovered")
        self.assertEqual(generation.call_count, 2)
        sleep.assert_called_once_with(0.25)

    @patch("chat.services.time.sleep")
    @patch("chat.services.genai.Client")
    def test_repeated_504_returns_gateway_timeout_after_two_attempts(self, client_factory, sleep):
        from google.genai import errors

        generation = client_factory.return_value.models.generate_content
        generation.side_effect = [
            errors.ServerError(504, {"message": "private diagnostic"}),
            errors.ServerError(504, {"message": "private diagnostic"}),
        ]

        with self.assertLogs("chat.services", level="WARNING") as captured_logs:
            with self.assertRaises(ChatServiceError) as caught:
                generate_reply("private prompt", "private-test-key", "test-model")

        self.assertEqual(caught.exception.status_code, 504)
        self.assertEqual(generation.call_count, 2)
        sleep.assert_called_once_with(0.25)
        logs = "\n".join(captured_logs.output)
        self.assertNotIn("private-test-key", logs)
        self.assertNotIn("private prompt", logs)
        self.assertNotIn("private diagnostic", logs)


class ChatEndpointTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="tester@example.com", email="tester@example.com", password="safe-test-password")
        self.client.force_authenticate(user=self.user)

    def test_health_check_returns_service_status(self):
        response = self.client.get("/api/", HTTP_ACCEPT="text/html")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/json")
        self.assertEqual(response.json(), {"status": "ok", "service": "MindForge API"})

    def test_rejects_empty_message(self):
        response = self.client.post("/api/chat/", {"message": "  "}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("error", response.data)

    @override_settings(GEMINI_API_KEY="")
    def test_reports_missing_api_key(self):
        response = self.client.post("/api/chat/", {"message": "Hello"}, format="json")
        self.assertEqual(response.status_code, 503)
        self.assertIn("GEMINI_API_KEY", response.data["error"])

    @override_settings(GEMINI_API_KEY="test-key", GEMINI_MODEL="test-model")
    @patch("chat.views.generate_reply", side_effect=ChatServiceError("Provider timed out.", 504))
    def test_provider_error_status_and_response_shape_are_preserved(self, generate_reply_mock):
        response = self.client.post("/api/chat/", {"message": "Hello"}, format="json")
        self.assertEqual(response.status_code, 504)
        self.assertEqual(response.data, {"error": "Provider timed out."})

    @override_settings(GEMINI_API_KEY="test-key", GEMINI_MODEL="test-model")
    @patch("chat.views.generate_reply", return_value="A real reply from the mocked provider")
    def test_returns_provider_reply(self, generate_reply_mock):
        response = self.client.post("/api/chat/", {"message": "Hello"}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {"reply": "A real reply from the mocked provider"})
        generate_reply_mock.assert_called_once_with("Hello", "test-key", "test-model", history=[])

    @override_settings(GEMINI_API_KEY="test-key", GEMINI_MODEL="test-model")
    @patch("chat.views.generate_reply", return_value="Mocked reply")
    def test_legacy_chat_request_keeps_response_shape_and_does_not_persist(self, generate_reply_mock):
        response = self.client.post("/api/chat/", {"message": "Legacy"}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {"reply": "Mocked reply"})
        self.assertEqual(Conversation.objects.count(), 0)

    @override_settings(GEMINI_API_KEY="test-key", GEMINI_MODEL="test-model")
    @patch("chat.views.generate_reply", return_value="First answer")
    def test_first_success_creates_conversation_and_ordered_messages(self, generate_reply_mock):
        prompt = "Explain SQLite persistence in a clear and practical way for beginners"
        response = self.client.post("/api/chat/", {"message": prompt, "persist": True}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["reply"], "First answer")
        conversation = Conversation.objects.get(pk=response.data["conversation_id"])
        self.assertEqual(conversation.title, prompt)
        generate_reply_mock.assert_called_once_with(prompt, "test-key", "test-model", history=[])
        self.assertEqual(list(conversation.messages.values_list("role", "content")), [
            (Message.Role.USER, prompt), (Message.Role.ASSISTANT, "First answer"),
        ])

    @override_settings(GEMINI_API_KEY="test-key", GEMINI_MODEL="test-model")
    @patch("chat.views.generate_reply", return_value="Another answer")
    def test_existing_conversation_appends_messages_and_returns_same_id(self, generate_reply_mock):
        conversation = Conversation.objects.create(title="Existing", owner=self.user)
        Message.objects.create(conversation=conversation, role=Message.Role.USER, content="Explain Python loops.")
        Message.objects.create(conversation=conversation, role=Message.Role.ASSISTANT, content="A loop repeats instructions.")
        response = self.client.post("/api/chat/", {"message": "Give me an example.", "conversation_id": conversation.id}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {"reply": "Another answer", "conversation_id": conversation.id})
        generate_reply_mock.assert_called_once_with("Give me an example.", "test-key", "test-model", history=[
            {"role": "user", "content": "Explain Python loops."},
            {"role": "assistant", "content": "A loop repeats instructions."},
        ])
        self.assertEqual(list(conversation.messages.values_list("role", "content")), [
            (Message.Role.USER, "Explain Python loops."),
            (Message.Role.ASSISTANT, "A loop repeats instructions."),
            (Message.Role.USER, "Give me an example."), (Message.Role.ASSISTANT, "Another answer"),
        ])

    @override_settings(GEMINI_API_KEY="test-key", GEMINI_MODEL="test-model")
    @patch("chat.views.generate_reply", return_value="Scoped answer")
    def test_context_uses_only_the_selected_conversation(self, generate_reply_mock):
        selected = Conversation.objects.create(title="Selected", owner=self.user)
        unrelated = Conversation.objects.create(title="Unrelated", owner=self.user)
        Message.objects.create(conversation=selected, role=Message.Role.USER, content="Selected context")
        Message.objects.create(conversation=selected, role=Message.Role.ASSISTANT, content="Selected reply")
        Message.objects.create(conversation=unrelated, role=Message.Role.USER, content="Do not include this")
        Message.objects.create(conversation=unrelated, role=Message.Role.ASSISTANT, content="Unrelated reply")

        response = self.client.post("/api/chat/", {"message": "Continue", "conversation_id": selected.id}, format="json")

        self.assertEqual(response.status_code, 200)
        generate_reply_mock.assert_called_once_with("Continue", "test-key", "test-model", history=[
            {"role": "user", "content": "Selected context"},
            {"role": "assistant", "content": "Selected reply"},
        ])

    @override_settings(GEMINI_API_KEY="test-key", GEMINI_MODEL="test-model")
    @patch("chat.views.generate_reply", side_effect=ChatServiceError("Provider timed out.", 504))
    def test_gemini_failure_does_not_create_persisted_history(self, generate_reply_mock):
        response = self.client.post("/api/chat/", {"message": "No save", "persist": True}, format="json")
        self.assertEqual(response.status_code, 504)
        self.assertEqual(Conversation.objects.count(), 0)
        self.assertEqual(Message.objects.count(), 0)

    def test_conversation_list_orders_by_recent_activity(self):
        older = Conversation.objects.create(title="Older", owner=self.user)
        newer = Conversation.objects.create(title="Newer", owner=self.user)
        response = self.client.get("/api/conversations/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["id"] for item in response.data], [newer.id, older.id])

    def test_conversation_detail_returns_messages_in_creation_order(self):
        conversation = Conversation.objects.create(title="Ordered", owner=self.user)
        first = Message.objects.create(conversation=conversation, role=Message.Role.USER, content="First")
        second = Message.objects.create(conversation=conversation, role=Message.Role.ASSISTANT, content="Second")
        response = self.client.get(f"/api/conversations/{conversation.id}/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["id"] for item in response.data["messages"]], [first.id, second.id])

    def test_delete_conversation_also_deletes_messages(self):
        conversation = Conversation.objects.create(title="Delete", owner=self.user)
        Message.objects.create(conversation=conversation, role=Message.Role.USER, content="Remove me")
        response = self.client.delete(f"/api/conversations/{conversation.id}/")
        self.assertEqual(response.status_code, 204)
        self.assertFalse(Conversation.objects.filter(pk=conversation.id).exists())
        self.assertEqual(Message.objects.count(), 0)

    @override_settings(GEMINI_API_KEY="test-key", GEMINI_MODEL="test-model")
    @patch("chat.views.generate_reply", return_value="Answer")
    def test_title_is_limited_to_80_characters(self, generate_reply_mock):
        prompt = "x" * 120
        response = self.client.post("/api/chat/", {"message": prompt, "persist": True}, format="json")
        self.assertEqual(len(Conversation.objects.get(pk=response.data["conversation_id"]).title), 80)
