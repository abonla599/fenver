"""Idempotent publication of completed linked tasks into their conversation.

The persisted completed task is the outbox; session append + receipt are one
atomic write. A second task-store checkpoint merely acknowledges publication.
A crash between files retries against the session's durable receipt, never a
new model call or a freshly generated conversation.
"""
from bisect import bisect_right

from app.agents import task_store as store
from app.core.limits import MAX_MESSAGE_CHARS

OUTCOMES = store.RESULT_PUBLICATION_OUTCOMES


def pending(task):
    return bool(task.request_id and task.steering_session_id and not task.steering_invalid
                and task.status is store.TaskStatus.COMPLETED
                and not (task.cancelled or task.stop_requested or task.interrupted_by_restart)
                and isinstance(task.final_answer, str) and task.final_answer.strip()
                and not task.result_publication)


def detail(task):
    if task.result_publication:
        return {"status": task.result_publication, "message_ref": task.result_message_ref}
    return {"status": "pending" if pending(task) else "not_ready", "message_ref": None}


def publish(task_id, sessions):
    """Return an observed status; never overwrite a final task state on error."""
    with store._lock:
        task = store.get_task(task_id)
        if task is None or not pending(task):
            return None
        if len(task.final_answer) > MAX_MESSAGE_CHARS:
            status, ref = "too_large", None
        else:
            status, ref = sessions.publish_task_result(
                task.steering_session_id, task.user_id, task.task_id, task.final_answer)
        if status not in OUTCOMES or (status == "published") != bool(ref):
            raise ValueError("invalid task-result publication receipt")
        store.checkpoint(task, result_publication=status, result_message_ref=ref)
        return status


def pending_ids(limit=50, *, after=None):
    """A bounded, cyclic batch independent of insertion order and deleted cursors."""
    if limit <= 0:
        return []
    with store._lock:
        ids = sorted(task.task_id for task in store.task_store.values() if pending(task))
        start = bisect_right(ids, after) if after is not None else 0
        batch = ids[start:start + limit]
        # Wrap at most once, without copying the entire pending list again.
        return batch + ids[:min(start, limit - len(batch))]
