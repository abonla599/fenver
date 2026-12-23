"""One foreground, explicit screen-reference turn.

No tool registry, agent, trace, history or memory path reads this capability.
The request's opaque reference is used only to consume one sanitized snapshot
from the owner-scoped in-process A3.1 store, at the paid call boundary.
"""
from __future__ import annotations

import hmac
import logging
import os

from fastapi import HTTPException

from app.core import device_context

SCREEN_REF_UNAVAILABLE = "屏幕共享已失效或不可用，请重新选择共享。"
SCREEN_TURN_INVALID = "屏幕分享只支持当前一条文字问题，请勿同时附加文件或引用消息。"
SCREEN_UNSUPPORTED = "此接口不支持屏幕分享，请重新选择屏幕并使用前台问答。"
SCREEN_TURN_FAILED = "屏幕问答失败，请重新选择共享后再试。"
SCREEN_MODEL_BUDGET = 4000
SCREEN_OUTPUT_TOKENS = 2048
SCREEN_TIMEOUT_SECONDS = 45.0


def validate_question(request) -> str:
    """Only the explicit latest text question; never trust client history here."""
    if (request.attachments or request.reply_to is not None
            or not request.messages or request.messages[-1].get("role") != "user"):
        raise HTTPException(400, SCREEN_TURN_INVALID)
    text = request.messages[-1].get("content")
    if not isinstance(text, str) or not text.strip():
        raise HTTPException(400, SCREEN_TURN_INVALID)
    return text


def _private_logging_allowed() -> bool:
    # SDK debug request options can contain the complete HTTP body. Never
    # temporarily change global logger levels (concurrent requests would race).
    if os.getenv("OPENAI_LOG", "").strip().lower() in {"debug", "info"}:
        return False
    return not any(logging.getLogger(name).isEnabledFor(logging.DEBUG)
                   for name in ("openai", "openai._base_client", "httpx", "httpcore"))


def validate_dispatch_binding(owner: str, provider: str, model: str, binding: str, *, store) -> None:
    """Revalidate disclosure destination and consent generation without reading raw context."""
    if not _private_logging_allowed():
        raise HTTPException(503, SCREEN_TURN_FAILED)
    try:
        current = device_context.provider_binding_ref(owner, provider, model, store=store)
        valid = bool(current and binding and hmac.compare_digest(current, binding))
    except Exception:
        valid = False
    if not valid:
        raise HTTPException(404, SCREEN_REF_UNAVAILABLE)


def require_binding(owner: str, provider: str, model: str, *, store) -> str:
    if not _private_logging_allowed():
        raise HTTPException(503, SCREEN_TURN_FAILED)
    try:
        binding = device_context.provider_binding_ref(owner, provider, model, store=store)
    except Exception:
        binding = None
    if not binding:
        raise HTTPException(404, SCREEN_REF_UNAVAILABLE)
    return binding


def validate_reference(owner: str, reference: str, *, binding: str) -> None:
    """Metadata-only admission; pre-dispatch check/atomic consume remains authoritative."""
    if not _private_logging_allowed():
        raise HTTPException(503, SCREEN_TURN_FAILED)
    try:
        valid = device_context.feature_enabled() and bool(binding) and device_context.context_store.has_ref(owner, reference, expected_binding=binding)
    except Exception:
        valid = False
    if not valid:
        raise HTTPException(404, SCREEN_REF_UNAVAILABLE)


def _bounded_render(snapshot: dict) -> str:
    """Keep untrusted delimiters even after limiting context size."""
    # Device identifier and authorization reference never enter the model.
    # Client capture time is only part of the untrusted observed data.
    minimal = {key: snapshot[key] for key in ("captured_at", "package", "window_title", "permission", "nodes")
               if key in snapshot}
    rendered = device_context.render_for_model(minimal)
    start = device_context.UNTRUSTED_OPEN
    end = device_context.UNTRUSTED_CLOSE
    if not rendered.startswith(start + "\n") or not rendered.endswith("\n" + end):
        raise ValueError("invalid context envelope")
    if len(rendered) <= SCREEN_MODEL_BUDGET:
        return rendered
    notice = "\n…〔屏幕内容过长，余下部分已省略〕…\n"
    prefix = rendered[:SCREEN_MODEL_BUDGET - len(notice) - len(end)]
    return prefix + notice + end


def consume_messages(owner: str, reference: str, question: str, *, binding: str) -> list[dict]:
    """Only call synchronously immediately before the one admitted provider call.

    There is no independent cache or reservation: same-reference competing
    requests race at the store's atomic consume, so only one receives data.
    A failed/ambiguous upstream request never restores this used reference.
    """
    validate_reference(owner, reference, binding=binding)
    try:
        snapshot = device_context.context_store.consume(owner, reference, expected_binding=binding)
    except Exception:
        snapshot = None
    if snapshot is None:
        raise HTTPException(404, SCREEN_REF_UNAVAILABLE)
    # Revocation/kill switch after consumption cannot retract plaintext from
    # an upstream already in flight, but must stop before dispatch if observed.
    try:
        enabled = device_context.feature_enabled() and _private_logging_allowed()
    except Exception:
        enabled = False
    if not enabled:
        raise HTTPException(404, SCREEN_REF_UNAVAILABLE)
    try:
        context = _bounded_render(snapshot)
    except Exception:
        raise HTTPException(502, SCREEN_TURN_FAILED) from None
    return [{"role": "user", "content": question + "\n\n" + context}]
