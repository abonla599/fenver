"""The owner-scoped session CRUD and message actions HTTP boundary.

Chat history, suggestions and export-ticket redemption continue to use the
same app-owned SessionStore. The getter is intentionally resolved at request
time: no second store is constructed on import, and existing isolated-store
fixtures can replace the composition-root store without changing route wiring.
Export issuance/redemption and its separate capability policy remain in main.
"""
from typing import Any, Callable, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.core.authz import CurrentPrincipal, Principal
from app.core.limits import MAX_SESSION_MESSAGES
from app.core.pathmask import hide_paths
from app.session.session_store import REACTION_EMOJI, SessionLimitError, SessionStore


class SessionMessagesRequest(BaseModel):
    # 整份回写与单次聊天不是一个量：前端每次发消息都回写整份历史，500 条是
    # "会话还能正常存回去"的上限，不是"一次对话能带多少轮"。
    messages: List[Dict[str, Any]] = Field(default_factory=list,
                                           max_length=MAX_SESSION_MESSAGES)


class MessageReactionRequest(BaseModel):
    emoji: Optional[str] = Field(..., max_length=8)


def check_expected_owner(http: Request, principal: Principal) -> bool:
    """Only the principal grants access. Legacy callers may omit the precondition."""
    values = http.headers.getlist("x-fenver-expected-owner")
    if values and values != [principal.user_id]:
        raise HTTPException(status_code=409, detail="登录身份已变更，请刷新后重试。")
    return bool(values)


class SessionRoutes:
    def __init__(self, get_store: Callable[[], SessionStore]):
        self._get_store = get_store
        self.router = APIRouter()
        self.router.add_api_route("/v1/sessions", self.create_session, methods=["POST"])
        self.router.add_api_route("/v1/sessions", self.list_sessions, methods=["GET"])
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
    def create_session(self, http: Request, model: Optional[str] = None,
                       principal: Principal = CurrentPrincipal):
        # 默认不再刻服务商名（F-1f）。会话上的 model 只是展示元数据——真正用哪个
        # provider 是每次聊天时 resolve 决定的，这里传空串而不是 None：老记录与
        # 白名单投影里该字段一直是字符串，别让"没指定"把形状改成 null。
        check_expected_owner(http, principal)
        return self._get_store().create(model or "", owner=principal.user_id)

    def list_sessions(self, http: Request, principal: Principal = CurrentPrincipal):
        check_expected_owner(http, principal)
        return {"sessions": self._get_store().list_summaries(principal.user_id)}

    def get_session(self, http: Request, session_id: str, principal: Principal = CurrentPrincipal):
        check_expected_owner(http, principal)
        store = self._get_store()
        session = store.get(session_id, owner=principal.user_id)
        if session is None:
            # 404 而非 403：403 等于承认这个 id 存在，可以被拿来枚举
            raise HTTPException(status_code=404, detail="会话不存在")
        # 投影而不是裸记录：owner 是存储内部字段，列表侧早有白名单，详情没有就等于
        # 三条读路径各说各话，下一个加字段的人只能猜该抄哪一条。
        return store.public(session)

    def delete_session(self, http: Request, session_id: str, principal: Principal = CurrentPrincipal):
        check_expected_owner(http, principal)
        if self._get_store().delete(session_id, owner=principal.user_id):
            return {"status": "deleted", "session_id": session_id}
        raise HTTPException(status_code=404, detail="会话不存在")

    def replace_session_messages(self, http: Request, session_id: str, req: SessionMessagesRequest,
                                 principal: Principal = CurrentPrincipal):
        """整体替换会话消息，使前端编辑/删除/重新生成后的视图与后端一致。"""
        check_expected_owner(http, principal)
        try:
            replaced = self._get_store().replace(session_id, principal.user_id, req.messages)
        except SessionLimitError as e:
            # 422 而不是 404：replace 返回 False 的含义是"没有这条会话"，而超限是
            # "这条会话存在，但你给的这份历史存不下"。混成 404 只会让客户端把一次
            # 永远存不下的回写当成会话丢了，反复重试。
            raise HTTPException(status_code=422, detail=hide_paths(str(e)))
        if not replaced:
            raise HTTPException(status_code=404, detail="会话不存在")
        return {"status": "updated", "count": len(req.messages)}

    def set_message_reaction(self, http: Request, session_id: str, message_ref: str, request: MessageReactionRequest,
                             principal: Principal = CurrentPrincipal):
        check_expected_owner(http, principal)
        if request.emoji is not None and request.emoji not in REACTION_EMOJI:
            raise HTTPException(400, detail="不支持的表情")
        try:
            result = self._get_store().set_reaction(session_id, principal.user_id, message_ref, request.emoji)
        except OSError as exc:
            raise HTTPException(503, detail="表情未能保存，请重试") from exc
        if result is None:
            raise HTTPException(404, detail="消息不存在或已失效，请刷新会话")
        return result
