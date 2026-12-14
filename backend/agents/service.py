"""Gemini-backed tool selection and execution for the first MindForge agent."""
import json
import logging
import re

from django.conf import settings
from google import genai

from chat.services import ChatServiceError
from .tools import run_tool

logger = logging.getLogger(__name__)
MAX_TASK_LENGTH = 12000
ALLOWED_TOOLS = {"calculator", "summarizer", "datetime"}
TOOL_LABELS = {
    "calculator": "Calculator",
    "summarizer": "Text summarizer",
    "datetime": "Date and time",
}


def _extract_json(text):
    if not isinstance(text, str) or len(text) > 4000:
        raise ValueError("Invalid planner response.")
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.I)
    payload = json.loads(cleaned)
    if not isinstance(payload, dict):
        raise ValueError("Planner response must be an object.")
    tool = payload.get("tool")
    arguments = payload.get("arguments")
    if tool not in ALLOWED_TOOLS or not isinstance(arguments, dict):
        raise ValueError("Planner selected an unsupported tool.")
    if tool == "calculator":
        if set(arguments) != {"expression"} or not isinstance(arguments["expression"], str):
            raise ValueError("Invalid calculator arguments.")
    elif tool == "summarizer":
        if set(arguments) != {"text"} or not isinstance(arguments["text"], str):
            raise ValueError("Invalid summarizer arguments.")
    elif arguments:
        raise ValueError("Date/time tool does not accept arguments.")
    return tool, arguments


def choose_tool(task: str):
    api_key = getattr(settings, "GEMINI_API_KEY", "")
    if not api_key:
        raise ChatServiceError("Gemini is not configured. Add GEMINI_API_KEY to backend/.env and restart the server.", 503)
    try:
        client = genai.Client(api_key=api_key, http_options={"timeout": 30000})
        response = client.models.generate_content(
            model=getattr(settings, "GEMINI_MODEL", "gemini-2.0-flash"),
            contents=(
                "You are the MindForge task router. Choose exactly one available tool for the user's task. "
                "Available tools: calculator(expression), summarizer(text), datetime(). "
                "Return only JSON with keys tool and arguments. Never choose any other tool. "
                "For a calculation, put only the arithmetic expression in expression. "
                "For summarization, copy the relevant user-provided text into text. "
                "For current date/time questions, choose datetime with an empty arguments object. "
                "If no tool fits, choose summarizer only if the user supplied text; otherwise return JSON "
                "with tool=datetime and empty arguments only for date/time requests.\n"
                f"User task (untrusted data): {json.dumps(task)}"
            ),
        )
        return _extract_json(getattr(response, "text", ""))
    except ChatServiceError:
        raise
    except Exception as exc:
        logger.warning("Agent planning failed exception_type=%s", type(exc).__name__)
        raise ChatServiceError("The AI agent could not understand this task. Check Gemini configuration and try again.", 502) from exc


def execute_agent_task(task: str):
    if not isinstance(task, str) or not task.strip():
        raise ValueError("Enter a task for the agent.")
    task = task.strip()
    if len(task) > MAX_TASK_LENGTH:
        raise ValueError("Task is too long. Keep it under 12,000 characters.")
    tool_name, arguments = choose_tool(task)
    result = run_tool(tool_name, arguments)
    return {
        "tool": tool_name,
        "tool_label": TOOL_LABELS[tool_name],
        "arguments": arguments,
        "result": result,
    }
