"""智能体和任务中心的 HTTP 契约，保留同步编排与旧版客户端的请求形状。"""
import uuid
from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable, Literal, Optional

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.core.auth_router import throttle_orchestrate_attempt
from app.core.authz import CurrentPrincipal, Principal
from app.core.limits import MAX_MESSAGE_CHARS
from app.core.pathmask import hide_paths
from app.core.providers import ProviderError, scrub_secrets, store as provider_store
from app.core.provider_continuity import bind_provider, ProviderContinuityError
from app.task_service import TaskService
from app.agents import task_followups

if TYPE_CHECKING:
    from app.agents.orchestrator import Orchestrator

router = APIRouter()


@dataclass(frozen=True)
class TaskRuntime:
    service: TaskService
    engine: Optional["Orchestrator"]
    charge: Callable[[Request, Principal], None]
    sessions: Optional[Callable[[], object]] = None


def _runtime(http: Request) -> TaskRuntime:
    return http.app.state.tasks


def _attempt(http: Request, principal: Principal, *, require_center: bool = False) -> TaskRuntime:
    # 每次请求记尝试。付费额度只在规划或成功认领后由编排器/任务池记一次。
    runtime = _runtime(http)
    # The legacy synchronous endpoint needs only the engine. Background
    # start/resume additionally need the execution pool; never charge if absent.
    if runtime.engine is None or (require_center and runtime.service.center is None):
        raise HTTPException(503, "编排器模块尚未就绪")
    throttle_orchestrate_attempt(http, principal)
    return runtime


def _require_visible(value):
    # 不能区分任务不存在和无权查看。
    if value is None:
        raise HTTPException(404, "任务不存在")
    return value


class AgentRequest(BaseModel):
    task: str = Field(..., max_length=MAX_MESSAGE_CHARS)
    max_turns: Optional[int] = 10
    max_duration: Optional[int] = 120
    # provider id（或旧式模型名）；留空走默认配置。端点原先向上写死
    # "deepseek-chat"，等于在代码里刻了一个服务商名。
    model: Optional[str] = None


class OrchestrateRequest(BaseModel):
    # 目标文本和 AgentRequest.task 同一档上限：它会被送进一次付费规划调用，
    # 没有上限就等于按调用方的字数替服务方买单。
    goal: str = Field(..., max_length=MAX_MESSAGE_CHARS)
    task_id: Optional[str] = None
    #  用户对"挂在断上等输入的那一步"的回答（验证码、收货地址……）。
    # Optional + 默认 None 保持旧调用方兼容；不带它而
    # 恢复一条 waiting_user 的工具断点任务，得到的是"还在等"，不是"从头再跑一遍"
    # （判据在 Orchestrator.run 那一格，理由与它注释里那条一样：没答案就继续 = 替用户编）。
    # 这一格不进日志、不进游标：答案只在续跑的那一次调用里过手，落盘的是**断点**，
    # 不是用户填的那个值。
    user_answer: Optional[str] = None
    # 新客户端原样回传详情中的 waiting_since，旧客户端仍可按原协议续跑。
    expected_waiting_since: Optional[str] = Field(None, min_length=1, max_length=64)


class BackgroundTaskRequest(BaseModel):
    goal: str = Field(..., min_length=1, max_length=MAX_MESSAGE_CHARS)
    request_id: uuid.UUID
    provider_id: Optional[str] = Field(None, max_length=128)
    expected_user_id: Optional[str] = Field(None, min_length=1, max_length=256)
    session_id: Optional[str] = Field(None, min_length=1, max_length=128)


class TaskFollowupRequest(BaseModel):
    model_config = {"extra": "forbid"}
    request_id: uuid.UUID
    session_id: str = Field(..., min_length=1, max_length=128)
    expected_user_id: str = Field(..., min_length=1, max_length=256)
    expected_provider_id: str = Field(..., min_length=1, max_length=128)
    expected_attempt_id: str = Field(..., min_length=1, max_length=64)
    message_ref: str = Field(..., min_length=1, max_length=64)
    association: Literal["explicit", "auto"] = "explicit"


class ResumeTaskRequest(BaseModel):
    approval_decision: Optional[Literal["allow", "reject"]] = None
    checkpoint_id: Optional[str] = Field(None, min_length=1, max_length=64)
    expected_waiting_since: Optional[str] = Field(None, min_length=1, max_length=64)
    user_answer: Optional[str] = Field(None, max_length=MAX_MESSAGE_CHARS)


def _resolve_agent_provider(principal: Principal, requested: str = None) -> dict:
    """把"这个人用哪条模型服务"定在叫模型之前：发起人自己的池子与默认
    （providers.default_for），全局默认不许顶替用户选过的东西。
    没配 provider 的人是 400 加一句给他看的话，不是 500——这是他的配置状态，
    不是服务故障。出口照全站规矩过 scrub_secrets。
    """
    try:
        return provider_store.resolve(requested, legacy_model=requested,
                                      user_id=principal.user_id)
    except ProviderError as e:
        raise HTTPException(status_code=400, detail=hide_paths(scrub_secrets(str(e))))


@router.post("/v1/agent/run")
def run_agent(request: AgentRequest, http: Request,
              principal: Principal = CurrentPrincipal):
    # 与聊天同一本限流账（先判断、才叫模型）：这一族从"管理员专享"变成
    # "登录可用"的那一刻起，它就不再是可以没有闸门的遗留端点。
    _runtime(http).charge(http, principal)
    provider = _resolve_agent_provider(principal, request.model)
    try:
        from app.agents.react_agent import ReActAgent
        agent = ReActAgent(
            model=provider["model"],
            max_turns=request.max_turns
        )
        # user_id 必须往下传：needs_user 类工具（查日程/查记忆）靠执行器用服务端
        # 身份覆盖模型参数；provider_id 带上解析结果——统一出口按人记账。
        with bind_provider(principal.user_id, provider["id"], admitted=provider):
            result = agent.run(
                task=request.task,
                max_duration=request.max_duration,
                user_id=principal.user_id,
                provider_id=provider["id"],
            )
        return {"result": result}
    except ProviderContinuityError as e:
        raise HTTPException(502, str(e)) from None
    except ImportError:
        return {"result": "智能体模块尚未就绪，请稍后再试"}


@router.post("/v1/agent/orchestrate")
def orchestrate_task(request: OrchestrateRequest, http: Request,
                     principal: Principal = CurrentPrincipal):
    runtime = _attempt(http, principal)
    provider = _resolve_agent_provider(principal)
    return runtime.engine.run(
        goal=request.goal,
        task_id=request.task_id,
        user_id=principal.user_id,
        provider_id=provider["id"],
        admitted_provider=provider,  # in memory; only the ID enters Task storage
        #  答案原样递给编排器，判"能不能接"的闸在执行器 + Orchestrator 里。
        # 这一格不写进日志、不写进游标（里面可能是验证码），也不参与归属判断——
        # 归属在 orchestrator.run 开头那道"是不是你的任务"里已经判完了。
        user_answer=request.user_answer,
        expected_waiting_since=request.expected_waiting_since,
        #  付费额度在这里交出去，由编排器决定"哪一刻才真的该记"。
        # 不在端点里提前记账：那会把"没跑、没花钱"的拒绝也记成一笔。
        charge_upstream=lambda: runtime.charge(http, principal),
    )


@router.post("/v1/tasks", status_code=202)
def start_background_task(request: BackgroundTaskRequest, http: Request,
                          principal: Principal = CurrentPrincipal):
    runtime = _attempt(http, principal, require_center=True)
    if request.expected_user_id is not None and request.expected_user_id != principal.user_id:
        raise HTTPException(409, "登录账号已变更，请刷新任务后重新提交。")
    linkage = {}
    if request.session_id is not None:
        if runtime.sessions is None:
            raise HTTPException(503, "会话关联暂不可用")
        sessions = runtime.sessions()
        if sessions.get(request.session_id, principal.user_id) is None:
            raise HTTPException(404, "会话不存在")
        linkage["session_id"] = request.session_id
        linkage["result_sessions"] = sessions
    return runtime.service.center.pool.start(
        runtime.engine, principal.user_id, str(request.request_id), request.goal,
        resolve=lambda: _resolve_agent_provider(principal, request.provider_id),
        charge=lambda: runtime.charge(http, principal), provider_id=request.provider_id,
        **linkage)


@router.post("/v1/tasks/{task_id}/followups", status_code=202)
def add_task_followup(task_id: str, request: TaskFollowupRequest, http: Request,
                      principal: Principal = CurrentPrincipal):
    expected_owner = http.headers.getlist("x-fenver-expected-owner")
    if expected_owner and expected_owner != [principal.user_id]:
        raise HTTPException(409, "登录账号已变更，请刷新任务后重新提交。")
    runtime = _attempt(http, principal, require_center=True)
    if runtime.service.storage is None or runtime.sessions is None:
        raise HTTPException(503, "补充输入暂不可用")
    try:
        return task_followups.admit(
            task_id, user_id=principal.user_id, body=request, sessions=runtime.sessions(),
            replay_only=request.association == "auto")
    except task_followups.FollowupMissing as exc:
        raise HTTPException(404, "任务不存在") from exc
    except task_followups.FollowupConflict as exc:
        raise HTTPException(409, str(exc)) from exc
    except OSError as exc:
        raise HTTPException(503, "补充输入未能保存，请刷新后重试。") from exc


@router.post("/v1/tasks/{task_id}/resume", status_code=202)
def resume_background_task(task_id: str, request: ResumeTaskRequest, http: Request,
                           principal: Principal = CurrentPrincipal):
    runtime = _attempt(http, principal, require_center=True)
    return runtime.service.center.pool.resume(
        runtime.engine, principal.user_id, task_id, request,
        resolve=lambda provider_id: _resolve_agent_provider(principal, provider_id),
        charge=lambda: runtime.charge(http, principal),
        **({"result_sessions": runtime.sessions()} if runtime.sessions else {}))


@router.get("/v1/tasks/{task_id}")
def get_task_status(task_id: str, http: Request, principal: Principal = CurrentPrincipal):
    # An explicitly owner-scoped Web selection cannot adopt a replacement
    # Cookie, including a new administrator Cookie. Legacy callers unchanged.
    expected_owner = http.headers.getlist("x-fenver-expected-owner")
    if expected_owner and expected_owner != [principal.user_id]:
        raise HTTPException(409, "登录账号已变更，请刷新任务后重新提交。")
    service = _runtime(http).service
    if service.storage is None:
        raise HTTPException(503, "任务存储模块尚未就绪")
    return _require_visible(service.detail(
        task_id, user_id=principal.user_id, is_admin=principal.role == "admin" and not expected_owner))


@router.get("/v1/tasks")
def list_all_tasks(http: Request, principal: Principal = CurrentPrincipal, mine: bool = False,
                   status: Optional[str] = None, offset: int = Query(0, ge=0),
                   limit: Optional[int] = Query(None, ge=1, le=100),
                   activity_sort: Optional[str] = None):
    return _runtime(http).service.list_tasks(
        user_id=principal.user_id, is_admin=principal.role == "admin",
        mine=mine, status=status, offset=offset, limit=limit, activity_sort=activity_sort)


@router.post("/v1/tasks/{task_id}/cancel")
def cancel_task(task_id: str, http: Request, principal: Principal = CurrentPrincipal):
    service = _runtime(http).service
    if service.storage is None:
        raise HTTPException(404, "任务不存在")
    try:
        outcome, status = _require_visible(service.cancel(
            task_id, user_id=principal.user_id, is_admin=principal.role == "admin"))
    except OSError as exc:
        raise HTTPException(503, "停止请求未能保存，请刷新后重试。") from exc
    if outcome == "stopping":
        return {"status": "stopping", "task_id": task_id, "message": "当前正在执行的调用结束后将停止。"}
    if outcome == "executing":
        # 落败的取消拿到一句可判的话，而不是 200 里藏一个"其实没取消"。
        # 用 409：请求本身合法，只是与任务此刻的状态冲突（正在被另一趟占着）。
        raise HTTPException(
            status_code=409,
            detail=("任务正在执行中，取消未被接受：这一趟不会丢下已经递进去的答案。"
                    "等它跑完（或停在新问题上）再取消。"))
    if outcome == "terminal":
        return {
            "status": "warning",
            "task_id": task_id,
            "message": f"任务已处于终态: {status.value}，无需取消"
        }
    return {
        "status": "cancelled",
        "task_id": task_id,
        "message": "任务已标记为取消，将在当前子任务完成后停止"
    }


@router.delete("/v1/tasks/{task_id}")
def delete_task(task_id: str, http: Request, principal: Principal = CurrentPrincipal):
    service = _runtime(http).service
    if service.storage is None:
        raise HTTPException(404, "任务不存在")
    try:
        outcome = _require_visible(service.delete(
            task_id, user_id=principal.user_id, is_admin=principal.role == "admin"))
    except OSError as exc:
        raise HTTPException(503, "未能删除任务，请刷新后重试。") from exc
    if outcome == "executing":
        raise HTTPException(409, "任务正在执行，请等它停止后再删除。")
    return {"status": "deleted", "task_id": task_id}
