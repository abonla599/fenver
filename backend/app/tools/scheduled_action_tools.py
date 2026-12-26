"""Only the server-bound chat turn may create an unconfirmed typed proposal."""
from contextlib import contextmanager
from contextvars import ContextVar

from app.core import scheduled_actions
from app.tools.registry import register_tool, get_available_tools_schema
from app.tools.response import ToolResponse

_current = ContextVar("scheduled_proposal_scope", default=None)


@contextmanager
def proposal_scope(owner, session_id, assistant_message_id):
    scope = (owner, session_id, assistant_message_id) if owner and session_id and assistant_message_id else None
    token = _current.set(scope)
    try:
        yield
    finally:
        _current.reset(token)


def _available():
    return _current.get() is not None


@register_tool(
    name="propose_scheduled_action", needs_user=True, available=_available,
    description="提出待用户确认的后台计划，不会创建或执行。支持一次或固定周期会话内提醒；"
                "搜索监控仅检查已启用官方搜索结果中连续两次相同新匹配链接，不证实现实事件。"
                "用户必须点击真实确认卡，确认前不要声称已创建。时间须 ISO8601 带时区。",
    parameters={"type": "object", "additionalProperties": False,
                "properties": {
                    "kind": {"type": "string", "enum": ["reminder", "search_monitor"]},
                    "title": {"type": "string"}, "text": {"type": "string"},
                    "due_at": {"type": "string", "description": "首次运行ISO8601日期含时区"},
                    "recurrence": {"type": "string", "enum": ["once", "periodic", "daily", "weekdays", "weekly", "monthly"]},
                    "timezone": {"type": "string", "description": "IANA时区，例如Asia/Shanghai"},
                    "notification_enabled": {"type": "boolean"},
                    "interval_minutes": {"type": "integer", "description": "仅periodic：提醒最短5分钟，监控最短60分钟"},
                    "max_runs": {"type": "integer", "minimum": 1, "maximum": 30},
                    "query": {"type": "string", "description": "监控固定公开查询"},
                    "match_text": {"type": "string", "description": "监控精确匹配文字"},
                    "source": {"type": "string", "enum": ["bocha", "tavily"]},
                }, "required": ["kind", "title", "text", "due_at"]})
def propose_scheduled_action(kind, title, text, due_at, user_id="", interval_minutes=None,
                             max_runs=None, query=None, match_text=None, source=None,
                             recurrence=None, timezone="UTC", notification_enabled=True):
    scope = _current.get()
    if scope is None or scope[0] != user_id:
        return ToolResponse(False, error="此处没有可关联的会话，未创建计划。")
    owner, session_id, assistant_id = scope
    try:
        scheduled_actions.service().propose(
            owner, session_id, scheduled_actions._uuid("chat-proposal", assistant_id),
            {"kind": kind, "title": title, "text": text, "due_at": due_at,
             "recurrence": recurrence, "timezone": timezone,
             "notification_enabled": notification_enabled,
             "interval_minutes": interval_minutes, "max_runs": max_runs,
             "query": query, "match_text": match_text, "source": source},
            assistant_message_id=assistant_id)
        return ToolResponse(True, data="已保存待确认方案。请用户查看并点击确认；计划尚未创建。")
    except scheduled_actions.ActionError as exc:
        return ToolResponse(False, error=str(exc))


def augment_schema(schema):
    if schema is None or not _available():
        return schema
    if any(row.get("function", {}).get("name") == "propose_scheduled_action" for row in schema):
        return schema
    return [*schema, *(row for row in get_available_tools_schema()
                       if row.get("function", {}).get("name") == "propose_scheduled_action")]
