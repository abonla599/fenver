"""Validate model-suggested task steps before persistence or execution.

No model call, dispatch, retry, tool approval or identity change is performed
here. Invalid structured output is an error, not a second set of instructions.
"""
import json
import re

MAX_STEPS = 5
MAX_STEP_CHARS = 1000
MAX_RESPONSE_CHARS = 8192
_ERROR = "没有得到可执行的计划，请重试或把目标写得更具体。"
_FENCE = re.compile(r"\A```(?:json)?[ \t]*\r?\n(.*?)\r?\n```\Z", re.I | re.S)
_LIST_PREFIX = re.compile(r"^\s*(?:[-*•]\s+|\d{1,3}[.、)）]\s*)")


def validate_plan(plan: object) -> list[str]:
    """Shared boundary for sync and background orchestration."""
    if not isinstance(plan, list) or not 1 <= len(plan) <= MAX_STEPS:
        raise ValueError(_ERROR)
    cleaned = []
    for step in plan:
        if not isinstance(step, str):
            raise ValueError(_ERROR)
        value = step.strip()
        if (not value or len(value) > MAX_STEP_CHARS
                or any(ord(c) < 32 or ord(c) == 127 for c in value)):
            raise ValueError(_ERROR)
        cleaned.append(value)
    return cleaned


def parse_plan_response(response: object) -> list[str]:
    """Support JSON arrays and the existing plain-text step fallback.

    The text fallback is only for unstructured lines. Never turn invalid JSON,
    code fences, or a partial/oversize plan into executable text steps.
    """
    if not isinstance(response, str) or not response.strip() or len(response) > MAX_RESPONSE_CHARS:
        raise ValueError(_ERROR)
    text = response.strip()
    fenced = text.startswith("```")
    if fenced:
        match = _FENCE.fullmatch(text)
        if match is None:
            raise ValueError(_ERROR)
        text = match.group(1).strip()
    try:
        plan = json.loads(text)
    except (ValueError, RecursionError):
        lines = [_LIST_PREFIX.sub("", line).strip()
                 for line in text.splitlines() if line.strip()]
        if fenced or any(line.startswith(("[", "{", "]", "}", "```"))
                         for line in lines):
            raise ValueError(_ERROR) from None
        return validate_plan(lines)
    return validate_plan(plan)
