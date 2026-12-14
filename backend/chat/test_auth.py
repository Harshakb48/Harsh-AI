from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient
from django.core.management import call_command
from io import StringIO
from unittest.mock import patch

from .models import Conversation, Message


class SessionAuthenticationTests(TestCase):
    def setUp(self):
        self.client = APIClient(enforce_csrf_checks=True)
        csrf_response = self.client.get("/api/auth/csrf/")
        self.csrf_token = csrf_response.data["csrfToken"]

    def post_csrf(self, path, data=None):
        self.csrf_token = self.client.get("/api/auth/csrf/").data["csrfToken"]
        return self.client.post(path, data or {}, format="json", HTTP_X_CSRFTOKEN=self.csrf_token)

    def test_registration_hashes_password_and_establishes_persistent_session(self):
        response = self.post_csrf("/api/auth/register/", {"email": "new@example.com", "password": "very-safe-password"})
        self.assertEqual(response.status_code, 201)
        user = User.objects.get(email="new@example.com")
        self.assertNotEqual(user.password, "very-safe-password")
        self.assertTrue(user.check_password("very-safe-password"))
        self.assertTrue(self.client.get("/api/auth/me/").data["authenticated"])
        # A separate client with the same session cookie represents a browser refresh.
        refreshed = APIClient(enforce_csrf_checks=True)
        refreshed.cookies.update(self.client.cookies)
        self.assertTrue(refreshed.get("/api/auth/me/").data["authenticated"])

    def test_registration_requires_csrf(self):
        response = APIClient(enforce_csrf_checks=True).post(
            "/api/auth/register/", {"email": "csrf@example.com", "password": "very-safe-password"}, format="json"
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(User.objects.filter(email="csrf@example.com").exists())

    def test_memory_settings_write_requires_authenticated_csrf_token(self):
        user = User.objects.create_user(
            username="csrf-memory@example.com", email="csrf-memory@example.com", password="very-safe-password"
        )
        self.client = APIClient(enforce_csrf_checks=True)
        csrf_token = self.client.get("/api/auth/csrf/").data["csrfToken"]
        self.client.post(
            "/api/auth/login/", {"email": user.email, "password": "very-safe-password"},
            format="json", HTTP_X_CSRFTOKEN=csrf_token,
        )
        response = self.client.patch("/api/memory/settings/", {"enabled": True}, format="json")
        self.assertEqual(response.status_code, 403)

    def test_login_persists_until_logout_and_logout_clears_session(self):
        user = User.objects.create_user(username="login@example.com", email="login@example.com", password="very-safe-password")
        conversation = Conversation.objects.create(owner=user, title="Saved after refresh")
        Message.objects.create(conversation=conversation, role=Message.Role.USER, content="Persistent history")
        response = self.post_csrf("/api/auth/login/", {"email": "login@example.com", "password": "very-safe-password"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.cookies["sessionid"]["httponly"])
        self.assertEqual(response.cookies["sessionid"]["samesite"], "Lax")
        self.assertIn("csrftoken", response.cookies)
        self.assertTrue(self.client.get("/api/auth/me/").data["authenticated"])
        refreshed = APIClient(enforce_csrf_checks=True)
        refreshed.cookies.update(self.client.cookies)
        self.assertTrue(refreshed.get("/api/auth/me/").data["authenticated"])
        self.assertEqual(refreshed.get("/api/conversations/").data[0]["id"], conversation.id)
        self.assertEqual(refreshed.get(f"/api/conversations/{conversation.id}/").data["messages"][0]["content"], "Persistent history")
        logout_response = self.post_csrf("/api/auth/logout/")
        self.assertEqual(logout_response.status_code, 200)
        self.assertEqual(self.client.get("/api/auth/me/").data, {"authenticated": False})
        self.assertEqual(self.client.get("/api/conversations/").status_code, 403)

    def test_invalid_credentials_do_not_create_session(self):
        User.objects.create_user(username="valid@example.com", email="valid@example.com", password="very-safe-password")
        response = self.post_csrf("/api/auth/login/", {"email": "valid@example.com", "password": "incorrect"})
        self.assertEqual(response.status_code, 401)
        self.assertFalse(self.client.get("/api/auth/me/").data["authenticated"])

    @patch("chat.views.generate_reply")
    def test_users_cannot_list_view_append_or_delete_other_users_conversations(self, generate_reply_mock):
        first_user = User.objects.create_user(username="first@example.com", email="first@example.com", password="first-password")
        second_user = User.objects.create_user(username="second@example.com", email="second@example.com", password="second-password")
        conversation = Conversation.objects.create(owner=first_user, title="Private")
        Message.objects.create(conversation=conversation, role=Message.Role.USER, content="Private content")
        self.client.force_authenticate(user=second_user)

        self.assertEqual(self.client.get("/api/conversations/").data, [])
        self.assertEqual(self.client.get(f"/api/conversations/{conversation.id}/").status_code, 404)
        self.assertEqual(self.client.delete(f"/api/conversations/{conversation.id}/").status_code, 404)
        response = self.client.post("/api/chat/", {"message": "try append", "conversation_id": conversation.id}, format="json")
        self.assertEqual(response.status_code, 404)
        generate_reply_mock.assert_not_called()
        self.assertEqual(conversation.messages.count(), 1)

    @patch("chat.views.generate_reply", return_value="A mocked answer")
    def test_authenticated_chat_creates_conversation_owned_by_user(self, generate_reply_mock):
        user = User.objects.create_user(username="owner@example.com", email="owner@example.com", password="owner-password")
        self.client.force_authenticate(user=user)
        response = self.client.post("/api/chat/", {"message": "save me", "persist": True}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Conversation.objects.get(pk=response.data["conversation_id"]).owner, user)


class LegacyConversationOwnershipCommandTests(TestCase):
    def test_empty_database_does_not_create_an_owner_account(self):
        output = StringIO()
        call_command("assign_conversations_owner", stdout=output)
        self.assertEqual(User.objects.count(), 0)
        self.assertIn("no account was created", output.getvalue())

    def test_command_assigns_only_unowned_conversations_to_explicit_account(self):
        owner = User.objects.create_user(username="chosen@example.com", email="chosen@example.com", password="safe-password")
        legacy = Conversation.objects.create(title="Keep legacy history")
        existing = Conversation.objects.create(title="Already assigned", owner=owner)
        original_message = Message.objects.create(conversation=legacy, role=Message.Role.USER, content="Preserve this")
        call_command("assign_conversations_owner", email=owner.email, stdout=StringIO())
        legacy.refresh_from_db()
        existing.refresh_from_db()
        self.assertEqual(legacy.owner, owner)
        self.assertEqual(existing.owner, owner)
        self.assertEqual(legacy.messages.get().pk, original_message.pk)
        self.assertEqual(legacy.messages.get().content, "Preserve this")
