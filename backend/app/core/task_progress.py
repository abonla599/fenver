"""只对当前执行线程分摊模型用量。聊天请求与其他任务不共享这份上下文。"""
from contextlib import contextmanager
from contextvars import ContextVar

from app.core import credits


_current = ContextVar("task_progress", default=None)


@contextmanager
def track(task):
    token = _current.set(task)
    try:
        yield
    finally:
        _current.reset(token)


class ProgressWriteError(RuntimeError):
    """不能持久化工具执行边界时，必须离开模型循环。"""


def current_task():
    return _current.get()


def before_tool():
    """在交出执行权前落盘。若工具响应丢失，不能仅凭旧进度推断它没有执行。"""
    task = _current.get()
    if task is not None and task.phase == "step":
        from app.agents.task_store import checkpoint
        try:
            checkpoint(task, phase="tool")
        except Exception as exc:
            raise ProgressWriteError("无法保存进度，已阻止本次工具调用。") from exc


def record_model_call(provider, billed):
    task = _current.get()
    if task is None:
        return
    from app.agents.task_store import _lock

    previous = task.task_usage
    total = billed["total_tokens"] or billed["prompt_tokens"] + billed["completion_tokens"]
    unknown = not total or not (billed["prompt_tokens"] or billed["completion_tokens"])
    price = None
    if not unknown and previous.get("credits", 0) is not None:
        try:
            price = credits.credits_for_tokens(provider.get("pricing"),
                                               prompt=billed["prompt_tokens"],
                                               completion=billed["completion_tokens"])
        except (ValueError, TypeError, credits.PricingModeError):
            pass  # 定价不可用不影响执行，也不把缺价算成免费。
    # 与本步结果一起持久化，不为每个模型回合重写整张任务表。
    with _lock:
        task.task_usage = {
            "calls": previous.get("calls", 0) + 1,
            "total_tokens": previous.get("total_tokens", 0) + total,
            "unknown_usage": previous.get("unknown_usage", 0) + int(unknown),
            "credits": (None if price is None else round(previous.get("credits", 0) + price, 6)),
        }
