"""The owner-scoped session CRUD and message actions HTTP boundary.

Chat history, suggestions and export-ticket redemption continue to use the
same app-owned SessionStore. The getter is intentionally resolved at request
time: no second store is constructed on import, and existing isolated-store
fixtures can replace the composition-root store without changing route wiring.
Export issuance/redemption and its separate capability policy remain in main.
"""
import os
from typing import Any, Callable, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from app.core.authz import CurrentPrincipal, Principal
from app.core.limits import MAX_SESSION_MESSAGES
from app.core.pathmask import hide_paths
from app.session.session_store import (REACTION_EMOJI, SessionLimitError, SessionStore,
                                       SessionMessageConflict, SEARCH_MAX_QUERY_CHARS)


class SessionMessagesRequest(BaseModel):
    # Reject unknown fields in an unversioned ACK without changing the
    # versioned mutation request shape.
    model_config = ConfigDict(extra="allow")
    # 整份回写与单次聊天不是一个量：前端每次发消息都回写整份历史，500 条是
    # "会话还能正常存回去"的上限，不是"一次对话能带多少轮"。
    messages: List[Dict[str, Any]] = Field(default_factory=list,
                                           max_length=MAX_SESSION_MESSAGES)
    # Opt-in guard for a client snapshot. Omitted by older clients; new clients
    # read the response header on GET, send it on PUT, and refresh after 409
    # or before their next mutation. No change to the legacy JSON shape.
    base_revision: Optional[str] = Field(default=None, min_length=64, max_length=64,
                                         pattern=r"^[0-9a-f]{64}$")


class SessionSearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=1, max_length=SEARCH_MAX_QUERY_CHARS, strict=True)


class SessionArchiveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    session_id: str = Field(min_length=1, max_length=128, strict=True)
    archived: bool = Field(strict=True)


class MessageReactionRequest(BaseModel):
    emoji: Optional[str] = Field(..., max_length=8)


HISTORY_POLICY_ENV = "FENVER_HISTORY_REVISION_REQUIRED"


def _revision_required() -> bool:
    """Require revision protection; never re-enable blind replacement.

    Missing/empty or explicit 1 all enforce protection. A stale explicit
    opt-out from an earlier deployment must fail at startup rather than
    silently reintroduce a cross-client history-loss path.
    """
    value = os.getenv(HISTORY_POLICY_ENV, "1")
    if value not in ("", "1"):
        raise ValueError(f"{HISTORY_POLICY_ENV} 必须为 1；不允许关闭历史修订保护")
    return True


class SessionRoutes:
    def __init__(self, get_store: Callable[[], SessionStore], *, regeneration_stream_version: Optional[str] = None,
                 answer_replacement_stream_version: Optional[str] = None,
                 user_edit_stream_version: Optional[str] = None,
                 current_chat_stream_version: Optional[str] = None):
        self._get_store = get_store
        self._revision_required = _revision_required()
        self._regeneration_stream_version = regeneration_stream_version
        self._answer_replacement_stream_version = answer_replacement_stream_version
        self._user_edit_stream_version = user_edit_stream_version
        self._current_chat_stream_version = current_chat_stream_version
        self.router = APIRouter()
        self.router.add_api_route("/v1/sessions", self.create_session, methods=["POST"])
        self.router.add_api_route("/v1/sessions", self.list_sessions, methods=["GET"])
        self.router.add_api_route("/v1/session-search", self.search_sessions, methods=["POST"])
        self.router.add_api_route("/v1/session-archive", self.list_archived_sessions, methods=["GET"])
        self.router.add_api_route("/v1/session-archive", self.set_session_archive, methods=["PUT"])
        self.router.add_api_route("/v1/sessions/{session_id}", self.get_session, methods=["GET"])
        self.router.add_api_route("/v1/sessions/{session_id}", self.delete_session, methods=["DELETE"])
        self.router.add_api_route("/v1/sessions/{session_id}/messages",
                                  self.replace_session_messages, methods=["PUT"])
        self.router.add_api_route("/v1/sessions/{session_id}/messages/{message_ref}/reaction",
                                  self.set_message_reaction, methods=["PUT"])

    # ---------- 会话管理 ----------
    # 归属只由 principal 推导：路由不接受任何来自 body/query/path 的 user_id 或
    # owner，否则"我是谁"就成了客户端说了算。
    # 非本人一律 404 而不是 403：403 等于承认这个 id 存在，session_id 是 uuid4，
    # 但只要有一次 403 漏出来，这个接口就成了"哪些会话真实存在"的探测器。
    @staticmethod
    def _check_expected_owner(http: Request, principal: Principal) -> None:
        expected = http.headers.getlist("x-fenver-expected-owner")
        if expected and expected != [principal.user_id]:
            raise HTTPException(status_code=409, detail="登录身份已变更，请刷新后重试。")

    def create_session(self, http: Request, model: Optional[str] = None,
                       principal: Principal = CurrentPrincipal):
        self._check_expected_owner(http, principal)
        # 默认不再刻服务商名（F-1f）。会话上的 model 只是展示元数据——真正用哪个
        # provider 是每次聊天时 resolve 决定的，这里传空串而不是 None：老记录与
        # 白名单投影里该字段一直是字符串，别让"没指定"把形状改成 null。
        return self._get_store().create(model or "", owner=principal.user_id)

    def list_sessions(self, http: Request, principal: Principal = CurrentPrincipal):
        self._check_expected_owner(http, principal)
        return {"sessions": self._get_store().list_summaries(principal.user_id)}

    def search_sessions(self, req: SessionSearchRequest, response: Response, http: Request,
                        principal: Principal = CurrentPrincipal):
        self._check_expected_owner(http, principal)
        if not req.query.strip():
            raise HTTPException(status_code=422, detail="请输入有效的搜索关键词")
        response.headers["Cache-Control"] = "private, no-store"
        return self._get_store().search_summaries(principal.user_id, req.query)

    @staticmethod
    def _require_archive_owner(http: Request, principal: Principal) -> None:
        # Only archive-aware clients use these endpoints. Require their bound
        # identity rather than letting a stale UI apply a change to a new login.
        if http.headers.getlist("x-fenver-expected-owner") != [principal.user_id]:
            raise HTTPException(status_code=409, detail="登录身份已变更，请刷新后重试。")

    def list_archived_sessions(self, response: Response, http: Request,
                               principal: Principal = CurrentPrincipal):
        self._require_archive_owner(http, principal)
        response.headers["Cache-Control"] = "private, no-store"
        return {"archived_session_ids": self._get_store().archived_session_ids(principal.user_id)}

    def set_session_archive(self, req: SessionArchiveRequest, response: Response, http: Request,
                            principal: Principal = CurrentPrincipal):
        self._require_archive_owner(http, principal)
        if not self._get_store().set_archived(req.session_id, principal.user_id, req.archived):
            raise HTTPException(status_code=404, detail="会话不存在")
        response.headers["Cache-Control"] = "private, no-store"
        return {"session_id": req.session_id, "archived": req.archived}

    def get_session(self, session_id: str, response: Response, http: Request,
                    principal: Principal = CurrentPrincipal):
        self._check_expected_owner(http, principal)
        store = self._get_store()
        session = store.get(session_id, owner=principal.user_id)
        if session is None:
            # 404 而非 403：403 等于承认这个 id 存在，可以被拿来枚举
            raise HTTPException(status_code=404, detail="会话不存在")
        # 投影而不是裸记录：owner 是存储内部字段，列表侧早有白名单，详情没有就等于
        # 三条读路径各说各话，下一个加字段的人只能猜该抄哪一条。
        # The header and JSON both refer to this exact authorized copy,
        # not a separate read which could race another client's write.
        response.headers["X-Fenver-History-Revision"] = store.history_revision(session_id, session)
        if self._revision_required:
            response.headers["X-Fenver-History-Write-Policy"] = "revision-required"
        if self._regeneration_stream_version is not None:
            response.headers["X-Fenver-Regeneration-Stream"] = self._regeneration_stream_version
        if self._answer_replacement_stream_version is not None:
            # Route existence only: the exact-revision eligibility GET must
            # separately declare the eligible pair; clients must not guess.
            response.headers["X-Fenver-Answer-Replacement-Stream"] = self._answer_replacement_stream_version
        if self._user_edit_stream_version is not None:
            response.headers["X-Fenver-User-Edit-Stream"] = self._user_edit_stream_version
        if self._current_chat_stream_version is not None:
            response.headers["X-Fenver-Current-Chat-Text-Stream"] = self._current_chat_stream_version
        public = store.public(session)
        if http.headers.getlist("x-fenver-readonly-display") == ["calculator-v1"]:
            response.headers["Cache-Control"] = "private, no-store"
            cards = store.calculator_displays(session_id, principal.user_id, session)
            if cards:
                public["readonly_displays"] = cards
        return public

    def delete_session(self, session_id: str, principal: Principal = CurrentPrincipal):
        if self._get_store().delete(session_id, owner=principal.user_id):
            return {"status": "deleted", "session_id": session_id}
        raise HTTPException(status_code=404, detail="会话不存在")

    def replace_session_messages(self, session_id: str, req: SessionMessagesRequest, http: Request,
                                 principal: Principal = CurrentPrincipal):
        """整体替换会话消息，使前端编辑/删除/重新生成后的视图与后端一致。"""
        try:
            store = self._get_store()
            self._check_expected_owner(http, principal)
            # A missing array is never an intentional clear, even with a valid
            # revision. Only an explicitly provided [] may clear history.
            if "messages" not in req.model_fields_set:
                raise SessionMessageConflict("历史未修改，请重新打开会话，勿重复发送。")
            if req.base_revision is None:
                if req.model_extra or http.query_params:
                    raise SessionMessageConflict("历史未修改，请升级客户端并重新打开会话，勿重复发送。")
                replaced = store.confirm_legacy_snapshot(session_id, principal.user_id, req.messages)
            else:
                replaced = store.replace(session_id, principal.user_id, req.messages,
                                         base_revision=req.base_revision)
        except SessionMessageConflict as e:
            raise HTTPException(status_code=409, detail=hide_paths(str(e))) from e
        except SessionLimitError as e:
            # 422 而不是 404：replace 返回 False 的含义是"没有这条会话"，而超限是
            # "这条会话存在，但你给的这份历史存不下"。混成 404 只会让客户端把一次
            # 永远存不下的回写当成会话丢了，反复重试。
            raise HTTPException(status_code=422, detail=hide_paths(str(e)))
        if not replaced:
            raise HTTPException(status_code=404, detail="会话不存在")
        return {"status": "updated", "count": len(req.messages)}

    def set_message_reaction(self, session_id: str, message_ref: str, request: MessageReactionRequest,
                             principal: Principal = CurrentPrincipal):
        if request.emoji is not None and request.emoji not in REACTION_EMOJI:
            raise HTTPException(400, detail="不支持的表情")
        try:
            result = self._get_store().set_reaction(session_id, principal.user_id, message_ref, request.emoji)
        except OSError as exc:
            raise HTTPException(503, detail="表情未能保存，请重试") from exc
        if result is None:
            raise HTTPException(404, detail="消息不存在或已失效，请刷新会话")
        return result
