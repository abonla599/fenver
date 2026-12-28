"""LLM 客户端 - 统一的非流式模型调用接口。

模型配置一律取自 app.core.providers。此前本模块自带一份 MODEL_CONFIGS，与
streaming 里的那份重复且互不同步，是"界面模型与实际调用不一致"的根源。

这里也是**智能体侧唯一叫模型的门**，所以 v0.25 R1 起它同时承担记账：
`/v1/agent/*`、编排任务里的每一次调用都在统一账本（app.core.usage）落一行，
否则普通用户拿到任务能力的那天，花钱的入口就又成了两条腿——一条记账、
一条不记。判据在 tests/test_v025_task_ownership_contract.py。
"""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Callable, Iterator, List, Dict, Optional, Any

from app.core import task_progress, usage
from app.core.model_usage import empty_usage, set_usage
from app.core.provider_continuity import resolve_call_provider, require_current_route
from app.core.providers import store, build_client, thinking_kwargs_for


@dataclass(frozen=True)
class ModelCallReceipt:
    """Internal snapshot of one successful legacy call's already projected usage."""

    usage_reported: bool
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    reasoning_tokens: int
    cached_tokens: int


@dataclass
class _ReceiptCapture:
    receipt: Optional[ModelCallReceipt] = None


_receipt_capture = ContextVar("legacy_llm_receipt_capture", default=None)


@contextmanager
def capture_model_receipt() -> Iterator[_ReceiptCapture]:
    """Capture one synchronous call's receipt without changing its text API.

    Only callers that need round accounting create a scope. Nested scopes,
    exceptions and parallel execution cannot reuse a previous request's slot.
    """
    capture = _ReceiptCapture()
    token = _receipt_capture.set(capture)
    try:
        yield capture
    finally:
        _receipt_capture.reset(token)


def get_llm_response(
    model: str,
    messages: List[Dict[str, Any]],
    temperature: float = 0.7,
    tools: Optional[List[Dict]] = None,
    provider_id: str = None,
    user_id: str = None,
    thinking_index: int = None,
    *, max_tokens: int = None, timeout: float = None, expected_provider: dict = None,
    private_messages_factory: Optional[Callable[[], List[Dict[str, Any]]]] = None,
    private_dispatch_gate: Optional[Callable[[], None]] = None,
    suggestion_dispatch_gate: Optional[Callable[[], None]] = None,
) -> str:
    """统一 LLM 调用。

    失败时抛出异常而不是返回错误文本：把故障当正常回复返回，会让错误被写进
    会话历史、并被上层当作模型输出继续加工。

    `user_id` 是给 resolve 的归属闸门，也是账本上那一人：带了它，选路只在
    "共享 + 本人私有"的池子里做，默认模型按**这个人**的偏好解析（providers
    .default_for）——全局默认不许顶替用户自己的选择。记账与 pipeline 那条
    同一个口径：数取上游回传的 usage，上游没回就 0 并留 unknown_usage，
    抛出去的异常也要落一行 failed。
    """
    if (private_messages_factory is None) != (private_dispatch_gate is None):
        raise ValueError("private model dispatch requires both gates")
    if private_messages_factory is not None:
        # Internal foreground privacy lane only: raw content must not be
        # materialized until provider/DNS/client preparation is complete, and
        # tools, default route fallback and SDK retries are not allowed.
        if (messages or tools or not provider_id or not user_id
                or expected_provider is None or timeout is None
                or max_tokens is None):
            raise ValueError("invalid private model dispatch")
    provider = resolve_call_provider(store, provider_id, legacy_model=model, user_id=user_id)
    if expected_provider is not None and provider != expected_provider:
        raise ValueError("model configuration changed")
    client = (build_client(provider) if timeout is None else
              build_client(provider, timeout=timeout, max_retries=0))

    params: Dict[str, Any] = {
        "model": provider["model"],
        "messages": messages,
        "temperature": temperature,
    }
    if max_tokens is not None:
        params["max_tokens"] = max_tokens
    if tools:
        params["tools"] = tools
    # 思考参数只有一个写者（Task 12B B3 站点 3）：`USE_PIPELINE=False` 时的 `/v1/chat`
    # 与每一次 agent 调用都汇到这一个门口，漏掉它，"未核实就不发"就只在那两条路上成立。
    # 序号由 `_prepare_chat` 那一段唯一换算，这里不重算；`None` 与今天（登记表里只有
    # `none`）都得到空字典。
    params.update(thinking_kwargs_for(provider, thinking_index))

    if private_messages_factory is not None:
        # Check the actual admitted route before claim, then consume the ref
        # exactly once at the dispatch boundary. Shared consent rejection or
        # route invalidation before dispatch records zero paid model calls.
        require_current_route(store)
        private_messages = private_messages_factory()
        if (not isinstance(private_messages, list) or len(private_messages) != 1
                or not isinstance(private_messages[0], dict)
                or private_messages[0].get("role") != "user"
                or not isinstance(private_messages[0].get("content"), str)):
            raise ValueError("invalid private model message")
        params["messages"] = private_messages
        require_current_route(store)

    billed = empty_usage()
    # The final local consent/route check must follow rendering and precede
    # the billed call block. It cannot restore a consumed reference.
    if private_dispatch_gate is not None:
        private_dispatch_gate()
    if suggestion_dispatch_gate is not None:
        # Provider resolution and client setup may have raced a history write.
        # A rejected suggestion is neither a dispatch nor a failed usage entry.
        require_current_route(store)
        suggestion_dispatch_gate()
    usage_reported = False
    ok = True
    try:
        if private_messages_factory is None and suggestion_dispatch_gate is None:
            require_current_route(store)
        response = client.chat.completions.create(**params)
        u = getattr(response, "usage", None)
        if u is not None:
            usage_reported = True
            set_usage(billed, u)
        return response.choices[0].message.content
    except BaseException:
        ok = False
        raise
    finally:
        usage.record_call(user_id=(user_id or "").strip() or "unattributed",
                          provider_id=provider["id"],
                          paid_by=provider.get("paid_by") or "operator",
                          ok=ok, **billed)
        task_progress.record_model_call(provider, billed)
        # The real ledger and task accounting above retain their single call and
        # error behavior. Publish only the successful call's existing projection
        # to the opt-in caller, not another usage event, and no provider secrets.
        capture = _receipt_capture.get()
        if ok and capture is not None:
            capture.receipt = ModelCallReceipt(usage_reported=usage_reported, **billed)
