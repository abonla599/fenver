"""有界的进程内任务执行。数据根由单进程独占，重启后只由本人显式续跑。"""
import uuid
from concurrent.futures import ThreadPoolExecutor
from copy import copy

from fastapi import HTTPException

from app.agents import task_store as store
from app.agents import task_result_publication
from app.agents.task_delivery_cursor import DeliveryCursor
from app.agents.orchestrator import _trusted_failed_breakpoint
from app.agents.task_approval import TaskApproval, is_approval
from app.agents.task_store import Task, TaskStatus
from app.core import task_progress, task_link_clock
from app.core.provider_continuity import bind_provider


def recovery_key(task):
    """用户同意重做未完成的计算时，才能认领其看到的那次执行。"""
    if (task.steering_invalid or not task.request_id or not isinstance(task.attempt_id, str)
            or not task.attempt_id or task.stop_requested or task.cancelled):
        return None
    if not (task.status is TaskStatus.FAILED or (
            task.status in (TaskStatus.PENDING, TaskStatus.RUNNING)
            and task.interrupted_by_restart)):
        return None
    index = task.current_subtask
    if not (type(index) is int and isinstance(task.subtasks, list)
            and isinstance(task.results, list) and len(task.results) == index
            and 0 <= index <= len(task.subtasks) <= 5
            and all(isinstance(s, str) and s.strip() for s in task.subtasks)
            and all(isinstance(r, str) for r in task.results)):
        return None
    # 工具可能已经执行，即使还没有返回结果，也不能把这一步当成纯计算重放。
    if ((task.phase == "plan" and not task.subtasks)
            or (task.phase == "step" and index < len(task.subtasks))
            or (task.phase == "summary" and index and index == len(task.subtasks))):
        return task.attempt_id
    return None


def snapshot(task):
    # 步骤和结果使用写时复制，不把仍可能变化的 Task 对象直接交给响应序列化。
    with store._lock:
        return copy(task)


def list_snapshot(user_id=None):
    """一次取出同一时刻的行，筛选、排序和响应编码都在锁外完成。"""
    with store._lock:
        rows = store.task_store.values() if user_id is None else store.tasks_of(user_id)
        return [copy(row) for row in rows]


def approval_view(task):
    if not is_approval(task):
        return None
    return {"tool_name": task.resume_cursor.get("tool_name"),
            "plan_summary": task.resume_cursor.get("question"),
            "expires_at": task.resume_cursor.get("expires_at"),
            "pending": TaskApproval.current(task) is not None}


def _accepted(task, *, replayed=False):
    return {"task_id": task.task_id, "status": task.status, "replayed": replayed}


class TaskPool:
    """先占名额和执行权，再返回任务号。阻塞的模型调用只在工作线程内执行。"""

    def __init__(self, workers=4, per_user=2):
        self.workers = workers
        self.per_user = per_user
        self._pool = None
        self._active = {}
        self._result_sessions = None
        self._result_cursor = None
        self._result_cursor_file = None

    def configure_result_reconciliation(self, sessions):
        # Enabled only while the application's exclusive data-root lock is held.
        with store._lock:
            self._result_sessions = sessions
            self._result_cursor_file = DeliveryCursor(store._default_path()) if sessions is not None else None
            self._result_cursor = self._result_cursor_file.load() if self._result_cursor_file else None

    def reconcile_results(self):
        with store._lock:
            if self._result_sessions is None:
                return
            cursor_file = self._result_cursor_file
            batch = task_result_publication.pending_ids(after=self._result_cursor)
            if batch:
                # Persist the next scan position BEFORE attempting this batch.
                # Even a process loss mid-batch cannot pin every restart to
                # the first repeatedly failing rows. It is not proof of any
                # publication or durable claim; pending rows wrap and retry.
                self._result_cursor = batch[-1]
                if cursor_file is not None:
                    cursor_file.advance(self._result_cursor)
        for task_id in batch:
            with store._lock:
                if self._result_sessions is None or self._result_cursor_file is not cursor_file:
                    return
                self._publish_result(task_id, self._result_sessions())

    @staticmethod
    def _publish_result(task_id, sessions):
        try:
            task_result_publication.publish(task_id, sessions)
        except Exception:
            # A failed append or checkpoint leaves the durable task result
            # pending; idempotent periodic reconciliation can retry it.
            print(f"[TaskPool] 任务 {task_id} 的结果暂未发布")

    def shutdown(self):
        with store._lock:
            self._result_sessions = None
            self._result_cursor_file = None
            self._result_cursor = None
            pool, self._pool = self._pool, None
        if pool is not None:
            pool.shutdown(wait=True)

    def start(self, engine, user_id, request_id, goal, resolve, charge, provider_id=None,
              session_id=None, result_sessions=None):
        if not goal.strip():
            raise HTTPException(422, "请先填写任务目标。")
        with store._lock:
            for old in store.tasks_of(user_id):
                if old.request_id == request_id:
                    if (old.goal != goal.strip() or old.steering_session_id != session_id
                            or (provider_id and provider_id != old.provider_id)):
                        raise HTTPException(409, "该提交编号已用于其他目标或模型，请刷新任务。")
                    return _accepted(old, replayed=True)
            admitted = resolve()
            provider_id = admitted["id"] if isinstance(admitted, dict) else admitted
            task = Task(goal.strip(), user_id=user_id, provider_id=provider_id)
            task.request_id = request_id
            task.steering_session_id = session_id
            task.phase = "plan"
            return self._launch(engine, task, charge, admitted=admitted if isinstance(admitted, dict) else None,
                                result_sessions=result_sessions)

    def resume(self, engine, user_id, task_id, body, resolve, charge, result_sessions=None):
        with store._lock:
            task = store.get_task(task_id)
            if task is None or task.user_id != user_id:
                raise HTTPException(404, "任务不存在")
            if (task.steering_invalid or not task.request_id or task_id in self._active
                    or store.is_executing(task_id)):
                raise HTTPException(409, "任务状态已更新，请刷新后再试。")
            pending = None
            if body.checkpoint_id:
                if (body.expected_waiting_since or body.user_answer is not None
                        or body.approval_decision):
                    raise HTTPException(422, "继续任务和提交回答请分开操作。")
                if body.checkpoint_id != recovery_key(task):
                    raise HTTPException(409, "这个断点已失效，请查看最新进度。")
            else:
                answer = (body.user_answer or "").strip()
                decision = body.approval_decision
                if (not body.expected_waiting_since or not (answer or decision)
                        or (decision and body.user_answer is not None)):
                    raise HTTPException(422, "请仅提交当前问题的回答或授权决定。")
                if (task.status is not TaskStatus.WAITING_USER
                        or task.waiting_since != body.expected_waiting_since
                        or store.expire_parked_task(task)):
                    raise HTTPException(409, "任务已更新，刚才的回答未采用。请查看最新状态。")
                if decision:
                    action = TaskApproval.current(task)
                    if action is None:
                        raise HTTPException(409, "这次授权已失效，没有执行。请刷新查看。")
                    if decision == "reject":
                        # A durable terminal task is the authoritative rejection: persist
                        # it before burning the independently stored approval ticket.
                        # Otherwise a task-store failure strands the original question.
                        try:
                            task.set_status(TaskStatus.CANCELLED, cancelled=True,
                                            error="已拒绝本次授权，工具未执行。")
                        except OSError as exc:
                            raise HTTPException(503, "拒绝未能保存，请刷新后重试。") from exc
                        try:
                            action.reject(user_id)
                        except OSError:
                            # The task is already durably cancelled. The task-bound
                            # ticket cannot be used via either resume or chat.
                            print(f"[TaskPool] 任务 {task.task_id} 的拒绝票据未能清理")
                        return _accepted(task)
                    pending = action
                else:
                    suspension, reason = _trusted_failed_breakpoint(task)
                    if reason != "resumable":
                        raise HTTPException(409, "当前问题已无法继续，请检查工具是否可用。")
                    pending = (suspension, answer)
            admitted = resolve(task.provider_id)
            if isinstance(admitted, dict) and task.provider_id and admitted["id"] != task.provider_id:
                raise HTTPException(409, "模型服务配置已变更，请重新选择模型后重试。")
            # Old tasks with no provider ID retain their original default behavior.
            snapshot = admitted if isinstance(admitted, dict) and task.provider_id else None
            return self._launch(engine, task, charge, pending=pending, admitted=snapshot,
                                result_sessions=result_sessions)

    def _launch(self, engine, task, charge, *, pending=None, admitted=None, result_sessions=None):
        # 调用方持有存储锁。这个锁只串行化认领和落盘，不横跨实际执行。
        if (len(self._active) >= self.workers
                or sum(owner == task.user_id for owner in self._active.values()) >= self.per_user):
            raise HTTPException(429, "后台任务正在执行，请稍后再提交。")
        if self._pool is None:
            self._pool = ThreadPoolExecutor(max_workers=self.workers, thread_name_prefix="task")
        if not store.claim_execution(task.task_id):
            raise HTTPException(409, "这条任务正在执行，请刷新状态。")
        before = vars(task).copy()
        try:
            charge()
            attempt = str(uuid.uuid4())
            linkage = {}
            if task.steering_session_id:
                epoch, tick = task_link_clock.stamp()
                linkage = {"steering_attempt_epoch": epoch, "steering_attempt_tick": tick}
            task.set_status(TaskStatus.RUNNING, persist=False, error=None, attempt_id=attempt,
                            phase="answer" if pending else task.phase, **linkage)
            self._active[task.task_id] = task.user_id
            # 工作者在同一把锁外等待。先确认线程池能接收，再落盘；任何一步失败，
            # 原来的问题和断点都仍然有效，不用额外写一笔回滚记录。
            try:
                self._pool.submit(self._run, engine, task, pending, attempt, admitted, result_sessions)
            except RuntimeError as exc:
                raise HTTPException(503, "后台暂时不可用，请稍后重试。") from exc
            store.task_store[task.task_id] = task
            return _accepted(task)
        except BaseException as exc:
            self._active.pop(task.task_id, None)
            store.release_execution(task.task_id)
            vars(task).update(before)
            if isinstance(exc, OSError):
                raise HTTPException(503, "未能保存任务，本次没有启动，请稍后重试。") from exc
            raise

    def _run(self, engine, task, pending, attempt, admitted=None, result_sessions=None):
        with store._lock:
            if task.attempt_id != attempt or store.get_task(task.task_id) is not task:
                return  # 提交后写盘失败，不能执行，也不能归还下一次认领的执行权。
        try:
            with task_progress.track(task):
                # The admitted configuration stays in this worker call only.
                with bind_provider(task.user_id, task.provider_id, admitted=admitted):
                    engine.execute_claimed(task, pending)
            # A completed result is already durable in the task store. Publish
            # it separately; a session write failure is not a task failure.
            if result_sessions is not None and task.steering_session_id:
                self._publish_result(task.task_id, result_sessions)
        except Exception:
            # 编排器会处理常规执行失败。若连失败记录本身都写不下来，至少在
            # 本进程结束“正在运行”的假象。重启时仍以最后一次落盘的进度为准。
            with store._lock:
                if task.status is TaskStatus.RUNNING:
                    error = "任务进度保存失败，请先核对结果再继续。"
                    task.set_status(TaskStatus.FAILED, error=error, persist=False)
                    try:
                        store.save(task)
                    except OSError:
                        pass
            print(f"[TaskPool] 任务 {task.task_id} 异常退出，未能正常保存进度")
        finally:
            with store._lock:
                store.release_execution(task.task_id)
                self._active.pop(task.task_id, None)


pool = TaskPool()
