"""Typed proposal/confirmation and owner-only scheduled action HTTP API."""
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app.core import authz, scheduled_actions as actions
from app.core.auth_router import throttle_orchestrate_attempt
from app.core.authz import CurrentPrincipal, Principal

router = APIRouter()


def _sessions(http):
    return http.app.state.scheduled_sessions()


def owner_active(user_id):
    mode = authz._auth_mode()
    bootstrap = user_id == authz.BOOTSTRAP_PRINCIPAL.user_id
    if mode == "disabled":
        return bootstrap and authz._disabled_mode_allowed()
    if mode != "enforced":
        return False
    if bootstrap:
        return bool(authz._bootstrap_token())
    return authz.auth_store.active_user(user_id)


class ActionConfig(BaseModel):
    model_config = {"extra": "forbid"}
    kind: Literal["reminder", "search_monitor"]
    title: str = Field(..., min_length=1, max_length=80)
    text: str = Field(..., min_length=1, max_length=800)
    due_at: str = Field(..., max_length=64)
    recurrence: Optional[Literal["once", "periodic", "daily", "weekdays", "weekly", "monthly"]] = None
    timezone: str = Field("UTC", max_length=80)
    notification_enabled: bool = Field(True, strict=True)
    interval_minutes: Optional[int] = Field(None, strict=True, ge=5, le=10080)
    max_runs: Optional[int] = Field(None, strict=True, ge=1, le=30)
    query: Optional[str] = Field(None, max_length=160)
    match_text: Optional[str] = Field(None, max_length=80)
    source: Optional[Literal["bocha", "tavily"]] = None


class ProposalBody(ActionConfig):
    request_id: UUID
    session_id: str = Field(..., min_length=1, max_length=128)
    # Optional for wire compatibility; native manual creation captures the exact identity.
    expected_user_id: Optional[str] = Field(None, min_length=1, max_length=256)


class EditBody(BaseModel):
    model_config = {"extra": "forbid"}
    expected_user_id: str = Field(..., min_length=1, max_length=256)
    session_id: str = Field(..., min_length=1, max_length=128)
    expected_revision: int = Field(..., strict=True, ge=0, le=30)
    request_id: UUID
    config: ActionConfig


class ConfirmBody(BaseModel):
    model_config = {"extra": "forbid"}
    expected_user_id: str = Field(..., min_length=1, max_length=256)
    session_id: str = Field(..., min_length=1, max_length=128)
    decision: Literal["allow", "reject"]


class StateBody(BaseModel):
    model_config = {"extra": "forbid"}
    expected_user_id: str = Field(..., min_length=1, max_length=256)
    session_id: str = Field(..., min_length=1, max_length=128)
    action: Literal["pause", "resume", "cancel", "run_now"]
    request_id: Optional[UUID] = None
    expected_revision: Optional[int] = Field(None, strict=True, ge=0, le=30)
    expected_state: Optional[Literal["active", "paused", "completed", "failed", "cancelled"]] = None


def _expected(body, principal):
    if body.expected_user_id != principal.user_id:
        raise HTTPException(409, "当前登录身份已变更")


def _expected_header(http, principal):
    # Older clients omit the header, but a captured Web identity cannot read
    # another account after the Cookie changes in another tab.
    expected = http.headers.getlist("x-fenver-expected-owner")
    if expected and expected != [principal.user_id]:
        raise HTTPException(409, "当前登录身份已变更")


def _scoped_read(http, response, principal):
    _expected_header(http, principal)
    response.headers["Cache-Control"] = "no-store"


def _translate(call):
    try:
        return call()
    except actions.ActionError as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    except OSError as exc:
        raise HTTPException(503, "计划记录暂不可保存，请以原请求编号重试") from exc


@router.post("/v1/automations/proposals", status_code=202)
def create_proposal(body: ProposalBody, http: Request, principal: Principal = CurrentPrincipal):
    if body.expected_user_id is not None:
        _expected(body, principal)
    throttle_orchestrate_attempt(http, principal)
    sessions = _sessions(http)
    if sessions.get(body.session_id, principal.user_id) is None:
        raise HTTPException(404, "会话不存在")
    result = _translate(lambda: actions.service().propose(
        principal.user_id, body.session_id, str(body.request_id), body.model_dump()))
    # Only the caller of the manual mutation receives the idempotency echo.
    # List/detail responses keep their existing public projection.
    return {**result, "request_id": str(body.request_id)}


@router.get("/v1/automations/proposals")
def list_proposals(session_id: str, http: Request, response: Response, principal: Principal = CurrentPrincipal):
    _scoped_read(http, response, principal)
    session = _sessions(http).get(session_id, principal.user_id)
    if session is None:
        raise HTTPException(404, "会话不存在")
    rows = _translate(lambda: actions.service().proposals(principal.user_id, session_id))
    # A pending model proposal is saved before its reply; the list is not
    # authority to attach it to a fabricated, edited or ambiguous local row.
    # Existing confirmed automations remain accessible in their task list.
    return {"proposals": [row for row in rows if actions.proposal_anchor_available(row, session)]}


@router.post("/v1/automations/proposals/{proposal_id}/confirm", status_code=202)
def confirm_proposal(proposal_id: str, body: ConfirmBody, http: Request,
                     principal: Principal = CurrentPrincipal):
    _expected(body, principal)
    _expected_header(http, principal)
    throttle_orchestrate_attempt(http, principal)
    sessions = _sessions(http)
    store = _translate(actions.service)
    accepted = _translate(lambda: store.confirmation(
        principal.user_id, proposal_id, body.session_id, body.decision, sessions))
    if accepted["automation_id"]:
        # The confirmation already exists durably. A transient delivery
        # failure cannot turn success into a second task creation.
        try:
            store.deliver(sessions, owner_active, only=accepted["automation_id"])
        except (OSError, actions.ActionError):
            pass
    actions.wake_scheduler()
    return accepted


@router.get("/v1/automations")
def list_automations(http: Request, response: Response, principal: Principal = CurrentPrincipal,
                     session_id: Optional[str] = None):
    _scoped_read(http, response, principal)
    return {"automations": _translate(lambda: actions.service().actions(principal.user_id, session_id))}


@router.get("/v1/automations/capabilities")
def automation_capabilities(principal: Principal = CurrentPrincipal):
    # Read-only operator-derived availability, not a model suggestion or key
    # disclosure. Fail closed if the durable store is unavailable.
    _translate(actions.service)
    sources = [source for source in sorted(actions.SOURCES)
               if actions.search_enabled(source)]
    owner_cap, global_cap = actions.search_caps()
    return {
        "reminder": True,
        "search_sources": sources,
        "max_runs": actions.MAX_RUNS,
        "max_manual_runs": actions.MAX_RUNS,
        "daily_search_cap": owner_cap,
        "global_daily_search_cap": global_cap,
        "recurrences": sorted(actions.RULES),
        "delivery": "related_chat",
    }


@router.get("/v1/automations/{automation_id}")
def get_automation(automation_id: str, http: Request, response: Response, principal: Principal = CurrentPrincipal):
    _scoped_read(http, response, principal)
    return _translate(lambda: actions.service().detail(principal.user_id, automation_id))


@router.post("/v1/automations/{automation_id}/edit")
def edit_automation(automation_id: str, body: EditBody, http: Request,
                    principal: Principal = CurrentPrincipal):
    _expected(body, principal)
    throttle_orchestrate_attempt(http, principal)
    if _sessions(http).get(body.session_id, principal.user_id) is None:
        raise HTTPException(404, "会话不存在")
    result = _translate(lambda: actions.service().edit(
        principal.user_id, automation_id, body.session_id, str(body.request_id),
        body.expected_revision, body.config.model_dump()))
    actions.wake_scheduler()
    return result


@router.post("/v1/automations/{automation_id}/state")
def change_automation(automation_id: str, body: StateBody, http: Request,
                      principal: Principal = CurrentPrincipal):
    _expected(body, principal)
    throttle_orchestrate_attempt(http, principal)
    store = _translate(actions.service)
    if body.action == "run_now":
        if not body.request_id:
            raise HTTPException(422, "立即执行需要唯一请求编号")
        return _translate(lambda: store.run_now(
            principal.user_id, automation_id, body.session_id,
            _sessions(http), owner_active, str(body.request_id),
            expected_revision=body.expected_revision, expected_state=body.expected_state))
    result = _translate(lambda: store.transition(
        principal.user_id, automation_id, body.session_id, body.action,
        expected_revision=body.expected_revision, expected_state=body.expected_state))
    actions.wake_scheduler()
    return result
