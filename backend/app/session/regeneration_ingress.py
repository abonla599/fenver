"""Opt-in HTTP admission experiment. Do NOT mount in app.main yet.

The adapter is deliberately plain-text, synchronous and synthetic-testable.
A production binding must enforce the actual provider, quota, auth, tool and
stream/usage lifecycle; an injected producer is NOT that integration. An old
server cannot confuse this separate path with ordinary /v1/chat/stream.
"""
from dataclasses import dataclass
from hashlib import sha256
import json
from typing import Callable
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from app.core.authz import CurrentPrincipal, Principal
from app.core.limits import MAX_CHAT_MESSAGES, MAX_MESSAGE_CHARS
from .regeneration import RegenerationConflict, _resolve_snapshot, _server_event
from .regeneration_claim import begin_regeneration, observe_regeneration, settle_regeneration


class RegenerateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation_id: str = Field(min_length=36, max_length=36)
    user_message_ref: str = Field(min_length=36, max_length=36)
    base_revision: str = Field(pattern=r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class TextContext:
    owner: str
    session_id: str
    revision: str
    user_ref: str
    source_provider_id: str
    messages: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class TextBinding:
    """Opaque nonsecret admission revision from trusted server policy, not JSON."""
    provider_id: str
    model: str
    policy_revision: str


def _context(store, owner, sid, body):
    session = store.get(sid, owner)
    user = _resolve_snapshot(store, session, principal_id=owner, session_id=sid,
                             base_revision=body.base_revision, user_message_ref=body.user_message_ref)
    original = store._find_ref(session, user.user_message_ref)
    source = original.get("source_provider_id") if original else None
    if not isinstance(source, str) or not source.strip() or len(source) > 256:
        raise RegenerationConflict
    rows = []
    for row in session["messages"]:
        if _server_event(session, row):
            continue
        role, content = row.get("role"), row.get("content")
        # No untrusted system/tool instructions, lost attachment reconstruction,
        # or silently dropped quote metadata anywhere in the admitted history.
        if (role not in ("user", "assistant") or not isinstance(content, str)
                or len(content) > MAX_MESSAGE_CHARS or "[附件]" in content
                or any(k in row for k in ("reply_to", "reply_user_ref", "attachments", "upload_ids",
                                          "task_result_id", "automation_id", "automation_event_id"))):
            raise RegenerationConflict
        rows.append((role, content))
    if not rows or len(rows) > MAX_CHAT_MESSAGES or rows[-1] != ("user", user.content):
        raise RegenerationConflict
    return TextContext(owner, sid, body.base_revision, body.user_message_ref, source, tuple(rows))


def _digest(context, binding):
    if not isinstance(binding, TextBinding) or not all(
        isinstance(v, str) and v.strip() and len(v) <= 256
        for v in (binding.provider_id, binding.model, binding.policy_revision)
    ):
        raise RegenerationConflict
    if binding.provider_id != context.source_provider_id:
        raise RegenerationConflict
    encoded = json.dumps(["plain-text-v1", context.owner, context.session_id, context.revision,
                          context.user_ref, context.source_provider_id, context.messages, binding.provider_id, binding.model,
                          binding.policy_revision], ensure_ascii=True, separators=(",", ":")).encode("utf-8")
    return sha256(encoded).hexdigest()


def _receipt(row):
    # Never expose internal context digest, provider credentials, or traceback.
    return {"operation_id": row.operation_id, "status": row.status,
            "run_id": row.run_id, "answer_ref": row.answer_ref}


def build_regeneration_router(get_store: Callable, *, admit: Callable, produce: Callable):
    """Explicit dependencies, no default producer and no registration side effect.

    admit(http, principal, context) must be a read-only server-side policy gate
    returning TextBinding; produce must use that exact admitted binding/context.
    The synchronous fake producer must never auto-retry an indeterminate call.
    """
    router = APIRouter()

    @router.post("/v1/sessions/{session_id}/regeneration/plain-text-v1")
    def regenerate(session_id: str, body: RegenerateRequest, http: Request,
                   principal: Principal = CurrentPrincipal):
        store = get_store()
        owner = principal.user_id
        expected_owner = http.headers.getlist("x-fenver-expected-owner")
        if expected_owner and expected_owner != [owner]:
            raise HTTPException(409, "登录身份已变更，请刷新后重试。")
        if store.get(session_id, owner) is None:
            raise HTTPException(404, "会话不存在")
        identity = dict(principal_id=owner, session_id=session_id,
                        operation_id=body.operation_id, base_revision=body.base_revision,
                        user_message_ref=body.user_message_ref)
        try:
            existing = observe_regeneration(store, **identity)
            if existing is not None:
                return _receipt(existing)
            context = _context(store, owner, session_id, body)
            binding = admit(http, principal, context)
            digest = _digest(context, binding)
            dispatched = begin_regeneration(store, **identity, context_digest=digest,
                                            run_id=str(uuid4()), message_id=str(uuid4()))
        except RegenerationConflict:
            raise HTTPException(409, "重生成状态已变化，请刷新会话；不要自动重发。") from None
        except OSError:
            raise HTTPException(503, "重生成预约未确认，请刷新；不要自动重发。") from None
        if not dispatched.acquired:
            return _receipt(dispatched)
        settlement = dict(principal_id=owner, session_id=session_id, operation_id=body.operation_id,
                          context_digest=digest, run_id=dispatched.run_id)
        try:
            # Once dispatched, even an exception may mean the provider ran.
            # Only a known successful return with an atomically saved answer
            # is reported completed. No fallback to ordinary chat.
            text = produce(context, binding)
            result = settle_regeneration(store, **settlement, status="completed", content=text)
        except Exception:
            try:
                result = settle_regeneration(store, **settlement, status="unknown")
            except Exception:
                raise HTTPException(503, "重生成结果未知，请刷新；不要自动重发。") from None
        return _receipt(result)

    return router
