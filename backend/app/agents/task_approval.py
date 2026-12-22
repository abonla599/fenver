"""后台任务的授权停点。参数只保存在一次性审批票据里，任务里只留展示信息。"""
from dataclasses import dataclass

from app.agents.task_store import TaskStatus
from app.core import approval
from app.tools.executor import execute_tool_detailed
from app.tools.registry import is_available, tools_registry


def _reference(task):
    return f"{task.task_id}:{task.attempt_id}"


def is_approval(task):
    return (task.status is TaskStatus.WAITING_USER and bool(task.request_id)
            and isinstance(task.resume_cursor, dict)
            and task.resume_cursor.get("kind") == "approval")


def _eligible(name):
    info = tools_registry.get(name)
    # 同时声明“需要审批”和“可挂起”的工具仍受执行器的组合禁令约束。
    return bool(info and info.get("requires_approval") and not info.get("suspends")
                and is_available(info))


class ApprovalNeeded(Exception):
    """把待确认的工具请求交还编排器，模型无权消费票据。"""

    def __init__(self, tool_name, arguments):
        super().__init__("等待用户确认工具调用")
        self.tool_name = tool_name
        self.arguments = arguments

    def park(self, task):
        ticket = approval.create_approval_request(
            self.tool_name, self.arguments, task.user_id, task_ref=_reference(task))
        task.wait_for_user(ticket["plan_summary"], {
            "kind": "approval", "tool_name": self.tool_name, "expires_at": ticket["expires_at"],
        })
        return {"task_id": task.task_id, "status": "waiting_user"}


def check_tool(task, name, arguments):
    # Chat's user/tool round fuse has no authority over an independent task.
    # Each task is stopped at its own reject decision instead.
    if isinstance(arguments, dict) and _eligible(name):
        raise ApprovalNeeded(name, arguments)


@dataclass(frozen=True)
class TaskApproval:
    reference: str
    tool_name: str

    @classmethod
    def current(cls, task):
        if not is_approval(task) or not task.attempt_id or task.cancelled:
            return None
        cursor = task.resume_cursor
        name = cursor.get("tool_name")
        index = task.current_subtask
        if (not isinstance(name, str) or type(index) is not int
                or not 0 <= index < len(task.subtasks) or len(task.results) != index
                or cursor.get("subtask_index") != index):
            return None
        ref = _reference(task)
        if not approval.task_ticket_pending(ref, task.user_id, name):
            return None
        return cls(ref, name)

    def reject(self, user_id):
        return approval.consume_ticket(None, "reject", user_id, task_ref=self.reference,
                                       task_tool=self.tool_name)

    def execute(self, user_id):
        ticket = approval.consume_ticket(None, "allow", user_id, task_ref=self.reference,
                                         task_tool=self.tool_name)
        if ticket is None or not _eligible(self.tool_name):
            raise RuntimeError("授权已过期或工具不可用，未执行。")
        outcome = execute_tool_detailed(ticket.tool_name, ticket.arguments,
                                        user_id=user_id, granted_ticket=ticket)
        approval.record_execution(None, outcome.text, outcome.ok, task_ticket=ticket,
                                  suspended=outcome.suspended)
        if not outcome.ok or outcome.suspended:
            raise RuntimeError("授权操作未能完成，请核对工具结果。")
        return {"tool_name": ticket.tool_name, "result": outcome.text}
