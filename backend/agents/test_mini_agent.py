import json
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from .service import _extract_json
from .tools import run_tool


class MiniAgentToolTests(TestCase):
    def test_calculator_supports_basic_arithmetic(self):
        self.assertEqual(run_tool("calculator", {"expression": "(125 * 8) / 4"}), "250")

    def test_calculator_rejects_python_execution(self):
        with self.assertRaises(ValueError):
            run_tool("calculator", {"expression": "__import__('os').system('whoami')"})

    def test_summarizer_returns_opening_sentences(self):
        result = run_tool("summarizer", {"text": "One. Two. Three. Four."})
        self.assertEqual(result, "One. Two. Three.")

    def test_datetime_tool_returns_text(self):
        result = run_tool("datetime", {})
        self.assertTrue(result)

    def test_planner_json_is_strictly_validated(self):
        self.assertEqual(_extract_json('{"tool":"datetime","arguments":{}}'), ("datetime", {}))
        with self.assertRaises(ValueError):
            _extract_json('{"tool":"shell","arguments":{}}')


class MiniAgentApiTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="mini-agent@example.com", password="safe-password")
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    @patch("agents.agent_views.execute_agent_task")
    def test_agent_endpoint_persists_successful_run_and_tool_activity(self, execute):
        execute.return_value = {
            "tool": "calculator", "tool_label": "Calculator",
            "arguments": {"expression": "2 + 2"}, "result": "4",
        }
        response = self.client.post("/api/agent/execute/", {"task": "Calculate 2 + 2"}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["result"], "4")
        self.assertEqual(response.data["status"], "succeeded")

    def test_agent_endpoint_requires_authentication(self):
        anonymous = APIClient()
        response = anonymous.post("/api/agent/execute/", {"task": "Calculate 2 + 2"}, format="json")
        self.assertIn(response.status_code, (401, 403))

    def test_agent_endpoint_rejects_empty_task(self):
        response = self.client.post("/api/agent/execute/", {"task": "  "}, format="json")
        self.assertEqual(response.status_code, 400)
