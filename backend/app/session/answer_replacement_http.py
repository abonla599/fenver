"""Opt-in ordinary answered SSE regeneration, with no pre-emptive deletion.

The wire carries identifiers/CAS only. A strict replay guard fences one actual
prepared plain SDK input, current owner/provider and durable claim immediately
before dispatch. No normal send fallback, dynamic pipeline, tools or SDK retry.
"""
from contextlib import nullcontext
from hashlib import sha256
import json
import threading
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from app.core import stream_runs
from app.core.limits import MAX_MESSAGE_CHARS
from app.core.authz import CurrentPrincipal, Principal
from app.core.providers import ProviderError
from .answer_replacement import (ReplacementDispatch, begin_answer_replacement,
    check_answer_dispatch, observe_answer_replacement, preview_answer_replacement,
    settle_answer_replacement)
from .ordinary_replay import (VERSION, CURRENT_CHAT_VERSION, ordinary_rows,
                              policy_revision, project_model_input)
from .regeneration import RegenerationConflict
from .user_edit import (EditDispatch, begin_user_edit, check_user_edit_dispatch,
                        observe_user_edit, preview_user_edit, settle_user_edit)

EDIT_VERSION = "plain-text-edit-sse-v1"
CURRENT_CHAT_EDIT_VERSION = "current-chat-edit-text-sse-v1"
CURRENT_CHAT_POLICY = "current-transcript-no-tools-no-memory"

_BASE_ROUTE = "/v1/sessions/{session_id}/regeneration/" + VERSION
_ROUTE = _BASE_ROUTE + "/stream"
_NO_STORE = {"Cache-Control": "no-store"}
_UNAVAILABLE = {"code": "cannot_resume", "resumable": False, "retryable": False,
                "detail": "重生成状态或缓冲无法确认，请刷新会话，不要自动重发。"}
_CONFLICT = "回答上下文未确认或已变化，请刷新会话；不要自动重发。"


class ReplaceAnswerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation_id: str = Field(min_length=36, max_length=36)
    user_message_ref: str = Field(min_length=36, max_length=36)
    assistant_message_ref: str = Field(min_length=36, max_length=36)
    base_revision: str = Field(pattern=r"^[0-9a-f]{64}$")


class EditAnswerRequest(ReplaceAnswerRequest):
    content: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)


class CurrentChatReplaceRequest(ReplaceAnswerRequest):
    context_policy: Literal["current-transcript-no-tools-no-memory"]


class CurrentChatEditRequest(EditAnswerRequest):
    context_policy: Literal["current-transcript-no-tools-no-memory"]


def build_answer_replacement_stream_router(*, get_store, providers, prepare_chat, chat_request,
                                            throttle, shadow_gate, require_owner, launch, parse_cursor,
                                            plain_enabled, edit=False, dependency_guard=None, current_chat=False):
    router = APIRouter()
    # Keep the V2 route and request unchanged. The edit route is an independent
    # startup opt-in with its own exact version and stricter dependency gate.
    version = ((CURRENT_CHAT_EDIT_VERSION if edit else CURRENT_CHAT_VERSION)
               if current_chat else (EDIT_VERSION if edit else VERSION))
    proof_version = CURRENT_CHAT_VERSION if current_chat else VERSION
    proof_args = {"proof_version": proof_version} if current_chat else {}
    base_route = "/v1/sessions/{session_id}/regeneration/" + version
    route = base_route + "/stream"
    Body = ((CurrentChatEditRequest if edit else CurrentChatReplaceRequest)
            if current_chat else (EditAnswerRequest if edit else ReplaceAnswerRequest))
    dispatch_type = EditDispatch if edit else ReplacementDispatch

    # Resolve the same module seams at operation time as the original V2
    # router, preserving its injectable concurrent-write regression tests.
    def observe(*args, **kwargs):
        return (observe_user_edit if edit else observe_answer_replacement)(*args, **kwargs)

    def preview(*args, **kwargs):
        return (preview_user_edit if edit else preview_answer_replacement)(*args, **kwargs)

    def begin(*args, **kwargs):
        return (begin_user_edit if edit else begin_answer_replacement)(*args, **kwargs)

    def check(*args, **kwargs):
        return (check_user_edit_dispatch if edit else check_answer_dispatch)(*args, **kwargs)

    def settle_op(*args, **kwargs):
        return (settle_user_edit if edit else settle_answer_replacement)(*args, **kwargs)

    def guard(owner, sid):
        if edit or current_chat:
            if dependency_guard is None:
                raise RegenerationConflict
            return dependency_guard(owner, sid)
        return nullcontext()


    def scope(store, sid, body, http, principal):
        if http.headers.getlist("x-fenver-expected-owner") != [principal.user_id]:
            raise HTTPException(409, "登录身份已变更，请刷新后重试。")
        require_owner(sid, principal)
        identity = dict(principal_id=principal.user_id, session_id=sid,
                        operation_id=body.operation_id, base_revision=body.base_revision,
                        user_ref=body.user_message_ref, assistant_ref=body.assistant_message_ref)
        if edit:
            identity["content"] = body.content
        return identity, observe(store, **identity)

    def cannot_resume():
        return JSONResponse(status_code=410, content=_UNAVAILABLE, headers=_NO_STORE)

    def run_for(receipt, sid, principal):
        run = stream_runs.get_run(receipt.run_id) if receipt else None
        if (run is None or run.user_id != principal.user_id or run.session_id != sid
                or getattr(run, "regeneration_http_operation", None) != receipt.operation_id
                or not getattr(run, "_replacement_plain_guard", None)
                or bool(getattr(run, "_replacement_edit_mode", False)) != edit
                or getattr(run, "_replacement_wire_version", EDIT_VERSION if edit else VERSION) != version):
            return None
        return run

    def stream_response(run, cursor=0):
        return StreamingResponse(stream_runs.sse_frames(run, cursor), media_type="text/event-stream",
                                 headers={**_NO_STORE, "X-Accel-Buffering": "no"})

    def replay(receipt, http, principal, sid):
        run = run_for(receipt, sid, principal)
        cursors = http.headers.getlist("last-event-id")
        if cursors:
            if len(cursors) != 1:
                return cannot_resume()
            rid, cursor = parse_cursor(cursors[0])
            if run is None or rid != run.run_id:
                return cannot_resume()
        else:
            cursor = 0
        if not stream_runs.resumable(run, cursor):
            return cannot_resume()
        with run.cond:
            if run.finished and run.last_seq == 0:
                return cannot_resume()
        return stream_response(run, cursor)

    @router.get(base_route + "/eligibility")
    def eligibility(session_id: str, http: Request,
                    base_revision: str = Query(..., pattern=r"^[0-9a-f]{64}$"),
                    principal: Principal = CurrentPrincipal):
        # Mandatory revision ties the authorization declaration to the exact
        # canonical GET the client is displaying. No receipt, quota charge,
        # model call, pipeline injection, or history mutation occurs here.
        if http.headers.getlist("x-fenver-expected-owner") != [principal.user_id]:
            raise HTTPException(409, "登录身份已变更，请刷新后重试。", headers=_NO_STORE)
        store, owner = get_store(), principal.user_id

        def exact_snapshot():
            snapshot = store.get(session_id, owner)
            if snapshot is None:
                raise HTTPException(404, "会话不存在", headers=_NO_STORE)
            if store.history_revision(session_id, snapshot) != base_revision:
                raise HTTPException(409, _CONFLICT, headers=_NO_STORE)
            return snapshot

        snapshot = exact_snapshot()
        result = {"version": version, "eligible": False, "base_revision": base_revision}
        if current_chat:
            result["context_policy"] = CURRENT_CHAT_POLICY
        if plain_enabled():
            try:
                ordinary = ordinary_rows(store, session_id, snapshot)
                if len(ordinary) < 2:
                    raise RegenerationConflict
                user, answer = ordinary[-2][1], ordinary[-1][1]
                metadata = store.get_ordinary_answer_provenance(session_id, owner, answer["message_ref"],
                                                                 base_revision=base_revision)
                if (metadata is None or metadata["status"] != "completed"
                        or metadata["user_message_ref"] != user["message_ref"]):
                    raise RegenerationConflict
                provider_id = metadata["source_provider_id"]
                record = providers.get(provider_id)
                if (record is None or record.get("id") != provider_id
                        or (record.get("owner") or "") not in ("", owner)):
                    raise RegenerationConflict
                policy = policy_revision(record, proof_version)
                with guard(owner, session_id):
                    preview(store, principal_id=owner, session_id=session_id,
                        operation_id=str(uuid4()), base_revision=base_revision, user_ref=user["message_ref"],
                        assistant_ref=answer["message_ref"], provider_id=provider_id, replay_policy=policy, **proof_args)
                latest = providers.get(provider_id)
                if latest is None or policy_revision(latest, proof_version) != policy or not plain_enabled():
                    raise RegenerationConflict
            except (RegenerationConflict, ProviderError, ValueError, TypeError):
                pass
            else:
                result.update(eligible=True, user_message_ref=user["message_ref"],
                              assistant_message_ref=answer["message_ref"])
        # A concurrent write between the reads must not return IDs for an old
        # revision. The POST still repeats every admission/authorization check.
        exact_snapshot()
        return JSONResponse(result, headers=_NO_STORE)

    @router.post(route)
    def replace_answer(session_id: str, body: Body, http: Request,
                       principal: Principal = CurrentPrincipal):
        store = get_store()
        try:
            identity, existing = scope(store, session_id, body, http, principal)
            if existing is not None:
                return replay(existing, http, principal, session_id)
            if http.headers.getlist("last-event-id"):
                return cannot_resume()
            if not plain_enabled():
                raise RegenerationConflict
            metadata = store.get_ordinary_answer_provenance(session_id, principal.user_id,
                body.assistant_message_ref, base_revision=body.base_revision)
            if (metadata is None or metadata["status"] != "completed"
                    or metadata["user_message_ref"] != body.user_message_ref):
                raise RegenerationConflict
            provider_id = metadata["source_provider_id"]
            exact = providers.get(provider_id)
            if (exact is None or exact.get("id") != provider_id
                    or (exact.get("owner") or "") not in ("", principal.user_id)):
                raise RegenerationConflict
            policy = policy_revision(exact, proof_version)
            with guard(principal.user_id, session_id):
                messages = preview(store, **identity, provider_id=provider_id, replay_policy=policy, **proof_args)
            throttle(http, principal)
            shadow_gate(principal)
            prepared = prepare_chat(chat_request(provider=provider_id, session_id=session_id,
                messages=[{"role": role, "content": content} for role, content in messages]), principal)
            if (prepared[0] != exact or project_model_input(prepared[1]) != messages
                    or prepared[2] != messages[-1][1] or prepared[3] is not None):
                raise RegenerationConflict
            digest = sha256(json.dumps([version, identity, provider_id, policy, messages],
                    ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
            dispatch = None
            run = stream_runs.create_run(principal.user_id, session_id)
            run.regeneration_http_operation = body.operation_id
            run._replacement_edit_mode = edit
            run._replacement_wire_version = version
            run._replacement_terminal_lock = threading.Lock()

            def current_policy(actor, *, after_dispatch=False):
                require_owner(session_id, actor)
                if not after_dispatch:
                    shadow_gate(actor)
                latest = providers.get(provider_id)
                return (plain_enabled() and latest is not None and (latest.get("owner") or "") in ("", actor.user_id)
                        and policy_revision(latest, proof_version) == policy)

            def claim(actual_run, actor, user_ref, inputs):
                nonlocal dispatch
                if (actual_run is not run or actor.user_id != principal.user_id
                        or user_ref != body.user_message_ref or inputs != prepared
                        or actual_run.cancel_event.is_set() or not current_policy(actor)):
                    return False
                with guard(actor.user_id, session_id):
                    acquired = begin(store, **identity, provider_id=provider_id,
                        context_digest=digest, replay_policy=policy, run_id=run.run_id, message_id=run.message_id,
                        **proof_args)
                if not isinstance(acquired, dispatch_type):
                    return False
                dispatch = acquired
                return True

            def plain_guard(actual_provider, actual_messages):
                if (dispatch is None or run.cancel_event.is_set() or not current_policy(principal)
                        or policy_revision(actual_provider, proof_version) != policy
                        or project_model_input(actual_messages) != messages):
                    raise RegenerationConflict
                with guard(principal.user_id, session_id):
                    check(store, dispatch)

            def settle(*, run, user_message_ref, status, full_text,
                       trace, memory_ids, reply_to, usage):
                if (dispatch is None or run.run_id != dispatch.run.run_id or run.message_id != dispatch.run.message_id
                        or run.user_id != principal.user_id or run.session_id != session_id
                        or user_message_ref != body.user_message_ref):
                    return False
                # Cancel and settlement have one linearization point. A cancel
                # winning before this lock prevents replacement; a durable
                # terminal winning first makes later cancel return warning.
                with run._replacement_terminal_lock:
                    try:
                        if status not in ("completed", "cancelled") or trace or memory_ids or reply_to is not None:
                            settle_op(store, dispatch, status="unknown")
                            return False
                        requested = status
                        if status == "completed" and run.cancel_event.is_set():
                            status = "cancelled"
                        if (edit or current_chat) and status == "completed":
                            try:
                                with guard(principal.user_id, session_id):
                                    if not current_policy(principal, after_dispatch=True):
                                        raise RegenerationConflict
                                    result = settle_op(store, dispatch, status=status, content=full_text)
                            except (RegenerationConflict, HTTPException):
                                result = settle_op(store, dispatch, status="failed")
                        else:
                            result = settle_op(store, dispatch, status=status,
                                               content=full_text if status == "completed" else None)
                        return result.status == requested
                    finally:
                        run._replacement_terminal_settled = True

            run._replacement_plain_guard = plain_guard
            launch(run, principal, prepared, None, [], user_message_ref=body.user_message_ref,
                   claim=claim, settle=settle)
            return stream_response(run)
        except (RegenerationConflict, ProviderError, ValueError, TypeError):
            try:
                _, existing = scope(store, session_id, body, http, principal)
            except RegenerationConflict:
                existing = None
            if existing is not None:
                return replay(existing, http, principal, session_id)
            raise HTTPException(409, _CONFLICT) from None
        except OSError:
            raise HTTPException(503, "回答重生成结果未确认，请刷新；不要自动重发。") from None

    @router.post(route + "/cancel")
    def cancel(session_id: str, body: Body, http: Request,
               principal: Principal = CurrentPrincipal):
        try:
            _, receipt = scope(get_store(), session_id, body, http, principal)
        except RegenerationConflict:
            raise HTTPException(409, _CONFLICT) from None
        run = run_for(receipt, session_id, principal)
        if run is None:
            return cannot_resume()
        with run._replacement_terminal_lock:
            if getattr(run, "_replacement_terminal_settled", False) or run.finished:
                return JSONResponse({"status": "warning", "run_id": run.run_id}, headers=_NO_STORE)
            run.cancel_event.set()
        # Close outside the terminal lock: a producer may be waking from read.
        run.cancel()
        return JSONResponse({"status": "cancelled", "run_id": run.run_id}, headers=_NO_STORE)

    return router
