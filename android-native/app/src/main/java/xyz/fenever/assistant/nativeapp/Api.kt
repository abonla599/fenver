package xyz.fenever.assistant.nativeapp

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.FlowCollector
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.flow.flowOn
import kotlinx.coroutines.flow.onCompletion
import kotlinx.coroutines.withContext
import kotlinx.serialization.Serializable
import kotlinx.serialization.decodeFromString
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import okhttp3.MediaType.Companion.toMediaType
import xyz.fenever.assistant.core.ExportName
import xyz.fenever.assistant.nativeapp.export.TicketRedeemTransport
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.ConnectionPool
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean

class ApiException(val status: Int, message: String) : Exception(message)

/* 401 自愈（阶梯第三层）的豁免名单：这四条端点的 401 意思是"口令/答案不对"，不是
 * "会话过期"。拿续命凭据去换一段新会话再重打，等于猜错一次密码反而白得一个可用会话，
 * 而且重打那一枪把登录失败账记了两格。Web 侧 api.js 的 HEAL_EXEMPT_PATHS 是同一份
 * 名单，两边错开就会出现"手机上被拦、网页上没拦"这种没法解释的差别
 * （锁：backend/tests/test_v0340_web_device_vault.py 逐字比这两个集合）。 */
private val SELF_HEAL_EXEMPT = setOf("/v1/auth/login", "/v1/auth/register",
                                     "/v1/auth/reset", "/v1/auth/change-password")

@Serializable data class AuthResult(val token: String = "", val user_id: String = "",
                                    val username: String = "", val role: String = "user",
                                    // 登录/注册那一刻服务端同时发的续命凭据。
                                    // 存量账号重新登录之前，这个字段一直是空串（判据 8）。
                                    val device_secret: String = "")
@Serializable data class MeResult(val user_id: String = "", val username: String = "",
                                  val role: String = "user")
@Serializable data class SessionSummary(val session_id: String = "", val title: String = "新对话",
                                        val created_at: String = "", val model: String = "")
@Serializable data class SessionsList(val sessions: List<SessionSummary> = emptyList())
@Serializable internal data class SessionSearchReply(val sessions: List<SessionSummary>, val complete: Boolean)
@Serializable data class ChatMessageDto(val role: String, val content: String)
@Serializable data class AttachmentDto(val id: String = "", val name: String = "",
                                       val kind: String = "", val size: Long = 0)
@Serializable data class ReplyTarget(val message_ref: String = "", val role: String = "", val excerpt: String = "")
@Serializable internal data class FollowUpReply(val suggestions: List<String> = emptyList(), val source: String = "none")
@Serializable data class MessageReaction(val message_ref: String = "", val reaction: String? = null)
internal val MESSAGE_REACTIONS = listOf("❤️", "👍", "👎", "‼️", "😂", "✅")
internal class MessageScope(val owner: String, val server: String,
                            internal val renewal: RenewalScope?, private val historyPermit: HistoryPermit? = null) {
    fun consumeHistoryRevision(id: String): String = checkNotNull(historyPermit).take(this, id)
    val token: String get() = renewal?.token.orEmpty()
    fun identityCurrent() = owner.isNotBlank() && server.isNotBlank() && renewal != null &&
        renewal.identity.owner == owner &&
        renewal.identity.server == server && Prefs.requestIdentity() == renewal.identity
    fun current() = identityCurrent() && renewal != null && token.isNotEmpty() &&
        Prefs.renewalCurrent(renewal)
}
@Serializable data class StoredMessage(val role: String, val content: String,
                                       val message_id: String? = null,
                                       val model: String? = null,
                                       val attachments: List<AttachmentDto>? = null,
                                       // 过程留痕：步的形状异构（按 kind 分四种），
                                       // 原样收进 JsonObject 最省也最不丢字段；界面层再翻译成
                                       // UI 模型。json 开了 ignoreUnknownKeys（见 Api.json），
                                       // 服务端将来给步加键，老包也只是看不懂而不是解崩。
                                       val trace: List<JsonObject>? = null,
                                       val message_ref: String? = null, val reaction: String? = null,
                                       val reply_to: ReplyTarget? = null,
                                       val task_result_id: String? = null,
                                       val reply_user_ref: String? = null,
                                       val automation_id: String? = null,
                                       val automation_event_id: String? = null,
                                       val created_at: String? = null,
                                       val source_provider_id: JsonElement? = null,
                                       val upload_ids: JsonElement? = null,
                                       val memory_ids: JsonElement? = null,
                                       val readonly_display: JsonElement? = null)
@Serializable data class SessionDetail(val session_id: String = "", val title: String = "新对话",
                                       val created_at: String = "", val model: String = "",
                                       val messages: List<StoredMessage> = emptyList()) {
    @kotlinx.serialization.Transient internal var legacyWire: JsonArray? = null
    @kotlinx.serialization.Transient internal var idleFields = IdleFields.UNVERIFIED
    @kotlinx.serialization.Transient internal var historyRevision: String? = null
    @kotlinx.serialization.Transient internal var retrySession: String? = null
    @kotlinx.serialization.Transient internal var replacementSession: String? = null
    @kotlinx.serialization.Transient internal var editSession: String? = null
    @kotlinx.serialization.Transient internal var currentChatSession: String? = null
}
/* 模型卡字段。思考参数带默认值；旧服务端 /v1/models 可能不含这些键，缺省必须解得开、且不能
 * 替服务端说话：默认态只能是「不支持思考 + 改不动」。这与 Done.usage 同一容错纪律
 * （锁：backend/tests/test_v0391_native_cockpit.py 逐格钉 `= 默认值`）。
 * priced/multiplier 是目录中的字段，用于模型行
 * （选模型时真正比的两个数：能带多少历史、花多少）。
 *
 * `multiplier` 必须是**可空** `String? = null`。服务端那一格出自
 * `credits.multiplier_label`，它对 `per_call` 定价**返回 None**（`credits.py` 里明写
 * "per_call → None（不显示倍率）"），而下面的 `json` 只开了 `ignoreUnknownKeys`、
 * **没有**开 `coerceInputValues` ⇒ 显式 `null` 撞非空 `String` 会抛 JsonDecodingException
 * ⇒ 整份 `/v1/models` 解不开 ⇒ 手机端「没有可用的模型」，选模型与预算全废。
 * per_call 定价会返回 null；同一空值兼容规则也适用于：`ModelsResult.default`、
 * `StoredMessage.message_id/model`、`Done.usage`——它们正是为这条规则才写成可空。
 * 不在这里开 `coerceInputValues`：那会一次性改掉全站所有 DTO 的"null 当缺省值"语义，
 * 此处只定义字段形状。 */
@Serializable data class ModelInfo(val id: String = "", val name: String = "",
                                   val model: String = "", val supports_vision: Boolean = false,
                                   val usable: Boolean = true, val default: Boolean = false,
                                   val shared: Boolean = true, val reason: String = "",
                                   val max_context_k: Int = 0,
                                   val supports_thinking: Boolean = false,
                                   val thinking_levels: List<String> = emptyList(),
                                   val thinking_default: String = "",
                                   val thinking_status: String = "unsupported",
                                   val can_edit: Boolean = false,
                                   val priced: Boolean = false,
                                   val multiplier: String? = null)
@Serializable data class ModelsResult(val models: List<ModelInfo> = emptyList(),
                                      val default: String? = null)
@Serializable data class UploadInfo(val id: String = "", val name: String = "",
                                    val kind: String = "", val mime: String = "",
                                    val size: Long = 0)
@Serializable data class ChatReply(val reply: String = "", val message_id: String = "")
/* done 帧的可选 usage（本轮计费口径的结算值，
   backend/app/core/stream_events.py 的 done_frame(usage=…) 是发端）。
   字段与服务端 streaming.billed 的键一一对应；老服务端不发 usage 键——
   ChatEvent.Done.usage 就是 null，收尾链路一律不依赖它。
   注意单位：这些是 **token 原值**，与预算的 K 之间换算只许出现在显式的
   ×1000 / ÷1000 处（见 outbound 与 ChatUi 的环）。 */
@Serializable data class Usage(val prompt_tokens: Int = 0, val completion_tokens: Int = 0,
                               val total_tokens: Int = 0, val reasoning_tokens: Int = 0,
                               val cached_tokens: Int = 0)
@Serializable data class ExportTicket(val path: String = "")
/* 意见反馈提交回执：服务端给回那条反馈的独立编号 + 落库时间（见 core 的
   user_feedback_storage.submit）。编号是 FB-xxxxxx 形，用户自己留存、管理员按它定位。 */
@Serializable data class UserFeedbackResult(val id: String = "", val created_at: String = "")

/* 日程：与服务端 app/main.py 的 /v1/schedule 两面同形。
   GET 回 {day, items, days}，PUT 回 {day, items, count}——PUT 的响应里**没有** days，
   所以"哪些天有安排"这一份要客户端自己补（见 ui/ScheduleUi.kt 的保存分支）。
   id 只在 GET 那份里有意义（整天 PUT 会重新发号），客户端不拿它做任何判断。 */
@Serializable data class ScheduleItemDto(val id: String = "", val text: String = "",
                                         val at: String = "", val done: Boolean = false)
@Serializable data class ScheduleDayResult(val day: String = "",
                                           val items: List<ScheduleItemDto> = emptyList(),
                                           val days: List<String> = emptyList())
@Serializable data class ScheduleSaveResult(val day: String = "",
                                            val items: List<ScheduleItemDto> = emptyList(),
                                            val count: Int = 0)

/* /v1/chat/stream 的帧集合（，唯一真源是 backend/app/core/stream_events.py，
   与网页 api.js 那份内核逐条对齐）。完整八类帧，按出现序：
     start(message_id,model) → thinking(text)* → tool_call(id,name,label,arguments|arguments_text)
     → tool_result(id,name,ok,summary,elapsed_ms,truncated) → search(id,query,results[,source])
     → content(text)* → done(full_text,message_id,model[,trace]) / error(message)。
   旧的 start/content/done/error 字段一个都不动（两个客户端都按 data.type 分发，
   改了名字会先打断线上）；thinking/tool_call/tool_result/search 是 新增；
   cancelled/cannot_resume 是被服务端显式发出的停止/续播帧，
   以及"看不懂的帧不再静默丢"这一型（ChatEvent.Unknown）。

   trace 步（done.trace 与会话历史里存的是同一套形状）按 kind 区分：
   thinking{text} / tool{id,name,label,ok,summary,elapsed_ms,truncated} /
   search{id,query,results[{title,url,snippet}][,source]} / omitted{count}。

   终帧纪律：cancelled 与 cannot_resume **都不是终止帧**——它们是 done 之前的一帧，
   必须等随后那条 type:"done" 收尾。停/续不上的信息全进 done 的新字段
   （status/stopped_reason/resumable），旧骨架 full_text/message_id/model 不变。 */
/* 一条搜索命中：title/url/snippet 全是第三方可控文本，界面只当字面量渲染；
   url 服务端已把非 http(s) 抹成空串，客户端仍要自校验之后才允许挂点击。 */
data class SearchHit(val title: String, val url: String, val snippet: String)

sealed class ChatEvent {
    data class Start(val runId: String, val messageId: String, val model: String,
                     val userMessageRef: String? = null) : ChatEvent()
    data class Content(val text: String) : ChatEvent()
    // 过程帧：思考文本（服务端已按 120 字/0.4 秒攒片）、工具一头一尾、搜索命中。
    data class Thinking(val text: String) : ChatEvent()
    // 参数合法 JSON 时进 arguments（逐键字符串），否则退化成 arguments_text 整段。
    data class ToolCall(val id: String, val name: String, val label: String,
                        val arguments: Map<String, String>,
                        val argumentsText: String?) : ChatEvent()
    data class ToolResult(val id: String, val name: String, val ok: Boolean,
                          val summary: String, val elapsedMs: Int,
                          val truncated: Boolean) : ChatEvent()
    data class Search(val id: String, val query: String,
                      val results: List<SearchHit>,
                      val source: String = "") : ChatEvent()
    // 审批层：服务端发来的确认请求。客户端据此显示确认卡片，用户允许/拒绝后
    // POST /v1/approval/confirm。票据一次性消费，超时作废。
    data class ApprovalRequest(val ticketId: String, val toolName: String,
                               val planSummary: String,
                               val expiresAt: Double) : ChatEvent()
    // 停止或宽限到点：半句已产出，随后紧跟一条 done 收尾，这里不单独终结。
    data class Cancelled(val fullText: String, val messageId: String, val message: String) : ChatEvent()
    // 这条连接追不上服务端缓冲（这一轮续不上了）：同样等随后的 done 收尾，不单独终结。
    data class CannotResume(val message: String) : ChatEvent()
    // trace：服务端裁过的权威步序（含 omitted），老服务端不发这字段就是空表。
    // usage：本轮计费口径的结算值；老服务端不发就是 null，
    // 收尾与落账都不许依赖它（context_meter 的校准读它只为画环）。
    data class Done(val fullText: String, val messageId: String, val model: String,
                    val status: String, val stoppedReason: String, val resumable: Boolean,
                    val trace: List<JsonObject> = emptyList(),
                    val usage: Usage? = null) : ChatEvent()
    data class Failed(val message: String) : ChatEvent()
    // 认不出的帧类型：不静默丢——上报一次，同时不打断正常收尾（网页 onUnknown 同语义）。
    data class Unknown(val type: String) : ChatEvent()
}

/* 断线不重跑整轮的可续播参数，与网页 api.js 逐字/逐值对齐：
   - STREAM_RESUME_STATUS 是断线重连那一句人话，全场只有一份，界面直接落状态条。
   - STREAM_RESUME_MAX_ATTEMPTS=5、BACKOFF_BASE_MS=500 是重连的次数上限与退避起始，
     与网页一致。**上限不是省钱旋钮**：宽限期长短与花销由服务端的轮次边界钱闸决定，
     和这里试几次无关；上限存在的意义只是"别无限期敲一条已经续不上的门"，到点转取历史。
   所以安卓这一侧刻意不加"为了少花钱提前放弃重连"的逻辑。 */
const val STREAM_RESUME_STATUS = "连接断了，正在接着上次的进度取回…"
const val STREAM_RESUME_MAX_ATTEMPTS = 5
private const val BACKOFF_BASE_MS = 500L

/* 续不上（410 / cannot_resume / 试到上限）的统一信号：去会话历史取回，绝不重发生成。
   对应网页 runResilientStream 抛的那个 err.needHistory=true、retryable=false。 */
class StreamNeedHistoryException(message: String) : Exception(message)

/* 后端接口的原生封装。契约面与 backend/app/web/static/api.js 逐条对齐：
 * - 凭据只走 Authorization: Bearer（authz._header_credential 认可的头）。
 * - 所有路径相对 Prefs.baseUrl，服务换域名只改一处。
 */
object Api {
    private val json = Json { ignoreUnknownKeys = true }
    private val JSON_MT = "application/json".toMediaType()

    private val client = OkHttpClient.Builder()
        .stagingBoundary()
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(5, TimeUnit.MINUTES)   // 流式回答与工具循环都从这条线路上走
        .writeTimeout(2, TimeUnit.MINUTES)
        .build()

    /* 冷启动「等半天才出模型」的那条线：上面 5 分钟读超时是为流式设的，
     * 但元数据 GET（模型清单/会话列表/身份/健康戳）都是几 KB 的 JSON——弱网或链路
     * 被网关劫持时它们照样挂满五分钟，把"打开软件后一直不能用"钉死在这里。
     * GET 单列一条快线：连接 10 秒、读 15 秒封顶；POST/PUT/DELETE、上传与票据字节
     * 照旧走大超时那条——付费的生成长答不许被 15 秒掐断。 */
    private val metaClient = OkHttpClient.Builder()
        .stagingBoundary()
        .connectTimeout(10, TimeUnit.SECONDS)
        .readTimeout(15, TimeUnit.SECONDS)
        .followRedirects(false).followSslRedirects(false).retryOnConnectionFailure(false)
        .build()

    // Only the already-existing second read attempt uses a fresh idle-free pool.
    private val freshMetaClient = metaClient.newBuilder().connectionPool(ConnectionPool(0, 1, TimeUnit.SECONDS)).build()
    private val canonicalMetadataRead = ScopedMetadataRead(metaClient)
    private val personalUsageTransport = TaskWriteTransport(metaClient)

    private fun failDetail(body: String, status: Int): String =
        runCatching {
            json.parseToJsonElement(body).jsonObject["detail"]?.jsonPrimitive?.contentOrNull
        }.getOrNull() ?: "HTTP $status"

    private suspend fun call(path: String, method: String = "GET", body: String? = null,
                             tokenOverride: String? = null,
                             expectedIdentity: RenewalIdentity? = null,
                             revision: ((HistoryHeaders) -> Unit)? = null): String {
        // Capture before dispatch. A 401 may heal only the original request's
        // identity, never the account selected while the old response was in flight.
        if (expectedIdentity != null && Prefs.requestIdentity() != expectedIdentity)
            throw ApiException(409, "账号或服务器已变化，请刷新后重试。")
        // Explicit scoped credentials (including an empty bearer for login/reset)
        // must not resolve a remembered fallback account or require its token.
        val requestCapture = if (expectedIdentity != null && tokenOverride != null)
            RenewalScope(expectedIdentity, "") else Prefs.requestCapture()
        if (expectedIdentity != null && (requestCapture.identity != expectedIdentity ||
                (tokenOverride == null && requestCapture.token.isEmpty())))
            throw ApiException(409, "账号或服务器已变化，请刷新后重试。")
        val origin = requestCapture.identity.server
        val token = tokenOverride ?: requestCapture.token
        val initialScope = requestCapture.takeIf { tokenOverride == null && it.token.isNotEmpty() }
        fun current(captured: RenewalScope?) = if (captured != null)
            Prefs.renewalCurrent(captured) else Prefs.requestIdentity() == requestCapture.identity
        fun changed(): Nothing = throw ApiException(409, "账号或服务器已变化，请刷新后重试。")
        fun requireCurrent(captured: RenewalScope?) { if (!current(captured)) changed() }

        var dispatchedScope = initialScope
        val first = runCatching {
            withContext(Dispatchers.IO) {
                // A queued request may use a token rotated for this exact same
                // identity before its first dispatch. Never resolve a new owner.
                val captured = initialScope?.let { Prefs.latestRenewalScope(it.identity) ?: changed() }
                requireCurrent(captured)
                dispatchedScope = captured
                callOnce(path, method, body, origin, captured?.token ?: token, captured, ::current) { revision?.invoke(it) }
            }
        }
        val authScope = dispatchedScope
        val err = first.exceptionOrNull()
        if (err is CancellationException) throw err
        val latestAfterFirst = authScope?.let { Prefs.latestRenewalScope(it.identity) ?: changed() }
        if (authScope == null) requireCurrent(null)
        // Keep the existing single recovery of a confirmed HTTP 401; never
        // start recovery for an auth/login/override or an obsolete scope.
        if (err is ApiException && err.status == 401 && authScope != null
            && path !in SELF_HEAL_EXEMPT) {
            // A concurrent same-generation rotation may already have healed it.
            val outcome = if (latestAfterFirst != null && latestAfterFirst.token != authScope.token)
                ReauthOutcome.Recovered(latestAfterFirst)
            else withContext(Dispatchers.IO) { SessionRenew.reauthOnce(authScope) }
            val latestAfterHeal = Prefs.latestRenewalScope(authScope.identity) ?: changed()
            val fresh = if (latestAfterHeal.token != authScope.token) latestAfterHeal
                else (outcome as? ReauthOutcome.Recovered)?.scope
            if (fresh != null) {
                requireCurrent(fresh)
                val retry = runCatching {
                    withContext(Dispatchers.IO) {
                        callOnce(path, method, body, origin, fresh.token, fresh, ::current) { revision?.invoke(it) }
                    }
                }
                val retryError = retry.exceptionOrNull()
                if (retryError is CancellationException) throw retryError
                val latestAfterRetry = Prefs.latestRenewalScope(fresh.identity) ?: changed()
                // A delayed retry's 401 can no longer reject a rotated token.
                // Never replay it again; a same-generation success is still valid.
                if (retryError is ApiException && retryError.status == 401 &&
                    latestAfterRetry.token != fresh.token) changed()
                return retry.getOrThrow()
            }
            // Busy, cooldown, or uncertain network result is not a definitive
            // credential rejection. Never let it log out a healthy identity.
            if (outcome != ReauthOutcome.Terminal)
                throw ApiException(409, "登录状态暂未确认，请稍后刷新或重新登录。")
            requireCurrent(authScope)
        }
        val value = first.getOrThrow()
        // Only the request's own successful authenticated response can trigger
        // renewal. No renewal on account adoption/other-account logout.
        if (authScope != null && path !in SELF_HEAL_EXEMPT)
            withContext(Dispatchers.IO) { SessionRenew.renewIfDue(authScope) }
        // Renewal itself can rotate this token. Check identity generation rather
        // than the old token here so a successful same-scope rotation is not an error.
        if (authScope != null) {
            if (Prefs.latestRenewalScope(authScope.identity) == null) changed()
        } else requireCurrent(null)
        return value
    }

    private suspend fun callOnce(path: String, method: String, body: String?,
                                 origin: String, token: String, scope: RenewalScope?,
                                 current: (RenewalScope?) -> Boolean, revision: (HistoryHeaders) -> Unit): String =
        withContext(Dispatchers.IO) {
            if (!current(scope)) throw ApiException(409, "账号或服务器已变化，请刷新后重试。")
            val rb = Request.Builder().url(origin.trimEnd('/') + path).apply {
                if (ScopedMetadataRead.admits(path, body, method))
                    header("X-Fenver-Readonly-Display", "calculator-v1")
                if (token.isNotEmpty()) header("Authorization", "Bearer " + token)
            }
            if (method == "GET") rb.get() else {
                val payload = body?.toRequestBody(JSON_MT) ?: "".toRequestBody(null)
                val oneShot = object : okhttp3.RequestBody() {
                    override fun contentType() = payload.contentType()
                    override fun contentLength() = payload.contentLength()
                    override fun writeTo(sink: okio.BufferedSink) = payload.writeTo(sink)
                    override fun isOneShot() = true
                }
                rb.method(method, oneShot)
            }
            val req = rb.build()
            if (req.method == "GET") return@withContext getMeta(req, scope, current) { revision(it) }
            if (!current(scope)) throw ApiException(409, "账号或服务器已变化，请刷新后重试。")
            mutationClient.newCall(req).execute().use { res ->
                val text = res.body?.string() ?: ""
                if (!res.isSuccessful) throw ApiException(res.code, failDetail(text, res.code))
                if (scope != null) SessionRenew.noteExpiry(scope, res.header("X-Token-Expires-In"), res.code)
                text
            }
        }

    // Generic mutations keep the original confirmed-401 recovery, but never
    // automatically replay a potentially accepted write or follow a redirect.
    // Stream and upload clients are deliberately unchanged in this amendment.
    private val mutationClient = client.newBuilder()
        .followRedirects(false).followSslRedirects(false).retryOnConnectionFailure(false).build()

    // A renewal/reauth request has its own fixed-origin credential, and might
    // consume a single-use secret. No redirects or automatic HTTP/body replay.
    private val ladderClient = client.newBuilder()
        .followRedirects(false).followSslRedirects(false).retryOnConnectionFailure(false).build()

    internal fun ladderCall(scope: RenewalScope, path: String, body: String, credential: String?):
            Triple<Int, String, String?> {
        if (!Prefs.renewalCurrent(scope)) throw ApiException(409, "账号或服务器已变化。")
        val rb = Request.Builder().url(scope.identity.server.trimEnd('/') + path)
        if (!credential.isNullOrEmpty()) rb.header("Authorization", "Bearer " + credential)
        val payload = body.toRequestBody(JSON_MT)
        val oneShot = object : okhttp3.RequestBody() {
            override fun contentType() = payload.contentType()
            override fun contentLength() = payload.contentLength()
            override fun writeTo(sink: okio.BufferedSink) = payload.writeTo(sink)
            override fun isOneShot() = true
        }
        val req = rb.post(oneShot).build()
        if (!Prefs.renewalCurrent(scope)) throw ApiException(409, "账号或服务器已变化。")
        ladderClient.newCall(req).execute().use { res ->
            return Triple(res.code, res.body?.string() ?: "", res.header("X-Token-Expires-In"))
        }
    }

    /* Existing idempotent metadata GET network retry, fixed origin and token.
     * HTTP 401 is handled only by call(), not by this retry loop. */
    private fun getMeta(req: Request, scope: RenewalScope?,
                        current: (RenewalScope?) -> Boolean, revision: (HistoryHeaders) -> Unit): String {
        var last: java.io.IOException? = null
        for (attempt in 0 until 2) {
            if (!current(scope)) throw ApiException(409, "账号或服务器已变化，请刷新后重试。")
            try {
                (if (attempt == 0) metaClient.newCall(req) else freshMetaClient.newCall(req)).execute().use { res ->
                    val text = res.body?.string() ?: ""
                    if (!res.isSuccessful) throw ApiException(res.code, failDetail(text, res.code))
                    if (scope != null) SessionRenew.noteExpiry(scope, res.header("X-Token-Expires-In"), res.code)
                    revision(res.historyHeaders())
                    return text
                }
            } catch (e: java.io.IOException) {
                last = e
            }
        }
        throw last!!
    }

    private suspend inline fun <reified T> callJson(path: String, method: String = "GET",
                                                    body: String? = null): T =
        json.decodeFromString<T>(call(path, method, body))

    private fun obj(pairs: List<Pair<String, JsonElement?>>): String = buildJsonObject {
        pairs.forEach { (k, v) -> if (v != null) put(k, v) }
    }.toString()

    private fun s(v: String?): JsonElement? = v?.let { JsonPrimitive(it) }
    private fun arr(v: List<String>?): JsonElement? =
        v?.let { JsonArray(it.map { x -> JsonPrimitive(x) }) }

    // ---------- 身份 ----------
    suspend fun login(username: String, password: String): AuthResult =
        callJson("/v1/auth/login", "POST",
            obj(listOf("username" to s(username), "password" to s(password))))

    suspend fun register(username: String, password: String, answers: List<String>): AuthResult =
        callJson("/v1/auth/register", "POST",
            obj(listOf("username" to s(username), "password" to s(password),
                       "security_answers" to arr(answers))))

    suspend fun resetPassword(username: String, answers: List<String>, newPassword: String) {
        call("/v1/auth/reset", "POST",
            obj(listOf("username" to s(username), "answers" to arr(answers),
                       "new_password" to s(newPassword))))
    }

    internal suspend fun login(username: String, password: String, identity: RenewalIdentity): AuthResult =
        json.decodeFromString(call("/v1/auth/login", "POST",
            obj(listOf("username" to s(username), "password" to s(password))),
            tokenOverride = "", expectedIdentity = identity))

    internal suspend fun register(username: String, password: String, answers: List<String>,
                                  identity: RenewalIdentity): AuthResult =
        json.decodeFromString(call("/v1/auth/register", "POST",
            obj(listOf("username" to s(username), "password" to s(password), "security_answers" to arr(answers))),
            tokenOverride = "", expectedIdentity = identity))

    internal suspend fun resetPassword(username: String, answers: List<String>, newPassword: String,
                                       identity: RenewalIdentity) {
        call("/v1/auth/reset", "POST", obj(listOf("username" to s(username), "answers" to arr(answers),
            "new_password" to s(newPassword))), tokenOverride = "", expectedIdentity = identity)
    }

    suspend fun me(): MeResult = callJson("/v1/auth/me")
    internal suspend fun me(identity: RenewalIdentity): MeResult =
        json.decodeFromString(call("/v1/auth/me", expectedIdentity = identity))

    /** 撤销指定那一枚令牌（删掉清单里某个人时用它自己的令牌，不当场切换身份）。 */
    suspend fun logout(tokenOverride: String) {
        call("/v1/auth/logout", "POST", "{}", tokenOverride)
    }

    internal suspend fun logout(tokenOverride: String, expectedIdentity: RenewalIdentity) {
        call("/v1/auth/logout", "POST", "{}", tokenOverride, expectedIdentity)
    }

    // Dedicated unanswered-user retry only.
    internal val regeneration = RegenerationApi(client)
    // Dormant answered replacement, separate capability and one-use grant.
    internal val answerReplacement = AnswerReplacementApi(client)

    // ---------- 会话 ----------
    // Preserve public and scoped entry points; SessionApi owns only the wire shapes.
    private val sessionApi = SessionApi(json,
        call = { path, method, identity -> call(path, method, expectedIdentity = identity) },
        messageRequest = ::messageRequest,
    )

    suspend fun listSessions(): List<SessionSummary> = sessionApi.listSessions(null)
    internal suspend fun listSessions(identity: RenewalIdentity): List<SessionSummary> =
        sessionApi.listSessions(identity)
    internal suspend fun searchSessionContent(query: String, identity: RenewalIdentity): SessionSearchReply {
        val scope = messageScope(identity.owner, identity.server)
        if (scope.renewal?.identity != identity || !scope.current()) throw ApiException(409, "账户已变化")
        val result = sessionApi.searchSessionContent(query, scope)
        if (!scope.current()) throw ApiException(409, "账户已变化")
        return result
    }
    // Archived IDs are a separate private metadata catalogue. No renew/replay on a lost PUT receipt.
    internal suspend fun listSessionArchive(identity: RenewalIdentity,
                                            stillCurrent: () -> Boolean): Set<String> =
        SessionArchiveWire.ids(json, sessionArchiveExchange(identity, null, "GET", stillCurrent))

    internal suspend fun setSessionArchive(id: String, archived: Boolean, identity: RenewalIdentity,
                                           stillCurrent: () -> Boolean) {
        val response = sessionArchiveExchange(identity, SessionArchiveWire.body(id, archived), "PUT", stillCurrent)
        SessionArchiveWire.confirm(json, response, id, archived)
    }

    private suspend fun sessionArchiveExchange(identity: RenewalIdentity, body: String?, method: String,
                                               stillCurrent: () -> Boolean): TaskWriteTransport.Result {
        val scope = messageScope(identity.owner, identity.server)
        fun current() = scope.renewal?.identity == identity && scope.current() && stillCurrent()
        if (!current()) throw ApiException(409, "账户已变化")
        val response = try {
            withContext(Dispatchers.IO) {
                personalUsageTransport.exchangeExpectedOwner(SessionArchiveWire.path, body, scope.server, scope.token,
                    method, scope.owner, maxResponseBytes = 1024L * 1024L, current = ::current)
            }
        } catch (_: TaskWriteScopeChanged) {
            throw ApiException(409, "账户已变化")
        }
        if (!current()) throw ApiException(409, "账户已变化")
        if (response.code != 200) throw ApiException(response.code, "暂时无法核对归档")
        return response
    }

    internal suspend fun createSession(model: String?, identity: RenewalIdentity): SessionDetail =
        sessionApi.createSession(model, identity)
    internal suspend fun getSession(id: String, identity: RenewalIdentity): SessionDetail {
        var revision: HistoryHeaders? = null
        val text = call("/v1/sessions/" + enc(id), expectedIdentity = identity, revision = { revision = it })
        return json.decodeMessageMetadata(text, id).also {
            it.historyRevision = revision?.revision
            it.retrySession = revision?.retrySession
            it.replacementSession = revision?.replacementSession
            it.editSession = revision?.editSession
            it.currentChatSession = revision?.currentChatSession
        }
    }
    internal fun messageScope(owner: String, server: String): MessageScope {
        val capture = Prefs.requestCapture()
        return MessageScope(owner, server, capture.takeIf {
            it.identity.owner == owner && it.identity.server == server && it.token.isNotEmpty()
        })
    }

    private suspend fun messageRequest(path: String, body: String?, method: String,
                                       scope: MessageScope): String = messageExchange(path, body, method, scope, null)

    private suspend fun messageExchange(path: String, body: String?, method: String, scope: MessageScope,
                                        revision: ((HistoryHeaders) -> Unit)?): String {
        if (ScopedMetadataRead.admits(path, body, method)) {
            val metadata = try {
                withContext(Dispatchers.IO) {
                    canonicalMetadataRead.read(path, scope.server, scope.token, scope::current)
                }
            } catch (_: TaskWriteScopeChanged) {
                throw ApiException(409, "账号或服务器已变化，请刷新会话。")
            }
            if (!scope.current()) throw ApiException(409, "账号或服务器已变化，请刷新会话。")
            if (metadata.code !in 200..299) throw ApiException(metadata.code, failDetail(metadata.text, metadata.code))
            revision?.invoke(metadata.headers)
            return metadata.text
        }
        val response = try {
            withContext(Dispatchers.IO) {
                taskWriteTransport.exchangeMethod(path, body, scope.server, scope.token, method, scope::current)
            }
        } catch (_: TaskWriteScopeChanged) {
            throw ApiException(409, "账号或服务器已变化，请刷新会话。")
        }
        if (!scope.current()) throw ApiException(409, "账号或服务器已变化，请刷新会话。")
        if (response.code !in 200..299)
            throw ApiException(response.code, failDetail(response.text, response.code))
        return response.text
    }

    // Read-only owner-bound use of the existing personal ledger. No model call, no charge.
    internal suspend fun personalUsage(identity: RenewalIdentity, day: String?,
                                       stillCurrent: () -> Boolean): PersonalUsageSnapshot {
        val scope = messageScope(identity.owner, identity.server)
        if (scope.renewal?.identity != identity) throw ApiException(409, "账户已变化")
        fun current() = scope.current() && stillCurrent()
        if (day != null && !Regex("^\\d{4}-\\d{2}-\\d{2}$").matches(day))
            throw ApiException(400, "用量日期无效")
        val path = "/v1/me/usage" + (day?.let { "?day=" + enc(it) } ?: "")
        val response = try {
            withContext(Dispatchers.IO) {
                personalUsageTransport.exchangeExpectedOwner(path, null, scope.server, scope.token,
                    "GET", scope.owner, maxResponseBytes = 1024L * 1024L, current = ::current)
            }
        } catch (_: TaskWriteScopeChanged) {
            throw ApiException(409, "账户已变化")
        }
        if (!current()) throw ApiException(409, "账户已变化")
        if (response.code != 200 || !personalUsageReceiptMatches(scope.owner, response.usageOwner, response.cacheControl))
            throw ApiException(response.code.takeIf { it !in 200..299 } ?: 502, "暂时无法核对本人用量")
        return parsePersonalUsage(json, response.text, day)
    }

    // Dormant one-shot context wire API. No capture or automatic caller exists.
    internal val deviceContext = DeviceContextApi(json, ::deviceContextRequest)

    private var contextAuthority: DeviceContextConsent? = null

    @Synchronized internal fun deviceContextConsent(scope: MessageScope): DeviceContextConsent? {
        val identity = scope.renewal?.identity ?: return null
        if (!scope.current()) return null
        contextAuthority?.let { old ->
            if (old.scope.renewal?.identity == identity && old.scope.token == scope.token && old.scope.current())
                return old
            old.disable()
            if (!old.idle()) return null
        }
        val id = Prefs.deviceContextDeviceId(identity) ?: return null
        if (!scope.current()) return null
        return DeviceContextConsent(scope, id).also { contextAuthority = it }
    }

    private suspend fun deviceContextRequest(path: String, body: String?, method: String,
                                             scope: MessageScope, deviceId: String?, stillCurrent: () -> Boolean): PrivateDeviceResponse {
        val admitted = when (path) {
            "/v1/device/context/provider-binding" -> method == "POST" && body != null && deviceId == null
            "/v1/device/context" -> when (method) {
                "GET" -> body == null && deviceId == null
                "POST" -> body != null && deviceId == null
                "DELETE" -> body == null && deviceId != null
                else -> false
            }
            else -> false
        }
        if (!admitted) throw ApiException(400, "设备上下文请求无效")
        fun current() = scope.current() && stillCurrent()
        val response = try {
            withContext(Dispatchers.IO) {
                taskWriteTransport.exchangeExpectedOwner(path, body, scope.server, scope.token, method, scope.owner, deviceId,
                    maxResponseBytes = 4096L, current = ::current)
            }
        } catch (_: TaskWriteScopeChanged) {
            throw ApiException(409, "设备上下文操作已失效")
        }
        if (!current()) throw ApiException(409, "设备上下文操作已失效")
        if (response.code !in 200..299) throw ApiException(response.code, "设备上下文请求失败")
        return PrivateDeviceResponse(response.text, response.cacheControl)
    }

    // Separate synchronous ephemeral chat adapter; never the normal chat or stream path.
    internal val privateDeviceQuestions = PrivateDeviceQuestionApi(json, ::privateDeviceQuestionRequest)

    private suspend fun privateDeviceQuestionRequest(body: String, scope: MessageScope,
                                                      stillCurrent: () -> Boolean): PrivateDeviceResponse {
        fun current() = scope.current() && stillCurrent()
        val response = try {
            withContext(Dispatchers.IO) {
                taskWriteTransport.exchangeExpectedOwner("/v1/chat", body, scope.server, scope.token, "POST", scope.owner,
                    maxResponseBytes = 256L * 1024L, current = ::current)
            }
        } catch (_: TaskWriteScopeChanged) {
            throw ApiException(409, "本次私密问题已失效")
        }
        if (!current()) throw ApiException(409, "本次私密问题已失效")
        if (response.code !in 200..299) throw ApiException(response.code,
            if (response.code == 404) "分享已失效，请重新分享" else "私密问题请求失败")
        return PrivateDeviceResponse(response.text, response.cacheControl)
    }

    internal suspend fun getMessageMetadata(id: String, scope: MessageScope): SessionDetail {
        var revision: HistoryHeaders? = null
        val text = messageExchange("/v1/sessions/" + enc(id), null, "GET", scope) { revision = it }
        return json.decodeMessageMetadata(text, id).also {
            it.historyRevision = revision?.revision
            it.retrySession = revision?.retrySession
            it.replacementSession = revision?.replacementSession
            it.editSession = revision?.editSession
            it.currentChatSession = revision?.currentChatSession
        }
    }

    internal suspend fun followUpSuggestions(sessionId: String, messageRef: String,
                                             localHour: Int, scope: MessageScope): FollowUpReply =
        sessionApi.followUpSuggestions(sessionId, messageRef, localHour, scope)

    internal suspend fun reactToMessage(id: String, ref: String, emoji: String?,
                                        scope: MessageScope): MessageReaction =
        sessionApi.reactToMessage(id, ref, emoji, scope)

    internal suspend fun deleteSession(id: String, scope: MessageScope) {
        sessionApi.deleteSession(id, scope)
    }
    internal suspend fun replaceMessages(id: String, messages: List<StoredMessage>, scope: MessageScope) {
        sessionApi.replaceMessages(id, messages, scope)
    }

    /* 导出：票据签发和会话读仍经原有身份绑定的通道；兑换字节另有固定来源门禁。 */
    internal suspend fun exportTicket(id: String, identity: RenewalIdentity): ExportTicket =
        sessionApi.exportTicket(id, identity)

    internal suspend fun getSessionForExport(id: String, identity: RenewalIdentity): SessionDetail =
        sessionApi.getSessionForExport(id, identity)

    /**
     * 匿名兑换票据字节流（的 DownloadManager 替代路）。
     *
     * 不带 Authorization：与网页 location.href 同一身份——链接本身就是凭据。
     * 顺手带过期 token 反而会被鉴权门误伤，网页侧从来不带，这里逐字对齐。
     * 形状门在发网之前再过一遍：这是服务端 path 字段唯一可能流向网络的第二处，
     * 门禁不收窄成一处有例外。
     */
    private val ticketRedeemTransport = TicketRedeemTransport(client)

    internal suspend fun fetchTicketBytes(path: String, identity: RenewalIdentity): ByteArray =
        withContext(Dispatchers.IO) {
            fun current() = Prefs.requestIdentity() == identity && identity.owner.isNotBlank()
            if (!ExportName.isTicketPath(path)) throw IllegalStateException("服务端给的票据形状不对")
            ticketRedeemTransport.fetch(identity.server, path, ::current).use { res ->
                if (!current()) throw ApiException(409, "导出所属账号或服务器已变化，请刷新后重试。")
                if (!res.isSuccessful) {
                    val text = res.body?.string().orEmpty()
                    if (!current()) throw ApiException(409, "导出所属账号或服务器已变化，请刷新后重试。")
                    throw ApiException(res.code, failDetail(text, res.code))
                }
                val bytes = res.body?.bytes() ?: ByteArray(0)
                if (!current()) throw ApiException(409, "导出所属账号或服务器已变化，请刷新后重试。")
                bytes
            }
        }

    private fun enc(v: String) = java.net.URLEncoder.encode(v, "UTF-8")

    // ---------- 模型清单 ----------
    suspend fun models(): ModelsResult = callJson("/v1/models")

    // ---------- 个人模型服务 ----------
    /* 消费端只读共享目录，个人配置与个人默认均通过 /v1/me/providers。 */
    suspend fun myProviders(): JsonObject =
        json.parseToJsonElement(call("/v1/me/providers")).jsonObject
    suspend fun addMyProvider(rec: JsonObject) { call("/v1/me/providers", "POST", rec.toString()) }
    suspend fun updateMyProvider(id: String, rec: JsonObject) {
        call("/v1/me/providers/" + enc(id), "PUT", rec.toString())
    }
    suspend fun deleteMyProvider(id: String) { call("/v1/me/providers/" + enc(id), "DELETE") }
    suspend fun setMyDefaultProvider(id: String) {
        call("/v1/me/providers/default", "POST",
            obj(listOf("provider_id" to s(id))))
    }
    suspend fun testMyProvider(id: String): JsonObject =
        json.parseToJsonElement(call("/v1/me/providers/" + enc(id) + "/test", "POST")).jsonObject

    /** /health 免鉴权；build 字段 = 服务端构建戳（构建时由 git tag 烘进包里）。
     *  原生「关于 → 版本」不再显示它：手机上的那一行只报能装的那一版，
     *  而 build 的形状就是 vX.Y.Z，摆在一起会被读成第二个可安装版本。
     *  字段本身与这条端点都没动（换包验收、tools\pre_tag_gate.py、网页侧「关于」都读它）。 */
    suspend fun health(): JsonObject =
        json.parseToJsonElement(call("/health")).jsonObject
    // 这里不再有 latestRelease()——检查更新改走自建服务端的
    // GET /v1/update/info（唯一下载入口，见 update/Updater.kt）；客户端直连
    // api.github.com 是 那类「GitHub 漂了自家不漂」事故的入口，封死。
    suspend fun testMyProviderDraft(rec: JsonObject): JsonObject =
        json.parseToJsonElement(call("/v1/me/providers/test", "POST", rec.toString())).jsonObject

    internal suspend fun models(identity: RenewalIdentity): ModelsResult =
        json.decodeFromString(call("/v1/models", expectedIdentity = identity))
    internal suspend fun myProviders(identity: RenewalIdentity): JsonObject =
        json.parseToJsonElement(call("/v1/me/providers", expectedIdentity = identity)).jsonObject
    internal suspend fun setMyDefaultProvider(id: String, scope: MessageScope) {
        messageRequest("/v1/me/providers/default", obj(listOf("provider_id" to s(id))), "POST", scope)
    }
    internal suspend fun addMyProvider(rec: JsonObject, scope: MessageScope) {
        messageRequest("/v1/me/providers", rec.toString(), "POST", scope)
    }
    internal suspend fun updateMyProvider(id: String, rec: JsonObject, scope: MessageScope) {
        messageRequest("/v1/me/providers/" + enc(id), rec.toString(), "PUT", scope)
    }
    internal suspend fun deleteMyProvider(id: String, scope: MessageScope) {
        messageRequest("/v1/me/providers/" + enc(id), null, "DELETE", scope)
    }
    internal suspend fun testMyProvider(id: String, scope: MessageScope): JsonObject =
        json.parseToJsonElement(messageRequest("/v1/me/providers/" + enc(id) + "/test", null, "POST", scope)).jsonObject
    internal suspend fun testMyProviderDraft(rec: JsonObject, scope: MessageScope): JsonObject =
        json.parseToJsonElement(messageRequest("/v1/me/providers/test", rec.toString(), "POST", scope)).jsonObject

    // ---------- 附件 ----------
    private val attachmentTransport = AttachmentTransport(client)

    private suspend fun attachmentRequest(path: String, body: okhttp3.RequestBody?, scope: MessageScope,
                                         selectionCurrent: (() -> Boolean)? = null): ByteArray {
        if (!scope.current() || selectionCurrent?.invoke() == false) throw ApiException(409, "账号或服务器已变化，请重新选择附件。")
        val response = try {
            withContext(Dispatchers.IO) {
                if (selectionCurrent == null)
                    attachmentTransport.exchange(path, body, scope.server, scope.token, scope::current)
                else attachmentTransport.exchange(path, body, scope.server, scope.token) {
                    scope.current() && selectionCurrent()
                }
            }
        } catch (_: AttachmentScopeChanged) {
            throw ApiException(409, "账号或服务器已变化，请重新选择附件。")
        }
        if (!scope.current() || selectionCurrent?.invoke() == false) throw ApiException(409, "账号或服务器已变化，请重新选择附件。")
        if (response.code !in 200..299)
            throw ApiException(response.code, failDetail(response.bytes.decodeToString(), response.code))
        return response.bytes
    }

    suspend fun upload(bytes: ByteArray, filename: String, mime: String): UploadInfo =
        upload(bytes, filename, mime, messageScope(Prefs.currentEntry()?.userId.orEmpty(), Prefs.baseUrl))

    internal suspend fun upload(bytes: ByteArray, filename: String, mime: String, scope: MessageScope,
                                selectionCurrent: (() -> Boolean)? = null): UploadInfo {
        val part = MultipartBody.Part.createFormData("file", filename,
            bytes.toRequestBody(mime.ifBlank { "application/octet-stream" }.toMediaType()))
        val body = MultipartBody.Builder().setType(MultipartBody.FORM).addPart(part).build()
        return json.decodeFromString(attachmentRequest("/v1/uploads", body, scope, selectionCurrent).decodeToString())
    }

    suspend fun uploadBytes(id: String): ByteArray =
        uploadBytes(id, messageScope(Prefs.currentEntry()?.userId.orEmpty(), Prefs.baseUrl))

    internal suspend fun uploadBytes(id: String, scope: MessageScope): ByteArray =
        attachmentRequest("/v1/uploads/" + enc(id) + "/file", null, scope)

    // ---------- 对话 ----------
    /* token 估算与截断逐行照抄 app.js 的 estimateTokens/truncateWithin：
     * CJK 一字一 token，其余四个字符一 token；每条 +4 包装开销；
     * 最后一条永远带上，往前塞不下就整条收手——不回头丢中间。 */
    fun estimateTokens(text: String): Int {
        var cjk = 0
        for (ch in text) {
            val c = ch.code
            if ((c in 0x2E80..0x9FFF) || (c in 0xF900..0xFAFF) || (c in 0xFF01..0xFF60)) cjk++
        }
        return cjk + kotlin.math.ceil((text.length - cjk) / 4.0).toInt()
    }

    fun truncateWithin(list: List<ChatMessageDto>, budgetTokens: Int): List<ChatMessageDto> {
        val out = ArrayDeque<ChatMessageDto>()
        var used = 0
        for (i in list.lastIndex downTo 0) {
            val cost = estimateTokens(list[i].content) + 4
            if (out.isNotEmpty() && used + cost > budgetTokens) break
            out.addFirst(list[i])
            used += cost
        }
        return out.toList()
    }

    /** 组装出站消息：本机历史（去掉空/瞬时条）按预算截断，角色设定置顶为 system。
     *  budgetK 是调用方读到的 per-provider 预算（K token）；读数时对模型上限再取一次
     *  min（与网页 outbound() 同一条防线）。K 在这里才第一次 ×1000 换成 token 原值。 */
    fun outbound(history: List<ChatMessageDto>, persona: String, budgetK: Int,
                 modelCapK: Int): List<ChatMessageDto> {
        val reserve = if (persona.isNotEmpty()) estimateTokens(persona) + 4 else 0
        val effK = minOf(budgetK, modelCapK)
        val msgs = truncateWithin(history.filter { it.content.isNotEmpty() },
            maxOf(500, effK * 1000 - reserve))
        return if (persona.isNotEmpty()) listOf(ChatMessageDto("system", persona)) + msgs else msgs
    }

    /* ---------------- 纯函数（，与网页 app.js 同一公式） ----------------
     * 单位口径钉死：下面三个函数的入参与返回一律是 **token 原值**（estimateTokens
     * 的量纲）；K 只出现在调用方的显示与预算读数处，换算必须显式 ×1000 / 除 1000。
     * 函数名沿用网页的 calibrateUsedK——名里的 K 是历史包袱，语义是 token，别被名字带偏。 */

    /** 校准：客户端估算与上一轮服务端真实 prompt_tokens 的比值夹在 [1,4] 内乘回读数。
     *  没有上一轮锚点（首条消息、或服务端没回 usage）时不校准，原样返回。 */
    fun calibrateUsedK(clientTokens: Int, lastPromptTokens: Int, lastClientTokens: Int): Int {
        val c = maxOf(0, clientTokens)
        val lp = maxOf(0, lastPromptTokens)
        val lc = maxOf(0, lastClientTokens)
        if (lp <= 0 || lc <= 0) return c
        val ratio = (lp.toDouble() / lc).coerceIn(1.0, 4.0)
        return Math.round(c * ratio).toInt()
    }

    /** 轻量整理：整段历史按 token 预算从最近一条往回收（truncateWithin 的规则），
     *  返回保留清单——丢了多少条由调用方按「条数差」算（重建过对象，按引用比会全数错）。
     *  下限取 0 不取 500：这是"整理"不是"发送"，小预算也得真吐出差额；
     *  最后一条仍由 truncateWithin 的"必带"规则兜住，与 outbound 同一口径。 */
    fun dropOldestToBudget(list: List<ChatMessageDto>, budgetTokens: Int): List<ChatMessageDto> =
        truncateWithin(list, maxOf(0, budgetTokens))

    /** 分段：已知段（角色设定/历史/输入）之外的一切——系统提示、检索注入、校准差额——
     *  收进 residual 返回，客户端不猜服务端注入了什么。 */
    fun contextSegments(usedTokens: Int, personaTokens: Int,
                        historyTokens: Int, inputTokens: Int): Int =
        maxOf(0, usedTokens - maxOf(0, personaTokens) -
            maxOf(0, historyTokens) - maxOf(0, inputTokens))

    /* payload 形状与网页一致：{model, provider, messages, attachments, session_id}。
       providerId 传 null 时整个键省略（服务端用它自己的默认）。 */
    fun chatPayload(providerId: String?, model: String?, messages: List<ChatMessageDto>,
                    attachments: List<String>, sessionId: String?,
                    thinkingLevel: String? = null, replyTo: String? = null): String {
        val msgs = JsonArray(messages.map { m ->
            buildJsonObject {
                put("role", JsonPrimitive(m.role))
                put("content", JsonPrimitive(m.content))
            }
        })
        return obj(listOf(
            "model" to s(model),
            "provider" to s(providerId),
            "messages" to msgs,
            "attachments" to arr(attachments),
            "session_id" to s(sessionId),
            // 整格省略而不是发空值：obj() 跳过 null 键，服务端把"没带这一格"与"带了一格
            // 但值是空的"当两件事。调用方负责把"没什么要发的"传成 null（见 ChatUi 那唯一
            // 的发送点），这一格不许在这里有缺省值。
            "thinking_level" to thinkingLevel?.let { s(it) },
            "reply_to" to s(replyTo),
        ))
    }

    suspend fun chat(payload: String): ChatReply = callJson("/v1/chat", "POST", payload)

    internal suspend fun scopedModelFeedback(sessionId: String, messageRef: String, messageId: String,
                                              rating: Int, scope: MessageScope): ModelFeedbackReceipt =
        ScopedModelFeedbackApi { path, body -> messageRequest(path, body, "POST", scope) }
            .submit(sessionId, messageRef, messageId, rating)

    /* 意见反馈 → 反馈处理。图片先经 /v1/uploads 传上去拿到 upload id，
       再把 id 随 text/email 一起提交；服务端在 submit 时把图复制进反馈目录，
       与用户后来删不删自己那份附件无关。空白邮箱不发出去（obj 会跳过 null）。 */
    internal suspend fun submitUserFeedback(text: String, email: String, imageIds: List<String>,
                                             scope: MessageScope, selectionCurrent: () -> Boolean): UserFeedbackResult {
        val body = obj(listOf("text" to s(text),
            "email" to email.trim().takeIf { it.isNotEmpty() }?.let { s(it) },
            "images" to arr(imageIds.ifEmpty { null })))
        fun current() = scope.current() && selectionCurrent()
        val response = try { withContext(Dispatchers.IO) {
            taskWriteTransport.exchange("/v1/user-feedback", body, scope.server, scope.token, ::current)
        } } catch (_: TaskWriteScopeChanged) {
            throw ApiException(409, "账号或页面已变化，请重新提交反馈。")
        }
        if (!current()) throw ApiException(409, "账号或页面已变化，请重新提交反馈。")
        if (response.code !in 200..299) throw ApiException(response.code, failDetail(response.text, response.code))
        return json.decodeFromString(response.text)
    }

    /* "停止"终于是一个动作，不再只是关页面/断连的副作用：带 run_id 打服务端取消，
       翻标志、尽力当场关上游、下一个付费轮不发生（见 core/stream_runs.py + main.py 的 cancel 端点）。
       归属判定在服务端：不是你的/不存在的 run_id 都是同一句 404，cancel 不是探测信道。
       与网页 api.js 的 cancelStreamRun 同一条路径。 */
    suspend fun cancelStreamRun(runId: String) {
        call("/v1/chat/stream/" + enc(runId) + "/cancel", "POST")
    }

    internal suspend fun cancelStreamRun(runId: String, scope: MessageScope) {
        messageRequest("/v1/chat/stream/" + enc(runId) + "/cancel", null, "POST", scope)
    }

    /* 审批层：一次性票据确认。与网页 api.js 的 confirmApproval / getApprovalStatus
     * 同一条路径。decision 只接受 "allow" / "reject"；票据超时或已消费时服务端返回 404。 */
    suspend fun confirmApproval(ticketId: String, decision: String): String {
        val body = buildJsonObject {
            put("ticket_id", JsonPrimitive(ticketId))
            put("decision", JsonPrimitive(decision))
        }.toString()
        return call("/v1/approval/confirm", "POST", body)
    }

    internal suspend fun confirmApproval(ticketId: String, decision: String,
                                         scope: MessageScope): String {
        val body = buildJsonObject {
            put("ticket_id", JsonPrimitive(ticketId))
            put("decision", JsonPrimitive(decision))
        }.toString()
        return messageRequest("/v1/approval/confirm", body, "POST", scope)
    }

    suspend fun getApprovalStatus(ticketId: String): String {
        return call("/v1/approval/" + enc(ticketId))
    }

    internal suspend fun getApprovalStatus(ticketId: String, scope: MessageScope): String =
        messageRequest("/v1/approval/" + enc(ticketId), null, "GET", scope)

    // Both screens bind the displayed identity. Only scoped GETs may renew a session.
    internal fun tasks(identity: RenewalIdentity) = TaskApi(
        identity,
        read = { path, expected -> call(path, expectedIdentity = expected) },
        write = ::taskWrite,
    )

    internal fun scheduledActions(identity: RenewalIdentity) = ScheduledActionRepository(
        identity,
        read = { path, expected -> call(path, expectedIdentity = expected) },
        write = ::taskWrite,
    )

    private val taskWriteTransport = TaskWriteTransport(client)

    private suspend fun taskWrite(path: String, body: String?, identity: RenewalIdentity): String {
        fun changed(): Nothing = throw ApiException(409, "账号或服务器已变化，请刷新任务状态。")
        if (identity.server.isBlank()) changed()
        // One synchronized capture includes generation, origin and owner. Re-entry
        // into the same account must invalidate even a request with the same token.
        val captured = Prefs.latestRenewalScope(identity) ?: changed()
        fun current() = Prefs.renewalCurrent(captured)
        val response = try {
            withContext(Dispatchers.IO) {
                taskWriteTransport.exchange(path, body, identity.server, captured.token, ::current)
            }
        } catch (_: TaskWriteScopeChanged) {
            changed()
        }
        if (!current()) changed()
        // Refresh via the read path rather than replaying a task mutation.
        if (response.code == 401) throw ApiException(409, "登录状态已变化，请刷新后确认任务状态。")
        if (response.code !in 200..299)
            throw ApiException(response.code, failDetail(response.text, response.code))
        return response.text
    }

    /* 续播内核的一次游标累加。这几个状态跨多次重开存活：
       run_id 给"停止"当目标、lastEventId 给续播当凭据、resumable 一旦被 cannot_resume 置
       false 就不再尝试续播、terminal 收到 done/error 才止住重连。 */
    private class StreamResumeState {
        var runId = ""
        var lastEventId = ""      // "<run_id>:<seq>"，续播时放进 Last-Event-ID
        var resumable = true
        var terminal = false
        var cancelledSeen = false
        var errorSeen = false
        var normalTerminal = false
    }

    /* 打开这一条流：首次不带游标 = 开这一轮（一次付费）；续播带 Last-Event-ID 头重开
       同一条流端点，服务端据此只补缓冲帧、不叫模型不记账。POST 无法用 EventSource，
       所以续播凭据由这里手动塞进头里（协议上这是 SSE 的合法用法）。
       body 每次照发（与网页 api.js 的 open 逐字同语义）：路由是 POST-only，Builder 不挂
       方法就是 GET——壳在这里漏过一次 .post()，线上整轮 405。 */
    private val streamTransport = ScopedStreamTransport(client)

    private fun openStream(payload: String, lastEventId: String?, scope: MessageScope,
                           requestAttempt: StreamRequestAttempt?): okhttp3.Response {
        return try {
            streamTransport.open(payload, lastEventId, scope.server, scope.token, requestAttempt, scope::current)
        } catch (_: TaskWriteScopeChanged) {
            throw ApiException(409, "账号或服务器已变化，请刷新会话。")
        }
    }

    /** Capture once at invocation, before cold Flow collection. An unavailable or
     * stale scope cannot dispatch under another account. An unknown first POST
     * outcome goes to history; reconnect only with a server cursor for this run. */
    internal fun streamChat(payload: String,
                   onStatus: ((String) -> Unit)? = null,
                   onRun: ((String) -> Unit)? = null,
                   messageScope: MessageScope? = null,
                   requestAttempt: StreamRequestAttempt? = null): Flow<ChatEvent> {
        val scope = messageScope ?: Prefs.requestCapture().let {
            MessageScope(it.identity.owner, it.identity.server, it.takeIf { c -> c.token.isNotEmpty() })
        }
        // This Flow represents a single paid intent, not a repeatable cold
        // request. A second collector must not silently dispatch another start.
        val started = AtomicBoolean(false)
        val normalTerminal = AtomicBoolean(false)
        return flow {
            if (!started.compareAndSet(false, true))
                throw ApiException(409, "这一轮已经开始，请刷新会话取回结果。")
            val renewal = scope.renewal ?: throw ApiException(409, "登录状态已变化，请刷新会话。")
            fun requireIdentity() {
                if (!scope.identityCurrent()) throw ApiException(409, "账号或服务器已变化，请刷新会话。")
            }
            fun requireCurrent() {
                if (!scope.current()) throw ApiException(409, "账号或服务器已变化，请刷新会话。")
            }
            fun needHistory(): Nothing = throw StreamNeedHistoryException(
                "这一轮接不上了：不用重发原文，结果若已生成会写进会话历史，刷新会话取回")
            val st = StreamResumeState()
            requireCurrent()
            if (!SessionRenew.streamOpen(renewal)) throw ApiException(409, "登录状态已变化，请刷新会话。")
            var attempt = 0
            try {
                suspend fun backoff() {
                    requireCurrent()
                    if (!StreamResumePolicy.canResume(st.runId, st.lastEventId, st.resumable,
                            attempt, STREAM_RESUME_MAX_ATTEMPTS)) needHistory()
                    attempt++
                    onStatus?.invoke(STREAM_RESUME_STATUS)
                    delay(BACKOFF_BASE_MS shl (attempt - 1))
                    requireCurrent()
                }
                resumeLoop@ while (!st.terminal) {
                    requireCurrent()
                    val cursor = StreamResumePolicy.cursorFor(st.runId, st.lastEventId)
                    // Once any reconnect is attempted, never allow a null cursor.
                    if (attempt > 0 && cursor == null) needHistory()
                    val res = try {
                        openStream(payload, cursor, scope, requestAttempt)
                    } catch (ce: CancellationException) {
                        throw ce
                    } catch (e: java.io.IOException) {
                        // A lost connection before the first frame does not prove
                        // the server did not receive or bill the initial request.
                        backoff()
                        continue@resumeLoop
                    }
                    try {
                        // Scope may have changed while execute() was blocking.
                        requireCurrent()
                        if (res.code == 410) needHistory()
                        if (!res.isSuccessful) {
                            if (res.code != 401 && cursor != null) {
                                res.close()
                                // A failed resume at its limit becomes history recovery,
                                // not an invitation to POST a fresh paid generation.
                                backoff()
                                continue@resumeLoop
                            }
                            val text = try { res.body?.string() ?: "" }
                                catch (_: java.io.IOException) { "" }
                            requireCurrent()
                            throw ApiException(res.code, failDetail(text, res.code))
                        }
                        val src = res.body?.source() ?: needHistory()
                        var idValue: String? = null
                        var dataLine: String? = null
                        var readFailed = false
                        while (true) {
                            val line = try { src.readUtf8Line() }
                            catch (_: java.io.IOException) {
                                readFailed = true
                                null
                            }
                            if (line == null) break
                            if (line.isEmpty()) {
                                requireIdentity()
                                emitFrame(this, dataLine, idValue, st, onRun)
                                idValue = null; dataLine = null
                                if (st.terminal) break
                                continue
                            }
                            if (line.startsWith("id:")) idValue = line.substring(3).trim()
                            else if (line.startsWith("data:")) dataLine = line.substring(5).trim()
                        }
                        if (!st.terminal && !readFailed) {
                            requireIdentity()
                            emitFrame(this, dataLine, idValue, st, onRun)
                        }
                    } finally {
                        res.close()
                    }
                    if (!st.terminal) backoff()
                }
                normalTerminal.set(st.normalTerminal)
            } finally {
                SessionRenew.streamClose(renewal)
            }
        }.flowOn(Dispatchers.IO).onCompletion { cause ->
            // After the downstream collector sees the final frame, not while it
            // still has buffered frames to consume. Never renew a canceled/stale
            // stream or follow live credentials into another identity.
            val renewal = scope.renewal
            if (cause == null && normalTerminal.get() && renewal != null && scope.current()) {
                withContext(Dispatchers.IO) {
                    if (scope.current()) SessionRenew.renewIfDue(renewal)
                }
            }
        }
    }

    /* 单帧分发：先累加游标与 run_id（停止/续播都认它），再按 data.type 落成 ChatEvent。
       旧事件名 start/content/done/error 原样保留；新增 thinking/tool_call/
       tool_result/search 四臂（字段口径以 core/stream_events.py 为唯一真源）；
       cancelled/cannot_resume 是 done 之前的非终帧；认不出的帧不静默丢——落一个
       ChatEvent.Unknown 上报，同时不打断正常收尾。新臂全部用「取不到就给空值」的
       全量读法（as? + contentOrNull），任何一帧字段畸变都不会抛。 */
    private suspend fun emitFrame(col: FlowCollector<ChatEvent>, data: String?,
                                  idValue: String?, st: StreamResumeState,
                                  onRun: ((String) -> Unit)?) {
        if (data == null || st.terminal) return
        val o = runCatching { json.parseToJsonElement(data).jsonObject }.getOrNull() ?: return
        val reportedRun = (o["run_id"] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull
        val identity = StreamResumePolicy.frameIdentity(
            st.runId, idValue, o.containsKey("run_id"), reportedRun)
            ?: throw StreamNeedHistoryException("这一轮的运行身份不一致：不用重发原文，请刷新会话取回。")
        if (st.runId.isEmpty() && identity.runId.isNotEmpty()) {
            st.runId = identity.runId
            onRun?.invoke(st.runId)
        }
        val cursor = identity.cursor
        if (cursor != null) {
            if (!StreamResumePolicy.isNewerCursor(st.runId, st.lastEventId, cursor)) return
            st.lastEventId = cursor
        } else if (st.lastEventId.isNotEmpty()) {
            // A cursor-bearing server's unsequenced frame cannot safely be replayed.
            // Continue displaying it, but recover from history if the connection fails.
            st.resumable = false
        }
        val str: (String) -> String = { k -> o[k]?.jsonPrimitive?.contentOrNull.orEmpty() }
        // 新增臂专用的全量读法：值不是字符串原语就当没有，绝不 jsonPrimitive 抛异常。
        val sOf: (JsonObject, String) -> String =
            { o2, k -> (o2[k] as? JsonPrimitive)?.contentOrNull.orEmpty() }
        val bOf: (JsonObject, String) -> Boolean =
            { o2, k -> (o2[k] as? JsonPrimitive)?.contentOrNull?.toBooleanStrictOrNull() ?: false }
        val iOf: (JsonObject, String) -> Int =
            { o2, k -> (o2[k] as? JsonPrimitive)?.contentOrNull?.toIntOrNull() ?: 0 }
        when (val type = o["type"]?.jsonPrimitive?.contentOrNull) {
            "start" -> col.emit(ChatEvent.Start(st.runId, str("message_id"), str("model"),
                (o["user_message_ref"] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull))
            "content" -> col.emit(ChatEvent.Content(str("text")))
            "thinking" -> col.emit(ChatEvent.Thinking(sOf(o, "text")))
            "tool_call" -> {
                // arguments 给的是对象就逐键取字符串（非原语退化成 toString）；
                // 模型参数不是合法 JSON 时服务端发的是 arguments_text。两头都照收，不抛。
                val args = (o["arguments"] as? JsonObject)?.entries
                    ?.associate { (k, v) ->
                        k to ((v as? JsonPrimitive)?.contentOrNull ?: v.toString()) }
                    ?: emptyMap()
                col.emit(ChatEvent.ToolCall(sOf(o, "id"), sOf(o, "name"), sOf(o, "label"),
                    args, (o["arguments_text"] as? JsonPrimitive)?.contentOrNull))
            }
            "tool_result" -> col.emit(ChatEvent.ToolResult(
                sOf(o, "id"), sOf(o, "name"), bOf(o, "ok"),
                sOf(o, "summary"), iOf(o, "elapsed_ms"), bOf(o, "truncated")))
            "search" -> {
                val hits = (o["results"] as? JsonArray)?.mapNotNull { el ->
                    val r = el as? JsonObject ?: return@mapNotNull null
                    SearchHit(sOf(r, "title"), sOf(r, "url"), sOf(r, "snippet"))
                } ?: emptyList()
                col.emit(ChatEvent.Search(sOf(o, "id"), sOf(o, "query"), hits,
                    sOf(o, "source")))
            }
            "cancelled" -> {
                st.cancelledSeen = true
                col.emit(ChatEvent.Cancelled(str("full_text"), str("message_id"), str("message")))
            }
            "cannot_resume" -> {
                st.resumable = false
                col.emit(ChatEvent.CannotResume(str("message")))
            }
            "done" -> {
                st.terminal = true
                val status = str("status")
                st.normalTerminal = !st.cancelledSeen && !st.errorSeen && st.resumable &&
                    (status.isEmpty() || status == "completed")
                val resumable = o["resumable"]?.jsonPrimitive?.contentOrNull?.toBooleanStrictOrNull()
                    ?: true
                // trace：服务端裁过的权威步序（落盘回放同一份形状），原样收进 JsonObject。
                val steps = (o["trace"] as? JsonArray)
                    ?.mapNotNull { it as? JsonObject } ?: emptyList()
                // usage：全量读法（缺键/非对象/值畸变都不抛）——没有 usage 键就是 null。
                val usage = (o["usage"] as? JsonObject)?.let { u ->
                    Usage(iOf(u, "prompt_tokens"), iOf(u, "completion_tokens"),
                        iOf(u, "total_tokens"), iOf(u, "reasoning_tokens"),
                        iOf(u, "cached_tokens"))
                }
                col.emit(ChatEvent.Done(str("full_text"), str("message_id"), str("model"),
                    str("status"), str("stopped_reason"), resumable, steps, usage))
            }
            "error" -> {
                st.errorSeen = true
                st.terminal = true
                col.emit(ChatEvent.Failed(str("message").ifEmpty { "模型返回错误" }))
            }
            "approval_request" -> {
                val expiresAt = (o["expires_at"] as? JsonPrimitive)?.doubleOrNull ?: 0.0
                col.emit(ChatEvent.ApprovalRequest(sOf(o, "ticket_id"), sOf(o, "tool_name"),
                    sOf(o, "plan_summary"), expiresAt))
            }
            else -> col.emit(ChatEvent.Unknown(type ?: ""))   // 未知帧不静默丢
        }
    }

    // ---------- 记忆 ----------
    // The original scope is captured by the settings view, not inferred again
    // when the coroutine finally invokes the authenticated transport.
    internal suspend fun addMemory(content: String, identity: RenewalIdentity): JsonElement =
        json.parseToJsonElement(call("/v1/memory/add", "POST",
            obj(listOf("content" to s(content), "summarize" to JsonPrimitive(false))),
            expectedIdentity = identity))

    internal suspend fun listMemory(limit: Int, identity: RenewalIdentity): JsonElement =
        json.parseToJsonElement(call("/v1/memory/list?limit=$limit", expectedIdentity = identity))

    internal suspend fun searchMemory(query: String, topK: Int, identity: RenewalIdentity): JsonElement =
        json.parseToJsonElement(call("/v1/memory/search", "POST",
            obj(listOf("query" to s(query), "top_k" to JsonPrimitive(topK.coerceIn(1, 20)))),
            expectedIdentity = identity))

    internal suspend fun deleteMemory(ids: List<String>, identity: RenewalIdentity): Int {
        val result = json.parseToJsonElement(call("/v1/memory/delete", "DELETE",
            obj(listOf("memory_ids" to arr(ids))), expectedIdentity = identity)).jsonObject
        val count = (result["deleted_count"] as? JsonPrimitive)?.takeUnless { it.isString }
            ?.content?.toIntOrNull()
        if ((result["status"] as? JsonPrimitive)?.content != "success" || count == null || count !in 0..ids.size)
            throw ApiException(502, "删除结果未确认，请刷新后检查")
        return count
    }

    // ---------- 日程：与 api.js 的 getSchedule/putSchedule 同两条路 ----------
    /* 归属人只从凭据里来：这里不拼任何 user_id，服务端按 token 认人（与
       backend/app/core/schedule.py 的"归属人只从凭据里来"同一个口径）。
       day 传空 = 问服务端"今天"，回来的 day 字段就是这一页的锚点（R3-AC-3）。 */
    suspend fun getSchedule(day: String? = null): ScheduleDayResult =
        callJson("/v1/schedule" + (if (day.isNullOrEmpty()) ""
            else "?day=" + enc(day)))

    /** 整天替换（幂等）：items 只带 {text, at, done}，id 由服务端重新发。 */
    suspend fun putSchedule(day: String, items: List<ScheduleItemDto>): ScheduleSaveResult {
        val arr = JsonArray(items.map { it2 ->
            buildJsonObject {
                put("text", JsonPrimitive(it2.text))
                put("at", JsonPrimitive(it2.at))
                put("done", JsonPrimitive(it2.done))
            }
        })
        return json.decodeFromString(call("/v1/schedule", "PUT",
            buildJsonObject {
                put("day", JsonPrimitive(day))
                put("items", arr)
            }.toString()))
    }

    /* ---------- 移动端感知（只读） ---------- */

    /* 上传一份设备侧已脱敏的快照。body 由 core.DeviceContextPayload.build() 产出——
     * 这里刻意只收成品字符串：让 Api 自己拼 JSON，脱敏那一道就多了一个可以绕过的地方。
     * 走 call() 而不是自己打 OkHttp，是为了白拿那一层 401 自愈（会话过期时重打一次）；
     * 服务端 403/413 的 reason 在 ApiException.message 里，界面照原样显示即可。 */
    suspend fun postDeviceContext(body: String): String =
        call("/v1/device/context", "POST", body)

    /* 用户随时停止共享：不带 deviceId 撤自己名下全部（§9.8 可达性 ≤2 步）。 */
    suspend fun clearDeviceContext(deviceId: String? = null) {
        call("/v1/device/context" + (if (deviceId.isNullOrEmpty()) ""
            else "?device_id=" + enc(deviceId)), "DELETE")
    }
}
