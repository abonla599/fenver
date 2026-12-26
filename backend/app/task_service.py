"""任务中心的查询、可见性和原子写入。请求校验和 HTTP 状态映射归 task_router。"""
from copy import copy
from dataclasses import dataclass
from types import ModuleType
from typing import Optional

from app.agents import task_followups, task_result_publication


@dataclass(frozen=True)
class TaskService:
    """复用启动时加载的存储和执行池。编排器不可用时，仍可读取已有任务。"""

    storage: Optional[ModuleType]
    center: Optional[ModuleType]

    def _task_for_principal(self, task_id, user_id, is_admin):
        # 不存在和越权均返回 None。管理视图可以看他人的任务，不能恢复其执行。
        task = self.storage.get_task(task_id)
        if task is None or (not is_admin and task.user_id != user_id):
            return None
        return task

    def detail(self, task_id, *, user_id, is_admin):
        with self.storage._lock:
            task = self._task_for_principal(task_id, user_id, is_admin)
            if task is None:
                return None
            if self.center is not None:
                task = self.center.snapshot(task)
        return _detail_view(task, user_id, self.center, self.storage.waiting_timeout_info)

    def list_tasks(self, *, user_id, is_admin, mine, status, offset, limit, activity_sort=None):
        if self.storage is None:
            return {"total": 0, "tasks": []}
        owner = None if is_admin and not mine else user_id
        if self.center is not None:
            tasks = self.center.list_snapshot(owner)
        else:
            with self.storage._lock:
                values = (self.storage.task_store.values() if owner is None
                          else self.storage.tasks_of(owner))
                tasks = [copy(task) for task in values]
        return _page_view(tasks, self.center, self.storage.TaskStatus.WAITING_USER,
                          user_id=user_id, is_admin=is_admin, mine=mine, status=status, offset=offset, limit=limit,
                          activity_sort=activity_sort)

    def cancel(self, task_id, *, user_id, is_admin):
        # 归属判断和执行权判定共用存储的可重入锁。并发删除后不能重新写回旧对象。
        with self.storage._lock:
            task = self._task_for_principal(task_id, user_id, is_admin)
            if task is None:
                return None
            return self.storage.cancel_task(task), task.status

    def delete(self, task_id, *, user_id, is_admin):
        with self.storage._lock:
            if self._task_for_principal(task_id, user_id, is_admin) is None:
                return None
            if self.storage.is_executing(task_id):
                return "executing"
            self.storage.delete_task(task_id)
            return "deleted"


def _detail_view(task, user_id, task_center, waiting_timeout_info):
    own = task.user_id == user_id
    cursor = getattr(task, "resume_cursor", None)
    if not own:
        # The admin operations view only consumes question; the stored cursor
        # also carries tool arguments, resume state and arbitrary future keys.
        # Keep its existing display contract without exposing execution data.
        question = cursor.get("question") if isinstance(cursor, dict) else None
        cursor = {"question": question} if isinstance(question, str) else None
    response = {
        "task_id": task.task_id,
        "background": bool(task.request_id),
        "interrupted_by_restart": task.interrupted_by_restart,
        "phase": task.phase,
        "stop_requested": task.stop_requested,
        "checkpoint_id": task_center.recovery_key(task) if own and task_center else None,
        "step_results": task.results if own else None,
        "task_usage": task.task_usage if own else None,
        "approval": task_center.approval_view(task) if own and task_center else None,
        "user_id": task.user_id,
        "legacy": bool(getattr(task, "legacy", False)),
        "goal": task.goal,
        "status": task.status,
        "current_subtask": task.current_subtask,
        "total_subtasks": len(task.subtasks),
        "subtasks": task.subtasks,
        "results": task.results if task.status == "completed" else None,
        "final_answer": task.final_answer,
        "error": task.error,
        "created_at": task.created_at,
        "updated_at": getattr(task, "updated_at", None),
        "cancelled": task.cancelled,
        #  等待用户这一态要答得出三件事——在等什么（游标里的 question）、
        # 能不能续（can_resume，**布尔字段**，不是状态字面量）、等了多久（waiting_since）。
        # 字段为向后兼容的可选扩展；旧客户端仍能读取原有状态。
        "can_resume": bool(getattr(task, "can_resume", False)),
        "waiting_since": getattr(task, "waiting_since", None),
        "resume_cursor": cursor,
        #  一条 ended 的任务**为什么**结束 ——
        # failed / cancelled_by_timeout / cancelled_by_user（None = 还没定论，或那一态
        # 本身答得出原因）。以前这件事只有 `error` 里一句中文能说，客户端要为每种措辞
        # 写一份 matcher。纯读字段：这一格不新增任何一次落盘、也不依赖墙上时钟。
        "end_reason": getattr(task, "end_reason", None),
    }
    if own and task.steering_session_id:
        response["steering"] = task_followups.detail(task)
        response["result_publication"] = task_result_publication.detail(task)
    # 超时计算是纯读取，作废只发生在执行入口。
    response.update(waiting_timeout_info(task))
    if task.subtasks:
        response["progress_percent"] = round(
            (task.current_subtask / len(task.subtasks)) * 100, 1
        )
    else:
        response["progress_percent"] = 0
    return response


def _activity_rank(task, waiting):
    if task.interrupted_by_restart or task.status in ("failed", "cancelled"):
        return 3
    if task.status == "completed":
        return 2
    if task.status == waiting:
        return 0
    if task.status in ("pending", "running"):
        return 1
    # Unknown future statuses must not be mislabeled as successful history.
    return 4


def _activity_order_key(task):
    value = getattr(task, "updated_at", None) or task.created_at
    return (value if isinstance(value, str) else "", task.task_id)


def _activity_summary(task):
    # The opt-in owner list shows a bounded excerpt of an already persisted
    # result, never a generated or inferred result; keep old/admin views intact.
    if task.status == "completed":
        value = task.final_answer
    elif task.status in ("failed", "cancelled"):
        value = task.error
    elif isinstance(task.results, list) and task.results:
        value = task.results[-1]
    else:
        value = None
    if not isinstance(value, str):
        return ""
    preview = " ".join(value.split())
    return preview[:120] + ("…" if len(preview) > 120 else "")


def _page_view(tasks, task_center, waiting, *, user_id, is_admin, mine, status, offset, limit,
               activity_sort=None):
    stored_total = len(tasks)
    waiting_total = sum(t.status == waiting for t in tasks)
    if status == "interrupted":
        tasks = [t for t in tasks if t.interrupted_by_restart]
    elif status:
        tasks = [t for t in tasks if t.status == status and not t.interrupted_by_restart]
    total = len(tasks)
    # This opt-in sort is global within the owner snapshot, never per page.
    # Old records have no last-update timestamp; fall back to their creation
    # sort key without inventing a value for updated_at.
    activity_sort = activity_sort if (mine and limit is not None
                                      and activity_sort in ("status", "updated")) else None
    if activity_sort:
        tasks.sort(key=_activity_order_key, reverse=True)
        if activity_sort == "status":
            tasks.sort(key=lambda t: _activity_rank(t, waiting))
    elif mine or limit is not None:
        tasks.sort(key=lambda t: t.created_at, reverse=True)
        tasks.sort(key=lambda t: t.status != waiting)
    tasks = tasks[offset:offset + limit if limit is not None else None]
    body = {
        "total": total,
        "tasks": [
            {
                "task_id": t.task_id,
                "goal": t.goal[:50] + "..." if len(t.goal) > 50 else t.goal,
                "status": t.status,
                "user_id": t.user_id,
                "legacy": bool(getattr(t, "legacy", False)),
                "progress": f"{t.current_subtask}/{len(t.subtasks)}",
                "created_at": t.created_at,
                "updated_at": getattr(t, "updated_at", None),
                "background": bool(t.request_id),
                "awaiting_approval": bool(task_center and task_center.is_approval(t)),
                "interrupted_by_restart": t.interrupted_by_restart,
                "stop_requested": t.stop_requested,
                **({"activity_summary": _activity_summary(t)}
                   if activity_sort and t.user_id == user_id else {}),
                **({"steering": task_followups.linkage(t)}
                   if t.user_id == user_id and t.steering_session_id else {}),
            }
            for t in tasks
        ]
    }
    # 等待数跨分页和筛选。全库计数只能给管理视图，不能泄漏给普通用户。
    if mine and limit is not None:
        body["waiting_total"] = waiting_total
        if activity_sort:
            body["activity_sort"] = activity_sort
    if is_admin and not mine:
        body["stored_total"] = stored_total
    return body
