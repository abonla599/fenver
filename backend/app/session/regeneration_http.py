"""Versioned regeneration stream, explicit opt-in only until client migration.

Uses the actual app admission and producer dependencies. No ordinary-send
fallback, no arbitrary client context or provider, no public enable by default.
"""
import hmac
import json
import secrets

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse

from app.core import stream_runs
from app.core.authz import CurrentPrincipal, Principal
from app.core.providers import ProviderError
from .regeneration import RegenerationConflict
from .regeneration_claim import observe_regeneration
from .regeneration_ingress import RegenerateRequest, TextBinding, _context
from .regeneration_stream_binding import stream_callbacks

STREAM_VERSION = "plain-text-v1"
_ROUTE = "/v1/sessions/{session_id}/regeneration/" + STREAM_VERSION + "/stream"
_SECRET = secrets.token_bytes(32)
_NO_STORE = {"Cache-Control": "no-store"}
_CANNOT_RESUME = {"code": "cannot_resume", "resumable": False, "retryable": False,
                  "detail": "重生成状态或缓冲无法确认，请刷新会话，不要自动重发。"}
_CONFLICT = "重生成状态已变化，请刷新会话，不要自动重发。"


def _policy_revision(provider):
    # Only a process-secret HMAC of the actual server record; do not expose or
    # persist raw credentials. Changes including endpoint/key/options are bound.
    payload = json.dumps(provider, sort_keys=True, ensure_ascii=True,
                         separators=(",", ":")).encode("utf-8")
    return hmac.digest(_SECRET, payload, "sha256").hex()


def build_regeneration_stream_router(*, get_store, providers, prepare_chat, chat_request,
                                      throttle, shadow_gate, require_owner, launch, parse_cursor):
    router = APIRouter()

    def scoped(store, sid, body, http, principal):
        if http.headers.getlist("x-fenver-expected-owner") != [principal.user_id]:
            raise HTTPException(409, "登录身份已变更，请刷新后重试。")
        require_owner(sid, principal)
        identity = dict(principal_id=principal.user_id, session_id=sid,
                        operation_id=body.operation_id, base_revision=body.base_revision,
                        user_message_ref=body.user_message_ref)
        return identity, observe_regeneration(store, **identity)

    def run_for(receipt, principal, sid):
        run = stream_runs.get_run(receipt.run_id) if receipt and receipt.run_id else None
        if (run is None or run.user_id != principal.user_id or run.session_id != sid
                or getattr(run, "regeneration_http_operation", None) != receipt.operation_id):
            return None
        return run

    def cannot_resume():
        return JSONResponse(status_code=410, content=_CANNOT_RESUME, headers=_NO_STORE)

    def replay(receipt, http, principal, sid):
        run = run_for(receipt, principal, sid)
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
        return StreamingResponse(stream_runs.sse_frames(run, cursor), media_type="text/event-stream",
                                 headers={**_NO_STORE, "X-Accel-Buffering": "no"})

    @router.post(_ROUTE)
    def regenerate(session_id: str, body: RegenerateRequest, http: Request,
                   principal: Principal = CurrentPrincipal):
        store = get_store()
        try:
            identity, existing = scoped(store, session_id, body, http, principal)
            if existing is not None:
                return replay(existing, http, principal, session_id)
            # A resume without a durable receipt must never start a fresh run.
            if http.headers.getlist("last-event-id"):
                return cannot_resume()
            context = _context(store, principal.user_id, session_id, body)
            throttle(http, principal)
            shadow_gate(principal)
            exact = providers.get(context.source_provider_id)
            if (exact is None or exact.get("id") != context.source_provider_id
                    or (exact.get("owner") or "") not in ("", principal.user_id)):
                raise RegenerationConflict
            prepared = prepare_chat(chat_request(provider=context.source_provider_id,
                session_id=session_id, messages=[{"role": role, "content": text}
                                                for role, text in context.messages]), principal)
            actual = prepared[0]
            if actual != exact or actual.get("id") != context.source_provider_id:
                raise RegenerationConflict
            binding = TextBinding(actual["id"], actual["model"], _policy_revision(actual))
            claim, settle = stream_callbacks(store, body=body, context=context, binding=binding,
                                             prepared=prepared)

            def guarded_claim(run, actor, user_ref, inputs):
                # Recheck admission immediately before the durable dispatch.
                # Existing bind_provider also checks continuity before upstream.
                require_owner(session_id, actor)
                shadow_gate(actor)
                record = providers.get(binding.provider_id)
                if (record is None or (record.get("owner") or "") not in ("", actor.user_id)
                        or _policy_revision(record) != binding.policy_revision):
                    return False
                return claim(run, actor, user_ref, inputs)

            run = stream_runs.create_run(principal.user_id, session_id)
            run.regeneration_http_operation = body.operation_id
            launch(run, principal, prepared, None, [], user_message_ref=context.user_ref,
                   claim=guarded_claim, settle=settle)
            return StreamingResponse(stream_runs.sse_frames(run, 0), media_type="text/event-stream",
                                     headers={**_NO_STORE, "X-Accel-Buffering": "no"})
        except (RegenerationConflict, ProviderError, ValueError):
            # A concurrent identical request may have won after our read.
            try:
                _, existing = scoped(store, session_id, body, http, principal)
            except RegenerationConflict:
                existing = None
            if existing is not None:
                return replay(existing, http, principal, session_id)
            raise HTTPException(409, _CONFLICT) from None
        except OSError:
            raise HTTPException(503, "重生成预约或结果未确认，请刷新，不要自动重发。") from None

    @router.post(_ROUTE + "/cancel")
    def cancel(session_id: str, body: RegenerateRequest, http: Request,
               principal: Principal = CurrentPrincipal):
        try:
            _, receipt = scoped(get_store(), session_id, body, http, principal)
        except RegenerationConflict:
            raise HTTPException(409, _CONFLICT) from None
        run = run_for(receipt, principal, session_id)
        if run is None:
            return cannot_resume()
        outcome = run.cancel()
        return JSONResponse({"status": outcome, "run_id": run.run_id}, headers=_NO_STORE)

    return router
