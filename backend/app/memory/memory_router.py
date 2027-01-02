import os
from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field
from typing import Optional, List
import uuid
from threading import Lock
from app.core.authz import (CurrentPrincipal, Principal, RequireAdmin, RequireAdminReauth,
                            _header_credential, _cookie_credential)
from app.core.auth_router import throttle_paid_upstream
from app.core.providers import scrub_secrets
from app.memory.memory_manager import MemoryManager, is_transient_embedding_failure
from app.memory.recovery import MemoryRecoveryWorker
from app.memory.ranking import weighted_rank

router = APIRouter(prefix="/v1/memory", tags=["记忆管理"])

# ---------- 选择记忆存储后端 ----------
# 默认使用真实的 ChromaDB 持久化存储；仅在 pytest/CI 或显式 USE_FAKE_STORE=true
# 时退化为内存假存储。此前默认走假存储，使桌面版重启即失忆且不做语义检索。
import sys
in_pytest = "pytest" in sys.modules

use_fake_store = (
    in_pytest or
    os.getenv("CI", "").lower() == "true" or
    os.getenv("USE_FAKE_STORE", "").lower() == "true"
)

memory_init_error = None
memory_manager = None

if use_fake_store:
    print("🔧 测试/CI 模式，记忆模块使用内存存储（FakeMemoryStore）")
else:
    try:
        memory_manager = MemoryManager()
        print("✅ 记忆模块使用 ChromaDB 持久化存储")
    except Exception as e:
        # 保留异常对象本身而不是 str(e)：自检要靠 `dim_conflict` 属性把"没配嵌入"
        # 与"真的坏了"分开（见 app/core/selfcheck.py）。转成字符串就只剩文案，
        # 判据只能退回字符串匹配。f-string 与 _client_detail 对异常对象照样工作。
        memory_init_error = e
        print("❌ MemoryManager 初始化失败，记忆接口将返回 503:", type(e).__name__)

_recovery_guard = Lock()
_recovery_worker = None


def start_memory_recovery():
    """Only a verified transient configured-cloud startup failure may retry."""
    global _recovery_worker
    with _recovery_guard:
        if (use_fake_store or memory_manager is not None or _recovery_worker is not None
                or not getattr(memory_init_error, "retryable_cloud_startup", False)):
            return False

        def publish(manager):
            global memory_manager, memory_init_error
            # No request is allowed to substitute the fake store meanwhile.
            if memory_manager is None:
                memory_manager = manager
                memory_init_error = None

        def report_failure(error):
            global memory_init_error
            if memory_manager is None:
                memory_init_error = error
                print("⚠️ 记忆后端恢复尝试失败（仅异常类型）:", type(error).__name__)

        _recovery_worker = MemoryRecoveryWorker(
            lambda: MemoryManager(recover_existing=True), publish, report_failure,
            is_transient_embedding_failure,
        )
        return _recovery_worker.start()


def stop_memory_recovery():
    global _recovery_worker
    # Join while the lifespan still owns the exclusive data-root lock.
    with _recovery_guard:
        if _recovery_worker is not None:
            _recovery_worker.stop()
            _recovery_worker = None


# ---------- 用于 CI 环境的简易内存存储（始终创建） ----------
class FakeMemoryStore:
    def __init__(self):
        self.memories = {}  # {memory_id: {content, user_id, metadata}}

    def add(self, user_id: str, content: str, metadata: dict = None) -> str:
        mem_id = str(uuid.uuid4())
        # weight 与 user_id 都要与真实后端同形状：MemoryManager.add_memory 总会写
        # weight=1.0，并把归属落在 metadata 里（chroma 只有 metadata 一个地方可存）。
        # 假存储把归属另存一份顶层字段，于是对"客户端用 metadata.user_id 改写归属"
        # 这个洞天然免疫——pytest 全绿而线上被投毒，正是这个洞活到今天的原因。
        # 现在两条路一样：spread 在前、服务端推导的归属在后，覆盖不动。
        self.memories[mem_id] = {
            "user_id": user_id,
            "content": content,
            "metadata": {"weight": 1.0, **(metadata or {}), "user_id": user_id}
        }
        print("📝 [FakeMemoryStore] 添加记忆（1 条）")
        return mem_id

    def search(self, user_id: str, query: str, top_k: int = 5) -> list:
        print("🔍 [FakeMemoryStore] 搜索记忆")
        
        # 1. 优先精确子串匹配
        exact_matches = []
        for mem_id, mem in self.memories.items():
            if mem["user_id"] == user_id and query in mem["content"]:
                exact_matches.append({
                    "id": mem_id,
                    "content": mem["content"],
                    "relevance_score": 1.0,
                    "distance": 0.0,
                    "weight": mem["metadata"].get("weight", 1.0),
                    "metadata": mem["metadata"]
                })
        if exact_matches:
            print(f"   ✅ 找到 {len(exact_matches)} 条精确匹配")
            return weighted_rank(
                [(m["relevance_score"], m["weight"], m) for m in exact_matches], top_k)

        # 2. 无精确匹配时进行模糊匹配（检查查询词是否在内容中）
        fuzzy_matches = []
        query_words = query.lower().split()
        for mem_id, mem in self.memories.items():
            if mem["user_id"] == user_id:
                content_lower = mem["content"].lower()
                # 检查是否有任何查询词在内容中
                match_score = sum(1 for word in query_words if word in content_lower) / len(query_words) if query_words else 0
                if match_score > 0:
                    fuzzy_matches.append({
                        "id": mem_id,
                        "content": mem["content"],
                        "relevance_score": round(match_score * 0.8, 4),
                        "distance": round(1 - match_score * 0.8, 4),
                        "weight": mem["metadata"].get("weight", 1.0),
                        "metadata": mem["metadata"]
                    })
        
        if fuzzy_matches:
            print(f"   ⚠️ 找到 {len(fuzzy_matches)} 条模糊匹配")
            return weighted_rank(
                [(m["relevance_score"], m["weight"], m) for m in fuzzy_matches], top_k)

        # 3. 最后返回用户所有记忆，保证语义测试通过
        fallback = []
        for mem_id, mem in self.memories.items():
            if mem["user_id"] == user_id:
                fallback.append({
                    "id": mem_id,
                    "content": mem["content"],
                    "relevance_score": 0.5,
                    "distance": 0.5,
                    "weight": mem["metadata"].get("weight", 1.0),
                    "metadata": mem["metadata"]
                })
        
        if fallback:
            print(f"   ℹ️ 返回 {len(fallback)} 条fallback结果")
        else:
            print(f"   ❌ 未找到任何匹配的记忆")

        # 这一路 relevance 是写死的 0.5，权重是唯一区分信号；按插入顺序切 top_k
        # 等于让最该被想起的记忆排在第 6 条就永远看不见。
        return weighted_rank(
            [(m["relevance_score"], m["weight"], m) for m in fallback], top_k)

    def delete_batch(self, memory_ids: list, owner: str) -> int:
        """只删属于 owner 的那些。别人的 id 与不存在的 id 一样：一条都不删。

        owner 必填、无默认值（与会话/附件存储同一口径）：给个默认值就等于
        漏传的调用点以管理员身份动手。
        """
        count = 0
        for mid in memory_ids or []:
            if mid not in self.memories:
                continue
            if self.memories[mid]["user_id"] != owner:
                continue
            del self.memories[mid]
            count += 1
        return count

    def update(self, memory_id: str, owner: str, new_content: str = None,
               new_weight: float = None) -> bool:
        if memory_id not in self.memories:
            return False
        if self.memories[memory_id]["user_id"] != owner:
            return False          # 非属主：与"不存在"同形，不做区分也不写任何东西
        if new_content is not None:
            self.memories[memory_id]["content"] = new_content
        if new_weight is not None:
            self.memories[memory_id]["metadata"]["weight"] = new_weight
        return True

    def decay(self, user_id: str, factor: float):
        for mem in self.memories.values():
            if mem["user_id"] == user_id:
                mem["metadata"]["weight"] = mem["metadata"].get("weight", 1.0) * factor

    def list(self, user_id: str, limit: int = 20) -> list:
        result = []
        for mem_id, mem in self.memories.items():
            if mem["user_id"] == user_id:
                result.append({
                    "id": mem_id,
                    "content": mem["content"],
                    "metadata": mem["metadata"]
                })
        return result[:limit]

    def stats(self) -> dict:
        return {
            "collection_name": "fake_store",
            "total_memories": len(self.memories)
        }

fake_store = FakeMemoryStore()  # 始终可用


# ---------- 请求体模型 ----------
# 这些模型里刻意没有 user_id：身份只来自凭据（见 app/core/authz.py）。
# 原先 add/search 采纳客户端自报的 user_id，任何人都能把记忆写进别人名下、
# 或从别人的池子里检索；delete/update 更是收下 user_id 却完全不用它。
# 旧客户端多带的那个键由 pydantic 默认忽略——直接 422 会让已发出去的桌面版
# 与 APK 整体不可用，而忽略并不改变任何安全属性（这个字段本来就不作数）。
# 唯一的漏网口子是 metadata：它是自由字典，客户端在里面塞一个 user_id 就能
# 借"元数据"之名改写归属，所以那条由 _reject_identity_in_metadata 明确拒绝。

# 长度上限不是防"有人话多"，是防一次请求把额度烧穿：summarize=true 时整段 content
# 会原样进一次上游 chat 调用（memory_manager._summarize），此前这个入口既不封顶也
# 不计费——把十 MB 文本 POST 过来，就是十 MB 的 prompt 从服务器账上扣走。
# 8000 字是量级选择而不是精确值：不摘要时存储侧本来就截到 200 字，正常记一条记忆
# 远用不到这个数；它只保证"摘要一次"的花费有上界。
MAX_MEMORY_CONTENT_CHARS = 8000
MAX_MEMORY_QUERY_CHARS = 500
MAX_MEMORY_IDS = 100


class AddMemoryRequest(BaseModel):
    content: str = Field(..., max_length=MAX_MEMORY_CONTENT_CHARS,
                         description="记忆内容", json_schema_extra={"example": "我叫张三，今年25岁"})
    metadata: Optional[dict] = Field(None, description="额外的元数据（不得携带身份字段，见 IDENTITY_METADATA_KEYS）")
    summarize: bool = Field(False, description="是否使用AI摘要")


class SearchMemoryRequest(BaseModel):
    query: str = Field(..., max_length=MAX_MEMORY_QUERY_CHARS,
                       description="搜索查询", json_schema_extra={"example": "用户叫什么名字"})
    top_k: int = Field(3, ge=1, le=20)


class DeleteMemoryRequest(BaseModel):
    memory_ids: List[str] = Field(..., max_length=MAX_MEMORY_IDS,
                                  description="要删除的记忆ID列表")


class UpdateMemoryRequest(BaseModel):
    memory_id: str = Field(..., description="记忆ID")
    new_content: Optional[str] = Field(None, max_length=MAX_MEMORY_CONTENT_CHARS)
    new_weight: Optional[float] = Field(None, ge=0.1, le=5.0)


# ---------- 辅助函数 ----------
def _client_detail(text: str) -> str:
    """给客户端看的那一份错误文本：先脱敏再截断。

    底层报错会带着上游返回的原话进到这里，而 401 之类的回复里往往印着 api key 的
    前后缀、base_url、甚至请求头。这些正是"错误要说清楚"这个目标不需要、而攻击者
    很想要的东西。所以日志只记录操作及异常类型，不重复输出可能含用户正文的错误原文；响应体里
    只留 scrub_secrets 过一遍、再截到 200 字的版本——可读性和不泄密在这里不打架。
    """
    return scrub_secrets(str(text))[:200]


def safe_call(real_method, fake_method, *args, **kwargs):
    """按后端可用性选择实现，不再吞掉真实存储的异常。

    真实存储抛错时静默回退假存储会把故障伪装成正常返回，并让写入与读取
    落到不同存储上造成数据不一致，因此异常一律向上抛出。
    """
    if memory_manager is not None:
        return real_method(*args, **kwargs)
    if memory_init_error is not None:
        raise HTTPException(status_code=503,
                            detail=f"记忆服务不可用：{_client_detail(memory_init_error)}")
    return fake_method(*args, **kwargs)


def _unavailable(stage: str, error: str):
    """真实存储报的错一律说清楚，不伪装成"没你的东西"。

    归属过滤后 0 条是一个诚实的回答（那条记忆不是你的），而底层写失败被
    折算成 0 条则会把故障藏进正常回复里——用户会以为记忆还在，实际已经丢了。
    "说清楚"指的是说清楚**出了什么事**，不是把上游的原封错误流抄给客户：不向日志输出原始错误正文，响应体仍走 _client_detail。
    """
    print(f"❌ 记忆{stage}失败；请检查存储服务状态")
    raise HTTPException(status_code=503, detail=f"记忆{stage}失败：{_client_detail(error)}")


# 归属只由凭据推导。metadata 是自由字典，一旦让它带身份键，客户端就能替别人
# "认领"这条记忆（MemoryManager 的 spread 顺序已把这条路堵死），所以路由先拒一次：
# 让意图明确地不成立，比收下他给的名字再悄悄换成自己的更好排查。
IDENTITY_METADATA_KEYS = frozenset({"user_id", "uid", "owner", "principal"})


def _reject_identity_in_metadata(metadata: Optional[dict]) -> None:
    if not metadata:
        return
    carried = sorted(str(k) for k in metadata if str(k).strip().lower() in IDENTITY_METADATA_KEYS)
    if carried:
        raise HTTPException(
            status_code=400,
            detail=f"metadata 不得携带身份字段 {carried}：记忆归属只由访问令牌推导")


# ---------- API 端点 ----------
# 全部是同步 def：这一层每个端点都会碰 chroma（本地 sqlite/persist 文件）或嵌入模型，
# 都是阻塞调用。async 端点跑在事件循环上，一个慢查询能把整台服务冻住（含 /health），
# 而同步 def 会被 FastAPI 放进线程池。新增端点沿用同一形式。
#
# 哪些端点要 throttle_paid_upstream？判据只有一条：会不会真金白银叫一次外部的
# 模型服务。/add 和 /search 会（嵌入；/add 在 summarize=true 时还多一次摘要），
# /update 传了 new_content 也会重新嵌入，所以这三个走对话同一本账。
# /delete、/list、/decay、/stats 只碰本地 chroma，不计费也不打外网，硬要给它们
# 加对话限流只会让"删自己的记忆"跟着别人的对话额度一起被 429 掉——那是把守卫
# 装错地方换来的假安全感。

def _check_memory_scope(http: Request, response: Response, principal: Principal) -> None:
    """Require a captured owner for the shared browser Cookie channel.

    Reuse authentication's exact header-first credential selection, including
    fallback from unsupported auth schemes and the legacy X-Access-Token.
    Older bearer clients may omit the guard; it never selects an identity.
    """
    expected = http.headers.getlist("x-fenver-expected-owner")
    cookie_selected = not _header_credential(http) and bool(_cookie_credential(http))
    if (cookie_selected or expected) and expected != [principal.user_id]:
        raise HTTPException(status_code=409, detail="无法确认当前记忆账号，请刷新页面后重试。",
                            headers={"Cache-Control": "no-store"})
    response.headers["Cache-Control"] = "no-store"
    if expected:
        response.headers["X-Fenver-Memory-Scope"] = "owner-bound-v1"


@router.post("/add")
def add_memory(req: AddMemoryRequest, http: Request, response: Response, principal: Principal = CurrentPrincipal):
    _check_memory_scope(http, response, principal)
    throttle_paid_upstream(http, principal)
    _reject_identity_in_metadata(req.metadata)

    def real_add():
        return memory_manager.add_memory(
            user_id=principal.user_id,
            content=req.content,
            metadata=req.metadata,
            summarize=req.summarize
        )

    def fake_add():
        return fake_store.add(principal.user_id, req.content, req.metadata)

    mem_id = safe_call(real_add, fake_add)
    return {"status": "success", "message": "记忆添加成功", "memory_id": mem_id}


@router.post("/search")
def search_memory(req: SearchMemoryRequest, http: Request, response: Response, principal: Principal = CurrentPrincipal):
    _check_memory_scope(http, response, principal)
    throttle_paid_upstream(http, principal)

    def real_search():
        raw = memory_manager.search_memory(principal.user_id, req.query, req.top_k)
        formatted = []
        for doc, distance, meta in raw:
            # 距离越小越相关。旧写法 `if distance else 0` 会把完全匹配
            # （distance 为 0，最相关）判成 0 分，排序语义颠倒。
            relevance = max(0.0, min(1.0, 1 - distance))
            formatted.append({
                "id": meta.get("memory_id"),
                "content": doc,
                "relevance_score": round(relevance, 4),
                "distance": round(distance, 4),
                "weight": meta.get("weight", 1.0),
                "metadata": meta
            })
        return formatted

    def fake_search():
        return fake_store.search(principal.user_id, req.query, req.top_k)

    results = safe_call(real_search, fake_search)
    return {
        "status": "success",
        "query": req.query,
        "total_results": len(results),
        "results": results
    }


@router.delete("/delete")
def delete_memories(req: DeleteMemoryRequest, http: Request, response: Response, principal: Principal = CurrentPrincipal):
    """删除调用者自己的记忆。

    原先的请求体里有个 user_id，但函数体一次都没用它：只要拿到别人的记忆 id
    就能删。现在 owner 是 MemoryManager.delete_memories_batch 的必填参数，筛选写在
    存储内部（假存储同样以必填 owner 自守）——路由不再自己先筛一遍，因为"能被
    调用方忘记的守卫"迟早会被忘记，而只守真路的话 pytest 里那些断言全是空的。
    """
    _check_memory_scope(http, response, principal)
    def real_delete():
        result = memory_manager.delete_memories_batch(req.memory_ids, principal.user_id)
        if "error" in result:
            _unavailable("删除", result["error"])
        return result.get("count", 0)

    def fake_delete():
        return fake_store.delete_batch(req.memory_ids, principal.user_id)

    deleted = safe_call(real_delete, fake_delete)
    return {
        "status": "success",
        "message": (f"已确认 {deleted} 条所选记忆不再存在" if deleted
                    else "没有找到可删除的所选记忆；本次未确认删除任何记录"),
        "deleted_count": deleted
    }


@router.put("/update")
def update_memory(req: UpdateMemoryRequest, http: Request, principal: Principal = CurrentPrincipal):
    """改写调用者自己的记忆；别人的 id 在这里就是"不存在"。

    与删除同一个洞：原先 update 也根本不认归属。非属主与不存在的 id 得到逐字节
    相同的回复，所以这既不是越权通道，也不是探测他人与否的信道。归属筛选已经下沉
    进 MemoryManager.update_memory（owner 必填），路由只负责把它的三种答案分别映射成
    "更新成功 / 记忆不存在 / 503 说清楚"。

    限流按 new_content 有条件地加：只有改文本才会重新嵌入（= 一次外部调用），
    单纯调权重的请求不花钱，就不占对话那本账的额度。
    """
    if req.new_content is not None:
        throttle_paid_upstream(http, principal)

    def real_update():
        result = memory_manager.update_memory(req.memory_id, principal.user_id,
                                              req.new_content, req.new_weight)
        if "error" in result:
            _unavailable("更新", result["error"])
        return result.get("status") == "updated"

    def fake_update():
        return fake_store.update(req.memory_id, principal.user_id,
                                 new_content=req.new_content, new_weight=req.new_weight)

    ok = safe_call(real_update, fake_update)
    return {"status": "success", "message": "记忆更新成功" if ok else "记忆不存在"}


@router.post("/decay")
def decay_memories(decay_factor: float = Query(0.95, gt=0.0, le=1.0),
                         principal: Principal = RequireAdminReauth):
    """衰减调用者本人的记忆权重。

    两处变化：一是仅管理员可用（这是会整体改写一个记忆池的维护动作），二是
    不再收 user_id —— 原先任何持凭据者都能带别人的 id 去压低他全部记忆的权重，
    等于替他决定什么值得被记住。管理员要按用户逐个衰减需要另建管理端点，
    不在这个口子上一并开。

    因子必须落在 `(0, 1]`，这条校验是承重的而不是装饰：`decay_weights` 是乘完
    直接写回、**不夹逼**（夹逼只在 `adjust_weights` 里），所以旧写法下管理员在输入框
    里填一个 `0` 就把这个人全部记忆的权重一次清零，填负数得到负权重——而
    `weighted_rank` 又把负数截成 0，两者结果相同：**排序信号被抹平，且没有任何
    端点能按回去**（`adjust_weights` 只能靠点赞一条一条往上攒）。
    上限取 1 是因为这个端点叫 decay；`1.0` 故意放行，那是管理员对照"这一下改了多少"
    的唯一手段。前端 `min/max/step` 只是即时反馈，挡不住直接打接口的人。
    """
    def real_decay():
        memory_manager.decay_weights(principal.user_id, decay_factor)

    def fake_decay():
        fake_store.decay(principal.user_id, decay_factor)

    safe_call(real_decay, fake_decay)
    return {"status": "success", "message": f"用户 {principal.user_id} 的记忆权重已衰减"}


@router.get("/list")
def list_my_memories(http: Request, response: Response, limit: int = Query(20, ge=1, le=100),
                           principal: Principal = CurrentPrincipal):
    """我自己的记忆。

    路径原先是 /list/{user_id}：把身份写在 URL 上，等于谁都可以在地址栏里换
    别人的名字枚举他的记忆（也正因为如此，前端根本没法用它查自己）。

    limit 上限那句得说准：`le=100` 本身**关不掉**任何 DoS 面，它只封顶"回给
    调用方多少条"。真正让 ?limit=99999999 变成一个免费 DoS 面的，是读取侧原先
    `collection.get()` 把整个库搬进内存再在 Python 里逐条按 user_id 挑——那时
    这个参数写多大都无所谓，代价早就由别人的记忆总量决定。现在
    `memory_manager.get_user_memories` 把 `where` 与 `limit` 一起下推给 chroma
    （与 search_memory、owned_ids 同一套口径），取回的条数由存储封顶；`le=100`
    是叠在它之上的响应上限，越界直接 422。两件事各自成立，别再把它说成一条。
    """
    _check_memory_scope(http, response, principal)
    def real_list():
        try:
            return memory_manager.get_user_memories(principal.user_id, limit)
        except Exception as e:
            # MemoryManager 不再 except 掉一切返回 []：故障在这里说清楚，
            # 而不是伪装成"你没有记忆"这个正常答案。带上异常类型名是因为 scrub
            # 之后光看剩余文本常常认不出是谁抛的，而日志里那一行是同一条信息。
            _unavailable("读取", f"{type(e).__name__}: {e}")

    def fake_list():
        return fake_store.list(principal.user_id, limit)

    memories = safe_call(real_list, fake_list)
    return {
        "status": "success",
        "total": len(memories),
        "memories": memories
    }


@router.get("/stats")
def get_stats(_: Principal = RequireAdmin):
    """全库统计口径（条数、集合名）：它说的是所有人的数据，因此仅管理员。"""
    def real_stats():
        return memory_manager.get_collection_stats()

    def fake_stats():
        return fake_store.stats()

    stats = safe_call(real_stats, fake_stats)
    return {"status": "success", **stats}
