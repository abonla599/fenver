"""Data-minimized operational diagnostics for model and tool execution.

These logs are visible to the server operator, not scoped conversation history.
Only fixed event names, reviewed built-in operation labels, bounded integer
counters and coarse error categories belong here. Neither opt-in verbose mode
nor a malformed upstream/tool response is authority to print private content.
The caller still owns model context, trace frames, result and exception semantics.
"""

_CHANNELS = {
    "pipeline": "Pipeline",
    "stream": "Stream",
    "task": "TaskAgent",
    "react": "ReActAgent",
    "executor": "Tools",
    "orchestrator": "Orchestrator",
}
_EVENTS = frozenset({
    "started", "round", "time_limit", "model_error", "tool_candidate", "tool_dispatch",
    "tool_finished", "tool_blocked", "approval_blocked", "invalid_arguments",
    "tool_error", "final_answer", "round_limit", "suspension_config_error",
    "suspension_config_missing", "arguments_dropped", "output_truncated",
    "planning_error", "task_error", "park_sweep_error", "park_sweep_expired",
})
# Intentionally fixed, never learned from registry/MCP or model arguments.
# Even a registered external name may contain private text.
_PUBLIC_TOOLS = frozenset({
    "calculator", "web_search", "web_read", "help", "execute_code", "http_fetch",
    "today_plan", "plan_add", "propose_scheduled_action",
})
_OUTCOMES = frozenset({"succeeded", "failed", "suspended"})


def _error_category(error: BaseException) -> str:
    """Never stringify an exception or print a dynamically named class."""
    kind = type(error)
    for klass, label in (
        (TimeoutError, "timeout"), (PermissionError, "permission"),
        (FileNotFoundError, "missing"), (ConnectionError, "connection"),
        (ValueError, "invalid"), (TypeError, "invalid"), (OSError, "io"),
    ):
        if issubclass(kind, klass):
            return label
    return "other"


def flow_log(channel: str, event: str, *, tool=None, round_no=None,
             count=None, limit=None, duration=None, outcome=None, error=None) -> None:
    """Print one bounded, single-line, non-content diagnostic; never fail work.

    Text is selected only from fixed allowlists; no arbitrary log-message
    parameter exists. A tool name is emitted only if it matches a reviewed
    built-in label verbatim. Counters describe execution (including how many disallowed fields
    were discarded), never field names, user identifiers, paths, raw errors,
    input lengths, or tool result text.
    """
    if (type(channel) is not str or channel not in _CHANNELS or
            type(event) is not str or event not in _EVENTS):
        return
    fields = [f"[{_CHANNELS[channel]}]", f"event={event}"]
    if tool is not None:
        label = tool if type(tool) is str and tool in _PUBLIC_TOOLS else "other"
        fields.append(f"tool={label}")
    for key, value in (("round", round_no), ("count", count),
                       ("limit", limit), ("duration_s", duration)):
        if type(value) is int and 0 <= value <= 1_000_000:
            fields.append(f"{key}={value}")
    if type(outcome) is str and outcome in _OUTCOMES:
        fields.append(f"outcome={outcome}")
    if isinstance(error, BaseException):
        fields.append(f"error_kind={_error_category(error)}")
    try:
        print(" ".join(fields), flush=True)
    except Exception:
        # Broken stdout (closed pipe, encoding, etc.) is not a failed tool
        # action. Never retry the tool or alter its receipt because of logging.
        pass
