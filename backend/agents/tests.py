from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from rest_framework.test import APIClient

from chat.models import Conversation

from .models import AgentApproval, AgentRun, AgentStep, ToolInvocation


class AgentApiTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="agent-user@example.com", email="agent-user@example.com", password="safe-password"
        )
        self.other_user = User.objects.create_user(
            username="other-agent@example.com", email="other-agent@example.com", password="safe-password"
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def test_registry_returns_only_public_profile_metadata(self):
        response = self.client.get("/api/agents/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual({profile["key"] for profile in response.data}, {"general", "research", "coding", "data_analyst"})
        self.assertTrue(all(set(profile) == {"key", "display_name", "description"} for profile in response.data))
        self.assertNotIn("prompt", str(response.data).lower())

    def test_anonymous_users_cannot_list_profiles_or_create_runs(self):
        anonymous = APIClient()
        self.assertEqual(anonymous.get("/api/agents/").status_code, 403)
        self.assertEqual(
            anonymous.post("/api/agent-runs/", {"goal": "Do work", "agent_key": "general"}, format="json").status_code,
            403,
        )

    def test_authenticated_user_can_create_queued_run(self):
        conversation = Conversation.objects.create(owner=self.user, title="Planning context")
        response = self.client.post("/api/agent-runs/", {
            "goal": "Research Python Django and prepare a beginner roadmap",
            "agent_key": "research",
            "conversation_id": conversation.id,
        }, format="json")
        self.assertEqual(response.status_code, 201)
        run = AgentRun.objects.get(pk=response.data["id"])
        self.assertEqual(run.owner, self.user)
        self.assertEqual(run.conversation, conversation)
        self.assertEqual(run.status, AgentRun.Status.QUEUED)
        self.assertIsNone(run.plan)
        self.assertEqual(response.data["status"], "queued")

    def test_null_conversation_is_allowed(self):
        response = self.client.post("/api/agent-runs/", {"goal": "Organize my next steps", "agent_key": "general", "conversation_id": None}, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertIsNone(response.data["conversation_id"])

    def test_empty_goal_and_invalid_profile_are_rejected(self):
        empty = self.client.post("/api/agent-runs/", {"goal": "   ", "agent_key": "general"}, format="json")
        invalid_profile = self.client.post("/api/agent-runs/", {"goal": "Do useful work", "agent_key": "unregistered"}, format="json")
        self.assertEqual(empty.status_code, 400)
        self.assertEqual(invalid_profile.status_code, 400)
        self.assertEqual(AgentRun.objects.count(), 0)

    def test_conversation_must_belong_to_request_user(self):
        other_conversation = Conversation.objects.create(owner=self.other_user, title="Private")
        response = self.client.post("/api/agent-runs/", {
            "goal": "Use this context", "agent_key": "general", "conversation_id": other_conversation.id,
        }, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(AgentRun.objects.count(), 0)

    def test_client_cannot_assign_owner_status_or_other_server_fields(self):
        response = self.client.post("/api/agent-runs/", {
            "goal": "Do useful work", "agent_key": "general", "owner": self.other_user.id, "status": "succeeded",
        }, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(AgentRun.objects.count(), 0)

    def test_run_list_contains_only_request_users_runs(self):
        own = AgentRun.objects.create(owner=self.user, goal="My run", agent_key="general")
        AgentRun.objects.create(owner=self.other_user, goal="Other run", agent_key="coding")
        response = self.client.get("/api/agent-runs/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["id"] for item in response.data], [own.id])

    def test_user_cannot_retrieve_another_users_run(self):
        other_run = AgentRun.objects.create(owner=self.other_user, goal="Private run", agent_key="research")
        response = self.client.get(f"/api/agent-runs/{other_run.id}/")
        self.assertEqual(response.status_code, 404)

    def test_details_return_ordered_steps_and_safe_invocation_and_approval_summaries(self):
        run = AgentRun.objects.create(owner=self.user, goal="Prepare a plan", agent_key="general")
        later = AgentStep.objects.create(run=run, sequence=2, description="Second step")
        earlier = AgentStep.objects.create(run=run, sequence=1, description="First step")
        invocation = ToolInvocation.objects.create(
            step=earlier,
            tool_name="calculator",
            arguments={"expression": "2 + 2"},
            status=ToolInvocation.Status.PENDING_APPROVAL,
        )
        approval = AgentApproval.objects.create(
            owner=self.user,
            run=run,
            invocation=invocation,
            action_description="Review the requested action",
        )

        response = self.client.get(f"/api/agent-runs/{run.id}/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual([step["id"] for step in response.data["steps"]], [earlier.id, later.id])
        invocation_data = response.data["steps"][0]["tool_invocations"][0]
        self.assertEqual(invocation_data["tool_name"], "calculator")
        self.assertNotIn("arguments", invocation_data)
        self.assertEqual(response.data["approvals"][0]["id"], approval.id)
        self.assertNotIn("owner", response.data["approvals"][0])

    def test_duplicate_step_sequence_is_rejected_by_database_constraint(self):
        run = AgentRun.objects.create(owner=self.user, goal="Prepare a plan", agent_key="general")
        AgentStep.objects.create(run=run, sequence=1, description="First")
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                AgentStep.objects.create(run=run, sequence=1, description="Duplicate")

    def test_tool_invocation_rejects_credential_fields_and_mismatched_approval_owner(self):
        run = AgentRun.objects.create(owner=self.user, goal="Prepare a plan", agent_key="general")
        step = AgentStep.objects.create(run=run, sequence=1, description="Review input")
        with self.assertRaises(ValidationError):
            ToolInvocation.objects.create(
                step=step, tool_name="search", arguments={"authorization": "Bearer placeholder"}
            )
        invocation = ToolInvocation.objects.create(step=step, tool_name="calculator", arguments={"expression": "2 + 2"})
        with self.assertRaises(ValidationError):
            AgentApproval.objects.create(
                owner=self.other_user, run=run, invocation=invocation, action_description="Approve action"
            )

    def test_session_authenticated_run_creation_requires_csrf(self):
        session_client = APIClient(enforce_csrf_checks=True)
        csrf = session_client.get("/api/auth/csrf/").data["csrfToken"]
        session_client.post(
            "/api/auth/login/",
            {"email": self.user.email, "password": "safe-password"},
            format="json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        response = session_client.post(
            "/api/agent-runs/", {"goal": "Create a safe task", "agent_key": "general"}, format="json"
        )
        self.assertEqual(response.status_code, 403)
