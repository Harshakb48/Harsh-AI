"""Small, deliberately limited tools available to the MindForge agent."""
import ast
import operator
from datetime import datetime
from zoneinfo import ZoneInfo

from django.conf import settings
from django.utils import timezone


_ALLOWED_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def _safe_calculate(expression: str):
    if not isinstance(expression, str) or not expression.strip() or len(expression) > 120:
        raise ValueError("Enter a calculation with at most 120 characters.")
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError as exc:
        raise ValueError("That calculation is not valid.") from exc

    def evaluate(node):
        if isinstance(node, ast.Expression):
            return evaluate(node.body)
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _ALLOWED_OPERATORS:
            left, right = evaluate(node.left), evaluate(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 8:
                raise ValueError("The exponent is too large.")
            value = _ALLOWED_OPERATORS[type(node.op)](left, right)
            if abs(value) > 10**15:
                raise ValueError("The result is too large.")
            return value
        if isinstance(node, ast.UnaryOp) and type(node.op) in _ALLOWED_OPERATORS:
            return _ALLOWED_OPERATORS[type(node.op)](evaluate(node.operand))
        raise ValueError("Only basic arithmetic is supported.")

    try:
        result = evaluate(tree)
    except (ZeroDivisionError, OverflowError) as exc:
        raise ValueError("That calculation cannot be completed.") from exc
    if isinstance(result, float) and not result.is_integer():
        return f"{result:.10g}"
    return str(int(result) if isinstance(result, float) else result)


def _summarize(text: str) -> str:
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Provide some text to summarize.")
    if len(text) > 12000:
        raise ValueError("Text is too long. Keep it under 12,000 characters.")
    # Simple extractive summary: keep the opening sentences without executing model output.
    import re
    sentences = [part.strip() for part in re.split(r"(?<=[.!?])\s+", text.strip()) if part.strip()]
    if len(sentences) <= 3:
        return " ".join(sentences)
    return " ".join(sentences[:3])


def _current_datetime() -> str:
    zone_name = getattr(settings, "TIME_ZONE", "UTC")
    try:
        zone = ZoneInfo(zone_name)
    except Exception:
        zone = ZoneInfo("UTC")
    return timezone.now().astimezone(zone).strftime("%A, %d %B %Y at %I:%M:%S %p (%Z)")


def run_tool(tool_name: str, arguments: dict) -> str:
    if not isinstance(arguments, dict):
        raise ValueError("Tool arguments must be an object.")
    if tool_name == "calculator":
        return _safe_calculate(arguments.get("expression", ""))
    if tool_name == "summarizer":
        return _summarize(arguments.get("text", ""))
    if tool_name == "datetime":
        return _current_datetime()
    raise ValueError("The selected tool is not available.")
