package xyz.fenever.assistant.nativeapp.ui

import android.content.ComponentName
import android.content.Intent
import android.content.res.Configuration
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.LinearLayout
import android.widget.PopupWindow
import android.widget.TextView
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.EnterTransition
import androidx.compose.animation.ExitTransition
import androidx.compose.animation.core.CubicBezierEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.scaleIn
import androidx.compose.animation.scaleOut
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutHorizontally
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.ime
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.DrawerValue
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalNavigationDrawer
import androidx.compose.material3.Slider
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.rememberDrawerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.State
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.compose.runtime.structuralEqualityPolicy
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.input.pointer.PointerInputChange
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.onLongClick
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.layout.boundsInRoot
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.platform.LocalSoftwareKeyboardController
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.platform.LocalTextToolbar
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.platform.TextToolbar
import androidx.compose.ui.platform.TextToolbarStatus
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.TextRange
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.TextFieldValue
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.compose.ui.zIndex
import androidx.core.view.WindowInsetsCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.LifecycleOwner
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import xyz.fenever.assistant.nativeapp.Api
import xyz.fenever.assistant.nativeapp.ApiException
import xyz.fenever.assistant.nativeapp.ChatEvent
import xyz.fenever.assistant.nativeapp.ChatMessageDto
import xyz.fenever.assistant.nativeapp.ModelInfo
import xyz.fenever.assistant.nativeapp.Prefs
import xyz.fenever.assistant.nativeapp.SessionSummary
import xyz.fenever.assistant.nativeapp.StoredMessage
import xyz.fenever.assistant.nativeapp.ReplyTarget
import xyz.fenever.assistant.nativeapp.MessageScope
import xyz.fenever.assistant.nativeapp.RenewalIdentity
import xyz.fenever.assistant.nativeapp.MessageMetadataIdentity
import xyz.fenever.assistant.nativeapp.matchMessageMetadata
import xyz.fenever.assistant.nativeapp.MESSAGE_REACTIONS
import xyz.fenever.assistant.nativeapp.StreamNeedHistoryException
import xyz.fenever.assistant.nativeapp.Usage
import xyz.fenever.assistant.core.TaskCard
import xyz.fenever.assistant.nativeapp.theme.AiBrandMark
import xyz.fenever.assistant.nativeapp.theme.FenverTokens
import xyz.fenever.assistant.nativeapp.theme.text3Color

/* 聊天主屏 —— 逐块对位旧壳加载的网页（backend/app/web/static）：
 * index.html 的 .topbar/.messages/.composer 结构，style.css 移动端那档数值
 * （@media max-width:860 就是手机上的真身），行为语义逐条照 app.js 移植。
 * 侧栏 = 拉开的抽屉（SessionDrawer）；设置 = 底部弹层，二级页在同一张弹层里
 * 换 view —— "谁都不该是第二个弹窗"。 */

/* .att-chip / .msg-atts 的附件条目：网页字段 {id,name,kind,size,url}；
 * 原生没有 blob URL，图片按 id 现取字节解码，取不到退化成 📄 标签（同一降级语义）。 */
data class AttItem(val id: String, val name: String, val kind: String, val size: Long)

/* v0.39.x 驾驶舱 Task 7「接力队列」：任务执行中继续发送不再被吞，按网页
 * queueFor/enqueueQueueItem 的语义进按会话分桶的内存队列，流正常收尾后自动接力。
 * 全部状态住在 remember——跨进程死亡不落盘，这是本版的产品口径，不是遗漏。 */
data class QueuedMsg(val id: String, val text: String,
                    val attachments: List<AttItem>, val k: Int)

/** 插话请求：「就现在发这一条」连同出发时的会话坐标——流收尾时对不上号就把它
 *  放回**原会话**的队列头，绝不改发给中途换上的别的会话。 */
private data class QueueConfirmation(val identity: RenewalIdentity, val ticket: SessionReadTicket, val item: QueuedMsg)
private data class AttachmentLaunch(val navigation: SessionReadTicket, val scope: MessageScope)
private data class VoiceOrigin(val navigation: SessionReadTicket, val identity: RenewalIdentity)
private data class AttachmentPayload(val bytes: ByteArray, val name: String, val mime: String)

// 会话还没建出来（sessionId 为空）时队列挂在这枚哨兵桶上：草稿期的待发也不许丢。
private const val QUEUE_DRAFT_KEY = "__draft__"
private fun queueKeyOf(sid: String): String = sid.ifEmpty { QUEUE_DRAFT_KEY }

/* 接力资格的闸全在这一个纯函数里，静态可查、双端可对照；
 * 「异常收尾/对不上号要暂停」的处置留在调用方，这里只回答能不能接力。 */
private fun canRelay(normal: Boolean, sameSession: Boolean, foreground: Boolean,
                     paused: Boolean, busy: Boolean, hasItem: Boolean): Boolean =
    normal && sameSession && foreground && !paused && !busy && hasItem

/* 接力/插话的图片闸：带图那条只许交给支持视觉的模型（网页 relayImageBlocked 同判据）。 */
private fun relayImageBlocked(atts: List<AttItem>, vision: Boolean): Boolean =
    atts.any { it.kind == "image" } && !vision

/* 一条已落地的消息。transient = 网页 runStream 失败那条 ⚠️ 气泡：看得见，
 * 但 replaceMessages/outbound 都把它滤掉，不发给服务端、不混进上下文。
 * trace/traceExpanded（v0.29.0）：这条回答的过程步与面板开合。开合记在消息上
 * 而不是组件里——LazyColumn 把条目滚出视口就销毁组合，记在组件上会丢用户点开的选择。
 * localId：还没拿到服务端 message_id 的消息（本地用户消息、⚠️ 占位）在列表里
 * 也要有稳定且唯一的 key——同一句话连发两次时，内容哈希会撞成同一个 key。 */
private val localMsgSeq = java.util.concurrent.atomic.AtomicLong(0L)
private fun nextLocalMsgSeq(): Long = localMsgSeq.incrementAndGet()

data class UiMsg(val role: String, val content: String,
                 val messageId: String? = null, val model: String? = null,
                 val feedback: Int? = null,
                 val attachments: List<AttItem> = emptyList(),
                 val transient: Boolean = false,
                 val trace: List<TraceItem> = emptyList(),
                 val traceExpanded: Boolean = false,
                 val localId: Long = nextLocalMsgSeq(),
                 val messageRef: String? = null, val reaction: String? = null,
                 val replyTo: ReplyTarget? = null)

/* ---------------- v0.39.x 驾驶舱 Task 6：环与账本的读数快照 ----------------
 * 单位在字段名里写死：*Tokens 一律是 estimateTokens 的 token 原值，*K 一律是
 * 千 token（显示口径）；两者之间只许在显式 ×1000 / 除 1000.0 处换算——Task 4 网页侧
 * 那个 "叫 K 存的是 token" 的命名坑不复制（Api.calibrateUsedK 的名字是沿用网页
 * 公式的例外，语义与注释都以 token 为准）。 */
internal data class ContextRingInfo(
    val available: Boolean,
    val modelName: String,
    val providerId: String,
    val personaTokens: Int,
    val historyTokens: Int,
    val inputTokens: Int,
    val knownTokens: Int,
    val usedTokens: Int,
    val usedK: Int,
    val residualTokens: Int,
    val budgetK: Int,
    val capK: Int,
    val pct: Int,
    val hasUsage: Boolean,
    val lastPromptTokens: Int,
    val lastClientTokens: Int,
    val dropped: Int,
)

/** clientCtx 的打包：发送截断与环读数吃同一份（同一条 .drop(drop)）。 */
private data class ClientCtx(val personaTokens: Int, val historyTokens: Int,
                             val msgs: List<ChatMessageDto>, val persona: String)

/** token 原值 → K（四舍五入，与网页 Math.round(used/1000) 同一口径）。 */
private fun roundK(tokens: Int): Int = Math.round(tokens / 1000.0).toInt()

/* v0.28 贴底的统一手段：超出条目高度的 offset 会被 LazyList 夹到**最大滚动位置**——
 * 最后一项的底边正好贴住视口底（含 6dp 底衬）。不拿"上一帧量到的高度"做减法，
 * 是因为条目会在贴过之后再长高（操作行晚一拍才挂出来）：高度会撒谎，边界不会。 */
private const val MAX_SCROLL_OFFSET = Int.MAX_VALUE / 2

/* v0.36.1 审查批：落定贴底的**有界**校正上限——补贴最多 3 轮帧检，一轮都不许多。
 * 这条常量存在的意义就是可被静态锁钉死：判据是"校正有界而非无限"，
 * 写死 3、且贴底效果里除了这一个 repeat 之外不许出现任何随帧循环
 * （没有 while(true)、没有 repeat(24)、没有别的 repeat）。
 * 不许把它改大，更不许借它复活 24 帧循环——那正是 v0.36.1 首帧批砍掉的东西。 */
private const val MAX_BOTTOM_CORRECTIONS = 3

/* v0.39 性能 A 包：流式发布与跟随的两个节拍（判据见 test_v0390_native_stream_perf.py）。
 * STREAM_PUBLISH_MS——ticker 把 acc 的最新快照发布到 streamText 的窗口：content 帧
 * 到达频率远高于刷新率，逐 token 写 state 会让整棵消息列表逐 token 重组；40ms 一更
 * 在观感上是"连贯打字"，在成本上是每帧最多一次的有界功。批准区间 30..50，锁会红。
 * STREAM_FOLLOW_MS——流式跟随环的判定周期：近底才贴、每轮先 delay 不忙等；
 * 80 与网页 paint 的 50ms 节流同族，慢半拍是因为原生这侧还要量 layoutInfo。 */
private const val STREAM_PUBLISH_MS = 40L
private const val STREAM_FOLLOW_MS = 80L

/* v0.36.1 动效批：会话切换的「挤入卡片」（方案 A）节拍与缓动。
 * 只动消息区这一张卡：新卡从抽屉侧（左）轻微滑入 + 缩放淡入，旧卡向右轻微滑出，
 * 像从牌堆里把下一张顶出来。进入 260ms、退出 220ms——先走的不许比进来的慢，
 * 接替感来自这里；缓动 .2f,0f,0f,1f 为标准慢出。
 * 变换全部走 AnimatedContent 自带的 graphicsLayer 通道，不在每帧重组里做重活。 */
private const val SESSION_SWAP_ENTER_MS = 260
private const val SESSION_SWAP_EXIT_MS = 220
private val SESSION_SWAP_EASING = CubicBezierEasing(0.2f, 0f, 0f, 1f)

/** v0.36.1 动效批：切换转场的目标状态——消息区卡片画的就是这一份快照。
 * contentKey 只取 sid：流式 token、消息增长会生成新实例但 key 不变（同一张卡就地
 * 换内容，不触发转场）；只有换会话才换 key，旧卡带着**切换那一刻的 msgs** 退场，
 * 退出过程中绝不读新会话的 messages。 */
private class SwapTarget(val sid: String, val msgs: List<UiMsg>, val loading: Boolean)

/* 第 7 轮真机反馈改判：第 4 轮为赶跑"点一下就浮出且关不掉的粘贴气泡"，把整屏
 * 文字工具条换成了空壳——代价是键盘开着时长按输入框也什么都出不来，想粘贴没门。
 * 用户钦定：键盘弹着的时候长按要出「粘贴/全选/选择」那套系统工具条。空壳拆掉，
 * 恢复 Compose 默认工具条；长按语音的门控本来就在（键盘在=不接管），互不打架。 */

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun ChatScreen(onRequireAuth: (String) -> Unit, onLoggedOut: () -> Unit,
               onOpenUrl: (String) -> Unit) {
    val scope = rememberCoroutineScope()
    val ctx = LocalContext.current
    val drawerState = rememberDrawerState(DrawerValue.Closed)
    // 当前身份（任务卡片的归属锚点）：换账号时 MainActivity 会整壳重建，这里再 remember
    // 一次，让任何一条重建路径都把旧卡片清干净，而不是只靠"外面恰好重建了"。
    val identityId = Prefs.currentEntry()?.userId.orEmpty()

    // Session navigation owns the single Compose snapshot for history/read state.
    // Legacy send/edit paths delegate to that same state until their next migration.
    val navigationServer = Prefs.baseUrl
    val navigationStore = remember(identityId, navigationServer) { androidx.lifecycle.ViewModelStore() }
    val navigationViewModel = remember(navigationStore) {
        SessionViewModel.obtain<UiMsg>(navigationStore, identityId, navigationServer, Prefs.lastSessionId)
    }
    DisposableEffect(navigationStore) { onDispose { navigationStore.clear() } }
    val navigation = navigationViewModel.navigation
    val catalogIdentity = remember(navigationStore) { Prefs.requestIdentity() }
    // Thumbnails are authenticated private bytes, never a process-global id cache.
    val thumbnailCache = remember(navigationStore) {
        android.util.LruCache<AttachmentPreviewKey, android.graphics.Bitmap>(48)
    }
    DisposableEffect(thumbnailCache) { onDispose { thumbnailCache.evictAll() } }
    var sessionId by navigation.sessionId
    var sessionEpoch by navigation.epoch
    var sessionLoading by navigation.loading
    // v0.41 冷启动首帧（用户真机反馈「打开软件会话要加载一下才显示」）：上一次退出时的
    // 会话清单已经落在本机（按 userId 隔离），首帧直接用它；网络刷新只负责把顺序、标题、
    // 可用性变得更准。没有快照（首次安装 / 换了账号）时仍是空表，行为与以前完全相同。
    val bootOwner = catalogIdentity.owner
    val bootSnapshot = remember(navigationStore) { Prefs.snapshot(bootOwner) }
    val warmSessions = canWarmSessionSnapshot(bootSnapshot.owner, bootSnapshot.sessionsOrigin, catalogIdentity)
    val catalogVm = remember(navigationStore) {
        SessionCatalogViewModel.obtain(navigationStore, catalogIdentity, warmSessions, bootSnapshot.sessions)
    }
    val sessionCatalog = catalogVm.catalog
    val sessions by catalogVm.sessionsState
    var messages by navigation.messages
    // Suggestions are only eligible after a successfully settled/read turn.
    var suggestionReady by remember(identityId, Prefs.baseUrl) {
        mutableStateOf<Triple<String, Int, Long>?>(null)
    }
    // A reopened history can lack terminal status on older servers. Never spend a
    // model request on an ambiguous historical partial answer.
    var suggestionModelReady by remember(identityId, Prefs.baseUrl) {
        mutableStateOf<Triple<String, Int, Long>?>(null)
    }
    // v0.36.1 动效批：会话切换「挤入卡片」的转场快照（见 SwapTarget 注释）——
    // 换会话/换消息/换加载态都会生成新实例，但 AnimatedContent 的 contentKey 只认
    // sid：流式 token 与消息增长不触发转场，只有真正的切换才换卡。
    val swapTarget = remember(sessionId, messages, sessionLoading) {
        SwapTarget(sessionId, messages, sessionLoading)
    }
    // 首次组合不播：进 App 恢复上一次会话是「恢复现场」，不是「切换」。
    // swappedOnce 由三个真实切换入口（openSession、新对话、删除当前会话）打标——
    // 打标前 transitionSpec 恒为 None，首帧零动画；打标后每次都走完整转场。
    var swappedOnce by remember { mutableStateOf(false) }
    // 用户关了系统动画（Settings.Global.ANIMATOR_DURATION_SCALE == 0）就不该硬塞动效。
    // remember 只取一次（每组合反复查系统服务是明确禁止的写法）：
    // 组合期读一拍 Global.getFloat，此后整棵组件树复用该值，换会话时不再问系统。
    val animScaleOff = remember {
        Settings.Global.getFloat(ctx.contentResolver,
            Settings.Global.ANIMATOR_DURATION_SCALE, 1f) == 0f
    }
    // TextFieldValue 而不是 String：程序改文案（点建议标语、发送后清空）时
    // String 版 BasicTextField 会把光标弹回句首，用户接着打字很别扭。
    val composerVm = remember(navigationStore) { ComposerViewModel.obtain(navigationStore) }
    val composer = composerVm.composer
    var input by composer.draft
    fun currentQuoteOrigin() = QuoteOrigin(Prefs.requestIdentity(), navigation.capture())
    fun currentReply() = composerVm.reply.current(currentQuoteOrigin())
    val quoteOriginAtRender = currentQuoteOrigin()
    val replyPresentation by composerVm.replyState
    val renderedReply = replyPresentation?.takeIf { it.origin == quoteOriginAtRender }
    val replyDraft = renderedReply?.target
    LaunchedEffect(navigationStore, quoteOriginAtRender) {
        composerVm.reply.clearOutside(currentQuoteOrigin())
    }
    var awaitingReplySync by remember(identityId, Prefs.baseUrl, sessionEpoch, sessionId) { mutableStateOf(false) }
    var metadataRefreshBlocked by remember(identityId, Prefs.baseUrl, sessionEpoch, sessionId) { mutableStateOf(false) }
    // A reopen is only authoritative after its GET succeeds, not when the drawer is tapped.
    var historyAwaitingLoad by navigation.historyAwaitingLoad
    val reactionsPending = remember(identityId, sessionEpoch, sessionId) { mutableStateMapOf<String, Boolean>() }
    // 同一份快照也给模型清单：顶栏模型芯片与设置页首帧都不再空一拍。
    val bootProviderScope = remember(identityId, navigationServer) { currentProviderScope() }
    val bootModelsValid = canWarmProviderSnapshot(bootSnapshot.owner, bootSnapshot.modelsOrigin,
        bootSnapshot.modelsAdmin, bootProviderScope)
    var providers by remember(bootProviderScope) { mutableStateOf(if (bootModelsValid) bootSnapshot.models else emptyList()) }
    var serverDefault by remember(bootProviderScope) { mutableStateOf(if (bootModelsValid) bootSnapshot.serverDefault else null) }
    var providerProvenance by remember(bootProviderScope) { mutableStateOf(bootProviderScope.takeIf { bootModelsValid }) }
    var pending by composer.attachments
    val streamUi = remember(navigationStore) { StreamUiViewModel.obtain(navigationStore) }
    val status by streamUi.statusState
    val statusErr by streamUi.statusErrorState
    val executionVm = remember(navigationStore) { StreamExecutionViewModel.obtain(navigationStore, identityId, navigationServer) }
    val outgoingIdentity = executionVm.identity
    val outgoingPreflight = executionVm.lifecycle
    val busy by executionVm.busyState
    val preparingSend by executionVm.preparingState
    val streamText by streamUi.textState
    val streamActive by streamUi.activeState
    val streamVisible by streamUi.visibleState
    val streamTrace by streamUi.traceState
    val streamTraceOpen by streamUi.traceOpenState
    val streamTraceStats by streamUi.traceStatsState
    // v0.31 审批卡片：流式中收到的 approval_request 帧。用户允许/拒绝/超时后置 resolved。
    val streamApproval by executionVm.approvalState
    val actions = executionVm.actions
    // v0.35 #99 任务卡片：当前在 waiting_user 的那一条（由 GET /v1/tasks 找到、详情由
    // GET /v1/tasks/{id} 现读）。流上的挂起前缀只触发"去读一次"，从不当卡片状态用。
    val taskCardVm = remember(navigationStore) { InlineTaskCardViewModel.obtain(navigationStore, Prefs.requestIdentity()) }
    val taskCards = taskCardVm.cards
    val taskCard by taskCardVm.cardState
    /* v0.39.x 驾驶舱 Task 6 的三张表（都随身份 remember——换账号不能把上一个人的
     * 用量/整理画到新会话头上，网页 resetViewForIdentity 的本机对位）：
     * - lastUsageByKey / lastClientKByKey：done.usage 落账与校准锚点，键「会话:模型」；
     * - contextDropBySession：轻量整理按会话记「从最早处切掉 N 条」，outboundMsgs 与
     *   clientCtx 读同一张表——只改显示不改发送的整理是假功能。历史 messages 永不动。 */
    val lastUsageByKey = remember(identityId) { mutableStateMapOf<String, Usage>() }
    val lastClientKByKey = remember(identityId) { mutableStateMapOf<String, Int>() }
    val contextDropBySession = remember(identityId) { mutableStateMapOf<String, Int>() }
    /* v0.39.x 驾驶舱 Task 7「接力队列」：忙碌时点发送不再吞掉，按会话分桶排队，
     * 流正常收尾后自动接力。全部住在 remember(identityId)——换账号绝不把上一个
     * 人的待发替他发出去；列表值用不可变 List，写回 map 才看得见变化。
     * 内存态、不落盘：跨进程死亡就清空，这是本版口径（网页端同为内存）。 */
    val relayQueueVm = remember(navigationStore) { RelayQueueViewModel.obtain(navigationStore) }
    val relayQueue = relayQueueVm.queue
    val relayDispatch = relayQueueVm.dispatch
    var queueNowConfirm by remember(navigationStore) { mutableStateOf<QueueConfirmation?>(null) }
    // 退后台整条接力链停下：不在用户看不见的地方替他往外发消息
    var foreground by remember { mutableStateOf(true) }

    fun resetQueuesForIdentity() {
        relayQueueVm.clear()
    }
    // 首次组合时各表本来就是空，这一枪是 no-op；换身份立刻全清。
    LaunchedEffect(identityId) { resetQueuesForIdentity() }
    val lifecycleOwner = ctx as? LifecycleOwner
    DisposableEffect(lifecycleOwner) {
        val obs = LifecycleEventObserver { _, ev ->
            when (ev) {
                Lifecycle.Event.ON_START -> foreground = true
                Lifecycle.Event.ON_STOP -> {
                    foreground = false
                    relayQueue.pause(queueKeyOf(sessionId))
                }
                else -> Unit
            }
        }
        lifecycleOwner?.lifecycle?.addObserver(obs)
        onDispose { lifecycleOwner?.lifecycle?.removeObserver(obs) }
    }
    // 预算住在 SharedPreferences（非快照态）：滑杆每写一次手动 +1，环/账本才跟着重画。
    var ringTick by remember { mutableIntStateOf(0) }
    var contextPanelOpen by remember { mutableStateOf(false) }
    var attachOpen by remember { mutableStateOf(false) }
    var modelMenuOpen by remember { mutableStateOf(false) }
    /* v0.39.x 驾驶舱 Task 10「模型卡」的四格本机态 + 一条记录缓存：
     * - providerRecords：/v1/me/providers 那份**完整**记录（含 base_url/api_key_masked/
     *   is_default/thinking_profile）。全量 PUT 的 body 只能从它取——/v1/models 的目录项
     *   没有 base_url，拿目录项凑等于把上游地址洗掉。随身份 remember：换账号绝不能
     *   拿着上一个人的记录往新账号的门里 PUT（网页 resetViewForIdentity 的同一条）。
     * - modelCardOpen：窄屏一次只展开一张卡（点行展开/收起，同网页 toggleModelDetail 触屏支）。
     * - modelManage：能力编辑区开关。关掉弹单**不清**它（收起弹单≠退出管理，
     *   管理员中途去看清单再回来还得接着改）——与网页 hideModelMenu 同一判据。
     * - budgetClamped：上限被调小后把本机预算夹下来的那一笔（id/夹前/夹后），
     *   模型卡据此说一句人话；弹单关掉即消化（网页是渲染一次即清，Compose 不许在
     *   组合期写状态，所以收口点放在 onClose——差在哪已写进 Task 10 报告）。 */
    val modelRecords = remember(navigationStore) { ModelRecordAuthority(bootProviderScope) }
    val modelListReads = remember(navigationStore) { ModelRecordAuthority(bootProviderScope) }
    DisposableEffect(modelRecords, modelListReads) {
        onDispose { modelRecords.dispose(); modelListReads.dispose() }
    }
    var providerRecords by remember(navigationStore) { mutableStateOf(mapOf<String, JsonObject>()) }
    fun invalidateProviderRecords() { modelRecords.invalidate(); providerRecords = emptyMap() }
    var modelMenuGeneration by remember { mutableIntStateOf(0) }
    var modelDefaultIntent by remember { mutableIntStateOf(0) }
    var modelCardOpen by remember { mutableStateOf("") }
    var modelManage by remember { mutableStateOf(false) }
    var modelSaving by remember { mutableStateOf(false) }
    var modelSaved by remember { mutableStateOf<Pair<String, String>?>(null) }
    var modelCardError by remember { mutableStateOf("") }
    var budgetClamped by remember(identityId) { mutableStateOf<Triple<String, Int, Int>?>(null) }
    /* 关弹单的收尾**只有一份**（修复轮 Minor 1 + 6）：右上角 ×、卡里的「设为这条」、
     * 系统返回键三个出口都走这里。从前 onPick 只关了 modelMenuOpen，卡片展开态与那三句
     * 提示都没消化 ⇒ 换个模型再打开，还是那张卡展开着、还可能重印上一轮那句。
     * modelManage 仍然**不清**（收起弹单 ≠ 退出管理，与网页 hideModelMenu 同一判据）。
     * 清的都是本机快照态，不写 SharedPreferences，所以组合外调用是安全的。 */
    fun closeModelMenu() {
        modelMenuOpen = false
        modelMenuGeneration++
        modelCardOpen = ""
        budgetClamped = null
        modelSaved = null
        modelCardError = ""
    }
    var drawerTick by remember { mutableStateOf(0) }
    var settingsPage by remember { mutableStateOf<String?>(null) }  // null=关；""=一级列表
    // 这一轮的 run_id：从 start 帧/onRun 抓来存着——"停止"要打服务端 cancel 就认它，
    // 断线续播也认它。没有它就退化成只能本地断连（等于没停生产）。
    var editingIndex by remember { mutableStateOf<Int?>(null) }
    // v0.23 T2.2 AC-3：提交失败回编辑态时，草稿要原样还在——父侧存一份，
    // 只给 MessageRow 当初始值（子侧照常自己维护输入），重试成功即清空。
    var editingDraft by remember { mutableStateOf<String?>(null) }
    var copyTip by remember { mutableStateOf<Pair<Int, String>?>(null) }
    // 语音模式（第 4 轮真机反馈，对齐参考图）：点 🎙 把输入区换成「按住说话」大按钮，
    // 说话不再依赖"键盘恰好收着"这种碰运气的手势判定。
    var voiceMode by remember { mutableStateOf(false) }
    // 语音服务自己拒录音时记下它的包名/应用名：输入卡上给直达入口（第 5 轮：必须
    // 带上目标 App 的名字——用户会去开本 App「Fenver」自己的麦克风，俩不是一回事）。
    var voiceServicePkg by remember { mutableStateOf<String?>(null) }
    var voiceServiceLabel by remember { mutableStateOf<String?>(null) }
    var voiceHintOn by remember { mutableStateOf(false) }
    // 第 6 轮真机反馈：默认引擎连不上它自己的服务器（11/SERVER_TERMINATED），
    // 开麦克风没用——要能换引擎。picker=「换个语音引擎」弹窗；streak 数的是
    // 连续引擎死亡次数，到 2 就自动轮换下一个候选，别让用户干按。
    var enginePickerOpen by remember { mutableStateOf(false) }
    var engineDeadStreak by remember { mutableStateOf(0) }
    // v0.36.1：引擎候选改由 effect 在 IO 线程枚举（speechServiceCandidates 走
    // PackageManager 两次 queryIntentServices + 逐个 getApplicationInfo/Label，
    // 是同步 binder 往返）。从前它挂在弹窗的组合体里——一开弹窗就在主线程组合
    // 阶段查系统服务，帧直接被查询钉住。null = 这一枪还没回，弹窗先说"正在查找"。
    var engineCands by remember { mutableStateOf<List<SpeechServiceInfo>?>(null) }
    LaunchedEffect(enginePickerOpen) {
        if (!enginePickerOpen) return@LaunchedEffect
        engineCands = withContext(Dispatchers.IO) { speechServiceCandidates(ctx) }
    }
    // 第 19 轮（小米真机：「同意过麦克风还是听不到声音」）：语音自检。用户下一次再遇到，
    // 能在输入卡上一条一条念出来：设备有没有识别服务、跑的是哪个引擎、麦克风授权、
    // 上一次失败长什么样。null = 还没量（或正在量），界面先说「正在看」。
    var voiceCheckOpen by remember { mutableStateOf(false) }
    var voiceCheck by remember { mutableStateOf<VoiceCheckup?>(null) }
    val listState = rememberLazyListState()
    // v0.28：composer 那一块此刻的实测高度（像素）。悬浮「跳到底部」箭头
    // 要悬在它正上方 14dp——箭头是浮层不占布局，位置只能按实测高度算。
    val composerPx = remember { mutableIntStateOf(0) }
    val inputFocus = remember { FocusRequester() }
    val focusManager = LocalFocusManager.current

    fun setStatus(t: String, err: Boolean = false) { streamUi.setStatus(t, err) }
    // The identity was resolved by currentEntry on host mount. Compare its
    // stored selector without decoding all identities (or selecting a fallback) per message row.
    fun identityCurrent() = identityId.isNotBlank() && Prefs.currentId == identityId &&
        Prefs.baseUrl == navigationServer
    fun hostCurrent() = navigation.isMountedCurrent(::identityCurrent)
    fun turnScope() = TurnScope(outgoingIdentity, sessionId, sessionEpoch)
    fun historyWritesBlocked() = !hostCurrent() ||
        outgoingPreflight.historyLocked(turnScope()) ||
        metadataRefreshBlocked || historyAwaitingLoad == (sessionId to sessionEpoch)
    fun historyWriteStatus() {
        setStatus("会话历史未确认，已暂停发送和修改。请重新打开会话；输入框草稿会保留。" +
            if (editingIndex != null) "编辑中的文字请先复制。" else "", true)
    }
    fun allowHistoryWrite(): Boolean {
        if (!hostCurrent()) return false
        if (!historyWritesBlocked()) return true
        historyWriteStatus()
        return false
    }

    // 提示条 6 秒自己收（第 4 轮真机反馈：红色提示常驻非常影响观感）。
    // 「生成中…」这类由流程自己清的空串不碍事；常驻从此没有。
    LaunchedEffect(status) {
        if (status.isEmpty()) return@LaunchedEffect
        delay(6000)
        streamUi.setStatus("")
    }

    /* 第 16 轮真机回归（v0.28.0 后「模型丢失 + 会话丢失」）：服务端把每账户令牌
     * 封顶 8 条、超了静默挤最旧——一条 401 只说明**当前这条令牌**作废，过去用
     * clearAuth() 会把这台机器上所有身份（含各自的 providerId/lastSessionId）
     * 一起抹掉，把一次可恢复的过期放大成"账户全没"。改为只 forgetCurrent()。 */
    fun logoutIf401(e: Throwable): Boolean {
        if (e is ApiException && e.status == 401) {
            if (!hostCurrent()) return true // Consume stale 401; never forget the newly active identity.
            // 任务卡片里常是短信验证码/收货地址：落登录页这一刻就要让它消失，
            // 不等下一次重组或下一次读列表。
            taskCards.clear()
            Prefs.forgetCurrent(); onLoggedOut(); return true
        }
        return false
    }

    /* ---------------- v0.35 #99 任务卡片：读侧只有一个真相源 ----------------
     * 1) 触发面只有两个：冷启动/换人后进来读一次；流上出现挂起前缀时再读一次。
     *    帧上没有任务身份，所以"哪一条"由 GET /v1/tasks 的 waiting_user 现找，详情
     *    一律 GET /v1/tasks/{id} 现读——重启后卡片还在，靠的就是这一步不靠进程内缓冲。
     * 2) 回答是一次长阻塞 POST；提交在途时按钮与输入一起置灰（同一枚断点只许一个答案
     *    接走，双击送出的第二枪只会拿到"没接住"）。无论回没回话，收尾都再读一次 GET：
     *    断连时服务端照跑，唯一说得出"现在挂在哪一步"的地方还是读接口。
     * 3) 每一枪回来先比 owner；换人之后旧请求的结果一个字段都不许落进新界面。 */
    fun taskReadError(e: Throwable): String =
        if (e is ApiException) TaskCard.readError(e.status, e.message.orEmpty())
        else TaskCard.NETWORK_ERROR_TEXT

    suspend fun refreshTaskCard() {
        if (!hostCurrent()) return
        taskCards.refresh(
            now = Prefs::requestIdentity,
            listRaw = { Api.listTasks(taskCardVm.identity) },
            detailRaw = { Api.getTask(it, taskCardVm.identity) },
            handleAuthFailure = ::logoutIf401,
            errorText = ::taskReadError,
        )
    }

    fun submitTaskAnswer(rendered: TaskCardUi) {
        val cur = taskCards.rendered(rendered, Prefs.requestIdentity()) ?: return
        if (cur.busy) return                      // 双击/连点：第二下直接丢，不送第二枪
        val text = cur.draft.trim()
        if (text.isEmpty()) return
        val view = TaskCard.view(cur.detailJson, false)
        if (!view.canAnswer || view.taskId != cur.taskId || view.owner != cur.owner ||
            (Prefs.currentEntry()?.userId != cur.owner || Prefs.baseUrl != cur.server)) return
        val owner = cur.owner
        val server = cur.server
        fun current() = hostCurrent() && taskCards.current(Prefs.requestIdentity())
        if (!taskCards.replaceAnswerCard(cur, cur.copy(busy = true, error = ""), Prefs.requestIdentity())) return
        scope.launch {
            var loggedOut = false
            var cancelled = false
            var failure = ""
            try {
                if (!current()) return@launch
                val response = Api.answerTask(view.goal, view.taskId, text, view.waitingSince, owner, server,
                    background = TaskCard.isBackground(cur.detailJson))
                if (TaskCard.answerRefused(response)) failure = "回答未采用，请查看最新任务状态。"
            } catch (e: CancellationException) {
                cancelled = true
                throw e
            } catch (e: Exception) {
                // An old account response must never clear the newly selected account.
                if (!current()) return@launch
                if (logoutIf401(e)) {
                    loggedOut = true
                    taskCards.clear()
                } else if (current()) {
                    failure = taskReadError(e)
                }
            } finally {
                if (!loggedOut && current()) {
                    val now = taskCards.card
                    if (now != null && now.owner == owner && now.server == server && now.taskId == view.taskId) {
                        // 取消（整壳被换掉）也要把在途标记收回；只有真跑完的那一枪才
                        // 需要再去 GET 一次——取消之后界面已经不归这一次组合管了。
                        taskCards.replaceAnswerCard(now, now.copy(busy = false,
                            draft = if (cancelled || failure.isNotEmpty() || now.questionLease !== cur.questionLease)
                                now.draft else ""), Prefs.requestIdentity())
                    }
                    if (!cancelled) {
                        refreshTaskCard()
                        val latest = taskCards.card
                        if (failure.isNotEmpty() && latest != null && latest.owner == owner && latest.server == server &&
                            latest.questionLease === cur.questionLease && latest.error.isEmpty() && !latest.busy &&
                            current()) {
                            taskCards.replaceAnswerCard(latest, latest.copy(error = failure), Prefs.requestIdentity())
                        }
                    }
                }
            }
        }
    }

    /* app.js 的同一组纯函数：serverDefaultProvider / currentProvider / modelCapK。
     * 选中的那条不可用（新身份 providerId 是空的）→ 退回服务端默认，不拦发送键。 */
    fun serverDefaultProvider(): ModelInfo? =
        providers.firstOrNull { it.id == serverDefault && it.usable }

    fun currentProvider(): ModelInfo? {
        val listed = providers.firstOrNull { it.id == Prefs.defaultProviderId }
        return if (listed != null && listed.usable) listed else serverDefaultProvider()
    }

    fun modelCapK(): Int = currentProvider()?.max_context_k?.takeIf { it > 0 } ?: 64

    /* v0.39.x Task 10：上限比本机记着的预算小了（管理员/属主把这一格调小），当场把它
     * 夹回上限并记一笔该说的那句话。
     * 判据取 map 里的**原始**那一份（contextBudgetWantedK）。原生这边的理由是：它能把
     * 「这台设备从没为这条记过」（返回 0，没什么可夹）与「记过且越界」分开——
     * contextBudgetK 是读数口，只夹 1..10000（Prefs 那一对函数一字未动），**不夹模型上限**，
     * 所以网页那句"拿夹过的数比上限恒不成立"在这边并不成立，别把它的理由照抄过来。
     * 返回值（修复轮 I-2）：本轮这句话是不是由状态条说了。调用方那句清状态必须给它让路，
     * 否则同一帧两次写状态条、只有最后一次可见，这句话用户永远看不见。 */
    fun reconcileBudgetCap(pid: String, capK: Int): Boolean {
        if (pid.isEmpty() || capK <= 0) return false
        val stored = Prefs.contextBudgetWantedK(pid)
        if (stored > capK) {
            Prefs.setContextBudget(pid, capK)
            budgetClamped = Triple(pid, stored, capK)
            ringTick++
            if (!modelMenuOpen) {
                val name = providers.firstOrNull { it.id == pid }?.name ?: "这条模型"
                setStatus(budgetClampNote(name, stored, capK))
                // 手机上"要先点开模型卡才看得见"等于没说，所以这一句落状态条；
                // 回报 true 是给 loadModelsNow 看的：别在同一帧把它抹掉。
                return true
            }
        }
        return false
    }

    /* 全量 PUT 的原料：/v1/me/providers 的 shared + mine 两段按 id 建一份缓存。
     * 只在需要编辑时读一次（缓存为空才发这一枪），读不到就让保存键禁用并在卡上明说。 */
    suspend fun loadProviderRecordsNow() {
        if (!hostCurrent()) return
        val active = currentProviderScope()?.takeIf { it.sameMountAs(bootProviderScope) } ?: return
        if (!modelRecords.provenFor(active) && providerRecords.isNotEmpty()) invalidateProviderRecords()
        val ticket = modelRecords.begin(active) ?: return
        val identity = RenewalIdentity(active.owner, active.server, active.generation)
        runCatching { Api.myProviders(identity) }.onSuccess { data ->
            if (!hostCurrent() || !modelRecords.current(ticket, currentProviderScope())) return
            val out = mutableMapOf<String, JsonObject>()
            for (section in listOf("shared", "mine")) {
                ((data[section] as? JsonArray) ?: JsonArray(emptyList())).forEach { el ->
                    val o = el as? JsonObject ?: return@forEach
                    val rid = o["id"]?.jsonPrimitive?.contentOrNull ?: ""
                    if (rid.isNotEmpty()) out[rid] = o
                }
            }
            if (hostCurrent() && modelRecords.publish(ticket, currentProviderScope())) providerRecords = out
        }.onFailure { if (it is CancellationException) throw it }
    }
    fun loadProviderRecords() { scope.launch { loadProviderRecordsNow() } }

    /* 快照的唯一写口：只写「这一次成功拿到的东西」，绝不写半个状态。两处调用点在
     * loadModelsNow 与 refreshSessionsNow 的成功分支——失败时不覆盖旧快照，
     * 否则一次断网就会把上次的真值擦成空表（那正是要避免的"冷启动空白"）。 */
    fun persistStartupSnapshot() {
        synchronized(Prefs) {
            if (bootOwner.isEmpty() || !hostCurrent()) return
            val proof = providerProvenance
            val current = Prefs.requestIdentity()
            val sessionProof = sessionCatalog.provenFor(current) && current.owner == bootOwner
            val modelProof = proof != null && proof == currentProviderScope() && proof.owner == bootOwner
            if (!sessionProof && !modelProof) return
            var next = Prefs.snapshot(bootOwner).copy(owner = bootOwner)
            if (sessionProof) next = next.copy(sessions = sessions, sessionsOrigin = current.server)
            if (modelProof && proof != null) next = next.copy(models = providers,
                serverDefault = serverDefault, modelsOrigin = proof.server, modelsAdmin = proof.admin)
            Prefs.saveSnapshot(next)
        }
    }

    // ---------- 冷启动：模型清单 + 会话列表（网页 boot 的 loadModels/loadSessions） ----------
    suspend fun loadModelsNow(stillCurrent: (() -> Boolean)? = null) {
        if (!hostCurrent()) return
        if (stillCurrent?.invoke() == false) return
        val requestModelScope = currentProviderScope()?.takeIf { it.sameMountAs(bootProviderScope) } ?: return
        synchronized(Prefs) {
            if (requestModelScope != currentProviderScope() || !hostCurrent()) return
            if (providerProvenance != null && providerProvenance != requestModelScope) {
                providers = emptyList()
                serverDefault = null
                providerProvenance = null
                invalidateProviderRecords()
            }
        }
        val ticket = modelListReads.begin(requestModelScope) ?: return
        val identity = RenewalIdentity(requestModelScope.owner, requestModelScope.server, requestModelScope.generation)
        runCatching { Api.models(identity) }.onSuccess { r ->
            synchronized(Prefs) {
                if (!hostCurrent()) return
                if (requestModelScope != currentProviderScope()) return
                if (stillCurrent?.invoke() == false) return
                if (!modelListReads.publish(ticket, currentProviderScope())) return
                providers = r.models
                serverDefault = r.default
                providerProvenance = requestModelScope
                if (providers.none { it.id == Prefs.defaultProviderId && it.usable })
                    serverDefaultProvider()?.let { Prefs.defaultProviderId = it.id }
                // 预算迁移的挂点：清单回来才真正确定「那一位默认模型」——旧全局滑杆键
                // 只在这一刻被搬进按模型存的 map（map 已存在时是 no-op，见 Prefs）。
                Prefs.migrateContextBudget()
                // 清单到手即核对一次：服务端把某条上限调小过，本机预算跟着夹下来并说一声
                val clampedNow = reconcileBudgetCap(currentProvider()?.id ?: "", modelCapK())
                // 修复轮 I-2：这句清状态**不能无条件**。上一版这里是"同帧两次写"——
                // 上面 reconcileBudgetCap 刚把「上限降到了…」写进状态条，这里立刻写回空串，
                // 只有最后一次可见，那句提示等于从没说过。本轮它说过话就让它留在屏上
                // （状态条自己 6 秒收，见上面那条 LaunchedEffect(status)）。
                if (providers.any { it.usable } && !clampedNow) setStatus("")
                persistStartupSnapshot()
            }
        }.onFailure {
            if (it is CancellationException) throw it
            if (hostCurrent() && requestModelScope == currentProviderScope() &&
                modelListReads.current(ticket, currentProviderScope()) &&
                stillCurrent?.invoke() != false && !logoutIf401(it))
                setStatus(it.message ?: "", true)
        }
    }

    /* 模型卡的唯一写口（网页 saveModelCapabilities 的本机对位）：
     * PUT 是全量语义 ⇒ body 必须来自那条完整记录 + 这次要改的那几格；打哪扇门只由
     * 归属决定（shared → 管理员面 /v1/providers，否则自助面），can_edit=false 时界面
     * 只读、服务端仍二次校验，两边都不许省。
     * 成功后按「先记录、后清单」重读：反过来的话卡片会在新缓存落地之前自己再发一枪。 */
    fun saveModelCapabilities(id: String, patch: JsonObject) {
        val active = currentProviderScope()?.takeIf { it.sameMountAs(bootProviderScope) } ?: return
        if (!hostCurrent() || providerProvenance != active || !modelMenuOpen || !modelManage || modelCardOpen != id || modelSaving) return
        val item = providers.firstOrNull { it.id == id && it.can_edit } ?: return
        if (item.shared) return // #228: no native administrator reauthentication yet.
        val rec = providerRecords[id].takeIf { modelRecords.provenFor(active) }
        if (rec == null) {
            modelCardError = "没拿到这条模型的完整记录，保存已禁用：模型目录里没有 base_url，拿它 PUT 等于把上游地址洗掉。请先开一次「设置 → 模型服务」再回来。"
            return
        }
        val adminTarget = providerCapabilityScope(rec) == "admin"
        if (adminTarget != item.shared) return
        val body = runCatching { capabilityBody(rec, patch) }.getOrElse {
            modelCardError = it.message ?: "保存失败：模型记录不完整"; return
        }
        val expected = RenewalIdentity(active.owner, active.server, active.generation)
        val credential = Prefs.latestRenewalScope(expected)?.let { MessageScope(active.owner, active.server, it) }
        if (credential == null || currentProviderScope() != active) { modelCardError = "登录状态已变化，请刷新后重试。"; return }
        val menu = modelMenuGeneration
        fun currentSave() = hostCurrent() && currentProviderScope() == active
        fun sameMenu() = modelMenuOpen && menu == modelMenuGeneration
        modelSaving = true
        scope.launch {
            try {
                if (!currentSave() || !credential.current() || !modelRecords.provenFor(active) || providerRecords[id] != rec) return@launch
                if (adminTarget) Api.updateProvider(id, body, credential) else Api.updateMyProvider(id, body, credential)
                if (!currentSave()) return@launch
                invalidateProviderRecords()
                if (sameMenu()) {
                    if (modelCardOpen == id) modelCardError = ""
                    val label = rec["label"]?.jsonPrimitive?.contentOrNull ?: "这条模型"
                    modelSaved = id to "$label 的能力已保存"
                }
                loadProviderRecordsNow()
                loadModelsNow(stillCurrent = { currentSave() })
                if (currentSave()) reconcileBudgetCap(id, providers.firstOrNull { it.id == id }?.max_context_k ?: 0)
            } catch (ce: CancellationException) { throw ce }
            catch (e: Exception) {
                if (currentSave()) {
                    invalidateProviderRecords()
                    if (sameMenu() && modelCardOpen == id) modelCardError = e.message ?: "保存失败：服务端没给理由"
                }
            } finally { modelSaving = false }
        }
    }
    fun currentCatalog(ticket: SessionCatalogTicket) =
        hostCurrent() && sessionCatalog.current(ticket, Prefs.requestIdentity())
    fun publishCatalog(ticket: SessionCatalogTicket, fresh: List<SessionSummary>): Boolean =
        hostCurrent() && sessionCatalog.publish(ticket, fresh, Prefs.requestIdentity())
    suspend fun refreshSessionsNow(): String? {
        if (!hostCurrent()) return null
        val ticket = sessionCatalog.begin(Prefs.requestIdentity()) ?: return null
        return try {
            val fresh = Api.listSessions(ticket.identity)
            if (publishCatalog(ticket, fresh)) persistStartupSnapshot()
            null
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            if (!currentCatalog(ticket)) return null
            if (!logoutIf401(e)) e.message ?: "加载失败" else null
        }
    }
    fun refreshSessions() {
        scope.launch { refreshSessionsNow() }
    }

    fun drawerCurrent() = hostCurrent() && catalogIdentity == Prefs.requestIdentity()
    fun prepareSessionDelete(id: String): SessionDeleteIntent? {
        if (!drawerCurrent() || sessions.none { it.session_id == id }) return null
        val ticket = sessionCatalog.prepareDelete(id, catalogIdentity) ?: return null
        return SessionDeleteIntent(ticket, navigation.capture())
    }
    fun pendingSessionDelete(intent: SessionDeleteIntent): Boolean =
        drawerCurrent() && sessionCatalog.pendingDelete(intent.ticket, Prefs.requestIdentity()) &&
            sessions.any { it.session_id == intent.ticket.sessionId }
    suspend fun deleteConfirmedSession(intent: SessionDeleteIntent): String? {
        if (!pendingSessionDelete(intent)) return null
        val ticket = intent.ticket
        val credential = Prefs.latestRenewalScope(ticket.identity) ?: return "登录状态已变化，请重新登录。"
        val requestScope = MessageScope(ticket.identity.owner, ticket.identity.server, credential)
        if (!requestScope.current() || !sessionCatalog.claimDelete(ticket, Prefs.requestIdentity())) return null
        fun currentDelete() = drawerCurrent() && requestScope.current() &&
            sessionCatalog.deleting(ticket, Prefs.requestIdentity())
        try {
            if (!currentDelete()) return null
            Api.deleteSession(ticket.sessionId, requestScope)
            if (!currentDelete()) return null
            if (!sessionCatalog.completeDelete(ticket, sessions, Prefs.requestIdentity()) { it.session_id }) return null
            if (intent.shouldResetSelection(navigation, Prefs.requestIdentity())) {
                swappedOnce = true
                sessionEpoch++
                sessionId = ""; Prefs.lastSessionId = ""; messages = emptyList()
                sessionLoading = false
            }
            persistStartupSnapshot()
            refreshSessions()
            return null
        } catch (ce: CancellationException) {
            throw ce
        } catch (e: Exception) {
            return if (currentDelete()) e.message ?: "删除失败" else null
        } finally {
            sessionCatalog.finishDelete(ticket)
        }
    }
    // 离开任务中心后重读聊天里的问题，避免另一处仍保留已经答过的卡片。
    var inTaskCenter by remember(identityId) { mutableStateOf(false) }
    LaunchedEffect(settingsPage, identityId) {
        val wasOpen = inTaskCenter
        inTaskCenter = settingsPage == "tasks"
        if (wasOpen && !inTaskCenter) refreshTaskCard()
    }
    LaunchedEffect(Unit) {
        // 三路互不依赖：各发各的，谁先回来谁先落，不让任务卡读接口把模型清单挡住。
        // 各自的 401/错误处理仍在 loadModelsNow / refreshSessionsNow / refreshTaskCard 里。
        coroutineScope {
            launch { loadModelsNow() }
            launch { refreshSessionsNow() }
            launch { refreshTaskCard() }
        }
    }

    // switchSession：getSession 拉全量消息（含服务端留存的附件条目）
    fun openSession(id: String) {
        if (!drawerCurrent()) return
        val mayResolveMutationLock = !busy && !preparingSend
        val ticket = navigation.beginRead(id)
        swappedOnce = true   // v0.36.1 动效：从这一次起切换才走「挤入卡片」转场
        Prefs.lastSessionId = id
        editingIndex = null; editingDraft = null
        // Correct original generation and preserve confirmed-401 recovery.
        val repository = SessionReadRepository<UiMsg> { request ->
            val d = Api.getSession(request.sessionId, catalogIdentity)
            SessionReadResult(d.session_id, d.messages.map { m ->
                UiMsg(m.role, m.content, m.message_id, m.model,
                    attachments = (m.attachments ?: emptyList())
                        .map { AttItem(it.id, it.name, it.kind, it.size) },
                    trace = traceFromStored(m.trace), messageRef = m.message_ref,
                    reaction = m.reaction, replyTo = m.reply_to)
            })
        }
        scope.launch {
            when (val outcome = navigation.load(ticket, repository, ::drawerCurrent)) {
                SessionReadOutcome.Applied -> {
                    // A read begun while a PUT is pending cannot settle that operation.
                    if (mayResolveMutationLock && drawerCurrent() &&
                        navigation.current(ticket, ::identityCurrent)) {
                        val current = turnScope()
                        outgoingPreflight.resolveHistory(current, current, id, verifiedSettled = true)
                    }
                    suggestionReady = messages.lastOrNull()?.let { Triple(id, ticket.epoch, it.localId) }
                    if (outgoingPreflight.historyLocked(turnScope())) historyWriteStatus()
                    else if (status.startsWith("会话历史未确认")) setStatus("")
                }
                SessionReadOutcome.MismatchedSession -> historyWriteStatus()
                is SessionReadOutcome.Failed -> {
                    if (!logoutIf401(outcome.error)) setStatus(outcome.error.message ?: "", true)
                }
                SessionReadOutcome.Stale -> Unit
            }
        }
    }

    // 抽屉拉开时先显示已预取的列表，再由抽屉自己后台刷新；这里只通知它刷新。
    LaunchedEffect(drawerState.currentValue) {
        if (drawerState.currentValue == DrawerValue.Open) drawerTick++
    }

    // 贴底跟随：流式期间对齐网页 paint()（app.js:1556）——本来贴底才滚，上翻阅读不被打断。
    //
    // v0.28 把"贴底"的算法从"最后一项高出视口的部分"换成**顶到滚动边界**
    // （scrollToItem(last, MAX_SCROLL_OFFSET)）：旧算法拿上一帧量到的高度算 offset，
    // 而落定的那一拍消息条目还会**事后长高**——操作行（复制/编辑/重新生成/删除）
    // 要等 streaming 标记落下才挂出来。高度一变，按旧高度贴的底就把条目尾巴推进了
    // 输入卡后面（真机反馈「输入框老是挡着上面的输出」，截图里操作行被切掉半截）。
    // 越界的 offset 会被 LazyList 夹到最大滚动位置——"贴到最底"从此不依赖高度测量，
    // 量多高都贴得实。落定分支的退出判据也换成结果导向：最后一项底边已经进了视口
    // 才算贴完（v0.28 当时是随帧重贴直到那一刻、上限 24 帧；v0.36.1 收敛成
    // "下一帧量一次、没进视口才补一发"，切会话整屏替换不再背着循环跑）。
    // v0.29.0 过程面板与贴底的共存：面板长高搭的是 content 帧重跑的顺风车；落定那一拍
    // 的无条件顶到底会把整块过程连同答案尾行一起送回眼前；生成中分支自带「只有近底才
    // 跟」闸门，上翻阅读不被打断。
    // v0.29.2 改判：顺风车没了。服务端把思考帧改成即产即发之后，"只想不说"的那几十秒
    // 里 streamText 一直是空串——面板在长高、列表却一动不动，最新那几行思考始终在视口
    // 外，用户看到的仍然是"憋半天没动静"。所以跟着面板的**变化量**重跑这条效果：
    // 步数与思考总字数。为什么不拿 streamTrace 列表本身当 key——连续思考是就地并进最后
    // 一步的（30 个分片不许变 30 行），列表身份不变，那样 key 永不触发，等于没修。
    // 贴底/夹边界的判据一个字没动（test_settled_bottom_and_title_ink 钉的就是那部分），
    // 生成中分支的近底闸门继续挡住"每个 token 把上翻阅读的人拽回底部"。
    // v0.39 性能 A 包再改判：跟随的一半拆出去独立成 LaunchedEffect(streamActive) 的
    // 80ms 环（下面紧跟着那条），这里的 key 从 streamText 换成 streamActive——
    // 组合期逐 token 读正文本身就是病根，面板变化量（步数 + 思考总字数）留在 key 里
    // 继续叫醒"落定"那一支的判据重估；落定分支照旧在协程内读 streamText == null。
    LaunchedEffect(messages.size, streamActive, streamTraceStats.size, streamTraceStats.chars) {
        val first = listState.layoutInfo
        val total = first.totalItemsCount
        if (total == 0) return@LaunchedEffect

        if (streamText == null && !busy) {
            // 落定：无视中途上翻，把答案的最后一行送回眼前（对齐网页 renderMessages
            // 的无条件 scrollTop=scrollHeight）。
            // v0.36.1 改判：从前这里是一条最多 24 帧的随帧重贴循环，而切会话
            // messages 整屏替换那一拍也会触发它——一进会话就要连贴十几帧的"回底"，
            // 正是首帧观感卡顿的组成部分。收敛成"先把最后一项拉进视口，下一帧量一次"。
            // v0.36.1 审查批再收敛半步：只量一次的话，操作行/图片在量过之后才长高时，
            // 尾巴还是可能再藏进输入卡。改成【有界】短校正：最多
            // MAX_BOTTOM_CORRECTIONS(=3) 轮帧检，每轮量一次底边、没进视口才补一发
            // 夹边界；最后一项已经不在视口里（用户上翻走开）就立刻收手，不跟他抢滚动。
            // 有界性证据（静态锁钉死，见 test_native_ui_smoothness_v0361）：整个落定
            // 分支只有这一枚 repeat(MAX_BOTTOM_CORRECTIONS)，没有 while、没有别的
            // repeat——计数器轮数写死在常量里，不随布局结果续期，绝不是 24 帧循环复活。
            listState.scrollToItem(total - 1, 0)
            repeat(MAX_BOTTOM_CORRECTIONS) {
                withFrameNanos { }
                val now = listState.layoutInfo
                val t = now.totalItemsCount
                if (t == 0) return@LaunchedEffect
                val last = now.visibleItemsInfo.lastOrNull { it.index == t - 1 }
                // 1.6.8 的 ListItemInfo 没有 .end：底边就是 offset + size。
                if (last == null) return@LaunchedEffect   // 已离近底：这轮校正不归它管
                if (last.offset + last.size <= now.viewportEndOffset) return@LaunchedEffect
                listState.scrollToItem(t - 1, MAX_SCROLL_OFFSET)
            }
        }
    }

    // v0.39 性能 A 包：流式跟随独立环——起流（streamActive=true）时开跑，每轮先
    // delay(STREAM_FOLLOW_MS) 再判"近底"：只有本来就在底部附近（lastVisible >=
    // total-2，与搬走前同一道闸）才把列表顶到滚动边界；**无变化不滚**（见下）。
    // streamText 在这里是
    // **协程内**读取（退出条件），不是组合期 key；收尾那拍 streamActive 翻假，
    // LaunchedEffect 重入、循环条件不成立即退——面板长高的"只想不说"阶段由这环
    // 覆盖（streamText 是空串而非 null，条件成立），不再借落定效果的顺风车。
    // v0.39 修复批：环只在"这一拍真的变了"时才滚。孤儿流场景——用户从 A 切到 B
    // 后 A 的流静默（没有帧触发孤儿清扫，streamText 仍是 A 的旧串、streamActive
    // 仍真），没有这道比较时环会在 B 上每 80ms 滚一次底、劫走用户的滚动位置。
    // 判据是记住上一拍的（正文长度, 过程步数, 思考总字数），三者都没变就
    // continue；变了才更新标记、再走近底闸门。两个形状细节：初值取环启动那一刻
    // （streamText 此刻可能是 null，故 ?: -1），起流第一拍不白滚；标记更新排在
    // 近底判断**之前**——用户上翻时也算"已看见这次变化"，不在他回到底部后补滚。
    LaunchedEffect(streamActive) {
        var lastTextLen = streamText?.length ?: -1
        var lastTraceSize = streamTrace.size
        var lastTraceChars = streamTrace.sumOf { it.text.length }
        while (streamActive && streamText != null) {
            delay(STREAM_FOLLOW_MS)
            val text = streamText.orEmpty()
            val traceSize = streamTrace.size
            val traceChars = streamTrace.sumOf { it.text.length }
            if (text.length == lastTextLen && traceSize == lastTraceSize &&
                traceChars == lastTraceChars)
                continue
            lastTextLen = text.length
            lastTraceSize = traceSize
            lastTraceChars = traceChars
            val info = listState.layoutInfo
            val total = info.totalItemsCount
            if (total == 0) continue
            val lastVisible = info.visibleItemsInfo.lastOrNull()?.index ?: -1
            if (lastVisible < total - 2) continue
            listState.scrollToItem(total - 1, MAX_SCROLL_OFFSET)
        }
    }

    // v0.28：贴底与否——最后一项的底边在不在视口里。悬浮「跳到底部」小箭头据此
    // 出现/收起；上面的贴底逻辑每帧也靠同一判据收工，两处共用一份真相。
    var atBottom by remember { mutableStateOf(true) }
    LaunchedEffect(listState) {
        snapshotFlow {
            val i = listState.layoutInfo
            val t = i.totalItemsCount
            if (t == 0) true
            else (i.visibleItemsInfo.lastOrNull { it.index == t - 1 }
                ?.let { it.offset + it.size <= i.viewportEndOffset } ?: false)
        }.collect { atBottom = it }
    }

    // 复制提示 1.5s 后回到「复制」（网页 setTimeout 同语义）
    LaunchedEffect(copyTip) {
        val tip = copyTip ?: return@LaunchedEffect
        delay(1500)
        if (copyTip == tip) copyTip = null
    }

    // Result is scoped at launch, not when the external picker returns.
    val attachmentIdentity = remember(navigationStore) { Prefs.requestIdentity() }
    val pickerSlot = remember(navigationStore) { ExternalInputSlot<AttachmentLaunch>() }
    val cameraSlot = remember(navigationStore) { ExternalInputSlot<AttachmentLaunch>() }
    DisposableEffect(pickerSlot, cameraSlot) {
        onDispose { pickerSlot.dispose(); cameraSlot.dispose() }
    }
    fun attachmentCurrent(ticket: AttachmentLaunch) =
        navigation.current(ticket.navigation, ::identityCurrent) &&
            ticket.scope.renewal?.identity == attachmentIdentity && ticket.scope.current()
    fun beginAttachment(slot: ExternalInputSlot<AttachmentLaunch>, launch: () -> Unit) {
        val ticket = AttachmentLaunch(navigation.capture(), Api.messageScope(identityId, navigationServer))
        if (!attachmentCurrent(ticket) || !slot.begin(ticket)) return
        try { launch() } catch (e: Exception) {
            slot.cancel(ticket)
            if (attachmentCurrent(ticket)) setStatus("无法打开附件选择：" + e.message, true)
        }
    }
    fun uploadPicked(ticket: AttachmentLaunch, failure: String, read: () -> AttachmentPayload) {
        if (!attachmentCurrent(ticket)) return
        scope.launch {
            try {
                val payload = withContext(Dispatchers.IO) {
                    if (!ticket.scope.current()) throw CancellationException("attachment scope changed")
                    read()
                }
                if (!attachmentCurrent(ticket)) return@launch
                val u = Api.upload(payload.bytes, payload.name, payload.mime, ticket.scope)
                if (attachmentCurrent(ticket)) pending = pending + AttItem(u.id, u.name, u.kind, u.size)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                if (attachmentCurrent(ticket)) setStatus(failure + e.message, true)
            }
        }
    }
    val picker = key(navigationStore) {
        rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
            val ticket = pickerSlot.consume()
            if (uri != null && ticket != null) uploadPicked(ticket, "附件上传失败：") {
                val bytes = ctx.contentResolver.openInputStream(uri)?.use { it.readBytes() }
                    ?: throw Exception("读取附件失败")
                var name = "file.bin"
                ctx.contentResolver.query(uri,
                    arrayOf(android.provider.OpenableColumns.DISPLAY_NAME), null, null, null)
                    ?.use { c -> if (c.moveToFirst()) name = c.getString(0) ?: name }
                AttachmentPayload(bytes, name, ctx.contentResolver.getType(uri) ?: "application/octet-stream")
            }
        }
    }
    val camera = key(navigationStore) {
        rememberLauncherForActivityResult(ActivityResultContracts.TakePicturePreview()) { bmp ->
            val ticket = cameraSlot.consume()
            if (bmp != null && ticket != null) uploadPicked(ticket, "拍照上传失败：") {
                val out = java.io.ByteArrayOutputStream()
                if (!bmp.compress(android.graphics.Bitmap.CompressFormat.JPEG, 90, out)) throw Exception("读取照片失败")
                AttachmentPayload(out.toByteArray(), "camera.jpg", "image/jpeg")
            }
        }
    }

    // ---------- 持久化与出站（app.js replaceMessages / outbound 的原生对位） ----------
    /** 返回是否落到了服务端。true 也涵盖"本地草稿会话根本没 id"——那没什么可落。 */
    suspend fun persist(list: List<UiMsg>, messageScope: MessageScope): Boolean {
        if (!messageScope.current() || !allowHistoryWrite()) return false
        if (sessionId.isEmpty()) return true
        val ticket = navigation.capture()
        return try {
            // trace 必须随行回写：整份历史是 PUT 全量替换，这一句不带 trace，
            // 每一次保存都会把服务端落好的过程留痕抹平（v0.29.0 落盘回放）。
            Api.replaceMessages(ticket.sessionId, list.filter { !it.transient }
                .map { StoredMessage(it.role, it.content, it.messageId, it.model,
                    trace = traceToJson(it.trace), message_ref = it.messageRef) }, messageScope)
            if (!messageScope.current() || !navigation.current(ticket, ::identityCurrent)) return false
            NetMinder.noteSuccess()
            true
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            if (!messageScope.current() || !navigation.current(ticket, ::identityCurrent)) return false
            NetMinder.noteFailure(e)
            when {
                logoutIf401(e) -> false
                // 7.1-4 多端场景：会话在别的端被删了。提示后会话刷新——
                // 回空态重开，绝不让用户对着一条不存在的会话继续编辑重试。
                e is ApiException && e.status == 404 -> {
                    setStatus("这个会话已在其他端被删除，已为你刷新", true)
                    sessionEpoch++   // v0.36.1：这条会话已经没了，在途的读取/落地一并作废
                    sessionId = ""
                    Prefs.lastSessionId = ""
                    messages = emptyList()
                    sessionLoading = false
                    editingIndex = null; editingDraft = null
                    val resetTicket = navigation.capture()
                    val listTicket = sessionCatalog.begin(Prefs.requestIdentity())
                    if (listTicket != null) runCatching { Api.listSessions(listTicket.identity) }.onSuccess {
                        if (navigation.current(resetTicket, ::identityCurrent)) publishCatalog(listTicket, it)
                    }
                    false
                }
                else -> { setStatus("同步到服务端失败：" + e.message, true); false }
            }
        }
    }

    // Only adopt server refs if the complete persisted history matches the local snapshot.
    // A concurrent edit/other device append must not attach a different message's ref.
    suspend fun refreshMessageMetadata(canonicalReplyScope: MessageScope? = null,
                                       scopedRead: MessageScope? = null): Boolean {
        if (!hostCurrent()) return false
        val sid = sessionId
        val epoch = sessionEpoch
        val requestScope = canonicalReplyScope ?: scopedRead ?: Api.messageScope(identityId, Prefs.baseUrl)
        val snapshot = messages.filter { !it.transient }
        if (sid.isBlank() || (canonicalReplyScope == null && metadataRefreshBlocked)) return false
        val detail = runCatching { Api.getMessageMetadata(sid, requestScope) }.getOrNull() ?: return false
        if (!hostCurrent() || !requestScope.current() || sid != sessionId || epoch != sessionEpoch ||
            detail.session_id != sid) return false
        // A quoted turn is already persisted by the server, including attachment text.
        // Take canonical history directly rather than replacing it with the local approximation.
        if (canonicalReplyScope != null) {
            messages = detail.messages.map { m ->
                UiMsg(m.role, m.content, m.message_id, m.model,
                    attachments = (m.attachments ?: emptyList()).map { AttItem(it.id, it.name, it.kind, it.size) },
                    trace = traceFromStored(m.trace), messageRef = m.message_ref,
                    reaction = m.reaction, replyTo = m.reply_to)
            }
            awaitingReplySync = false
            metadataRefreshBlocked = false
            return true
        }
        if (messages.filter { !it.transient } != snapshot) return false
        val match = matchMessageMetadata(
            snapshot.map { MessageMetadataIdentity(it.role, it.content, it.messageId, it.messageRef) },
            detail.messages.map { MessageMetadataIdentity(it.role, it.content, it.message_id, it.message_ref) }
        )
        if (match == null) {
            // Proven disagreement: stop using this stale positional snapshot for metadata.
            // Reopening the session restores authoritative rows and resets the scope.
            metadataRefreshBlocked = true
            // The same stale snapshot is also unsafe for the legacy whole-history PUT.
            historyWriteStatus()
            messages = messages.map {
                if (it.transient) it else it.copy(messageRef = null, reaction = null, replyTo = null)
            }
            composerVm.reply.clearCurrent(currentQuoteOrigin())
            return false
        }
        val metadata = detail.messages.zip(snapshot).mapIndexed { index, (remote, local) ->
            local.localId to if (match[index]) remote else null
        }.toMap()
        messages = messages.map { local ->
            if (local.transient) local else {
                val remote = metadata[local.localId]
                local.copy(messageRef = remote?.message_ref, reaction = remote?.reaction, replyTo = remote?.reply_to)
            }
        }
        currentReply()?.let { selected ->
            if (messages.none { it.messageRef == selected.target.message_ref }) composerVm.reply.clear(selected)
        }
        return true
    }

    /* 轻量整理与发送的同一份切片：先按本会话的 drop 从最早处切掉，再滤空/瞬时条。
     * clientCtx 与 outboundMsgs 各自 .drop( 同一张 contextDropBySession 的同一个数——
     * 两边各维护一套 offset 迟早分叉（网页 Task 4 的同一教训）。 */
    fun clientCtx(persona: String = Prefs.persona(sessionId)): ClientCtx {
        val drop = contextDropBySession[sessionId] ?: 0
        val msgs = messages.drop(drop).filter { it.content.isNotEmpty() && !it.transient }
            .map { ChatMessageDto(it.role, it.content) }
        val personaTokens = if (persona.isNotEmpty()) Api.estimateTokens(persona) + 4 else 0
        val historyTokens = msgs.sumOf { Api.estimateTokens(it.content) + 4 }
        return ClientCtx(personaTokens, historyTokens, msgs, persona)
    }

    /** 实发组装：drop 之后按「这个模型的」预算截断（Prefs.contextBudgetK(pid)），
     *  读数侧对模型上限的 min 由 Api.outbound 那层防线兜住。K→token 的 ×1000 在 Api 内。 */
    fun outboundMsgs(providerId: String): List<ChatMessageDto> {
        val drop = contextDropBySession[sessionId] ?: 0
        return Api.outbound(messages.drop(drop)
            .filter { it.content.isNotEmpty() && !it.transient }
            .map { ChatMessageDto(it.role, it.content) },
            Prefs.persona(sessionId), Prefs.contextBudgetK(providerId), modelCapK())
    }

    /** 环与账本的读数（token 原值算，K 只为显示）：与 outboundMsgs 同一条 drop、
     *  同一个 pid（currentProvider 是唯一来源）；校准锚点吃「会话:模型」那一份 usage。 */
    fun contextRingInfo(ctx: ClientCtx, inputTokens: Int): ContextRingInfo {
        ringTick   // 预算写在 SharedPreferences 里，快照看不见：每次落笔手动敲一拍
        val cm = currentProvider()
        val pid = cm?.id ?: Prefs.defaultProviderId
        val known = ctx.personaTokens + ctx.historyTokens          // token 原值
        val last = lastUsageByKey["$sessionId:$pid"]
        val lastClient = lastClientKByKey["$sessionId:$pid"] ?: 0
        val used = Api.calibrateUsedK(known, last?.prompt_tokens ?: 0, lastClient)
        val capK = modelCapK()
        val budgetK = if (cm != null) minOf(Prefs.contextBudgetK(pid), capK) else 0
        val budgetTokens = maxOf(1, budgetK * 1000)                // K → token：显式换算
        val pct = if (cm == null) 0 else minOf(100, used * 100 / budgetTokens)
        return ContextRingInfo(
            available = cm != null,
            modelName = cm?.name ?: "",
            providerId = pid,
            personaTokens = ctx.personaTokens,
            historyTokens = ctx.historyTokens,
            inputTokens = inputTokens,
            knownTokens = known,
            usedTokens = used,
            usedK = Math.round(used / 1000.0).toInt(),  // token → K：显示口径显式换算
            residualTokens = Api.contextSegments(used, ctx.personaTokens,
                ctx.historyTokens, inputTokens),
            budgetK = budgetK,
            capK = capK,
            pct = pct,
            hasUsage = last != null,
            lastPromptTokens = last?.prompt_tokens ?: 0,
            lastClientTokens = lastClient,
            dropped = contextDropBySession[sessionId] ?: 0,
        )
    }

    /* 轻量整理：按当前模型的预算算出要吐掉几条最早的历史，条数累加进本会话的 drop。
     * 只改这张表，绝不删 messages——历史原文是用户资产；outboundMsgs/clientCtx 都读
     * 同一张表，所以省下来的每一 K 都是真不发出去的。 */
    fun applyContextTidy() {
        val cm = currentProvider() ?: return
        val ctx = clientCtx()
        val kept = Api.dropOldestToBudget(ctx.msgs, Prefs.contextBudgetK(cm.id) * 1000)
        val dropped = maxOf(0, ctx.msgs.size - kept.size)
        if (dropped <= 0) {
            setStatus("已在预算内，无需整理")
            return
        }
        contextDropBySession[sessionId] = (contextDropBySession[sessionId] ?: 0) + dropped
        setStatus("已从本轮发送移除最早 $dropped 条；历史原文未动")
    }

    /** 恢复：本会话的整理清零，下一轮发送重新带上全部历史。 */
    fun resetContextTidy() {
        if ((contextDropBySession[sessionId] ?: 0) == 0) {
            setStatus("本轮没有整理过，无需恢复")
            return
        }
        contextDropBySession.remove(sessionId)
        setStatus("已恢复本轮全部历史")
    }

    /* app.js ensureSession：会话不在清单里（或压根还没有）才建一条，model 记当前 provider。 */
    suspend fun ensureSession(onCreatedForSend: ((String) -> Boolean)? = null,
                              requestCurrent: () -> Boolean = { true }): Boolean {
        if (!requestCurrent() || !allowHistoryWrite()) return false
        if (!drawerCurrent()) return false
        if (sessionId.isNotEmpty() && sessions.any { it.session_id == sessionId }) return true
        // A paid outgoing intent tied to a nonempty session must not silently
        // become a different session merely because the local list is stale.
        if (onCreatedForSend != null && sessionId.isNotEmpty()) {
            setStatus("会话尚未确认，请重新打开会话后发送，草稿已保留", true)
            return false
        }
        val ticket = navigation.capture()
        if (!drawerCurrent()) return false
        val creation = sessionCatalog.beginCreation(catalogIdentity) ?: return false
        fun currentCreation() = drawerCurrent() && sessionCatalog.creating(creation, Prefs.requestIdentity())
        return try {
            if (!currentCreation() || !requestCurrent() || !navigation.current(ticket, ::identityCurrent)) return false
            val created = Api.createSession(currentProvider()?.id, creation.identity)
            if (!requestCurrent() || !navigation.current(ticket, ::identityCurrent)) return false
            if (!currentCreation()) return false
            if (created.session_id.isBlank()) {
                setStatus("会话创建结果未确认，请刷新会话列表", true)
                return false
            }
            if (onCreatedForSend != null && !onCreatedForSend(created.session_id)) return false
            val summary = SessionSummary(created.session_id, created.title, created.created_at, created.model)
            if (!sessionCatalog.recordCreated(creation, sessions, summary, Prefs.requestIdentity()) { it.session_id }) return false
            sessionId = created.session_id
            Prefs.lastSessionId = created.session_id
            messages = emptyList()
            val createdTicket = navigation.capture()
            persistStartupSnapshot()
            try {
                if (!currentCreation()) return false
                val listTicket = sessionCatalog.begin(creation.identity) ?: return false
                val fresh = Api.listSessions(listTicket.identity)
                if (!requestCurrent() || !navigation.current(createdTicket, ::identityCurrent)) return false
                if (!currentCreation()) return false
                if (publishCatalog(listTicket, fresh)) persistStartupSnapshot()
            } catch (e: CancellationException) {
                throw e
            } catch (_: Exception) {
                // The new session is already created: list refresh is best effort.
            }
            if (!currentCreation()) return false
            requestCurrent() && navigation.current(createdTicket, ::identityCurrent)
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            if (!requestCurrent() || !navigation.current(ticket, ::identityCurrent)) return false
            if (!currentCreation()) return false
            NetMinder.noteFailure(e)
            if (!logoutIf401(e)) setStatus("会话创建失败：" + e.message, true)
            false
        } finally {
            sessionCatalog.finishCreation(creation)
        }
    }

    /* app.js pullFromHistory (retired on Android). Unknown stream result: do not infer a turn from the latest assistant in
     * history. The user may explicitly reopen the session for an authoritative
     * GET, but this read is not proof that an earlier run finished. */
    /* ---------------- runStream（app.js send/runStream 的移植 · v0.25 安卓 T2.4/T2.5/T2.8） ----------------
     * content 增量 → 局部气泡重画；done 收尾按 status 分流：
     *   completed → 落 message_id/model；cancelled → 半截 +「（已停止生成）」照样落本地并持久化；
     *   cannot_resume → 不重发，去会话历史取回这一轮已落库的最终答案；
     * error 帧（模型真故障）→ ⚠️ 占位气泡，不重发、不取历史；
     * 流非正常结束（断线）→ Api.streamChat 内核里带 Last-Event-ID 续播，续不上/到上限抛
     * StreamNeedHistoryException → 去会话里取回。**绝不回头 POST /v1/chat 重发整轮**——
     * 老代码 `retryable → Api.chat(payload)` 那一手正是断线/退后台时再付一次钱、再落一条
     * 一样助手消息的病根。停止 = 先打服务端 cancel（run_id 来自 onRun），本地取消只是兜底。 */
    /* 接力触发槽：Kotlin 局部函数不能前向引用，streamInto 够不到后面才定义的
     * maybeRelay/sendNow——先声明空槽，sendNow/maybeRelay 全部就位后再接线。 */
    var afterStreamEnd: (String, Int, Boolean, Boolean, TurnTicket) -> Unit = { _, _, _, _, _ -> }
    fun streamInto(replyRef: String? = null, replyScope: MessageScope? = null,
                   preparation: TurnTicket? = null, onAccepted: (() -> Unit)? = null,
                   onUndispatched: (() -> Unit)? = null,
                   queuedDispatch: RelayDispatch<QueuedMsg, QueueOrigin>? = null,
                   requestIdentity: RenewalIdentity = Prefs.requestIdentity(),
                   runScope: MessageScope = replyScope ?: Api.messageScope(identityId, navigationServer)): Boolean {
        if (!allowHistoryWrite() || busy || !scope.isActive) return false
        val navigationAtSend = navigation.capture()
        if (!navigation.current(navigationAtSend, ::identityCurrent) ||
            requestIdentity != Prefs.requestIdentity() || !runScope.current() || replyScope?.current() == false) return false
        val operation = preparation ?: outgoingPreflight.reserve(turnScope(), historyReady = true, foreground = true)
            ?: return false
        if (!outgoingPreflight.beginOpening(operation, turnScope())) {
            outgoingPreflight.abandonPreparation(operation)
            return false
        }
        val prelaunch = StreamPrelaunchBoundary()
        val historyBefore = messages
        val replySyncBefore = awaitingReplySync
        fun originalCurrent() = requestIdentity == Prefs.requestIdentity() &&
            navigation.current(navigationAtSend, ::identityCurrent) && hostCurrent()
        fun abortUnstarted() {
            prelaunch.abortUnstarted({ outgoingPreflight.abortOpeningBeforeTransport(operation) }) { entered ->
                if (entered && originalCurrent()) {
                    messages = historyBefore
                    awaitingReplySync = replySyncBefore
                    metadataRefreshBlocked = true
                    relayQueue.pause(queueKeyOf(navigationAtSend.sessionId))
                    runCatching { onUndispatched?.invoke() }
                    setStatus("本轮未启动，请重新打开会话确认。草稿已尽量保留。", true)
                }
            }
        }
        try {
        scope.launch(start = CoroutineStart.UNDISPATCHED) {
            val ownJob = checkNotNull(coroutineContext[Job])
            // v0.36.1 发版前审查批：runStream 主落点的跨会话守卫（同 openSession /
            // pullFromHistory 的机制，扣的换成发流这一刻的请求号与会话 id）。用户从 A
            // 切到 B 之后，A 这一枪的流式回答绝不能 append 进 B 的 messages、更不能
            // persist 回 B——不匹配的帧与终局落地整包丢弃。
            // 有意不硬断仍在跑的流：本地 cancel 会改服务端的轮次走向（cancel 与任其
            // 跑完是两笔账），计费语义不动。A 的这轮由服务端照常收尾落库，用户回到 A
            // 经 openSession 取回——这是"先不落错会话"下的可接受最小行为。
            val epochAtSend = navigationAtSend.epoch
            val sidAtSend = navigationAtSend.sessionId
            val control = try {
                actions.begin(runScope, ownJob, sidAtSend, epochAtSend)
            } catch (e: CancellationException) {
                abortUnstarted()
                throw e
            } catch (_: Exception) {
                abortUnstarted()
                return@launch
            }
            try {
                if (!originalCurrent() || !runScope.current()) return@launch
                prelaunch.invokeAccepted(onAccepted)
                if (!originalCurrent() || !runScope.current()) return@launch
                if (!prelaunch.markStarted {
                    outgoingPreflight.markLegacyTransportStarted(operation) {
                        queuedDispatch == null || relayDispatch.accept(queuedDispatch)
                    }
                }) return@launch
            } catch (e: CancellationException) {
                throw e
            } catch (_: Exception) {
                return@launch
            } finally {
                if (!prelaunch.started) {
                    actions.end(control)
                    abortUnstarted()
                }
            }
            // Same-generation credential renewal may happen after the stream is consumed.
            // UI authority is the original noncredential generation + navigation ticket;
            // transport alone uses the original strict credential scope.
            fun sameIdentity() = requestIdentity == Prefs.requestIdentity() && runScope.identityCurrent() && hostCurrent()
            fun mine() = navigation.current(navigationAtSend, ::identityCurrent) && sameIdentity()
            val acc = StringBuilder()
            // One reducer per run, never shared across navigation generations.
            val traceBuffer = StreamTraceBuffer()
            fun settledTrace(): List<TraceItem> = traceBuffer.settledTrace()
            // 面板开合：用户点过就带走他的选择；没点过，落定即自动折叠。
            fun settledExpanded(): Boolean = streamUi.settledExpanded()
            var doneId: String? = null
            var doneModel: String? = null
            var doneStatus: String? = null
            var sawCancelled = false
            var sawCannotResume = false
            var doneFullText = ""
            var failed = false
            var failMsg = ""
            var stopped = false
            var needHistory = false
            // 错帧只扫一次屏：孤儿流的临时气泡不必每帧都清一遍
            var staleSwept = false
            // v0.39 性能 A 包：发布 ticker（try 内启动、finally 先 cancel 再清槽）。
            var publishJob: Job? = null
            // v0.39 修复批：pid/atts/payload 的构造三行整体挪进 try 内的第一段。
            // 留在 try 外时任一抛错（provider 恰好被删、消息体形状意外）都会绕过
            // catch/finally——busy、streamText、streamActive 永久卡在真值上：busy
            // 是发消息的闸，streamActive 还把上面的跟随环钉死在空转。构造仍排在
            // publishJob = launch 之前：payload 抛错时 ticker 还没起来，不会留下孤儿快照。
            try {
                streamUi.begin()
                setStatus("生成中…")
                val pid = currentProvider()?.id
                // v0.39.x 驾驶舱：出发锚点——usage 与校准 clientK 都只写给「出发时那个
                // 会话+模型」的账（Done 分支过 mine() 闸才落）；预算与 payload 的 provider
                // 同源（currentProvider 是唯一来源），各读各的必分叉。
                val usageKey = "$sidAtSend:${pid.orEmpty()}"
                val clientKAtSend = clientCtx().let { it.personaTokens + it.historyTokens }
                val atts = messages.lastOrNull { it.role == "user" }?.attachments
                    ?.map { it.id } ?: emptyList()
                // 档位这一格走发送路径上那同一个闸（pid 与它读的是同一条 currentProvider()
                // 记录，两次读数中间没有挂起点，不会分叉）。空串在这里转成 null——
                // Api.chatPayload 的 obj() 跳过 null 键，于是"不发"是整格省略而不是发个空值。
                val payload = Api.chatPayload(pid, pid, outboundMsgs(pid.orEmpty()), atts, sidAtSend,
                    thinkingLevelForSend(currentProvider()).takeIf { it.isNotEmpty() }, replyTo = replyRef)
                // v0.39 性能 A 包：content 帧不再逐条写 streamText——只进 acc；屏上由
                // 这条 40ms 的 ticker 发布最新快照（无变化不写，省一次整页重组）。
                // mine() 为假立刻停笔：A 的孤儿流不许把字画到 B 的卡上——守卫比"照发"
                // 多花的这一行，正是会话切换竞态的旧账（v0.36.1 审查批同一判据）。
                publishJob = launch {
                    val snapshots = AppendOnlySnapshot()
                    while (isActive) {
                        delay(STREAM_PUBLISH_MS)
                        if (!mine()) break
                        val snapshot = snapshots.next(acc) ?: continue
                        if (snapshot != streamText) streamUi.publishText(snapshot)
                    }
                }
                Api.streamChat(payload,
                    // 断线重连那句人话直接落状态条——但只对号的那一拍才落，
                    // 切了会话就不许再占用 B 屏幕上的状态行。
                    onStatus = { statusText ->
                        // Upstream flowOn(IO): only Main owns Compose/navigation state.
                        scope.launch { if (actions.current(control) && mine()) setStatus(statusText) }
                    },
                    // run_id 不设守卫是刻意的：它是「停止」要打的那一枪的靶子，不是
                    // 画面/持久化落点。认下最新 run_id，用户切了会话按停止也够得着
                    // 真在跑的那条服务端 run，计费语义不变。
                    messageScope = runScope,
                    onRun = {
                        // Publish immediately on IO, without reading Compose or navigation.
                        if (runScope.identityCurrent()) actions.observeRun(control, it)
                    }
                ).collect { ev ->
                    // 流式期间切了会话：这一帧整包丢弃，屏上/list/状态行一概不碰；
                    // 头一帧对不上号时顺手把这一轮挂在屏上的临时气泡与过程撤下，
                    // 别让 A 的半截字继续画在 B 的卡上（B 的卡是 live 的，读的就是
                    // 这些全局临时槽）。
                    if (!mine()) {
                        if (!staleSwept) {
                            staleSwept = true
                            streamUi.hideOrphan(); actions.clearApproval(control)
                        }
                        return@collect
                    }
                    if (control.detachRequested) throw CancellationException("stop")
                    when (ev) {
                        is ChatEvent.Start -> actions.observeRun(control, ev.runId)
                        is ChatEvent.Content -> acc.append(ev.text)
                        is ChatEvent.Thinking, is ChatEvent.ToolCall,
                        is ChatEvent.ToolResult, is ChatEvent.Search -> {
                            if (traceBuffer.accept(ev)) streamUi.publishTrace(traceBuffer)
                        }
                        // v0.31 审批帧：不进 trace 面板，单独显示确认卡片。
                        is ChatEvent.ApprovalRequest -> {
                            actions.observeApproval(control, ApprovalState(
                                ticketId = ev.ticketId, toolName = ev.toolName,
                                planSummary = ev.planSummary, expiresAt = ev.expiresAt))
                        }
                        // cancelled / cannot_resume 都不是终止帧：半句与"续不上"的信号都在流里，
                        // 等随后那条 done 收尾，这里不单独终结（与网页内核同一语义，别自创）。
                        is ChatEvent.Cancelled -> { sawCancelled = true }
                        is ChatEvent.CannotResume -> { sawCannotResume = true }
                        is ChatEvent.Done -> {
                            doneId = ev.messageId; doneModel = ev.model
                            doneStatus = ev.status
                            if (ev.fullText.isNotEmpty()) doneFullText = ev.fullText
                            traceBuffer.accept(ev)
                            // done.usage 落账（含 cancelled 终帧——服务端 billed 照发）：
                            // mine() 为假（切了会话）就不落，别让这一轮的用量记到新会话
                            // 头上；环读数吃快照 map，落账即自动跟上，不另起刷新链。
                            // 老服务端没有 usage 键 → null，这里什么都不做，收尾链路不依赖它。
                            val u = ev.usage
                            if (u != null && mine()) {
                                lastUsageByKey[usageKey] = u
                                lastClientKByKey[usageKey] = clientKAtSend
                            }
                        }
                        is ChatEvent.Failed -> { failed = true; failMsg = ev.message }
                        // 认不出的帧：不静默丢——内核已落 ChatEvent.Unknown，这里不打断正常收尾。
                        is ChatEvent.Unknown -> Unit
                    }
                }
                NetMinder.noteSuccess()
                // 终局落点（消息 append、状态行）整段先对号：切了会话，这一枪的
                // 收尾对屏幕就是废纸——不写 B 的列表、不占 B 的状态行。
                val outcome = classifyStreamTerminal(doneStatus, sawCancelled, sawCannotResume, failed)
                needHistory = requiresCanonicalHistory(outcome)
                if (mine()) {
                    val projection = projectStreamTerminal(outcome, acc.toString(), doneFullText,
                        doneId, doneModel, failMsg)
                    projection.row?.let { row ->
                        messages = messages + UiMsg("assistant", row.content, row.messageId, row.model,
                            transient = row.transient, trace = settledTrace(), traceExpanded = settledExpanded())
                    }
                    if (projection.stopped) stopped = true
                    projection.notice?.let { setStatus(it.text, it.error) }
                }
            } catch (e: CancellationException) {
                // Local detachment does not prove the server stopped.
                needHistory = true
            } catch (e: StreamNeedHistoryException) {
                // 410 / 续不上 / 试到上限：去会话里取回，不重发生成（这一枪到了服务端，不算断网）。
                needHistory = true
            } catch (e: Exception) {
                NetMinder.noteFailure(e)
                failed = true
                needHistory = true
                val msg = e.message ?: "请求失败"
                if (mine()) {
                    val row = transientStreamFailure(acc.toString(), msg)
                    messages = messages + UiMsg("assistant", row.content,
                        transient = row.transient, trace = settledTrace(),
                        traceExpanded = settledExpanded())
                    if (!logoutIf401(e)) setStatus(msg, true)
                }
            } finally {
                // finally 里这几行刻意不设守卫：streamText/busy 是全局单例流槽
                // （busy 闸在，A 的孤儿流没收尾前 B 根本起不了第二轮），这一枪
                // 终局时清掉它对任何会话都是事实；反过来若守卫掉不清，B 会被
                // busy=true 永久卡死发不出消息。这里只清临时显示态，不碰 messages、
                // 不 persist——那两样全在上面的对号分支里。
                // v0.39 性能 A 包：先撤 ticker 再清槽——反过来的话，被撤的那一拍
                // 可能把一份孤儿快照写回刚清空的 streamText。
                publishJob?.cancel()
                actions.end(control)
                streamUi.finish()
            }
            outgoingPreflight.enterLegacyReconciliation(operation)
            // 取回也是落地：切了会话目标就作废——不能对着 B 去取回「这一轮」的结果。
            if (needHistory && mine()) {
                metadataRefreshBlocked = true
                relayQueue.pause(queueKeyOf(sidAtSend))
                setStatus("这一轮结果未确认，请重新打开会话查看，不用重发。", true)
            }
            // persistCurrent + loadSessions：标题可能因首条消息被服务端改掉（顶栏要跟着新）
            withContext(NonCancellable) {
                var normal = false
                var verifiedTerminal = false
                try {
                var suggestionHistoryReady = false
                // persist 落地前必须对号：此刻 messages 是屏幕上的活列表（可能已是 B 的），
                // 不守卫就会把 A 的这一轮 PUT 进 B——更狠的变体是 B 还在加载中、列表为空，
                // 一发空 persist 把 B 的服务端历史整平。会话清单刷新取的是
                // 服务端真值、与这一轮内容无关，不设守卫照落。
                if (!needHistory && mine()) {
                    // Reacquire only this still-current generation after legitimate renewal.
                    // Never reuse a stale token or follow a different identity/session.
                    val settledScope = Api.messageScope(identityId, navigationServer)
                    if (mine() && settledScope.renewal?.identity == requestIdentity && settledScope.current()) {
                        // A quoted turn is server-persisted. Never use the legacy whole-history
                        // PUT after a quote (even if a response failed): it could erase metadata.
                        if (replyRef != null) {
                            suggestionHistoryReady = refreshMessageMetadata(settledScope)
                            if (!suggestionHistoryReady && mine())
                                setStatus("引用回复的同步未确认，请重新打开会话后再发送", true)
                        } else if (persist(messages, settledScope) && mine())
                            refreshMessageMetadata(scopedRead = settledScope).also { suggestionHistoryReady = it }
                    }
                }
                if (sameIdentity()) {
                    val listTicket = sessionCatalog.begin(requestIdentity)
                    if (listTicket != null) {
                        val refreshed = runCatching { Api.listSessions(listTicket.identity) }.getOrNull()
                        if (refreshed != null && sameIdentity()) publishCatalog(listTicket, refreshed)
                    }
                }
                // 任务卡读的是「当前身份在等哪一条」：身份级状态、不是这一轮的消息落点，无需守卫。
                // 取消态下它自己会再抛 CancellationException——必须 runCatching 接住并留在
                // NonCancellable 块内：裸调一抛，后面的 afterStreamEnd 就被截掉，
                // forceNext 插话隐身（用户点了「立即插话」却什么都没有）。
                if (traceBuffer.sawSuspend && sameIdentity())
                    runCatching { refreshTaskCard() }
                if (!historyWritesBlocked()) {
                    if (mine() && !failed && !stopped && !needHistory && !awaitingReplySync) setStatus("")
                }
                // 收尾同一 job 内触发接力。normal 只认「真的好好说完了」：停止/失败/
                // 断线取回/服务端 cancelled、cannot_resume 全算异常——异常时不该在用户
                // 没留神的地方替他接着发消息（maybeRelay 收到 false 会把队列暂停）。
                // GET success is not proof of THIS turn, especially canonical quoted history.
                val latestCanonical = messages.lastOrNull { !it.transient }
                val thisTurnInHistory = canonicalHistoryMatchesThisTurn(doneId,
                    latestCanonical?.role, latestCanonical?.messageId)
                normal = suggestionHistoryReady && thisTurnInHistory && !failed && !stopped && !needHistory && !control.detachRequested && !control.stopClaimed && !awaitingReplySync &&
                    doneStatus != "cancelled" && doneStatus != "cannot_resume" && !historyWritesBlocked()
                if (mine() && normal && suggestionHistoryReady) {
                    suggestionReady = messages.lastOrNull()?.let { Triple(sidAtSend, epochAtSend, it.localId) }
                    suggestionModelReady = suggestionReady
                }
                verifiedTerminal = !needHistory && suggestionHistoryReady && thisTurnInHistory && !historyWritesBlocked()
                } catch (_: Exception) {
                    normal = false; verifiedTerminal = false
                    if (mine()) {
                        metadataRefreshBlocked = true
                        relayQueue.pause(queueKeyOf(sidAtSend))
                        setStatus("会话同步未确认，请重新打开会话查看。", true)
                    }
                } finally {
                    outgoingPreflight.releaseAfterLegacyReconciliation(operation)
                }
                // No suspension after releasing busy, and no cleanup after the callback
                // (forceNext may synchronously start the next stream).
                if (queuedDispatch != null) relayDispatch.finish(queuedDispatch)
                if (sameIdentity())
                    afterStreamEnd(sidAtSend, epochAtSend, normal, verifiedTerminal, operation)
            }
        }
        } finally {
            if (!prelaunch.started) abortUnstarted()
        }
        return prelaunch.started
    }

    /** One existing PREPARING reservation excludes both write and paid send.
     * A confirmed edit/regen hands the same ticket to the stream boundary. */
    suspend fun applyHistoryMutation(next: List<UiMsg>, requestIdentity: RenewalIdentity,
                                     runScope: MessageScope, stillHere: () -> Boolean,
                                     regenerate: Boolean, publish: () -> Unit): Boolean {
        if (!stillHere() || !drawerCurrent() || requestIdentity != catalogIdentity ||
            runScope.renewal?.identity != requestIdentity || !runScope.current() ||
            !allowHistoryWrite() || sessionId.isBlank() || reactionsPending.isNotEmpty()) return false
        val operation = outgoingPreflight.reserve(turnScope(), historyReady = true, foreground = true)
            ?: return false
        var attempted = false
        var published = false
        try {
            if (!stillHere() || !outgoingPreflight.canPublish(operation, turnScope())) return false
            attempted = true
            if (!persist(next, runScope)) return false
            if (!stillHere() || !outgoingPreflight.canPublish(operation, turnScope())) return false
            publish()
            published = true
            if (regenerate && !streamInto(preparation = operation, requestIdentity = requestIdentity, runScope = runScope)) {
                if (drawerCurrent() && operation.scope == turnScope())
                    setStatus("修改已保存，本轮生成未启动，请核对会话后再发送。", true)
            }
            return true
        } finally {
            if (attempted && !published && outgoingPreflight.lockHistoryAfterMutation(operation)) {
                if (drawerCurrent() && requestIdentity == Prefs.requestIdentity()) {
                    relayQueue.pause(queueKeyOf(operation.scope.sessionId))
                    if (sessionId == operation.scope.sessionId) historyWriteStatus()
                }
            }
            outgoingPreflight.abandonPreparation(operation)
        }
    }

    /* app.js stop()：「停止」终于是一个动作，不再只是关页面/断连的副作用。
     * 主路径 = POST /v1/chat/stream/{run_id}/cancel（翻标志、尽力当场关上游、下一个付费轮
     * 不发生）；本地取消只是兜底——只在客户端断连等于没停生产，还把这个动作伪装成了"关页面"。
     * 取消成功后不本地断连：那条流会自己收到 cancelled→done 终帧并按 doneStatus=="cancelled"
     * 正常收尾（半句 +「（已停止生成）」照样落本地）。run_id 由 streamInto 的 onRun 抓来落在
     * 原始 run 控制槽。次序钉死：服务端取消在本地取消前面。 */
    fun stopNow() {
        val owner = actions.active ?: return
        if (!hostCurrent() || !owner.scope.identityCurrent() || !actions.claimStop(owner)) return
        // Stop belongs to the original run, even if the drawer switched sessions.
        relayQueue.pause(queueKeyOf(owner.sessionId))
        val rid = owner.runId
        if (rid != null && owner.scope.current()) {
            scope.launch {
                if (!hostCurrent() || !actions.current(owner) || !owner.scope.identityCurrent())
                    return@launch
                if (owner.scope.current()) try {
                    Api.cancelStreamRun(rid, owner.scope)
                    return@launch // Accepted cancel is not a terminal frame. Await the stream.
                } catch (e: CancellationException) {
                    throw e
                } catch (_: Exception) {
                    // Unknown delivery: do not replay against a renewed credential or a new run.
                }
                if (hostCurrent() && owner.scope.identityCurrent())
                    actions.detach(owner)?.cancel()
            }
            return
        }
        // Without the original run id/credential, local detachment is the only safe option.
        // Stage4B will not claim server cancellation or advance the queue.
        if (hostCurrent() && owner.scope.identityCurrent())
            actions.detach(owner)?.cancel()
    }

    /* IME 压制件（原本挂在语音闸门那段，v0.30 上移到这里）：
     * sendNow 发完消息要立刻收键盘，而局部函数不能前向引用——这套件必须在 sendNow 之前定义。
     * 第 9 轮：这 ROM 上键盘的 show 动画会吞掉同窗口里紧随的一次 hide() 调用——
     * 第 8 轮单发 stashIme 真机实测压不住（胶囊和键盘照样同屏）。改成连发补刀：
     * 先发落在动画里也无妨，后面 4 发（180/360/540/720ms）落在动画结束之后必收。
     * 必须 remember：键盘升降正会触发重组，裸 new Handler 会让 DisposableEffect
     * 的 key 每轮都变、把排队中的补刀全清掉——自己拆自己的台。 */
    val root = LocalView.current
    val keyboardController = LocalSoftwareKeyboardController.current
    val imeStash = remember { Handler(Looper.getMainLooper()) }
    // The explicit tap-to-type request must be visible before showing the IME.
    // It is scoped to the present conversation, not a remembered keyboard focus.
    var fieldPending by remember(navigationStore, sessionEpoch) { mutableStateOf(false) }
    var hardwareInputLease by remember(navigationStore, sessionEpoch) { mutableStateOf(false) }
    val composerHadFocus = remember(navigationStore, sessionEpoch) { booleanArrayOf(false) }
    DisposableEffect(imeStash) { onDispose { imeStash.removeCallbacksAndMessages(null) } }
    fun stashIme() {
        focusManager.clearFocus()
        fieldPending = false
        hardwareInputLease = false
        imeStash.removeCallbacksAndMessages(null)
        val hideEpoch = sessionEpoch
        // Do not issue both a Compose and a platform hide for the same attempt.
        fun hide() {
            if (android.os.Build.VERSION.SDK_INT >= 30) {
                runCatching { root.windowInsetsController?.hide(WindowInsetsCompat.Type.ime()) }
            } else keyboardController?.hide()
        }
        hide()
        for (i in 1..4) {
            imeStash.postDelayed({
                // Keep the proven ROM workaround, but not across later typing intent.
                if (hostCurrent() && sessionEpoch == hideEpoch && !fieldPending) hide()
            }, i * 180L)
        }
    }

    /* app.js send()：空输入且没有附件 → 什么都不做；清单还没回来先补拉一次；
     * 没有可用模型 → 指路文案（管理员/普通用户两句不一样）并打开「模型服务」。 */
    fun sendNow(text: String, reply: ReplyTarget? = currentReply()?.target,
                queuedDispatch: RelayDispatch<QueuedMsg, QueueOrigin>? = null) {
        val queuedItem = queuedDispatch?.item
        val origin = turnScope()
        val originNavigation = navigation.capture()
        val requestIdentity = Prefs.requestIdentity()
        fun sameRequest() = requestIdentity == Prefs.requestIdentity() && hostCurrent()
        // Queued dispatch is never put into the live composer pending/draft.
        // If preflight failed before any stream was accepted, restore once in
        // its ORIGINAL bucket, never auto-relay a failed preparation.
        fun retainUnsentQueue() {
            val claim = queuedDispatch ?: return
            if (claim.origin.identity != Prefs.requestIdentity() || !hostCurrent()) return
            relayQueueVm.restore(claim)
        }
        if (queuedDispatch != null && (!relayDispatch.current(queuedDispatch) ||
                queuedDispatch.origin.identity != requestIdentity ||
                !navigation.current(queuedDispatch.origin.ticket, ::identityCurrent))) {
            retainUnsentQueue()
            return
        }
        if (!sameRequest() || !allowHistoryWrite()) {
            if (sameRequest() && queuedItem == null && input.text.isEmpty() && text.isNotBlank())
                input = TextFieldValue(text, selection = TextRange(text.length))
            retainUnsentQueue()
            return
        }
        if (awaitingReplySync) {
            setStatus("引用回复的同步未确认，请重新打开会话后再发送", true)
            retainUnsentQueue()
            return
        }
        if (preparingSend) {
            if (queuedItem == null && input.text.isEmpty() && text.isNotBlank())
                input = TextFieldValue(text, selection = TextRange(text.length))
            setStatus("正在准备发送，请稍等，草稿已保留")
            retainUnsentQueue()
            return
        }
        val replyLease = if (reply != null) currentReply()?.takeIf { it.target == reply } else null
        val replyScope = replyLease?.scope
        val runScope = replyScope ?: Api.messageScope(identityId, navigationServer)
        if (!sameRequest() || !runScope.current()) { retainUnsentQueue(); return }
        val replyEpoch = sessionEpoch
        val replySid = sessionId
        if (reply != null && (busy || streamVisible)) {
            setStatus("请等当前回复结束后再发送这条引用回复", true)
            retainUnsentQueue()
            return
        }
        fun validReply() = reply == null || (replyScope?.current() == true &&
            replyEpoch == sessionEpoch && replySid == sessionId &&
            replyLease != null && currentReply() === replyLease &&
            messages.any { it.messageRef == reply.message_ref && !it.transient })
        if (!validReply()) {
            setStatus("引用的消息已变化，请重新选择", true)
            retainUnsentQueue()
            return
        }
        val t = text.trim()
        val intent = OutgoingIntent.capture(t, queuedItem?.attachments ?: pending, reply?.message_ref)
        if (intent.text.isEmpty() && intent.attachments.isEmpty()) {
            retainUnsentQueue()
            return
        }
        if (busy) {
            // Only a new manual submission joins a busy stream's queue.
            // An already-claimed queue item must stay in its original bucket.
            if (queuedItem != null) { retainUnsentQueue(); return }
            val key = queueKeyOf(sessionId)
            val k = Math.round(Api.estimateTokens(t) / 1000.0).toInt().coerceAtLeast(1)
            if (!relayQueue.enqueue(key,
                QueuedMsg(java.util.UUID.randomUUID().toString(), intent.text, intent.attachments, k))) {
                setStatus("接力队列已满，先发掉一条或清空", true)
                return
            }
            pending = emptyList()
            input = TextFieldValue("")
            setStatus("已加入接力队列")
            return
        }
        val draftCapture = composer.capture()
        val draftAtClick = draftCapture.value
        val historyAtClick = messages
        val modelAtClick = currentProvider()?.id
        var reservation = outgoingPreflight.reserve(origin, historyReady = true, foreground = foreground,
            claim = queuedItem?.let { TurnQueueClaim(it.id, origin) })
        if (reservation == null) { retainUnsentQueue(); return }
        scope.launch(start = CoroutineStart.UNDISPATCHED) {
            var accepted = false
            fun stillPreparing(): Boolean = reservation?.let {
                sameRequest() && runScope.current() && hostCurrent() && outgoingPreflight.canPublish(it, turnScope()) &&
                    !busy && !historyWritesBlocked() && (queuedItem == null || foreground)
            } == true
            try {
                if (!stillPreparing() || !navigation.current(originNavigation, ::identityCurrent)) return@launch
                if (providers.isEmpty()) {
                    setStatus("正在读取模型清单…")
                    loadModelsNow(::stillPreparing)
                    if (!stillPreparing()) return@launch
                }
                val provider = currentProvider()
                if (provider == null) {
                    setStatus(if (Prefs.role == "admin")
                        "当前没有可用模型，请在「设置 → 模型服务」中配置"
                    else "当前没有可用模型：可在「设置 → 模型服务」用自己的 API Key 添加模型，或联系管理员配置", true)
                    settingsPage = "providers"
                    return@launch
                }
                if (modelAtClick != null && provider.id != modelAtClick) {
                    setStatus("模型已变化，请确认后再发送，草稿已保留", true)
                    return@launch
                }
                if (!ensureSession(requestCurrent = { sameRequest() && runScope.current() }, onCreatedForSend = { created ->
                        val previous = reservation
                        val bound = if (previous != null) outgoingPreflight.bindCreatedSession(previous, turnScope(), created)
                            else null
                        if (bound != null) reservation = bound
                        bound != null
                    })) return@launch
                if (!stillPreparing()) return@launch
                if (!validReply()) { setStatus("引用的消息已变化，请重新选择", true); return@launch }
                if (messages != historyAtClick || currentProvider()?.id != provider.id) {
                    setStatus("会话内容或模型已变化，请确认后再发送，草稿已保留", true)
                    return@launch
                }
                // Attachments added later belong to the next draft; removing an
                // already captured attachment before dispatch cancels this intent.
                if (queuedItem == null && !intent.attachments.all { it in pending }) {
                    setStatus("附件已变化，请确认后再发送，草稿已保留", true)
                    return@launch
                }
                if (queuedItem != null && relayImageBlocked(intent.attachments, provider.supports_vision)) {
                    setStatus("当前模型不支持图片，请更换模型或移除图片后再发送", true)
                    return@launch
                }
                val ticket = reservation ?: return@launch
                accepted = streamInto(intent.replyRef, replyScope, preparation = ticket,
                    requestIdentity = requestIdentity, runScope = runScope, queuedDispatch = queuedDispatch, onAccepted = {
                    if (queuedItem == null) {
                        composer.accepted(draftCapture, intent.text, intent.attachments)
                    }
                    messages = messages + UiMsg("user", intent.text, attachments = intent.attachments)
                    runCatching { stashIme() }
                    if (reply != null) {
                        awaitingReplySync = true
                        replyLease?.let(composerVm.reply::clear)
                    }
                }, onUndispatched = {
                    if (queuedItem == null) {
                        if (input.text.isEmpty()) input = if (draftAtClick.text.isNotEmpty()) draftAtClick
                            else TextFieldValue(intent.text, selection = TextRange(intent.text.length))
                        val currentIds = pending.map { it.id }.toSet()
                        pending = pending + intent.attachments.filterNot { it.id in currentIds }
                    }
                })
            } finally {
                reservation?.let { outgoingPreflight.abandonPreparation(it) }
                if (!accepted) {
                    retainUnsentQueue()
                    // Voice may not have text in the composer. Recover only
                    // into the same still-current empty draft, never another session.
                    if (queuedItem == null && sameRequest() && navigation.current(originNavigation, ::identityCurrent) &&
                        composer.current(draftCapture) && input.text.isEmpty() && intent.text.isNotBlank())
                        input = TextFieldValue(intent.text, selection = TextRange(intent.text.length))
                }
            }
        }
    }

    fun sendComposer(text: String, rendered: ReplyPresentation<ReplyTarget, QuoteOrigin>?, origin: QuoteOrigin) {
        if (origin != currentQuoteOrigin() || !hostCurrent() ||
            !composerVm.reply.matches(rendered, origin)) {
            if (hostCurrent()) setStatus("引用的消息已变化，请重新选择", true)
            return
        }
        sendNow(text, reply = rendered?.target)
    }

    /* 接力（网页 maybeRelay 的原生对位）：正常收尾且还是出发时那个会话才往下发。
     * 同步闸先过 canRelay；异常（没好好说完/会话或请求号对不上）不静默吞——把这条
     * 队列标暂停，让「继续队列」成为用户看得见、点得动的出口。 */
    fun maybeRelay(sidAtSend: String, epochAtSend: Int, normal: Boolean) {
        if (!hostCurrent()) return
        val relayIdentity = Prefs.requestIdentity()
        val key = queueKeyOf(sidAtSend)
        val items = relayQueue.items(key)
        val sameSession = epochAtSend == sessionEpoch && sidAtSend == sessionId
        if (sameSession && !allowHistoryWrite()) {
            relayQueue.pause(key)
            return
        }
        if (!canRelay(normal, sameSession, foreground, relayQueue.isPaused(key),
                busy || preparingSend, items.isNotEmpty())) {
            if (!normal || !sameSession) relayQueue.pause(key)
            return
        }
        scope.launch {
            // 让 300ms：落定动画与状态行收尾走完再起飞下一条。这 300ms 是竞态窗口
            // ——用户可能又发了一条/切了会话/退到后台/按了暂停，所以醒来后全量重验。
            delay(300)
            if (relayIdentity != Prefs.requestIdentity() || !hostCurrent()) return@launch
            val fresh = relayQueue.items(key)
            if (epochAtSend == sessionEpoch && sidAtSend == sessionId && !allowHistoryWrite()) {
                relayQueue.pause(key)
                return@launch
            }
            if (!canRelay(true, epochAtSend == sessionEpoch && sidAtSend == sessionId,
                    foreground, relayQueue.isPaused(key), busy || preparingSend, fresh.isNotEmpty()) ||
                relayDispatch.active != null) return@launch
            val item = fresh.first()
            if (relayImageBlocked(item.attachments,
                    currentProvider()?.supports_vision == true)) {
                relayQueue.pause(key)
                setStatus("队首这条带图片，当前模型不支持视觉：换视觉模型或移除附件后点「继续」", true)
                return@launch
            }
            // 从这里到 sendNow 之间不允许任何挂起点：一 suspend，用户就可能在这空档
            // 又发了一轮，sendNow 的「忙时入队」会把这条重新塞回队列——重复发送。
            // sessions.any 是纯内存判断（零 suspend）：补这道判据是为了 sendNow 里的
            // ensureSession() 走「已在清单」支路立即返回 true，不跌进新建会话的挂起路径。
            if (currentProvider() != null && sessionId.isNotEmpty() &&
                sessions.any { it.session_id == sessionId }) {
                val claim = relayQueueVm.claim(item, QueueOrigin(relayIdentity, navigation.capture(), key), head = true)
                    ?: return@launch
                // Queue payload goes directly to sendNow, never overwrites composer attachments.
                // 发完就地清闸是假清：sendNow 的 launch 还没跑起来、busy 还没置真时，
                // 第二道闸已经敞开，下一个 300ms 协程能穿闸重发。清除统一挪到
                // afterStreamEnd 入口（每轮收尾只清一次，对本轮和接力轮都成立）。
                sendNow(item.text, reply = null, queuedDispatch = claim)
            } else {
                relayQueue.pause(key)
            }
        }
    }

    /* 立即插话（队列条上那条确认后走这里）：先过闸再离队——点一下就把消息弄丢不可接受，
     * 闸不过一律回队首 + 暂停 + 说明原因。忙时的发法是先立 forceNext 靶子再停止：
     * stopNow 的停是暂停与取消，不是发送信号，那条消息要等这一轮按旧坐标收尾后放行。 */
    fun sendQueuedNow(confirmation: QueueConfirmation) {
        if (confirmation.identity != Prefs.requestIdentity() ||
            !navigation.current(confirmation.ticket, ::identityCurrent)) return
        val item = confirmation.item
        val key = queueKeyOf(sessionId)
        if (item !in relayQueue.items(key)) return
        if (preparingSend) {
            setStatus("正在准备发送，这条仍保留在队列")
            return
        }
        if (!allowHistoryWrite()) {
            relayQueue.retain(key, item)
            return
        }
        val blocked = relayImageBlocked(item.attachments,
            currentProvider()?.supports_vision == true)
        if (blocked || currentProvider() == null || sessionId.isEmpty()) {
            relayQueue.retain(key, item)
            setStatus(if (blocked)
                "这条带图片，当前模型不支持视觉：换视觉模型或移除附件后再插话"
            else
                "没有可用模型或会话还没建起来，这条已放回队列并暂停", true)
            return
        }
        val origin = QueueOrigin(confirmation.identity, confirmation.ticket, key)
        if (busy) {
            val turn = outgoingPreflight.activeTicket
            if (actions.active == null || turn == null || !relayQueueVm.reserveInterrupt(item, origin, turn)) {
                setStatus("已有一条插话或当前正在收尾，这条仍保留在队列")
                return
            }
            relayQueue.pause(key)
            stopNow()
        } else {
            val claim = relayQueueVm.claim(item, origin, head = false) ?: return
            sendNow(item.text, reply = null, queuedDispatch = claim)
        }
    }

    // Only the exact finished turn may promote its confirmed interrupt. Unknown
    // history cannot authorize another dispatch; the original bucket is paused.
    afterStreamEnd = { sid, epoch, normal, verifiedTerminal, operation ->
        val command = relayDispatch.takeInterrupt(operation)
        if (command != null) {
            val claim = command.dispatch
            val origin = claim.origin
            if (origin.identity == Prefs.requestIdentity() && hostCurrent() &&
                origin.ticket.sessionId == sid && origin.ticket.epoch == epoch &&
                navigation.current(origin.ticket, ::identityCurrent) && !historyWritesBlocked() && verifiedTerminal) {
                relayQueue.pause(origin.key)
                val promoted = relayDispatch.promote(command)
                if (promoted != null) sendNow(promoted.item.text, reply = null, queuedDispatch = promoted)
                else relayQueue.retain(origin.key, claim.item)
            } else if (origin.identity == Prefs.requestIdentity() && hostCurrent()) {
                relayQueue.retain(origin.key, claim.item)
                if (origin.ticket.sessionId == sessionId && origin.ticket.epoch == sessionEpoch && historyWritesBlocked())
                    historyWriteStatus()
                else setStatus("插话那轮已切走：这条已放回原会话队列并暂停", true)
            }
        } else {
            maybeRelay(sid, epoch, normal)
        }
    }

    /* ---------------- 按住说话（VoiceUi 接线，放在 sendNow 之后：局部函数不能前向引用） ----------------
     * 只在输入框为空、没在生成时接管长按；松手出字直接 sendNow，上滑取消。 */
    val voiceOrigin = remember(navigationStore, sessionId, sessionEpoch) {
        VoiceOrigin(navigation.capture(), catalogIdentity)
    }
    fun voiceCurrent(origin: VoiceOrigin) = navigation.current(origin.navigation, ::identityCurrent) &&
        origin.identity == Prefs.requestIdentity()
    val voice = key(voiceOrigin) { rememberVoiceRecorder() }
    val pressSlot = remember(voiceOrigin) { ExternalInputSlot<VoiceOrigin>() }
    val micSlot = remember(navigationStore) { ExternalInputSlot<VoiceOrigin>() }
    val systemVoiceSlot = remember(navigationStore) { ExternalInputSlot<VoiceOrigin>() }
    DisposableEffect(pressSlot) { onDispose { pressSlot.dispose() } }
    DisposableEffect(micSlot, systemVoiceSlot) { onDispose { micSlot.dispose(); systemVoiceSlot.dispose() } }
    fun takePress() = pressSlot.consume()?.takeIf(::voiceCurrent)
    var voiceCancel by remember(voiceOrigin) { mutableStateOf(false) }
    // 第 19 轮：一次「长按真的开成了录音」的计数。粘贴兜底观察器在按下时记下它，
    // 抬手时对不上就说明这一按被语音接管了，整趟让位（详见 pasteBackstop）。
    var voiceGestureTick by remember { mutableIntStateOf(0) }
    // 自检快照在这里量：要读 voice.checkup()，它只能在录音器备好之后才拿得到
    //（上面那两个 state 是界面开关，先声明后使用没有问题）。
    LaunchedEffect(voiceCheckOpen, voiceOrigin) {
        if (!voiceCheckOpen || !voiceCurrent(voiceOrigin)) return@LaunchedEffect
        val check = withContext(Dispatchers.IO) { voice.checkup() }
        if (voiceCurrent(voiceOrigin)) voiceCheck = check
    }
    val micPermission = key(navigationStore) {
        rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
            val origin = micSlot.consume()
            if (origin != null && voiceCurrent(origin)) {
                if (granted) setStatus("麦克风打开了，按住说话就行")
                else setStatus("没让用麦克风，语音暂时用不了；想用的话再长按一次输入框", true)
            }
        }
    }
    fun requestMicPermission() {
        if (!voiceCurrent(voiceOrigin) || !micSlot.begin(voiceOrigin)) return
        try { micPermission.launch(android.Manifest.permission.RECORD_AUDIO) }
        catch (e: Exception) {
            micSlot.cancel(voiceOrigin)
            if (voiceCurrent(voiceOrigin)) setStatus("麦克风授权界面打不开", true)
        }
    }
    // 识别服务自己拒录音（权限明明给了）：不再拉起系统语音界面兜底——那东西在
    // 部分 ROM 上会弹它自己的白框错误「似乎出错了呢(2)」，比不响还吓人
    //（2026-09-28 真机反馈第 3 轮）。第 4 轮：提示中性色 + 直达入口。第 5 轮再修：
    // 用户拿本 App「Fenver」的麦克风页来对答案——提示必须点名是哪个语音服务 App，
    // 入口按钮也带上它的名字；另给一条手动的「系统语音输入」备用通路（用户点按
    // 才拉起，不违反第 3 轮"不自动弹"的教训）。
    voice.onFinal = { t ->
        if (takePress() != null) {
            voiceHintOn = false; voiceServicePkg = null; engineDeadStreak = 0; sendNow(t)
        }
    }
    voice.onError = { m -> if (takePress() != null) setStatus(m, true) }
    voice.onMicServiceDenied = denied@{
        if (takePress() == null) return@denied
        val cands = speechServiceCandidates(ctx)
        voiceServicePkg = speechServicePackage(ctx) ?: cands.firstOrNull()?.pkg
        voiceServiceLabel = cands.firstOrNull { it.pkg == voiceServicePkg }?.label
        voiceHintOn = true
        val who = if (voiceServiceLabel != null) "「$voiceServiceLabel」" else "语音服务"
        setStatus("不肯录音的是" + who + "那个App自己（不是本助手），先打字聊；" +
            "点下面的按钮去给它开麦克风，或试系统语音输入")
    }
    // 第 6 轮真机反馈：默认「系统语音引擎」连不上**它自己的**服务器——长按闪一下
    // 蓝穹顶就回 11（SERVER_TERMINATED），开麦克风怎么给都没用。装回上次选的引擎，
    // 并给接线：连续两次引擎死且机器上不止一个候选 → 自动轮换下一个；用户手动
    // 锁过引擎就不自作主张，只把「换个语音引擎」弹窗递过去。
    voice.engine = remember(ctx) {
        val p = Prefs.voiceEnginePkg; val c = Prefs.voiceEngineCls
        if (p.isNotEmpty() && c.isNotEmpty()) ComponentName(p, c) else null
    }
    fun applyEngine(info: SpeechServiceInfo?) {
        Prefs.voiceEnginePkg = info?.pkg.orEmpty()
        Prefs.voiceEngineCls = info?.cls.orEmpty()
        voice.engine = info?.cls?.takeIf { it.isNotEmpty() }
            ?.let { ComponentName(info.pkg, it) }
        pressSlot.consume()
        voice.destroy()   // 拆掉旧 binder：下次长按重绑新引擎
        engineDeadStreak = 0
    }
    voice.onEngineDead = dead@{ code ->
        if (takePress() == null) return@dead
        val cands = speechServiceCandidates(ctx)
        val curPkg = voice.engine?.packageName ?: speechServicePackage(ctx)
        voiceServicePkg = curPkg
        voiceServiceLabel = cands.firstOrNull { it.pkg == curPkg }?.label
        voiceHintOn = true
        engineDeadStreak++
        val who = if (voiceServiceLabel != null) "「$voiceServiceLabel」" else "这个语音引擎"
        val manual = Prefs.voiceEngineCls.isNotEmpty()
        if (!manual && cands.size > 1 && engineDeadStreak >= 2) {
            val i = cands.indexOfFirst { it.pkg == curPkg }
            val nxt = cands[((i + 1) + cands.size) % cands.size]
            applyEngine(nxt)
            setStatus(who + "连不上它自己的服务器（$code），已自动切到「${nxt.label}」，再按住说一句试试")
        } else {
            setStatus(who + "连不上它自己的服务器（$code），开麦克风没用——点「换个语音引擎」挑一个能用的")
        }
    }
    val launchSystemVoice = key(navigationStore) {
        rememberSystemVoiceFallback(
            onText = { t ->
                val origin = systemVoiceSlot.consume()
                if (origin != null && voiceCurrent(origin)) { voiceHintOn = false; sendNow(t) }
            },
            onFail = { m ->
                val origin = systemVoiceSlot.consume()
                if (origin != null && voiceCurrent(origin)) setStatus(m)
            })
    }
    fun trySystemVoice() {
        if (voiceCurrent(voiceOrigin) && systemVoiceSlot.begin(voiceOrigin)) launchSystemVoice()
    }
    // The system animates the edge-to-edge inset. Do not subscribe this entire
    // screen to each animated integer: only visibility transitions reach composition.
    // Older ROMs still get the measured window fallback from VoiceUi.
    val density = LocalDensity.current
    val imeInsets = WindowInsets.ime
    val imeKeyboardUp by remember(imeInsets, density) {
        derivedStateOf(structuralEqualityPolicy()) { imeInsets.getBottom(density) > 0 }
    }
    val frameKeyboardUp = rememberKeyboardVisible()
    val keyboardUp = imeKeyboardUp || frameKeyboardUp
    // Keep the field mounted and expand BEFORE the IME begins. Once visible,
    // ownership hands off to the real keyboard signal without a second layout switch.
    val typingSurface = keyboardUp || fieldPending
    val configuration = LocalConfiguration.current
    val hardwareKeyboardConnected =
        (configuration.keyboard == Configuration.KEYBOARD_QWERTY ||
            configuration.keyboard == Configuration.KEYBOARD_12KEY) &&
            configuration.hardKeyboardHidden != Configuration.HARDKEYBOARDHIDDEN_YES
    // Physical keyboard focus may keep the field mounted; it must never masquerade
    // as visible software IME (which would prevent a dismissed keyboard collapsing).
    val hardwareTyping = hardwareKeyboardConnected && hardwareInputLease
    val voiceArmed = input.text.isEmpty() && !busy && !voice.listening &&
        !preparingSend && !voiceMode && !keyboardUp && !fieldPending && !hardwareTyping
    LaunchedEffect(fieldPending, keyboardUp) {
        if (!fieldPending) return@LaunchedEffect
        // A fresh typing action cancels all delayed hides from the last send/voice turn.
        imeStash.removeCallbacksAndMessages(null)
        if (keyboardUp) fieldPending = false
        else {
            // Wait for the pending composition to mount/expand the TextField.
            withFrameNanos { }
            if (!fieldPending || !hostCurrent() || voiceMode || voice.listening) {
                fieldPending = false
                return@LaunchedEffect
            }
            if (runCatching { inputFocus.requestFocus() }.isFailure) {
                fieldPending = false
                return@LaunchedEffect
            }
            keyboardController?.show()
            // A hardware keyboard, failed focus/IME or canceled request must not
            // leave the expanded pending surface wedged. Visibility still wins if
            // the platform reports an unusually late IME; expiry never calls hide.
            delay(IME_OPEN_REQUEST_TIMEOUT_MS)
            fieldPending = false
        }
    }
    BackHandler(enabled = fieldPending && !keyboardUp) {
        focusManager.clearFocus()
        fieldPending = false
        hardwareInputLease = false
    }
    // 第 19 轮改判（小米真机：「虽然我同意了他对我的话筒权限，但是长按输入框的时候还是
    // 不能接收到声音」）：旧闸 `(voiceMode || !keyboardUp)` 把「键盘起着」整段排除在语音
    // 之外——用户先点一下输入框（键盘弹起）再长按，这一按根本到不了录音，交给的是文本框
    // 选字；可空文本框里本来就没有字可选，那道闸拦掉的只有「想说话」这一种动作。
    // 现在：文本框为空时长按一律归语音（键盘起没起都一样）；框里有字时长按仍归选字；
    // 🎙 语音模式无条件归语音。
    // 「键盘不许因长按闪现/抢焦点」的地基一个字没动：键盘没起时闸门在位、文本框压根不
    // 挂载（voiceArmed 仍吃 !keyboardUp，见上）；键盘起时长按也不再交给文本框，
    // 长按过判定线就 stashIme() 收键盘再 voice.start()，焦点照旧不落到框上。
    val voiceHoldMod = Modifier.voiceHold(
        // v0.41（用户点名「键盘弹出时希望长按对话框不会进行语音输入」）：
        // 键盘竖着的时段长按退回文本框选字，语音只由 🎙 或「键盘收起时空框长按」进入。
        enabled = { voiceCurrent(voiceOrigin) && !busy && !voice.listening && !preparingSend &&
            (voiceMode || (input.text.isEmpty() && !keyboardUp)) &&
            (voiceMode || (!fieldPending && !hardwareTyping)) },
        // 第 10 轮：短按松手 = 想打字——记一笔 fieldPending 让下面重组挂回文本框请键盘。
        onTap = { if (voiceCurrent(voiceOrigin) && !voiceMode) fieldPending = true },
        onStart = start@{
            if (!voiceCurrent(voiceOrigin) || busy || preparingSend || voice.listening) return@start
            if (!voice.available) {
                setStatus("这台设备没有语音识别服务，用不了按住说话", true)
            } else if (ctx.checkSelfPermission(android.Manifest.permission.RECORD_AUDIO)
                != android.content.pm.PackageManager.PERMISSION_GRANTED
            ) {
                requestMicPermission()
            } else {
                if (!pressSlot.begin(voiceOrigin)) return@start
                voiceCancel = false
                // 双保险压键盘：第 10 轮起闸门在位时文本框压根不挂载，正常路径这里
                // 是空转；只防极窄的重组间隙里键盘恰好在升的动画途中。
                voiceGestureTick++
                stashIme()
                voice.start()
            }
        },
        onZone = { if (voiceCurrent(voiceOrigin)) voiceCancel = it },
        onFinish = { cancelling ->
            val send = !cancelling && voiceCurrent(voiceOrigin)
            if (!send) pressSlot.consume()
            voice.finish(send)
        },
    )
    // 语音模式开关：切过去先收键盘（stashIme：clearFocus+窗口控制器双保险，第 8 轮
    // 实测 clearFocus 单独用在这 ROM 上键盘不收），输入区整块变成「按住说话」；
    // 切回文字模式不自动弹键盘，用户点输入框自己来，省一次"莫名其妙键盘跳出来"。
    fun setVoiceMode(on: Boolean) {
        voiceMode = on
        attachOpen = false
        modelMenuOpen = false
        if (on) stashIme()
    }

    fun sendFeedback(index: Int, rating: Int) {
        val m = messages.getOrNull(index) ?: return
        if (m.messageId == null) {
            setStatus("这条回复缺少 message_id，无法提交反馈", true); return
        }
        scope.launch {
            // v0.36.1 发版前审查批：反馈是「请求→按 index 落地」路径——回包慢的
            // 那一程里切了会话，index 指向的就是 B 的第 index 行，落不得。
            val epochAtRequest = sessionEpoch
            val sidAtRequest = sessionId
            fun stillHere() = epochAtRequest == sessionEpoch && sidAtRequest == sessionId
            runCatching { Api.feedback(m.messageId, rating) }.onSuccess {
                if (!stillHere()) return@onSuccess
                // 网页：同值再点撤销；message_id 缺失那句错误在上方已拦
                messages = messages.mapIndexed { i, x ->
                    if (i == index) x.copy(feedback = if (x.feedback == rating) null else rating) else x
                }
            }.onFailure {
                if (!stillHere()) return@onFailure
                if (!logoutIf401(it)) setStatus("反馈失败：" + it.message, true)
            }
        }
    }

    // 顶栏标题 = syncTopTitle：在会话清单里查当前 id，查不到就是「新对话」
    val topTitle = sessions.firstOrNull { it.session_id == sessionId }?.title
        ?.ifBlank { "新对话" } ?: "新对话"

    fun closeDrawer() { scope.launch { drawerState.close() } }

    /* 任务卡片的可画字段只在"详情/在途"变了才重算：打字只改 draft，不该每次都把
     * 那份 JSON 再解析一遍。visible 为假就整块不挂——一条不在等人的任务不该占位。 */
    val taskUi = taskCard.takeIf { taskCards.current(Prefs.requestIdentity()) }
    val taskView = remember(taskUi?.detailJson, taskUi?.busy) {
        taskUi?.let { TaskCard.view(it.detailJson, it.busy) }
    }
    // 录音只接管输入区域；上方既有空态仍绘制，手势/推荐写入闸单独判断。
    val homeContentReady = messages.isEmpty() && !sessionLoading && !busy && !streamVisible &&
        !historyWritesBlocked() && taskView?.visible != true && relayQueue.items(queueKeyOf(sessionId)).isEmpty()
    val homeInputEmpty = input.text.isEmpty() && pending.isEmpty() && replyDraft == null
    val homeInputReady = !keyboardUp && !fieldPending && !hardwareTyping && homeInputEmpty
    val homeEpoch = sessionEpoch
    val homeServer = Prefs.baseUrl
    val homeStarterRotation = remember(identityId, homeServer) { HomeStarterRotation() }
    val focusScope = HomeDeckScope(identityId, homeServer, sessionId, homeEpoch)
    var homeRecommendationFocus by remember(focusScope) { mutableStateOf<HomeRecommendationFocus?>(null) }
    val selectedHomeRecommendation = homeRecommendationFocus?.recommendation
    // Keep the expanded list mounted behind the selected draft, but disallow a
    // second prompt or gestures until the focus lease is dismissed.
    // An otherwise empty conversation keeps its one heading while typing or retaining a draft.
    val renderHome = homeContentReady && (voice.listening || (pending.isEmpty() && replyDraft == null))
    val homeHeadingOnly = !voice.listening && (hardwareTyping || input.text.isNotEmpty())
    val showHome = homeContentReady && homeInputReady && !voice.listening
    val homeDeckInteractive = showHome && !modelMenuOpen && settingsPage == null &&
        selectedHomeRecommendation == null && !attachOpen &&
        drawerState.currentValue == DrawerValue.Closed && drawerState.targetValue == DrawerValue.Closed
    val currentHomeAllowed by rememberUpdatedState(homeDeckInteractive)
    val homeFocusInteractive = homeContentReady && !preparingSend && selectedHomeRecommendation != null &&
        pending.isEmpty() && replyDraft == null && !voice.listening &&
        !modelMenuOpen && !attachOpen && settingsPage == null &&
        drawerState.currentValue == DrawerValue.Closed && drawerState.targetValue == DrawerValue.Closed
    val currentHomeFocusAllowed by rememberUpdatedState(homeFocusInteractive)
    LaunchedEffect(homeContentReady, pending.isEmpty(), replyDraft, voice.listening) {
        // Never clear the composer's text here: dispatch, attachment, voice and
        // history/navigation transitions invalidate only the preview lease.
        if (!homeContentReady || pending.isNotEmpty() || replyDraft != null || voice.listening)
            homeRecommendationFocus = null
    }
    val finalAssistant = messages.lastOrNull()?.takeIf {
        suggestionReady == Triple(sessionId, sessionEpoch, it.localId) &&
            completedAssistantForFollowUp(it.role, it.content, it.transient)
    }
    val finalUser = if (finalAssistant != null) messages.dropLast(1).lastOrNull { it.role == "user" } else null
    val showTurnFollowUps = finalAssistant != null && finalUser != null &&
        !sessionLoading && !busy && !streamVisible && !awaitingReplySync && !historyWritesBlocked() &&
        !keyboardUp && !fieldPending && !hardwareTyping && input.text.isEmpty() && pending.isEmpty() && replyDraft == null &&
        !voice.listening && taskView?.visible != true && relayQueue.items(queueKeyOf(sessionId)).isEmpty()
    val currentTurnAllowed by rememberUpdatedState(showTurnFollowUps)
    val localTurnPrompts = remember(identityId, homeServer, sessionEpoch, finalAssistant?.localId, finalUser?.localId) {
        if (finalAssistant != null && finalUser != null)
            localTurnFollowUps(finalUser.content, finalAssistant.content, finalAssistant.localId)
        else emptyList()
    }
    // Paid prediction is opt-in, one-shot and non-blocking. Local phrases are immediate.
    val modelSuggestionsOn = Prefs.followUpModelEnabled(identityId, homeServer)
    val predictionAttempted = remember(identityId, homeServer) { mutableSetOf<String>() }
    val predictionCache = remember(identityId, homeServer) { mutableStateMapOf<String, List<String>>() }
    val turnPredictionKey = if (suggestionModelReady == suggestionReady) {
        finalAssistant?.messageRef?.takeIf { it.isNotBlank() }
            ?.let { ref -> "turn:$sessionId:$ref" }
    } else null
    val predictionRequestKey = if (modelSuggestionsOn && foreground && settingsPage == null &&
        !modelMenuOpen && drawerState.currentValue == DrawerValue.Closed) {
        if (showTurnFollowUps) turnPredictionKey else null
    } else null
    val currentPredictionKey by rememberUpdatedState(predictionRequestKey)
    LaunchedEffect(predictionRequestKey, identityId, homeServer) {
        val key = predictionRequestKey ?: return@LaunchedEffect
        val ref = finalAssistant?.messageRef?.takeIf { it.isNotBlank() } ?: return@LaunchedEffect
        val sid = sessionId.takeIf { it.isNotBlank() } ?: return@LaunchedEffect
        if (!modelSuggestionsOn || !predictionAttempted.add(key)) return@LaunchedEffect
        val requestScope = Api.messageScope(identityId, homeServer)
        if (!requestScope.current()) return@LaunchedEffect
        val reply = try {
            Api.followUpSuggestions(
                sid, ref, java.util.Calendar.getInstance().get(java.util.Calendar.HOUR_OF_DAY), requestScope)
        } catch (e: CancellationException) {
            throw e
        } catch (_: Exception) {
            return@LaunchedEffect // Unsupported/old server/offline: keep local suggestions.
        }
        if (currentPredictionKey != key || !requestScope.current() ||
            !Prefs.followUpModelEnabled(identityId, homeServer)) return@LaunchedEffect
        val clean = safeFollowUpPhrases(reply.suggestions)
        if (reply.source == "model" && clean.size >= 2) {
            if (predictionCache.size >= 64) predictionCache.keys.firstOrNull()?.let { predictionCache.remove(it) }
            predictionCache[key] = clean
        }
    }
    val modelTurnPrompts = if (modelSuggestionsOn && turnPredictionKey != null) predictionCache[turnPredictionKey] else null
    fun chooseTurnSuggestion(text: String) {
        if (!currentTurnAllowed || fieldPending || homeEpoch != sessionEpoch ||
            identityId != Prefs.currentEntry()?.userId.orEmpty() || homeServer != Prefs.baseUrl ||
            input.text.isNotEmpty() || busy || streamVisible || sessionLoading || voice.listening ||
            pending.isNotEmpty() || currentReply() != null || messages.lastOrNull()?.localId != finalAssistant?.localId) return
        input = TextFieldValue(text, selection = TextRange(text.length))
        if (!voiceMode) fieldPending = true
    }
    fun homeStillCurrent() = currentHomeAllowed && !fieldPending && homeEpoch == sessionEpoch &&
        identityId == Prefs.currentEntry()?.userId.orEmpty() && homeServer == Prefs.baseUrl &&
        messages.isEmpty() && !sessionLoading && !busy && !streamVisible &&
        input.text.isEmpty() && pending.isEmpty() && currentReply() == null && !voice.listening &&
        !historyWritesBlocked()
    fun chooseHomeSuggestion(text: String): Boolean {
        if (!homeStillCurrent()) return false
        input = TextFieldValue(text, selection = TextRange(text.length))
        if (!voiceMode) fieldPending = true
        return true
    }
    fun chooseHomeRecommendation(recommendation: HomeRecommendation, mode: HomeRecommendationMode): Boolean {
        if (!homeStillCurrent() || preparingSend || attachOpen || homeRecommendationFocus != null) return false
        // BODY opens an empty topic composer; ACTION fills the concrete task prompt.
        // Both use the same scope lease and the actual keyboard-opening path.
        if (voiceMode) setVoiceMode(false)
        if (mode == HomeRecommendationMode.ACTION && !chooseHomeSuggestion(recommendation.prompt)) return false
        homeRecommendationFocus = HomeRecommendationFocus(focusScope, recommendation, mode)
        fieldPending = true
        return true
    }
    fun sendFromComposer(text: String, rendered: ReplyPresentation<ReplyTarget, QuoteOrigin>?,
                         origin: QuoteOrigin, focusAtRender: HomeRecommendationFocus?) {
        val currentFocus = homeRecommendationFocus
        // A stale send control cannot replace a newer selection or silently lose one.
        if (if (currentFocus == null) focusAtRender != null else !currentFocus.sameLease(focusAtRender)) {
            if (hostCurrent()) setStatus("推荐内容已变化，请确认后再发送", true)
            return
        }
        if (currentFocus == null || currentFocus.mode != HomeRecommendationMode.BODY) {
            sendComposer(text, rendered, origin)
            return
        }
        // Validate the same reply/navigation lease as ordinary typed sends before
        // touching a draft. Topic body context belongs only to this empty local chat.
        if (origin != currentQuoteOrigin() || !hostCurrent() || !composerVm.reply.matches(rendered, origin) ||
            !currentHomeFocusAllowed || preparingSend || busy || streamVisible || sessionLoading ||
            historyWritesBlocked() || awaitingReplySync || messages.isNotEmpty() ||
            voiceMode || voice.listening || attachOpen || pending.isNotEmpty() || currentReply() != null ||
            rendered != null || text != input.text ||
            focusScope != HomeDeckScope(identityId, Prefs.baseUrl, sessionId, sessionEpoch)) return
        val contextualText = currentFocus.contextualBodyText(focusScope, text) ?: return
        // Explicit send materializes the exact, visible user message first. Existing
        // preflight captures and clears that same draft only on accepted dispatch.
        // On failure the complete text stays editable; a retry cannot double-prefix.
        input = TextFieldValue(contextualText, selection = TextRange(contextualText.length))
        homeRecommendationFocus = null
        sendComposer(input.text, rendered, origin)
    }
    fun dismissHomeRecommendation(expected: HomeRecommendationFocus) {
        if (!currentHomeFocusAllowed || !hostCurrent() ||
            focusScope != HomeDeckScope(identityId, Prefs.baseUrl, sessionId, sessionEpoch) ||
            homeRecommendationFocus != expected) return
        // Only the exact untouched generated draft can be cleared. A user edit
        // (even if reverted), pasted text, or attachment can never be discarded.
        if (expected.canClearDraft(focusScope, input.text) && pending.isEmpty() && currentReply() == null)
            input = TextFieldValue("")
        homeRecommendationFocus = null
        stashIme()
    }
    BackHandler(enabled = homeFocusInteractive && !keyboardUp && !fieldPending) {
        homeRecommendationFocus?.let { dismissHomeRecommendation(it) }
    }

    // 第 11 轮改判（对齐 DeepSeek/豆包）：输入框恢复系统默认文字工具条——键盘起着
    // 时长按输入框出复制/粘贴/全选（光标旁）；键盘没起时输入位是占位条，单点不挂框
    // 不冒菜单、长按归语音。语音长按只在键盘收起（或语音模式）时接管，靠 voiceHold
    // 的 enabled 门控分流。
    // v0.39.x 驾驶舱：环/账本读数收进 remember——组合每拍都重算一遍全量估算太贵。
    // 修复轮 I-1：键必须按「值」入，不按 .size——usage/校准/整理都是往既有键上覆写，
    // size 恒定不变，换默认模型、同一会话第二次轻量整理、设置页改角色/预算回来，
    // 全都会吃旧缓存。先把 contextRingInfo 读的非快照态取成局部值，逐个入键；
    // ringTick 保留（预算住在 SharedPreferences，纯非快照写入仍靠它敲拍）。
    val ringProviderId = currentProvider()?.id ?: Prefs.defaultProviderId
    val ringBudget = Prefs.contextBudgetK(ringProviderId)
    val ringPersona = Prefs.persona(sessionId)
    val ringUsage = lastUsageByKey["$sessionId:$ringProviderId"]
    val ringClientK = lastClientKByKey["$sessionId:$ringProviderId"]
    val ringDrop = contextDropBySession[sessionId] ?: 0
    val ringQueue = relayQueue.items(queueKeyOf(sessionId))
    // Typing recomputes the draft estimate only. History tokenization is keyed
    // to the actual mounted history/persona/drop, not to keystrokes or queue edits.
    val ringCtx = remember(identityId, navigationServer, sessionId, sessionEpoch, messages, ringDrop, ringPersona) {
        clientCtx(ringPersona)
    }
    val ringInputTokens = remember(input.text) { Api.estimateTokens(input.text) }
    val ringInfo = remember(ringCtx, ringInputTokens, ringTick, sessionId, sessionEpoch,
        providers, ringProviderId, ringBudget, ringPersona, ringUsage, ringClientK,
        ringDrop, ringQueue) { contextRingInfo(ringCtx, ringInputTokens) }
    // 队列的「待发」只在账本里做附注：usedK/pct 是实发口径，还没发出去的不许混进去。
    val queuedK = relayQueue.items(queueKeyOf(sessionId)).sumOf { it.k }
    ModalNavigationDrawer(
        drawerState = drawerState,
        // 第 14 轮（用户真机：按住语音向右滑，整页被抽屉手势拖开、录音卡跟着错位，
        // 「非常影响观感」）：录音进行中锁死抽屉滑动手势——手指正占在语音状态机上，
        // 任何横向拖拽都不该再被第二套手势抢走。松手退场即恢复。
        // （此参数名按 material3 BOM 2024.06.00 定；新版改名了，别照旧名写——CI 红过一次）
        gesturesEnabled = !voice.listening,
        drawerContent = {
            SessionDrawer(
                tick = drawerTick,
                currentId = sessionId,
                currentTitle = topTitle,
                sessions = if (drawerCurrent()) sessions else emptyList(),
                onNewChat = {
                    // 网页 newChat：先清空再 ensureSession —— 新对话立刻建出来
                    scope.launch(start = CoroutineStart.UNDISPATCHED) {
                        if (!drawerCurrent() || sessionCatalog.creationBusy()) return@launch
                        sessionId = ""; Prefs.lastSessionId = ""
                        // v0.36.1：换会话根同样先作废在途的 getSession、清屏再走，
                        // 旧列表不许挂到"新对话"标题下。
                        // 动效批：这也是一次切换，打过标后走完整转场。
                        swappedOnce = true
                        sessionEpoch++; sessionLoading = false; messages = emptyList()
                        if (ensureSession(requestCurrent = ::drawerCurrent) && drawerCurrent()) closeDrawer()
                    }
                },
                onOpen = { id ->
                    if (drawerCurrent() && sessions.any { it.session_id == id }) {
                        openSession(id); closeDrawer()
                    }
                },
                onMemory = { settingsPage = "memory"; closeDrawer() },
                onTasks = { settingsPage = "tasks"; closeDrawer() },
                onSettings = { settingsPage = ""; closeDrawer() },
                onModelService = { settingsPage = "providers"; closeDrawer() },
                hostCurrent = ::drawerCurrent,
                onPrepareDelete = ::prepareSessionDelete,
                deleteIntentCurrent = ::pendingSessionDelete,
                onCancelDelete = { sessionCatalog.cancelDelete(it.ticket) },
                onDeleteConfirmed = ::deleteConfirmedSession,
                onRefreshSessions = { refreshSessionsNow() },
                onClose = { closeDrawer() },
            )
        },
    ) {
        // Paint the whole window, then emulate the old system-fitted viewport inside
        // the chat branch only. Safe drawing owns the IME and system bars for
        // composer/list/voice, so no child needs its own animated IME padding.
        // Keep the ModalNavigationDrawer itself outside this padding so its surface and
        // dimming scrim reach both physical screen edges.
        Box(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background).safeDrawingPadding()) {
            Column(Modifier.fillMaxSize()) {
                // ---------- 顶栏：单行品牌/模型与账户，当前会话名移入侧栏 ----------
                ChatTopNavigation(
                    sessionTitle = topTitle,
                    modelName = if (providers.any { it.usable }) currentProvider()?.name ?: "选择模型" else null,
                    accountName = Prefs.username.ifBlank { "未登录" },
                    onOpenDrawer = { scope.launch { drawerState.open() } },
                    onChooseModel = { modelMenuOpen = true; attachOpen = false; modelMenuGeneration++ },
                    onOpenAccount = {
                        if (hostCurrent() && !voice.listening) {
                            stashIme()
                            attachOpen = false; modelMenuOpen = false
                            settingsPage = "accounts"
                        }
                    },
                )

                // ---------- v0.36.1 动效批：会话切换「挤入卡片」（方案 A） ----------
                // 只动消息区这一张卡（输入卡/顶栏/抽屉本体不在转场射程）。
                // AnimatedContent 以 sessionId 为 contentKey：流式 token、消息增减只换
                // 快照内容不换 key——同一张卡就地换内容，绝不触发转场；只有换会话才换
                // key 整卡对调。新卡从抽屉侧（左）轻微滑入、放大、淡入，旧卡向右轻微
                // 滑出、缩小、淡出；新卡 zIndex 恒高于旧卡（旧卡从底下退走）。
                // 旧卡画 card.msgs——切换那一刻的快照——退出过程不读新会话的 messages；
                // 交互回调全部 live 闸门把关，旧卡是一张只许看的过场海报。
                // 时长/缓动见文件级常量；变换走 AnimatedContent 自带的 graphicsLayer
                // 通道，本转场不在每帧重组里做任何测量级重活。
                AnimatedContent(
                    targetState = swapTarget,
                    contentKey = { it.sid },
                    transitionSpec = {
                        // 首次组合不播（swappedOnce 由真实切换入口打标）；
                        // 系统动画缩放为 0（用户关了动画）时旁路转场，直接换卡。
                        if (animScaleOff || !swappedOnce)
                            EnterTransition.None togetherWith ExitTransition.None
                        else {
                            // 中缀 togetherWith 必须跟在左值同一行（Kotlin 解析规则），
                            // 六段式写不清爽——先各自攒出 enter/exit 再拼。
                            // v0.36.1 审查批对齐口径：位移按 -12%/+18% 卡宽直写
                            // （旧的 -it/12≈-8.3%、it/5=+20% 与提案对不上）；乘积是
                            // Float，滑入偏移要 Int，收尾取整、判据仍锁在系数上。
                            val enter = slideInHorizontally(
                                animationSpec = tween(SESSION_SWAP_ENTER_MS,
                                    easing = SESSION_SWAP_EASING),
                                initialOffsetX = { (-it * 0.12f).toInt() }) +
                                scaleIn(
                                    animationSpec = tween(SESSION_SWAP_ENTER_MS,
                                        easing = SESSION_SWAP_EASING),
                                    initialScale = 0.96f) +
                                fadeIn(tween(SESSION_SWAP_ENTER_MS,
                                    easing = SESSION_SWAP_EASING))
                            val exit = slideOutHorizontally(
                                animationSpec = tween(SESSION_SWAP_EXIT_MS,
                                    easing = SESSION_SWAP_EASING),
                                targetOffsetX = { (it * 0.18f).toInt() }) +
                                scaleOut(
                                    animationSpec = tween(SESSION_SWAP_EXIT_MS,
                                        easing = SESSION_SWAP_EASING),
                                    targetScale = 0.94f) +
                                fadeOut(tween(SESSION_SWAP_EXIT_MS,
                                    easing = SESSION_SWAP_EASING))
                            enter togetherWith exit
                        }
                    },
                    modifier = Modifier.weight(1f).fillMaxWidth(),
                ) { card ->
                    // live = sessionId 当前指着的那张卡；旧卡一进入退场就不再 live。
                    val live = card.sid == sessionId
                    // LazyListState 只能挂一枚 LazyColumn：转场那一帧新旧两张共用
                    // listState 会当场炸。live 卡用外层 listState（贴底效果、近底
                    // 判据、悬浮箭头都钉在它上面）；旧卡拿一次性 state——220ms 的
                    // 退场不再关心滚动位置。
                    val areaListState = if (live) listState else rememberLazyListState()
                    // 只禁消息区的误触；录音手势锚点在下面独立 composer，不会被拦截。
                    Box(Modifier.fillMaxSize().zIndex(if (live) 1f else 0f)
                        .blockRecordingHistoryTouches(voice.listening)) {
                        // ---------- .messages：padding 14/12/6，条目间 gap 22 ----------
                        LazyColumn(Modifier.fillMaxWidth()
                            .padding(horizontal = 12.dp),
                            state = areaListState,
                            userScrollEnabled = !voice.listening,
                            contentPadding = PaddingValues(top = 14.dp, bottom = 6.dp),
                            verticalArrangement = Arrangement.spacedBy(22.dp)) {
                            if (card.msgs.isEmpty() && (!live || (!busy && !streamVisible))) {
                                if (card.loading) item {
                                    // v0.36.1 读取中：旧消息已清、空态英雄不画——一行了无负担的
                                    // 提示顶着；数据回来后 key 没变，在同一次转场里填上，
                                    // 不发生第二次转场。
                                    Text("正在读取会话…", fontSize = 13.sp, color = text3Color(),
                                        modifier = Modifier.padding(horizontal = 4.dp, vertical = 10.dp))
                                }
                            }
                            itemsIndexed(card.msgs, key = { _, m -> m.messageId ?: "local-${m.localId}" }, contentType = { _, m -> m.role }) { index, m ->
                                val actionEpoch = sessionEpoch
                                val actionServer = navigationServer
                                fun currentRow(): Boolean = live && drawerCurrent() && actionEpoch == sessionEpoch &&
                                    card.sid == sessionId && Prefs.baseUrl == actionServer &&
                                    messages.getOrNull(index)?.localId == m.localId
                                fun editableRow(): Boolean = currentRow() && m.role == "user" &&
                                    !m.transient && !busy && !preparingSend && reactionsPending.isEmpty() &&
                                    !streamVisible && !awaitingReplySync && !historyWritesBlocked()
                                MessageRow(
                                    m = m,
                                    active = live && !voice.listening,
                                    isLastAssistant = m.role == "assistant" &&
                                        index == card.msgs.lastIndex && (!live || !streamVisible),
                                    editing = live && m.role == "user" && editingIndex == index,
                                    streaming = live && (busy || preparingSend || streamVisible || awaitingReplySync || historyWritesBlocked()),
                                    seedDraft = if (live) editingDraft else null,
                                    copyTip = if (live) copyTip?.takeIf { it.first == index }?.second else null,
                                    thumbnailCache = thumbnailCache,
                                    thumbnailIdentity = catalogIdentity,
                                    thumbnailEligible = live && card.sid == sessionId,
                                    thumbnailCurrent = {
                                        live && drawerCurrent() && actionEpoch == sessionEpoch && card.sid == sessionId &&
                                            messages.any { it.localId == m.localId && it.attachments == m.attachments }
                                    },
                                    onStartEdit = { if (editableRow()) { editingDraft = null; editingIndex = index } },
                                    onCancelEdit = { if (currentRow() && m.role == "user") { editingIndex = null; editingDraft = null } },
                                    onSaveEdit = { text ->
                                        scope.launch(start = CoroutineStart.UNDISPATCHED) {
                                            // 旧卡退场中：index 是快照的 index，拿它动全局
                                            // messages 会删错行——点不动才对。
                                            if (!editableRow() || editingIndex != index) return@launch
                                            // v0.36.1 发版前审查批：persist 是挂起点，保存
                                            // 在途时用户完全可能切了会话——回包之后的每一处
                                            // 落地（编辑态回填、消息列表、起重流）都必须还是
                                            // 出发那一号那一会话，否则整包作废。
                                            val epochAtAction = sessionEpoch
                                            val sidAtAction = sessionId
                                            val requestIdentity = Prefs.requestIdentity()
                                            val runScope = Api.messageScope(identityId, navigationServer)
                                            if (!runScope.current()) return@launch
                                            fun stillHere() =
                                                requestIdentity == Prefs.requestIdentity() && runScope.current() &&
                                                epochAtAction == sessionEpoch &&
                                                    sidAtAction == sessionId && currentRow()
                                            val next = messages.take(index).toMutableList()
                                            next.add(messages[index].copy(content = text, messageRef = null, reaction = null, replyTo = null))
                                            // T2.2 AC-3：先落服务端，失败就退回编辑态且草稿原样保留
                                            // （网页同判据：commit 里 await 抛错就不 renderMessages，
                                            // 编辑框和字都还在，按下一次「保存」即重试）。
                                            if (!applyHistoryMutation(next, requestIdentity, runScope, ::stillHere,
                                                    regenerate = true, publish = {
                                                        editingIndex = null; editingDraft = null
                                                        messages = next
                                                    })) {
                                                if (stillHere()) {
                                                    if (index <= messages.lastIndex) {
                                                        editingIndex = index; editingDraft = text
                                                    } else { editingIndex = null; editingDraft = null }
                                                }
                                                return@launch
                                            }
                                        }
                                    },
                                    reactionPending = m.messageRef?.let { reactionsPending[it] == true } ?: false,
                                    onReply = {
                                        if (currentRow() && !busy && !preparingSend && !streamVisible && !awaitingReplySync && !m.transient &&
                                            messages[index].messageRef == m.messageRef) {
                                            val ref = m.messageRef
                                            if (!ref.isNullOrBlank()) {
                                                val quoteScope = Api.messageScope(identityId, actionServer)
                                                val quoteOrigin = currentQuoteOrigin()
                                                if (quoteScope.current() && quoteScope.renewal?.identity == quoteOrigin.identity) {
                                                    composerVm.reply.select(ReplyTarget(ref, m.role, m.content.take(180)),
                                                        quoteScope, quoteOrigin)
                                                    setVoiceMode(false)
                                                }
                                            }
                                        }
                                    },
                                    onReaction = { emoji ->
                                        val ref = m.messageRef
                                        if (currentRow() && !preparingSend && !ref.isNullOrBlank() &&
                                            messages[index].messageRef == ref && reactionsPending[ref] != true) {
                                            val requestScope = Api.messageScope(identityId, actionServer)
                                            val desired = emoji.takeUnless { it == messages[index].reaction }
                                            reactionsPending[ref] = true
                                            scope.launch {
                                                try {
                                                    val result = Api.reactToMessage(card.sid, ref, desired, requestScope)
                                                    if (currentRow() && requestScope.current() &&
                                                        result.message_ref == ref &&
                                                        (result.reaction == null || result.reaction in MESSAGE_REACTIONS)) {
                                                        messages = messages.map {
                                                            if (it.localId == m.localId && it.messageRef == ref)
                                                                it.copy(reaction = result.reaction) else it
                                                        }
                                                    }
                                                } catch (ce: CancellationException) {
                                                    throw ce
                                                } catch (e: Exception) {
                                                    if (currentRow() && requestScope.current()) {
                                                        setStatus("表情回应未确认，请刷新会话后再试", true)
                                                        if (e is ApiException && (e.status == 404 || e.status == 409)) {
                                                            messages = messages.map {
                                                                if (it.localId == m.localId) it.copy(messageRef = null) else it
                                                            }
                                                            currentReply()?.takeIf { it.target.message_ref == ref }
                                                                ?.let(composerVm.reply::clear)
                                                        }
                                                    }
                                                } finally {
                                                    reactionsPending.remove(ref)
                                                }
                                            }
                                        }
                                    },
                                    onCopy = { ok ->
                                        if (live) copyTip = index to (if (ok) "已复制" else "失败")
                                    },
                                    onDelete = {
                                        scope.launch(start = CoroutineStart.UNDISPATCHED) {
                                            if (!editableRow()) return@launch
                                            val requestIdentity = Prefs.requestIdentity()
                                            val runScope = Api.messageScope(identityId, navigationServer)
                                            fun stillHere() = requestIdentity == Prefs.requestIdentity() &&
                                                runScope.current() && currentRow()
                                            val next = messages.filterIndexed { i, _ -> i != index }
                                            applyHistoryMutation(next, requestIdentity, runScope, ::stillHere,
                                                regenerate = false, publish = { messages = next })
                                        }
                                    },
                                    onRegen = {
                                        scope.launch(start = CoroutineStart.UNDISPATCHED) {
                                            if (!live || awaitingReplySync || !currentRow()) return@launch
                                            if (!allowHistoryWrite()) return@launch
                                            if (busy || preparingSend || streamVisible || m.role != "assistant" || index != messages.lastIndex) return@launch
                                            val epochAtAction = sessionEpoch
                                            val sidAtAction = sessionId
                                            val requestIdentity = Prefs.requestIdentity()
                                            val runScope = Api.messageScope(identityId, navigationServer)
                                            if (!runScope.current()) return@launch
                                            fun stillHere() = epochAtAction == sessionEpoch &&
                                                sidAtAction == sessionId && requestIdentity == Prefs.requestIdentity() &&
                                                runScope.current() && currentRow()
                                            val keep = messages.take(index)
                                            applyHistoryMutation(keep, requestIdentity, runScope, ::stillHere,
                                                regenerate = true, publish = { messages = keep })
                                        }
                                    },
                                    onFeedback = { if (currentRow() && m.role == "assistant") sendFeedback(index, it) },
                                    onToggleTrace = {
                                        // 人点过就尊重人的选择（落定时的"自动折叠"只没被碰过的面板）
                                        if (live && !voice.listening) messages = messages.mapIndexed { i, x ->
                                            if (i == index)
                                                x.copy(traceExpanded = !x.traceExpanded) else x
                                        }
                                    },
                                    onOpenUrl = { url -> if (!voice.listening) onOpenUrl(url) },
                                )
                            }
                            // v0.39 性能 A 包：挂载条件吃派生量 streamVisible（组合期
                            // 只读"有没有正文"这一个布尔），streamText 的字符串读取
                            // 挪进 item 体内——StreamingBubble 拿最新快照重画它自己。
                            if (live && streamVisible) item {
                                    // 流式气泡属于"当下这张卡"：旧卡退场 220ms 里若新会话
                                    // 恰好在流式，不许把这轮的字画到旧卡上。
                                    val approvalAtRender = streamApproval
                                    val ownerAtRender = actions.active
                                    StreamingBubble(streamText.orEmpty(), streamTrace, streamTraceOpen,
                                        onToggleTrace = {
                                    val owner = ownerAtRender
                                    if (owner != null && actions.current(owner) && owner.scope.identityCurrent() &&
                                        hostCurrent() && owner.sessionId == sessionId && owner.epoch == sessionEpoch)
                                        streamUi.toggleTrace()
                                },
                                        onOpenUrl = onOpenUrl,
                                        approval = approvalAtRender,
                                        onApprovalDecision = { decision ->
                                    val cur = approvalAtRender ?: return@StreamingBubble
                                    val owner = ownerAtRender ?: return@StreamingBubble
                                    fun stillHere() = actions.current(owner) && owner.scope.identityCurrent() &&
                                        hostCurrent() && owner.sessionId == sessionId && owner.epoch == sessionEpoch
                                    if (!stillHere()) return@StreamingBubble
                                    val command = actions.claimApproval(owner, cur, decision,
                                        System.currentTimeMillis(), owner.scope.current()) ?: return@StreamingBubble
                                    scope.launch {
                                        if (!stillHere() || !actions.owns(command)) return@launch
                                        if (!owner.scope.current() || owner.stopClaimed) {
                                            actions.completeApproval(command, false)
                                            return@launch
                                        }
                                        val confirmed = try {
                                            Api.confirmApproval(command.rendered.ticketId, command.decision, owner.scope)
                                            true
                                        } catch (e: CancellationException) {
                                            throw e
                                        } catch (_: Exception) {
                                            false // A lost response is not an approval/rejection receipt.
                                        }
                                        if (stillHere()) actions.completeApproval(command, confirmed && owner.scope.current())
                                    }
                                })
                            }
                            // v0.35 #99：卡片挂在消息与流式气泡之后。它是"这一轮停下来等你"，
                            // 不该夹在历史中间；状态住在 ChatScreen 层，滚出视口再回来还是同一份。
                            // 动效批：任务卡同样只挂 live 卡——它是当前会话的状态，不是快照。
                            val tc = taskUi
                            val tv = taskView
                            if (live && tc != null && tv != null && tv.visible) {
                                item(key = "task-card") {
                                    TaskWaitingCard(
                                        view = tv,
                                        draft = tc.draft,
                                        busy = tc.busy,
                                        error = tc.error,
                                        onDraft = { t -> taskCards.edit(tc, t, Prefs.requestIdentity()) },
                                        onSubmit = { submitTaskAnswer(tc) },
                                    )
                                }
                            }
                        }
                        // Home is a fixed sibling viewport, not a variable-height lazy item.
                        if (live && renderHome && !card.loading) {
                            HomeImeViewport(
                                typing = typingSurface && !voice.listening,
                                headingOnly = homeHeadingOnly,
                                focusMode = selectedHomeRecommendation != null && !voice.listening,
                                reduceMotion = animScaleOff,
                                imeBottomPx = { imeInsets.getBottom(density) },
                            ) { imeLayers ->
                                HomeDeckHost(
                                    deckScope = HomeDeckScope(identityId, homeServer, card.sid, homeEpoch),
                                    starterRotation = homeStarterRotation,
                                    imeLayers = imeLayers,
                                    interactive = homeDeckInteractive,
                                    animScaleOff = animScaleOff,
                                    validateBoundary = { card.sid == sessionId && homeStillCurrent() },
                                    selectedRecommendation = selectedHomeRecommendation,
                                    onRecommendation = { recommendation, mode ->
                                        card.sid == sessionId && chooseHomeRecommendation(recommendation, mode)
                                    },
                                    onSuggestion = { text ->
                                        card.sid == sessionId && chooseHomeSuggestion(text)
                                    },
                                )
                            }
                            val focusAtRender = homeRecommendationFocus
                            if (focusAtRender != null && !voice.listening) {
                                HomeSuggestionFocusOverlay(focusAtRender.recommendation,
                                    bodyContext = focusAtRender.mode == HomeRecommendationMode.BODY,
                                    interactive = homeFocusInteractive, animScaleOff = animScaleOff,
                                    onDismiss = { dismissHomeRecommendation(focusAtRender) })
                            }
                        }
                    }
                }

                // ---------- .composer：附件行 / 建议 / 输入卡 / 下挂两张玻璃面板 ----------
                Column(Modifier.fillMaxWidth()
                    // 录音卡顶部有圆角，且识别文字/IME 会改变覆盖范围，不能靠它的高度遮住输入卡。
                    // 只停画整块 composer：保留原测量、布局与按住事件的 Box，结束恢复同一节点。
                    .graphicsLayer { alpha = if (voice.listening) 0f else 1f }
                    .onSizeChanged { composerPx.intValue = it.height }
                    .padding(horizontal = 12.dp)
                    .padding(top = 4.dp, bottom = 12.dp)) {
                    renderedReply?.let { selection ->
                        val target = selection.target
                        Row(Modifier.fillMaxWidth().background(MaterialTheme.colorScheme.surfaceVariant,
                            RoundedCornerShape(12.dp)).padding(horizontal = 12.dp),
                            verticalAlignment = Alignment.CenterVertically) {
                            Column(Modifier.weight(1f).padding(vertical = 8.dp)) {
                                Text(if (target.role == "user") "回复你自己" else "回复助手",
                                    color = MaterialTheme.colorScheme.primary, fontSize = 12.sp)
                                Text(target.excerpt, maxLines = 2, overflow = TextOverflow.Ellipsis,
                                    color = MaterialTheme.colorScheme.onSurface, fontSize = 13.sp)
                            }
                            ToolBtn("取消") { composerVm.reply.clearRendered(selection, currentQuoteOrigin()) }
                        }
                    }
                    if (pending.isNotEmpty())
                        AttRow(pending) { a -> pending = pending.filter { it.id != a.id } }
                    // 接力队列条（网页 .queue-strip 对位）：只有待发才挂；暂停态写在
                    // 头行按钮上——排队的人要看得见「为什么还没发」和出口在哪。
                    val qKey = queueKeyOf(sessionId)
                    val queueTicket = navigation.capture()
                    val queueIdentity = Prefs.requestIdentity()
                    fun queueCurrent() = queueIdentity == Prefs.requestIdentity() &&
                        navigation.current(queueTicket, ::identityCurrent)
                    val queueItems = relayQueue.items(qKey)
                    if (queueItems.isNotEmpty())
                        QueueStrip(
                            items = queueItems,
                            paused = relayQueue.isPaused(qKey),
                            onTogglePause = {
                                if (queueCurrent() && relayQueue.isPaused(qKey)) {
                                    relayQueue.resume(qKey)
                                    // 空闲时立刻接力（内部还有 300ms 全量重验）；
                                    // 忙时只解除暂停，等这一轮正常收尾自己接上。
                                    if (!busy) maybeRelay(sessionId, sessionEpoch, normal = true)
                                } else if (queueCurrent()) {
                                    relayQueue.pause(qKey)
                                }
                            },
                            onEdit = { id, text ->
                                if (!queueCurrent()) Unit
                                else if (text.isEmpty()) {
                                    setStatus("改成空的了——想发就补几个字，不想发就删除这条", true)
                                } else {
                                    relayQueue.edit(qKey, id) { it.copy(text = text) }
                                }
                            },
                            onDelete = { id ->
                                if (queueCurrent()) relayQueue.delete(qKey, id)
                            },
                            onShowNow = { item ->
                                if (queueCurrent() && item in relayQueue.items(qKey))
                                    queueNowConfirm = QueueConfirmation(queueIdentity, queueTicket, item)
                            },
                        )
                    if (showTurnFollowUps) {
                        FollowUpSuggestions(modelTurnPrompts ?: localTurnPrompts,
                            fromModel = modelTurnPrompts != null, enabled = true,
                            onSuggestion = { text -> chooseTurnSuggestion(text) })
                    }
                    val composerFocusAtRender = homeRecommendationFocus
                    InputCard(
                        input = input, onInput = { edited ->
                            homeRecommendationFocus = homeRecommendationFocus?.recordEdit(input.text, edited.text)
                            input = edited
                        },
                        focusRequester = inputFocus,
                        bodyRecommendationFocus = composerFocusAtRender?.mode == HomeRecommendationMode.BODY,
                        onSendKey = { sendFromComposer(input.text, renderedReply, quoteOriginAtRender, composerFocusAtRender) },
                        attachOpen = attachOpen,
                        onToggleAttach = { attachOpen = !attachOpen; modelMenuOpen = false },
                        status = status, statusErr = statusErr, busy = busy,
                        chipModel = currentProvider()?.name ?: "选择模型",
                        chipVisible = providers.any { it.usable },
                        onToggleChip = { modelMenuOpen = true; attachOpen = false; modelMenuGeneration++ },
                        ringPct = ringInfo.pct, ringUsedK = ringInfo.usedK,
                        ringBudgetK = ringInfo.budgetK,
                        onRingClick = { contextPanelOpen = true },
                        onStop = { stopNow() },
                        onSend = { sendFromComposer(input.text, renderedReply, quoteOriginAtRender, composerFocusAtRender) },
                        canSend = input.text.isNotBlank() || pending.isNotEmpty(),
                        voiceMod = voiceHoldMod,
                        voiceMode = voiceMode,
                        onToggleVoice = {
                            // Explicit voice mode never inherits a typed topic lease.
                            if (!voiceMode) homeRecommendationFocus = null
                            setVoiceMode(!voiceMode)
                        },
                        keyboardUp = keyboardUp,
                        openingIme = fieldPending,
                        onComposerFocus = { focused ->
                            val lostFocus = composerHadFocus[0] && !focused
                            composerHadFocus[0] = focused
                            if (focused) {
                                imeStash.removeCallbacksAndMessages(null)
                                if (hardwareKeyboardConnected) hardwareInputLease = true
                            } else {
                                hardwareInputLease = false
                                // An initial unfocused mount must not cancel a request;
                                // only a real loss of previously granted focus can.
                                if (lostFocus) fieldPending = false
                            }
                        },
                        voiceArmed = voiceArmed,
                        voiceLive = voice.listening,
                        voiceHintOn = voiceHintOn,
                        voiceHintLabel = voiceServiceLabel,
                        onOpenVoiceService = {
                            val pkg = voiceServicePkg
                            if (pkg == null) {
                                setStatus("没找到语音服务App，去系统设置的「应用管理」里找手机自带的语音助手给它开麦克风")
                                return@InputCard
                            }
                            runCatching {
                                ctx.startActivity(
                                    Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS)
                                        .setData(Uri.fromParts("package", pkg, null))
                                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                            }.onFailure { setStatus("跳不过去，请在系统设置里找到语音服务开麦克风") }
                        },
                        onTrySystemVoice = {
                            homeRecommendationFocus = null
                            trySystemVoice()
                        },
                        onPickEngine = { enginePickerOpen = true },
                        voiceTick = voiceGestureTick,
                        onOpenVoiceCheck = {
                            voiceCheck = null
                            voiceCheckOpen = true
                        },
                    )
                    // 引擎选择弹窗（第 6 轮）：默认引擎连不上自家服务器时，换引擎
                    // 才是正解。列全部候选 + 跟随系统默认 + 系统语音设置直达。
                    if (enginePickerOpen) {
                        // v0.36.1：组合阶段不查系统服务——候选由上面的 LaunchedEffect
                        // 在 IO 线程枚举好，这里只读结果；没回来时明说"正在查找"。
                        val cands = engineCands ?: emptyList()
                        val manualPkg = Prefs.voiceEnginePkg
                        val manualOn = Prefs.voiceEngineCls.isNotEmpty()
                        Dialog(onDismissRequest = { enginePickerOpen = false }) {
                            Surface(shape = RoundedCornerShape(20.dp),
                                color = MaterialTheme.colorScheme.surface,
                                border = BorderStroke(1.dp, MaterialTheme.colorScheme.outline)) {
                                Column(Modifier.padding(vertical = 14.dp)) {
                                    Text("选一个语音识别引擎", fontSize = 16.sp,
                                        fontWeight = FontWeight.SemiBold,
                                        modifier = Modifier.padding(horizontal = 20.dp, vertical = 4.dp))
                                    Text("现在的引擎连不上它自己的服务器，换一个通常就能按住说话了",
                                        fontSize = 12.sp, color = text3Color(),
                                        modifier = Modifier.padding(horizontal = 20.dp, vertical = 2.dp))
                                    Column(Modifier.heightIn(max = 320.dp)
                                        .verticalScroll(rememberScrollState())) {
                                        EngineRow("跟随系统默认", !manualOn) {
                                            applyEngine(null); enginePickerOpen = false
                                            setStatus("已切回系统默认引擎，按住说一句试试")
                                        }
                                        if (engineCands == null)
                                            Text("正在查找可用引擎…",
                                                fontSize = 12.sp, color = text3Color(),
                                                modifier = Modifier.padding(horizontal = 20.dp, vertical = 6.dp))
                                        if (cands.isNotEmpty()) cands.forEach { info ->
                                            EngineRow(info.label,
                                                manualOn && info.pkg == manualPkg) {
                                                applyEngine(info); enginePickerOpen = false
                                                setStatus("已切到「${info.label}」，按住说一句试试")
                                            }
                                        }
                                        if (engineCands != null && cands.isEmpty())
                                            Text("这台手机没枚举到第二个引擎：去「设置 → 应用管理」确认语音服务有没有被停用",
                                                fontSize = 12.sp, color = text3Color(),
                                                modifier = Modifier.padding(horizontal = 20.dp, vertical = 6.dp))
                                        EngineRow("打开系统语音设置") {
                                            enginePickerOpen = false
                                            runCatching {
                                                ctx.startActivity(
                                                    Intent("android.settings.VOICE_INPUT_SETTINGS")
                                                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                                            }.onFailure {
                                                setStatus("这台手机没有系统语音设置页，去「设置 → 应用管理」里找语音服务")
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                    // 语音自检（第 19 轮，小米真机「同意过麦克风还是听不到声音」）：
                    // 四层逐条摊开说人话——设备有没有识别服务 / 跑的是哪个引擎 /
                    // 麦克风授权 / 上一次失败长什么样。用户照着念，就不用猜是哪一层。
                    if (voiceCheckOpen) {
                        Dialog(onDismissRequest = { voiceCheckOpen = false }) {
                            Surface(shape = RoundedCornerShape(20.dp),
                                color = MaterialTheme.colorScheme.surface,
                                border = BorderStroke(1.dp, MaterialTheme.colorScheme.outline)) {
                                Column(Modifier.fillMaxWidth().padding(20.dp)) {
                                    Text("语音自检", fontSize = 16.sp, fontWeight = FontWeight.SemiBold,
                                        color = MaterialTheme.colorScheme.onSurface)
                                    Spacer(Modifier.height(10.dp))
                                    val snap = voiceCheck
                                    if (snap == null) {
                                        Text("正在看这台手机的语音设置…", fontSize = 13.sp,
                                            color = text3Color())
                                    } else {
                                        Text(voiceCheckupWords(snap), fontSize = 13.sp,
                                            color = MaterialTheme.colorScheme.onSurface,
                                            lineHeight = 21.sp)
                                    }
                                    Spacer(Modifier.height(14.dp))
                                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                        if (snap != null && !snap.micGranted)
                                            ActionPill(text = "去允许麦克风", onClick = {
                                                voiceCheckOpen = false
                                                requestMicPermission()
                                            })
                                        ActionPill(text = "知道了", filled = false,
                                            onClick = { voiceCheckOpen = false })
                                    }
                                }
                            }
                        }
                    }
                    // .attach-menu：卡片下方的 surface 面板（网页 DOM 顺序就在 .input-card 之后）
                    AnimatedVisibility(visible = attachOpen,
                        enter = fadeIn(tween(140)) + slideInVertically(tween(140)) { it / 3 }) {
                        FenverSurface(
                            modifier = Modifier.fillMaxWidth().padding(top = 8.dp),
                            color = MaterialTheme.colorScheme.surface,
                            border = BorderStroke(1.dp, MaterialTheme.colorScheme.outline),
                            shape = RoundedCornerShape(16.dp),
                        ) {
                            Row(Modifier.fillMaxWidth().padding(10.dp),
                                horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                                val tileInk = MaterialTheme.colorScheme.onSurfaceVariant
                                AttachTile({ FenverIcon(FenverIcon.Camera, tileInk, Modifier.size(17.dp)) }, "相机") { attachOpen = false; beginAttachment(cameraSlot) { camera.launch(null) } }
                                AttachTile({ FenverIcon(FenverIcon.Image, tileInk, Modifier.size(17.dp)) }, "图片") { attachOpen = false; beginAttachment(pickerSlot) { picker.launch("image/*") } }
                                AttachTile({ FenverIcon(FenverIcon.File, tileInk, Modifier.size(17.dp)) }, "文件") { attachOpen = false; beginAttachment(pickerSlot) { picker.launch("*/*") } }
                            }
                        }
                    }
                    // .model-menu 第 12 轮改版：输入卡下挂的小面板退役，点模型钮改出
                    // 全屏「选择模型」页（豆包同款，见根层 ModelPickerScreen）。
                }
            }
            // 第 13 轮（用户点名全屏版「占据整个屏幕很不美观」）：录音界面收小成
            // 贴在屏幕底部的圆角卡片；原 composer 在录音期间只停止绘制、不卸载，
            // 不再依赖卡片高度遮挡圆边。手势锚点仍在输入位那个 Box：卡片不挂
            // pointerInput、不吃事件，已按下手指的后续事件照常发给锚点。
            // v0.41（用户真机截图：「语音输入还是没有填满」）：原来这里留了 14dp，
            // 卡片下面露出一条窗口底色，和卡片自身的表面色是两个色阶，看着就是没铺满。
            // 现在贴到底，卡片底色改用页面底色（见 VoiceScreen），底下那条导轨也是同一个色，
            // 视觉上从卡片顶一路连续到屏幕底。
            if (voice.listening) {
                VoiceScreen(voice.heard, { voice.level }, voiceCancel,
                    Modifier.align(Alignment.BottomCenter))
            }
            // 修复轮 Minor 6：这层全屏弹层从前只有右上角 × 一个出口——本文件唯一的
            // BackHandler 属于设置弹层（下面那枚），modelMenuOpen 从来没接返回键，
            // 真机上按返回可能直接退到会话外面。enabled 必须绑 modelMenuOpen：不绑就是
            // 常驻吃返回键。收尾走 closeModelMenu()，与 × 同一条路（两份收体会漂移）。
            BackHandler(enabled = modelMenuOpen) { closeModelMenu() }
            // 点模型钮弹出全屏「选择模型」页（对标图 3）：标题 + 右上 × + 模型清单，当前项 ✓。
            if (modelMenuOpen) {
                ModelPickerScreen(
                    models = providers.filter { it.usable },
                    currentId = currentProvider()?.id,
                    card = ModelCardUi(providerRecords, modelCardOpen, modelManage,
                        modelSaving, modelSaved?.first ?: "", modelSaved?.second ?: "",
                        modelCardError, budgetClamped?.first ?: "",
                        budgetClamped?.second ?: 0, budgetClamped?.third ?: 0),
                    onOpenCard = { id ->
                        // 点行展开/收起同一张卡（窄屏一次只开一张，同网页 toggleModelDetail
                        // 的触屏支）；要改能力的那一条才去读完整记录，别白打一枪。
                        val next = if (modelCardOpen == id) "" else id
                        modelCardOpen = next
                        if (next.isNotEmpty()) {
                            // 成功那句**不在这里清**：它绑着"我保存的是哪一张"（savedId），
                            // 由打印它的那张卡消化（网页 Task 9 修复轮 Minor 3 同一判据——
                            // 切出去看一眼再回来，"已保存"不该凭空消失）。错误那句切卡就清。
                            modelCardError = ""
                            val hit = providers.firstOrNull { it.id == next }
                            val active = currentProviderScope()
                            if (!modelRecords.provenFor(active) && providerRecords.isNotEmpty()) invalidateProviderRecords()
                            if (hit != null && hit.can_edit && !modelRecords.provenFor(active)) loadProviderRecords()
                        }
                    },
                    onToggleManage = { on -> modelManage = on },
                    onBudgetTouched = {
                        ringTick++
                        reconcileBudgetCap(currentProvider()?.id ?: "", modelCapK())
                    },
                    onSaveCaps = { id, patch -> saveModelCapabilities(id, patch) },
                    onClose = {
                        // 关掉弹单：卡片收起、三句提示消化掉；管理区**不**清（收起≠退出管理，
                        // 与网页 hideModelMenu 同一判据，注释与代码不许再打反向）
                        closeModelMenu()
                    },
                    onPick = { id ->
                        // 修复轮 Minor 1：换模型走**同一套**收尾。旧代码这里只关了
                        // modelMenuOpen ⇒ 换个模型再打开，还是那张卡展开着、
                        // 还可能重印上一轮那句「已保存/夹小了/失败」。
                        val active = currentProviderScope()?.takeIf { it.sameMountAs(bootProviderScope) } ?: return@ModelPickerScreen
                        val expected = RenewalIdentity(active.owner, active.server, active.generation)
                        val credential = synchronized(Prefs) {
                            if (!hostCurrent() || currentProviderScope() != active || providerProvenance != active ||
                                providers.none { it.id == id && it.usable }) return@ModelPickerScreen
                            val captured = Prefs.latestRenewalScope(expected)?.let { MessageScope(active.owner, active.server, it) }
                            closeModelMenu()
                            Prefs.defaultProviderId = id
                            captured
                        }
                        val intent = ++modelDefaultIntent
                        if (credential != null) scope.launch {
                            if (intent != modelDefaultIntent || !hostCurrent() || currentProviderScope() != active || !credential.current()) return@launch
                            try { Api.setMyDefaultProvider(id, credential) }
                            catch (ce: CancellationException) { throw ce }
                            catch (_: Exception) { /* preserve local selection */ }
                        }
                        setStatus("")
                    },
                )
            }
            // v0.39.x 驾驶舱：点上下文环开账本（弹层）。整理/恢复写 contextDropBySession，
            // 滑杆写 Prefs.setContextBudget——都落在发送真正吃得到的那张表上。
            if (contextPanelOpen) {
                ContextPanel(
                    info = ringInfo,
                    providerId = currentProvider()?.id ?: "",
                    queuedK = queuedK,
                    onBudgetChanged = { ringTick++ },
                    onTidy = { applyContextTidy() },
                    onReset = { resetContextTidy() },
                    onClose = { contextPanelOpen = false },
                )
            }
            // 「立即插话」确认弹层：忙时这一枪的代价是停掉正在生成的回答，必须说破
            // 并让用户点一次确认；空闲时就是「别排队，现在发」。
            queueNowConfirm?.let { confirmation ->
                val item = confirmation.item
                Dialog(onDismissRequest = { queueNowConfirm = null }) {
                    Surface(shape = RoundedCornerShape(20.dp),
                        color = MaterialTheme.colorScheme.surface,
                        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outline)) {
                        Column(Modifier.fillMaxWidth()
                            .padding(horizontal = 20.dp, vertical = 14.dp)) {
                            Text("立即插话", fontSize = 16.sp, fontWeight = FontWeight.SemiBold,
                                color = MaterialTheme.colorScheme.onSurface)
                            Text(item.text, fontSize = 13.sp, maxLines = 3,
                                overflow = TextOverflow.Ellipsis,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                                modifier = Modifier.padding(vertical = 8.dp))
                            Text(if (busy)
                                    "这会停掉正在生成的回答，然后把这条发出去；剩下待发的先暂停。"
                                else
                                    "现在没在生成，这条会直接发出去。",
                                fontSize = 12.sp, color = text3Color())
                            Row(Modifier.fillMaxWidth().padding(top = 10.dp),
                                horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                ActionPill("取消", onClick = { queueNowConfirm = null },
                                    filled = false)
                                ActionPill("确认插话", onClick = {
                                    queueNowConfirm = null
                                    sendQueuedNow(confirmation)
                                })
                            }
                        }
                    }
                }
            }
            // 断网小卡片：顶部居中悬浮，不占布局不推内容；今日静音过就不出
            if (NetMinder.show()) {
                NetMinderCard(Modifier.align(Alignment.TopCenter).statusBarsPadding()
                    .padding(horizontal = 36.dp, vertical = 10.dp))
            }
            // v0.28（用户点名照参考图加「小箭头，点击之后直接跳转到最下方」）：
            // 豆包同款「回到底部」——上翻阅读或流式结尾没在眼前时冒出来，点一下
            // 把最后一项的底边顶到视口底。录音卡盖场、模型页全屏时不抢位，先让路。
            AnimatedVisibility(
                visible = !atBottom && !voice.listening && !modelMenuOpen,
                enter = fadeIn(tween(160)) + scaleIn(tween(160), initialScale = 0.7f),
                exit = fadeOut(tween(120)) + scaleOut(tween(120), targetScale = 0.7f),
                modifier = Modifier.align(Alignment.BottomCenter)
                    .offset { IntOffset(0, -composerPx.intValue - 14.dp.roundToPx()) },
            ) {
                FenverSurface(
                    modifier = Modifier.size(40.dp),
                    color = MaterialTheme.colorScheme.surface,
                    border = BorderStroke(1.dp, MaterialTheme.colorScheme.outline),
                    shape = CircleShape,
                    contentAlignment = Alignment.Center,
                    onClick = {
                        scope.launch {
                            val t = listState.layoutInfo.totalItemsCount
                            if (t > 0) listState.scrollToItem(t - 1, MAX_SCROLL_OFFSET)
                        }
                    },
                ) {
                    FenverIcon(FenverIcon.ArrowDown, MaterialTheme.colorScheme.onSurface, Modifier.size(20.dp))
                }
            }
        }
    }

    // 设置弹层（.modal 手机档：底部出、一张弹层内换 view，不开第二层）。
    // 用户钦定出口只有两个：返回键 和 一级页右上角 ×。M3 1.6 的 ModalBottomSheet
    // 遮罩点击/下拉手势和返回键共用 onDismissRequest 分不开，也没有关手势的参数，
    // 所以这里用全屏 Dialog 自己拼底部弹层：dismissOnClickOutside=false 让点遮罩
    // 彻底无响应，无拖拽手势可关，返回键由弹层内 BackHandler 接管——二级页先退回
    // 一级列表（同 ‹），一级页关整层。
    if (settingsPage != null) {
        Dialog(onDismissRequest = { /* 只有 ×/返回键会改 settingsPage，这里轮不到 */ },
            properties = DialogProperties(usePlatformDefaultWidth = false,
                                          dismissOnClickOutside = false,
                                          dismissOnBackPress = false)) {
            BackHandler {
                val p = settingsPage ?: ""
                settingsPage = if (p.isNotEmpty()) "" else null
            }
            Box(Modifier.fillMaxSize()
                .background(MaterialTheme.colorScheme.scrim.copy(alpha = 0.4f))) {
                Column(Modifier.fillMaxWidth().align(Alignment.BottomCenter)
                    .clip(RoundedCornerShape(topStart = 22.dp, topEnd = 22.dp))
                    .background(MaterialTheme.colorScheme.surface)) {
                    SettingsSheet(
                        page = settingsPage ?: "",
                        cachedProviders = providers,
                        cachedProviderScope = providerProvenance,
                        accountIdentity = catalogIdentity, accountHostCurrent = ::drawerCurrent,
                        onOpenPage = { settingsPage = it },
                        onRequireAuth = { mode -> settingsPage = null; onRequireAuth(mode) },
                        onOpenUrl = onOpenUrl,
                        onModelsChanged = {
                            invalidateProviderRecords()
                            modelListReads.invalidate()
                            scope.launch { loadModelsNow() }
                        },
                        onLoggedOut = { settingsPage = null; onLoggedOut() },
                        // 网页 exportCurrent 的空会话判据：transient 的 ⚠️ 气泡不算话
                        canExport = messages.any { !it.transient },
                    )
                }
            }
        }
    }
}

// 仅挂消息区，不挂根层/输入区：不截获原语音持有手指的事件路径。
private fun Modifier.blockRecordingHistoryTouches(recording: Boolean): Modifier =
    if (recording) pointerInput(Unit) {
        awaitPointerEventScope {
            while (true) awaitPointerEvent(PointerEventPass.Initial).changes.forEach { it.consume() }
        }
    } else this

@Composable
internal fun FollowUpSuggestions(prompts: List<String>, fromModel: Boolean, enabled: Boolean,
                                 modifier: Modifier = Modifier, onSuggestion: (String) -> Unit) {
    if (prompts.isEmpty()) return
    val scheme = MaterialTheme.colorScheme
    Row(modifier.fillMaxWidth().clipToBounds()
        .then(if (enabled) Modifier else Modifier.clearAndSetSemantics {})
        .padding(bottom = 2.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        Text(if (fromModel) "智能建议" else "本地建议", style = MaterialTheme.typography.labelSmall,
            color = scheme.onSurfaceVariant)
        Row(Modifier.weight(1f).horizontalScroll(rememberScrollState(), enabled = enabled),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            prompts.take(3).forEach { text ->
                Box(Modifier.heightIn(min = 48.dp)
                    .then(if (enabled) Modifier.clickable(onClickLabel = "填入输入框") { onSuggestion(text) }
                        else Modifier.clearAndSetSemantics {}),
                    contentAlignment = Alignment.Center) {
                    Text(text, style = MaterialTheme.typography.labelMedium, color = scheme.onSurface,
                        modifier = Modifier.background(scheme.surface, RoundedCornerShape(12.dp))
                            .padding(horizontal = 10.dp, vertical = 6.dp), maxLines = 1)
                }
            }
        }
    }
}

/* ---------------- 待发送附件行（.att-row / .att-chip） ---------------- */
@Composable
private fun AttRow(items: List<AttItem>, onRemove: (AttItem) -> Unit) {
    Row(Modifier.fillMaxWidth().padding(bottom = 8.dp)
        .horizontalScroll(rememberScrollState()),
        horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        items.forEach { a ->
            Row(Modifier.background(MaterialTheme.colorScheme.surfaceVariant,
                RoundedCornerShape(10.dp))
                .border(BorderStroke(1.dp, MaterialTheme.colorScheme.outline),
                    RoundedCornerShape(10.dp))
                .padding(start = 6.dp, end = 8.dp, top = 5.dp, bottom = 5.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Box(Modifier.size(30.dp).background(hoverBg(), RoundedCornerShape(6.dp)),
                    contentAlignment = Alignment.Center) {
                    val attInk = MaterialTheme.colorScheme.onSurfaceVariant
                    if (a.kind == "image") FenverIcon(FenverIcon.Image, attInk, Modifier.size(16.dp))
                    else FenverIcon(FenverIcon.File, attInk, Modifier.size(16.dp))
                }
                Text(a.name, fontSize = 13.sp, maxLines = 1, overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.widthIn(max = 110.dp))
                Text(fmtSize(a.size), fontSize = 11.sp, color = text3Color())
                Box(Modifier.clickable { onRemove(a) }.padding(horizontal = 4.dp).size(18.dp),
                    contentAlignment = Alignment.Center) {
                    FenverIcon(FenverIcon.Close, text3Color(), Modifier.size(14.dp))
                }
            }
        }
    }
}

private fun fmtSize(bytes: Long): String = when {
    bytes < 1024 -> "$bytes B"
    bytes < 1024 * 1024 -> "${bytes / 1024} KB"
    else -> "%.1f MB".format(bytes / 1024.0 / 1024.0)
}

/* 单主题：bg-hover 取官网 --surface-3 那一档，不再按主题分叉。 */
@Composable
internal fun hoverBg(): Color = FenverTokens.BgHover

/** Chat owns a single-line brand/model selector; settings pages keep FenverTopBar.
 * User's current conversation name is still visible in the drawer header, and
 * the hamburger's accessibility label includes it even with the drawer closed.
 */
@Composable
private fun ChatTopNavigation(sessionTitle: String, modelName: String?, accountName: String,
                              onOpenDrawer: () -> Unit, onChooseModel: () -> Unit,
                              onOpenAccount: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    Row(Modifier.fillMaxWidth().heightIn(min = 56.dp).background(scheme.surface)
        .padding(horizontal = 4.dp),
        verticalAlignment = Alignment.CenterVertically) {
        FenverTopBarAction(onOpenDrawer) {
            FenverIcon(FenverIcon.Menu, scheme.onSurface, Modifier.size(24.dp)
                .semantics { contentDescription = "打开会话列表，当前会话：$sessionTitle" })
        }
        Row(Modifier.weight(1f).heightIn(min = 48.dp).clip(RoundedCornerShape(16.dp))
            .then(if (modelName != null) Modifier.clickable(role = Role.Button, onClick = onChooseModel)
                .semantics { contentDescription = "Fenver，切换模型：$modelName" } else Modifier)
            .padding(horizontal = 4.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            Text("Fenver", style = MaterialTheme.typography.titleLarge,
                color = scheme.onSurface, maxLines = 1, overflow = TextOverflow.Ellipsis,
                modifier = if (modelName != null) Modifier.weight(0.9f, fill = false) else Modifier)
            if (modelName != null) {
                Text(modelName, style = MaterialTheme.typography.bodyMedium,
                    color = scheme.onSurfaceVariant, maxLines = 1, overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.weight(1.1f, fill = false))
                FenverIcon(FenverIcon.ChevronDown, scheme.onSurfaceVariant, Modifier.size(18.dp))
            }
        }
        FenverTopBarAction(onOpenAccount) {
            Box(Modifier.size(38.dp).background(scheme.primary, CircleShape)
                .semantics { contentDescription = "打开账户：$accountName" },
                contentAlignment = Alignment.Center) {
                FenverIcon(FenverIcon.Profile, scheme.onPrimary, Modifier.size(24.dp))
            }
        }
    }
}

/* ---------------- 输入卡（第 12 轮真机反馈：豆包三态输入区） ----------------
 * 收起态一行：[声纹] [发消息或按住说话…] [＋]；
 * 单点展开两行：上行「输入消息…」文本区，下行 [声纹] [模型钮] [＋] [发送/停止]。
 * 声纹钮=语音模式开关（切语音换键盘图标+主色）；模型钮点开全屏「选择模型」页。
 * 占位符跟着键盘走：键盘没起「发消息或按住说话…」（长按即说），起了「输入消息…」。
 * 录音中整屏由 VoiceScreen 接管（见 ChatScreen 根层），输入位只留手势锚点。 */

/* One 48dp touch target, smaller visual circle: primary send stands out, while the
 * other tools stay quiet. Press/rotation affects the painted icon, not the touch target. */
@Composable
private fun GhostCircleButton(onClick: () -> Unit, size: Dp, rotation: Float = 0f,
                              fill: Color? = null, label: String,
                              content: @Composable () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val interaction = remember { MutableInteractionSource() }
    val pressed by interaction.collectIsPressedAsState()
    val scale by animateFloatAsState(if (pressed) 0.94f else 1f, tween(120), label = "btnScale")
    Box(Modifier.size(48.dp).clip(CircleShape)
        .clickable(role = Role.Button, interactionSource = interaction, indication = null, onClick = onClick)
        .semantics { contentDescription = label },
        contentAlignment = Alignment.Center) {
        Box(Modifier.size(size)
            .graphicsLayer { scaleX = scale; scaleY = scale; rotationZ = rotation }
            .background(fill ?: if (pressed) scheme.secondaryContainer else scheme.surface, CircleShape),
            contentAlignment = Alignment.Center) { content() }
    }
}

/* 第二行的小胶囊入口（去开麦克风 / 试系统语音）：主色实心与中性两种档位。 */
@Composable
private fun ActionPill(text: String, onClick: () -> Unit, filled: Boolean = true) {
    val scheme = MaterialTheme.colorScheme
    val interaction = remember { MutableInteractionSource() }
    val pressed by interaction.collectIsPressedAsState()
    val scale by animateFloatAsState(if (pressed) 0.94f else 1f, tween(120), label = "pillScale")
    Box(Modifier.graphicsLayer { scaleX = scale; scaleY = scale }
        .clip(RoundedCornerShape(12.dp))
        .background(if (filled) scheme.primaryContainer else scheme.surfaceVariant)
        .clickable(interactionSource = interaction, indication = null, onClick = onClick)
        .heightIn(min = 48.dp).padding(horizontal = 12.dp, vertical = 7.dp),
        contentAlignment = Alignment.Center) {
        Text(text, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis,
            modifier = Modifier.widthIn(max = 200.dp),
            color = if (filled) scheme.primary else scheme.onSurfaceVariant)
    }
}

/* 引擎选择弹窗的一行（第 6 轮）：左侧实心小圆点标"当前在用"，与图标族同手筋。 */
@Composable
private fun EngineRow(name: String, selected: Boolean = false, onClick: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    Row(Modifier.fillMaxWidth().clickable(onClick = onClick)
        .padding(horizontal = 20.dp, vertical = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        Box(Modifier.size(8.dp).background(
            if (selected) scheme.primary else scheme.surfaceVariant, CircleShape)
            .border(BorderStroke(1.dp, if (selected) scheme.primary else scheme.outline),
                CircleShape))
        Text(name, fontSize = 14.sp, color = scheme.onSurface,
            fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Normal,
            modifier = Modifier.weight(1f))
    }
}

/* ---------------- 接力队列条（v0.39.x 驾驶舱 Task 7） ----------------
 * 队列内容全是用户自己刚打的纯文本：一律 Compose Text/BasicTextField 渲染，
 * 不引入任何内嵌浏览视图、不拼标记语言。空队列由调用方整块不挂；暂停态
 * 明写在头行（"已暂停"+继续按钮），别让排队的人以为界面卡死。 */
@Composable
private fun QueueStrip(items: List<QueuedMsg>, paused: Boolean,
                       onTogglePause: () -> Unit, onEdit: (String, String) -> Unit,
                       onDelete: (String) -> Unit, onShowNow: (QueuedMsg) -> Unit) {
    // 行内编辑的临时态：普通 remember——队列一有写（接力弹出队首/入队/删除）就换
    // items，若编辑态跟着挂在 items 键上会被重置，半句草稿凭空消失（修复轮 M-4）。
    // 同 id 的队列写不重置草稿；正在编辑的那条真没了（弹出/删除）才由下面的
    // LaunchedEffect 回收孤儿编辑态。
    var editingId by remember { mutableStateOf<String?>(null) }
    var draft by remember { mutableStateOf("") }
    LaunchedEffect(items) {
        val id = editingId
        if (id != null && items.none { it.id == id }) {
            editingId = null; draft = ""
        }
    }
    val scheme = MaterialTheme.colorScheme
    FenverSurface(
        modifier = Modifier.fillMaxWidth().padding(bottom = 8.dp),
        color = scheme.surface,
        border = BorderStroke(1.dp, scheme.outline),
        shape = RoundedCornerShape(16.dp),
    ) {
        Column(Modifier.padding(horizontal = 12.dp, vertical = 8.dp)) {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text("${items.size} 条待发送", fontSize = 13.sp,
                    fontWeight = FontWeight.SemiBold, color = scheme.onSurface,
                    modifier = Modifier.weight(1f))
                if (paused) {
                    Text("已暂停", fontSize = 12.sp, color = text3Color(),
                        modifier = Modifier.padding(end = 8.dp))
                    ActionPill("继续队列", onClick = onTogglePause)
                } else {
                    ActionPill("暂停", onClick = onTogglePause, filled = false)
                }
            }
            items.forEach { item ->
                Column(Modifier.fillMaxWidth().padding(top = 6.dp)) {
                    if (editingId == item.id) {
                        BasicTextField(
                            value = draft, onValueChange = { draft = it },
                            textStyle = TextStyle(fontSize = 13.sp, color = scheme.onSurface),
                            cursorBrush = SolidColor(scheme.primary),
                            modifier = Modifier.fillMaxWidth()
                                .background(scheme.surfaceVariant, RoundedCornerShape(8.dp))
                                .border(BorderStroke(1.dp, scheme.outline),
                                    RoundedCornerShape(8.dp))
                                .padding(horizontal = 8.dp, vertical = 6.dp),
                            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
                            keyboardActions = KeyboardActions(onDone = {
                                onEdit(item.id, draft.trim()); editingId = null
                            }),
                        )
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp),
                            modifier = Modifier.padding(top = 4.dp)) {
                            ActionPill("保存", onClick = {
                                onEdit(item.id, draft.trim()); editingId = null
                            }, filled = false)
                            ActionPill("取消", onClick = { editingId = null }, filled = false)
                        }
                    } else {
                        Row(Modifier.fillMaxWidth(),
                            verticalAlignment = Alignment.CenterVertically) {
                            Text(item.text, fontSize = 13.sp, color = scheme.onSurface,
                                maxLines = 2, overflow = TextOverflow.Ellipsis,
                                modifier = Modifier.weight(1f))
                            Text("+${item.k}K", fontSize = 11.sp, color = text3Color(),
                                modifier = Modifier.padding(start = 6.dp))
                        }
                        if (item.attachments.isNotEmpty())
                            Text("带 ${item.attachments.size} 个附件", fontSize = 11.sp,
                                color = text3Color())
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            ActionPill("编辑", onClick = {
                                editingId = item.id; draft = item.text
                            }, filled = false)
                            ActionPill("删除", onClick = { onDelete(item.id) }, filled = false)
                            ActionPill("立即插话", onClick = { onShowNow(item) })
                        }
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun InputCard(input: TextFieldValue, onInput: (TextFieldValue) -> Unit,
                      focusRequester: FocusRequester,
                      bodyRecommendationFocus: Boolean,
                      onSendKey: () -> Unit,
                      attachOpen: Boolean, onToggleAttach: () -> Unit,
                      status: String, statusErr: Boolean, busy: Boolean,
                      chipModel: String, chipVisible: Boolean,
                      onToggleChip: () -> Unit,
                      ringPct: Int, ringUsedK: Int, ringBudgetK: Int,
                      onRingClick: () -> Unit,
                      onStop: () -> Unit, onSend: () -> Unit,
                      canSend: Boolean, voiceMod: Modifier,
                      voiceMode: Boolean, onToggleVoice: () -> Unit,
                      keyboardUp: Boolean, openingIme: Boolean,
                      onComposerFocus: (Boolean) -> Unit,
                      voiceArmed: Boolean, voiceLive: Boolean,
                      voiceHintOn: Boolean, voiceHintLabel: String?,
                      onOpenVoiceService: () -> Unit, onTrySystemVoice: () -> Unit,
                      onPickEngine: () -> Unit, onOpenVoiceCheck: () -> Unit,
                      voiceTick: Int) {
    val scheme = MaterialTheme.colorScheme
    // InputCard fills the viewport minus the composer's two 12dp outside margins.
    // Width sizing, not animated IME height; no per-frame constraint subcomposition.
    val controlMetrics = composerControlsMetrics(LocalConfiguration.current.screenWidthDp - 24)
    val controlSize = controlMetrics.visualDiameterDp.dp
    val controlIconSize = controlMetrics.iconDp.dp
    val controlGap = controlMetrics.gapDp.dp
    val view = LocalView.current
    // 第 17 轮（用户验收改判：「粘贴的UI不好看，希望它小一点并且位置跟着光标」）：
    // 第 15 轮的 PopupMenu 竖排大列表换紧凑胶囊 PopupWindow，弹在光标正上方
    // （见 PopupTextToolbar）。只罩输入框这一层，别处文本域不受牵连。
    val toolbarBg = scheme.inverseSurface.toArgb()
    val toolbarFg = scheme.inverseOnSurface.toArgb()
    val nativeToolbar = remember(view, toolbarBg, toolbarFg) {
        PopupTextToolbar(view, toolbarBg, toolbarFg)
    }
    // v0.28.3（真机「空框长按没粘贴」兜底，见 pasteBackstop 注释）：键盘起+空框+
    // 语音闸门不在位时，长按归文本框自家链条；链条哑了（工具条没弹起）才补位。
    val latestInput by rememberUpdatedState(input)
    // The paste popup needs only the latest position on demand. Geometry changes
    // every inset frame but must not write to the Compose snapshot.
    val fieldRect = remember { arrayOfNulls<Rect>(1) }
    // 第 12 轮（豆包三态输入区，用户逐图钦定）：收起=单胶囊 [声纹][发消息或按住
    // 说话…][＋]；单点展开（键盘起/有字/生成中）=上行「输入消息…」文本区 +
    // 下行 [声纹][模型钮][＋][发送/停止]。
    val expanded = composerExpanded(keyboardUp, openingIme, input.text.isNotEmpty(), busy)
    // 语音闸门在位就不挂文本框（第 10 轮零键盘闪机制原样保留）：没框就没焦点可抢。
    val gateOn = voiceMode || voiceArmed || voiceLive
    // 用户要求收起、展开文字输入都用简短品牌占位，长按说明只留在可访问语义。
    val inputPlaceholder = if (bodyRecommendationFocus) "围绕此内容展开对话" else "问问 Fenver"
    val pasteGuardMod = Modifier.pasteBackstop(
        toolbar = nativeToolbar,
        // 「键盘起 + 空框 + 语音闸门不在位」三条件原样保留（只在键盘竖着、文本框真的
        // 挂出来的时候才可能弹粘贴）。第 19 轮空框长按改归语音后，两者靠 voiceTick
        // 分流：这一按期间语音真的开起来了，兜底观察器整趟让位。
        eligible = { !gateOn && keyboardUp && !voiceMode && latestInput.text.isEmpty() },
        anchorRect = { fieldRect[0] },
        voiceTick = { voiceTick },
        onPasteText = { text ->
            val cur = latestInput
            val start = cur.selection.min
            val end = cur.selection.max
            onInput(TextFieldValue(cur.text.replaceRange(start, end, text),
                selection = TextRange(start + text.length)))
        },
    )
    FenverSurface(
        modifier = Modifier.fillMaxWidth(),
        color = scheme.surfaceVariant,
        border = BorderStroke(1.dp, scheme.outline.copy(alpha = 0.55f)),
        shape = RoundedCornerShape(24.dp),
    ) {
        Column(Modifier.padding(horizontal = controlMetrics.horizontalPaddingDp.dp,
            vertical = controlMetrics.verticalPaddingDp.dp)) {
            // 输入位行：锚点 Box 三态同一个节点——收起/展开切换不销毁它，
            // 已按下的手指不会半路丢录音状态机（第 11 轮锚点槽位教训）。
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(controlGap)) {
                if (!expanded) {
                    // 收起左钮：麦克风=语音模式开关；语音模式换键盘图标
                    GhostCircleButton(onClick = onToggleVoice, size = controlSize,
                        fill = if (voiceMode) scheme.primaryContainer else null,
                        label = if (voiceMode) "切换到键盘输入" else "切换到语音输入") {
                        if (voiceMode) FenverIcon(FenverIcon.Keyboard, scheme.primary, Modifier.size(controlIconSize))
                        else FenverIcon(FenverIcon.Mic, scheme.onSurface, Modifier.size(controlIconSize))
                    }
                }
                Box(Modifier.weight(1f).heightIn(min = 42.dp).then(voiceMod)
                    .then(pasteGuardMod)
                    .then(if (gateOn && !voiceLive) Modifier.semantics {
                        contentDescription = if (voiceMode) "按住说话" else "$inputPlaceholder，点击输入文字，长按语音"
                    } else Modifier),
                    contentAlignment = if (gateOn) Alignment.Center else Alignment.TopStart) {
                    if (gateOn) {
                        if (voiceMode) Row(horizontalArrangement = Arrangement.Center,
                            verticalAlignment = Alignment.CenterVertically) {
                            FenverIcon(FenverIcon.Mic, scheme.onSurface, Modifier.size(controlIconSize))
                            Spacer(Modifier.width(8.dp))
                            Text("按住说话", fontSize = 15.sp,
                                fontWeight = FontWeight.SemiBold,
                                color = scheme.onSurface, maxLines = 1, overflow = TextOverflow.Ellipsis)
                        }
                        else Text(if (voiceLive) "正在听你说…" else inputPlaceholder,
                            fontSize = 15.sp, color = text3Color(), maxLines = 1, overflow = TextOverflow.Ellipsis)
                    } else {
                        CompositionLocalProvider(
                            LocalTextToolbar provides nativeToolbar) {
                        BasicTextField(
                            value = input, onValueChange = onInput,
                            textStyle = TextStyle(fontSize = 15.sp, lineHeight = 24.sp,
                                color = scheme.onSurface),
                            cursorBrush = SolidColor(scheme.primary),
                            modifier = Modifier.fillMaxWidth().heightIn(min = 24.dp, max = 200.dp)
                                .padding(horizontal = 6.dp, vertical = 7.dp)
                                .focusRequester(focusRequester)
                                // A newly focused text field (also when a draft already exists)
                                // cancels older delayed hides. Focus is NOT keyboard visibility.
                                .onFocusChanged { onComposerFocus(it.isFocused) }
                                // v0.28.3：兜底粘贴弹胶囊要贴着框——把根坐标量下来备着
                                .onGloballyPositioned { fieldRect[0] = it.boundsInRoot() },
                            // 网页：Enter 发送、Shift+Enter 换行。手机键盘对位：Send 键=发送，
                            // 键盘上的回车/换行键照常插入换行（Gboard 上 Shift 语义由键面自己给）。
                            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Send),
                            keyboardActions = KeyboardActions(onSend = { onSendKey() }),
                            decorationBox = { inner ->
                                Box {
                                    if (input.text.isEmpty())
                                        Text(inputPlaceholder,
                                            fontSize = 15.sp, color = text3Color(),
                                            modifier = Modifier.padding(
                                                horizontal = 6.dp, vertical = 7.dp))
                                    inner()
                                }
                            },
                        )
                        }
                    }
                }
                // 第 13 轮（用户点名「模型切换放到加号旁边，不然我进去了怎么
                // 找到」）：收起态也在 ＋ 左边挂模型钮，不展开输入框也能换模型。
                // v0.39.x 驾驶舱：环钉在模型钮左边（与网页同序）——点环开账本、点钮仍开
                // 模型清单，两个手势互不抢。（这两行各自保持 `if (chipVisible) X(...)` 单句
                // 形状——v02312/v02313/v02314 的静态锁按原文吃这段的间距与整句，别折叠。）
                if (!expanded) {
                    // v0.41：模型钮与上下文环从输入卡退场（模型切换只在顶栏右上角那一处）
                    // 收起右钮：＋附件面板开关；open 态整枚旋转 45° 变「×」语义
                    GhostCircleButton(onClick = onToggleAttach, size = controlSize,
                        rotation = if (attachOpen) 45f else 0f,
                        fill = if (attachOpen) scheme.primaryContainer else null,
                        label = if (attachOpen) "收起附件" else "添加附件") {
                        FenverIcon(FenverIcon.Plus,
                            if (attachOpen) scheme.primary else scheme.onSurface,
                            Modifier.size(controlIconSize))
                    }
                }
            }
            if (expanded) {
                // 下行（对标图 2）：[声纹] [模型钮] … [＋] [发送/停止]。相机钮从输入条
                // 退役（＋面板里「相机」tile 照旧），腾出的位置给豆包同款声纹/模型钮。
                Row(Modifier.fillMaxWidth().padding(top = 6.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(controlGap)) {
                    GhostCircleButton(onClick = onToggleVoice, size = controlSize,
                        fill = if (voiceMode) scheme.primaryContainer else null,
                        label = if (voiceMode) "切换到键盘输入" else "切换到语音输入") {
                        if (voiceMode) FenverIcon(FenverIcon.Keyboard, scheme.primary, Modifier.size(controlIconSize))
                        else FenverIcon(FenverIcon.Mic, scheme.onSurface, Modifier.size(controlIconSize))
                    }
                    // v0.41：输入卡里不再有模型钮/上下文环——用户点名「对话框的模型切换删了吧，
                    // 右上角不是有了吗」。模型切换只保留顶栏那一处，上下文长度也已撤掉，
                    // 这一行只放每轮都要按的东西：[声纹] … [＋] [发送]。
                    Spacer(Modifier.weight(1f))
                    if (busy) {
                        // 生成中：右侧只留「停止」一枚，＋/发送都让位，避免误点
                        Box(Modifier.heightIn(min = 48.dp).clip(CircleShape)
                            .clickable(role = Role.Button, onClickLabel = "停止生成", onClick = onStop),
                            contentAlignment = Alignment.Center) {
                            Row(Modifier.heightIn(min = controlSize)
                                .background(scheme.surface, CircleShape)
                                .padding(horizontal = 12.dp, vertical = 6.dp),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(controlGap)) {
                                FenverIcon(FenverIcon.Stop, scheme.onSurface, Modifier.size(controlIconSize))
                                Text("停止", fontSize = 14.sp, color = scheme.onSurface)
                            }
                        }
                    } else {
                        GhostCircleButton(onClick = onToggleAttach, size = controlSize,
                            rotation = if (attachOpen) 45f else 0f,
                            fill = if (attachOpen) scheme.primaryContainer else null,
                            label = if (attachOpen) "收起附件" else "添加附件") {
                            FenverIcon(FenverIcon.Plus, if (attachOpen) scheme.primary else scheme.onSurface,
                                Modifier.size(controlIconSize))
                        }
                        if (canSend) {
                            // 发送：与工具同尺寸的实心 primary 圆钮，无光晕。
                            GhostCircleButton(onClick = onSend, size = controlSize,
                                fill = scheme.primary, label = "发送消息") {
                                FenverIcon(FenverIcon.ArrowUp, scheme.onPrimary, Modifier.size(controlIconSize))
                            }
                        }
                    }
                }
            }
            // 语音修复行（第 5 轮点名开麦 → 第 6 轮加换引擎）：真机证明这台手机的
            // 病根是引擎连不上自家服务器，不是麦克风——「换个语音引擎」排第一位，
            // 开麦入口降级为辅助。三枚胶囊用 FlowRow 摊开，窄屏换行不挤没。
            if (voiceHintOn) {
                FlowRow(Modifier.fillMaxWidth().padding(top = 6.dp),
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    ActionPill(onClick = onPickEngine, text = "换个语音引擎")
                    ActionPill(onClick = onOpenVoiceService, filled = false,
                        text = if (voiceHintLabel != null) "去给「$voiceHintLabel」开麦克风"
                               else "去开语音服务权限")
                    ActionPill(onClick = onTrySystemVoice, text = "用系统语音输入试试",
                        filled = false)
                    // 第 19 轮：出问题的时候给一条「看看到底卡在哪」——四层逐条摊开，
                    // 用户照着念就能说清是哪一层。
                    ActionPill(onClick = onOpenVoiceCheck, text = "看看语音卡在哪",
                        filled = false)
                }
            }
            // 状态条：6 秒自收（见 ChatScreen 的 LaunchedEffect），不再常驻挡视线
            //（第 4 轮真机反馈）。模型胶囊第 12 轮起搬进展开态下行（豆包同款 Auto 钮），
            // 这里只剩状态文字。
            if (status.isNotEmpty()) {
                Text(status, Modifier.fillMaxWidth().padding(top = 6.dp),
                    fontSize = 12.sp, maxLines = 2,
                    color = if (statusErr) scheme.error else text3Color())
            }
        }
    }
}

/* 第 15 轮起长按菜单不再是 Compose 自绘气泡（点外面不关）。第 15 轮的壳是系统
 * PopupMenu——原生但长相是贴控件角落的竖排大列表；第 17 轮用户验收改判：
 * 「这次改的不错，保持，但是这个粘贴的UI不好看，而且我希望它小一点并且位置是
 * 跟着光标的」。换紧凑胶囊 PopupWindow：横排一行 13sp 小字、10dp 圆角深色卡片
 * （inverseSurface 配色，和系统文本选择条一个味道）、带投影；位置直接用文本框
 * 递来的光标/选区 rect。第 18 轮再收（真机：「粘贴离光标还是有点远」）：多行
 * 选区的 rect 是整个大框，按顶边定位选区长就飘远——改锚选区末端把手：贴 rect
 * 右缘、悬最后一行上方；放不下翻到下方。
 * 非 focusable：不抢输入框焦点、键盘不收；点外面自动收（outsideTouchable）、
 * 选一项即关。动作仍走文本框原回调——只换壳不改行为。接口形状照 BOM 2024.06.00
 * （Compose 1.6.8）的 showMenu(rect, 四个可空回调)；新版才换 textActions/showToolbar 名。 */
private class PopupTextToolbar(
    private val view: View,
    private val bgColor: Int,
    private val fgColor: Int,
) : TextToolbar {
    private var popup: PopupWindow? = null

    override fun showMenu(rect: Rect, onCopyRequested: (() -> Unit)?,
                          onPasteRequested: (() -> Unit)?, onCutRequested: (() -> Unit)?,
                          onSelectAllRequested: (() -> Unit)?) {
        hide()
        val items = ArrayList<Pair<String, (() -> Unit)?>>(4)
        onCutRequested?.let { items.add("剪切" to it) }
        onCopyRequested?.let { items.add("复制" to it) }
        onPasteRequested?.let { items.add("粘贴" to it) }
        onSelectAllRequested?.let { items.add("全选" to it) }
        if (items.isEmpty()) return
        val ctx = view.context
        val dp = ctx.resources.displayMetrics.density
        fun d(v: Float) = (v * dp).toInt()
        val row = LinearLayout(ctx).apply {
            orientation = LinearLayout.HORIZONTAL
            background = GradientDrawable().apply {
                cornerRadius = d(10f).toFloat()
                setColor(bgColor)
            }
            setPadding(d(2f), 0, d(2f), 0)
        }
        for ((label, act) in items) {
            row.addView(TextView(ctx).apply {
                text = label
                setTextColor(fgColor)
                setTextSize(TypedValue.COMPLEX_UNIT_SP, 13f)
                setPadding(d(12f), d(9f), d(12f), d(9f))
                gravity = Gravity.CENTER
                isClickable = true
                setOnClickListener { act?.invoke(); hide() }
            })
        }
        row.measure(View.MeasureSpec.UNSPECIFIED, View.MeasureSpec.UNSPECIFIED)
        val w = row.measuredWidth
        val h = row.measuredHeight
        val screenW = ctx.resources.displayMetrics.widthPixels
        // 第 18 轮（真机：「粘贴离光标还是有点远」+截图）：多行选区递来的 rect
        // 是整个选区的大框，第 17 轮按 rect 顶边定位——选区长就飘得远。改锚到
        // 选区末端（绿色把手所在）：横向贴着 rect 右缘、纵向悬在最后一行上方，
        // 和系统把手工具条同落点；单光标 rect 本来就小，行为不变照样贴光标。
        val x = (rect.right - w - 6f * dp)
            .coerceAtMost(screenW - w - 8f * dp)
            .coerceAtLeast(8f * dp)
        val above = rect.bottom - h - 6f * dp
        val y = if (above >= 0f) above else rect.bottom + 6f * dp
        val p = PopupWindow(row, ViewGroup.LayoutParams.WRAP_CONTENT,
            ViewGroup.LayoutParams.WRAP_CONTENT, false)
        p.isOutsideTouchable = true
        p.elevation = d(12f).toFloat()
        p.showAtLocation(view, Gravity.TOP or Gravity.START, x.toInt(), y.toInt())
        popup = p
    }

    override fun hide() {
        popup?.dismiss()
        popup = null
    }

    override val status: TextToolbarStatus
        get() = if (popup != null) TextToolbarStatus.Shown else TextToolbarStatus.Hidden
}

/* v0.28.3（真机反馈「在这个界面长按怎么没有粘贴了」+截图：键盘起、空框）：
 * Compose 1.6.8 的长按链条里，「粘贴」一项被 clipboardManager.hasText() 把关——
 * 它只认 text/plain 这一种 MIME。国产 ROM 上不少 App 复制出来的剪贴板带的是
 * 自定义/非标准 MIME（内容其实是文字），hasText() 说不算，于是 showMenu 收到
 * 四个全 null 的回调，胶囊静默不弹，用户眼里就是"长按没反应、粘贴没了"。
 * 另一条可疑路径是整条长按链在个别 ROM 上压根没触发（同样无声无息）。
 *
 * 兜底观察器与 voiceHold 同款姿势：挂在输入位锚点 Box 上、PointerEventPass.Final
 * 收事件、一口不吃——文本框自己的正常链照常跑；只有"长按抬手后工具条仍未弹起"
 * （status != Shown，子节点 Main 段先于父节点 Final 段处理同一记 up，判定时机
 * 天然靠后）才补位：直接读平台剪贴板（coerceToText 能把非标准 MIME 里的文字
 * 硬取出来），复用同一只 PopupTextToolbar 弹「粘贴」，插入走 onInput 光标位。
 * 只管空框长按这一被点名的场景：框里有字时长按选词出剪切/复制/粘贴，那条链
 * 的判定不经过 hasText 门（复制项由选区决定），没有同样的哑点。 */
@Composable
private fun Modifier.pasteBackstop(
    toolbar: PopupTextToolbar,
    eligible: () -> Boolean,
    anchorRect: () -> Rect?,
    voiceTick: () -> Int = { 0 },
    onPasteText: (String) -> Unit,
): Modifier {
    val ctx = LocalContext.current
    val eligibleRef = rememberUpdatedState(eligible)
    val tickRef = rememberUpdatedState(voiceTick)
    val rectRef = rememberUpdatedState(anchorRect)
    val pasteRef = rememberUpdatedState(onPasteText)
    return pointerInput(toolbar) {
        val slop = viewConfiguration.touchSlop
        val holdMs = viewConfiguration.longPressTimeoutMillis
        awaitEachGesture {
            val down = awaitFirstDown(requireUnconsumed = false)
            // 第 19 轮：空文本框的长按现在一律归语音（voiceHold 的 enabled 不再让键盘）。
            // 两个 pointerInput 挂在同一个节点上，谁先看到抬手不定——所以拿"这一按期间
            // 语音有没有真的开起来"当判据（计数在 voice.start() 那一刻 +1），不赌时序。
            val tickAtDown = tickRef.value()
            if (!eligibleRef.value()) return@awaitEachGesture
            // 一趟循环等这一指头真正离开：滑出/丢指/取消都拿不到干净的抬手，直接让位。
            // 这段不许包进 run {} 或任何换接收者的挂起 lambda——AwaitPointerEventScope
            // 带 @RestrictSuspension，换了接收者就调不动 awaitPointerEvent（CI 判例）。
            var lift: PointerInputChange? = null
            while (lift == null) {
                val e = awaitPointerEvent(PointerEventPass.Final)
                val c = e.changes.firstOrNull { it.id == down.id } ?: break
                if ((c.position - down.position).getDistance() > slop) break
                if (!c.pressed) lift = c
            }
            val up = lift ?: return@awaitEachGesture
            // 按下不足长按时限 = 普通点按/放光标：这一下归文本框自己，全程不掺和
            if (up.uptimeMillis - down.uptimeMillis < holdMs) return@awaitEachGesture
            // 这一按期间语音真的开起来了 = 用户是在说话，兜底观察器整趟让位，
            // 别在刚说完话的地方再弹一枚「粘贴」。
            if (tickRef.value() != tickAtDown) return@awaitEachGesture
            if (toolbar.status == TextToolbarStatus.Shown) return@awaitEachGesture
            val text = readClipText(ctx) ?: return@awaitEachGesture
            val rect = rectRef.value() ?: return@awaitEachGesture
            toolbar.showMenu(rect, null, { pasteRef.value.invoke(text) }, null, null)
        }
    }
}

/* 平台剪贴板直读：Compose 的 hasText() 只认 text/plain，这里退一步——
 * coerceToText 能把带自定义 MIME 的文本项还原成字符串；图片/文件项
 * coerceToText 吐回来的是 content URI，那不算"可粘贴的文字"，拒掉。 */
private fun readClipText(ctx: android.content.Context): String? {
    val cm = ctx.getSystemService(android.content.ClipboardManager::class.java) ?: return null
    val clip = cm.primaryClip ?: return null
    if (clip.itemCount == 0) return null
    val t = clip.getItemAt(0).coerceToText(ctx)?.toString()?.trim() ?: return null
    if (t.isEmpty() || t.startsWith("content://") || t.startsWith("file://")) return null
    return t
}

/* ---------------- v0.39.x 驾驶舱 Task 6：上下文环与账本（原生 Compose） ----------------
 * 网页版是 conic-gradient + aria-label；Compose 这边用 Canvas 画弧 + semantics 标签，
 * 颜色全部吃既有 colorScheme（≥70% error / 其余 primary，网页的 --fv-warn 本来就是
 * 空头支票落到 --danger，这里不新增 token）。动态文本一律 Text/semantics 字面量——
 * 模型名、账本读数是服务端或本机原文，绝不拼 HTML/注解字符串往界面里塞。 */
@Composable
private fun ContextRing(pct: Int, usedK: Int, budgetK: Int, onClick: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val ink = if (pct >= 70) scheme.error else scheme.primary
    val track = scheme.surfaceVariant
    val frac = pct.coerceIn(0, 100) / 100f
    Canvas(modifier = Modifier.size(24.dp)
        .semantics { contentDescription = "上下文用量 $pct%，${usedK}K / ${budgetK}K" }
        .clickable(onClick = onClick)) {
        val stroke = Stroke(width = 3.dp.toPx(), cap = StrokeCap.Round)
        drawArc(color = track, startAngle = -90f, sweepAngle = 360f,
            useCenter = false, style = stroke)
        drawArc(color = ink, startAngle = -90f, sweepAngle = 360f * frac,
            useCenter = false, style = stroke)
    }
}

/* 账本弹层：used/budget、模型上限、分段（角色/历史/输入；服务端注入差额只在收到过
 * usage 时才说——客户端不猜服务端注入了什么）、预算滑杆（写 Prefs.setContextBudget，
 * 与 outbound 同源）、「轻量整理」「恢复」（写 contextDropBySession，实发真的少）。 */
@Composable
private fun ContextPanel(info: ContextRingInfo, providerId: String, queuedK: Int,
                         onBudgetChanged: () -> Unit, onTidy: () -> Unit,
                         onReset: () -> Unit, onClose: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val hi = maxOf(4, info.capK)
    val step = if (hi <= 64) 2 else if (hi <= 256) 8 else 32
    var k by remember(info.budgetK, hi) { mutableIntStateOf(info.budgetK.coerceIn(2, hi)) }
    Dialog(onDismissRequest = onClose) {
        Surface(shape = RoundedCornerShape(20.dp), color = scheme.surface,
            border = BorderStroke(1.dp, scheme.outline)) {
            Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState())
                .padding(horizontal = 20.dp, vertical = 14.dp)) {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Text("上下文账本", fontSize = 16.sp, fontWeight = FontWeight.SemiBold,
                        color = scheme.onSurface, modifier = Modifier.weight(1f))
                    Box(Modifier.size(32.dp).clip(CircleShape)
                        .clickable(onClick = onClose), contentAlignment = Alignment.Center) {
                        FenverIcon(FenverIcon.Close, scheme.onSurfaceVariant, Modifier.size(18.dp))
                    }
                }
                if (!info.available) {
                    // 清单为空/没有可用模型：如实说没有账可算，不画旧账。
                    Text("还没有可用模型，上下文用量暂无从算起。", fontSize = 13.sp,
                        color = text3Color(),
                        modifier = Modifier.padding(vertical = 10.dp))
                } else {
                    Text("${info.modelName} · ${info.usedK}K / ${info.budgetK}K（${info.pct}%）",
                        fontSize = 14.sp, fontWeight = FontWeight.SemiBold,
                        color = scheme.onSurface,
                        modifier = Modifier.padding(top = 4.dp, bottom = 6.dp))
                    Text("模型上限 ${info.capK}K · 发送按本模型预算截断", fontSize = 12.sp,
                        color = text3Color(), modifier = Modifier.padding(bottom = 6.dp))
                    Text("分段（估算）：角色 ${roundK(info.personaTokens)}K · " +
                        "历史 ${roundK(info.historyTokens)}K · 输入 ${roundK(info.inputTokens)}K",
                        fontSize = 12.sp, color = scheme.onSurface,
                        modifier = Modifier.padding(bottom = 4.dp))
                    if (info.hasUsage) {
                        Text("其余 ${roundK(info.residualTokens)}K = 系统提示/检索注入/校准差额；" +
                            "上轮实报 prompt ${roundK(info.lastPromptTokens)}K（当时客户端估 " +
                            "${roundK(info.lastClientTokens)}K，模型 ${info.providerId}）",
                            fontSize = 12.sp, color = text3Color(),
                            modifier = Modifier.padding(bottom = 4.dp))
                    } else {
                        Text("还没收到服务端 usage：当前读数全是客户端估算，首轮回账后自动校准。",
                            fontSize = 12.sp, color = text3Color(),
                            modifier = Modifier.padding(bottom = 4.dp))
                    }
                    Text("本轮发送已从最早处切掉 ${info.dropped} 条；历史原文未动。",
                        fontSize = 12.sp, color = text3Color(),
                        modifier = Modifier.padding(bottom = 8.dp))
                    // 待发是附注不是实发：接力队列的 K 不进 usedK/pct 那条公式。
                    if (queuedK > 0)
                        Text("待发 +${queuedK}K（接力队列）", fontSize = 12.sp,
                            color = text3Color(), modifier = Modifier.padding(bottom = 6.dp))
                    Text("预算 $k/${hi}K", fontSize = 13.sp, color = scheme.onSurface,
                        modifier = Modifier.padding(bottom = 2.dp))
                    Slider(value = k.toFloat(),
                        onValueChange = { v ->
                            val raw = ((v - 2) / step).toInt() * step + 2
                            k = raw.coerceIn(2, hi)
                        },
                        valueRange = 2f..hi.toFloat(),
                        onValueChangeFinished = {
                            // 与 outbound 同源的同一次落笔：K 值进按模型存的 map。
                            if (providerId.isNotEmpty())
                                Prefs.setContextBudget(providerId, k)
                            onBudgetChanged()
                        })
                    Row(Modifier.fillMaxWidth().padding(top = 8.dp, bottom = 4.dp),
                        horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        ActionPill("轻量整理", onClick = onTidy)
                        ActionPill("恢复", filled = false, onClick = onReset)
                    }
                    Text("轻量整理只影响本轮发送带哪几条，历史不删不改。", fontSize = 11.sp,
                        color = text3Color())
                }
            }
        }
    }
}

/* 模型切换钮（ⒶAuto）：第 13 轮起收起态也挂——用户点名「不然我进去了怎么找到」，
 * 就贴在 ＋ 左边；展开态下行照旧。点开全屏「选择模型」页（ModelPickerScreen）。
 * 外观收编到 FenverChip，触控区与顶栏那枚同源。 */
@Composable
private fun ModelChip(chipModel: String, onToggleChip: () -> Unit) {
    FenverChip(
        text = chipModel,
        onClick = onToggleChip,
        trailing = {
            FenverIcon(FenverIcon.ChevronDown, MaterialTheme.colorScheme.onSurfaceVariant, Modifier.size(14.dp))
        },
    )
}

/* ---------------- v0.39.x 驾驶舱 Task 10：模型卡 / 模型管理（与网页 Task 9 同一把尺） ----------------
 * 三态只认服务端派生的 thinking_status（providers._thinking_status），界面不按模型名猜；
 * 本版白名单只有 none ⇒ 所有 supports_thinking=true 的条目结构上都是 unverified，
 * 卡上没有任何「已开启」的说法，verified 一支今天不可达但代码路径要在（P0c 补 verified
 * 旗标后自动可用）。预算与思考偏好都只在本机（Prefs 那两张 map），与上下文面板同一份，
 * 卡片绝不另存一份真相。能力 PUT 是全量语义：body 每一格来自 /v1/me/providers。
 * 窄屏纪律：整页 fillMaxSize + 一列 verticalScroll，卡贴在行下面跟着滚，不开第二层弹窗、
 * 也不给固定高度（本 App 是 adjustResize，键盘与导航条会挤，写死高度就是撑破视口）。 */

/** 三态文案（与网页 thinkingStatusLabel 逐字同值）：verified 说的是「参数形状已核实」，
 *  不是「这个模型一定支持思考」，所以措辞落在"可切换强度"。 */
private fun thinkingStatusLabel(status: String): String = when (status) {
    "verified" -> "可切换思考强度"
    "unverified" -> "支持思考（参数未核实，暂时不能开）"
    else -> "不支持思考"
}

/** 禁用必须给原因（不给原因就是"控件坏了"）；enabled 的那一支返回空串。 */
private fun thinkingStateReason(status: String): String = when (status) {
    "unsupported" -> "这个模型没有思考能力，所以开关不给点。"
    "unverified" -> "这个模型标了支持思考，但参数配方还未核实（本版服务端白名单只有 none）：" +
        "现在把开关打开也发不出去，所以这里禁用，核实通过后（P0c）这一栏自动能用。"
    else -> ""
}

/* 发不发档位这一格，只由这一条路决定（网页 app.js thinkingLevelForSend 的原生对位）。
 * 三道闸的顺序是刻意的：
 *   1. 状态不是 verified ⇒ 不产出。prefs 是历史值、能力是服务端给的，两者可能不一致，
 *      不一致时以服务端为准（即便本机记着"开"，今天也一条都发不出去）；
 *   2. 本机开关没开 ⇒ 不产出（禁用态在请求构造路径上不可能产出这一格）；
 *   3. 要发的标签必须在这条记录**当前**那份清单里（界面不缓存"有几个档"，服务端发送点
 *      会重判序号上界，猜一份副本只会发出一个换不出参数的标签）。
 * 返回 ""＝整格省略：调用方把它转成 null 交给 Api.chatPayload，**不许**转成 ""，
 * 服务端把"没带这一格"和"带了一格但值是空的"当两件事。
 * 写成块体：本仓那把剥注释尺子按"锚点到第一个 `{`"抓函数体，表达式体会抓歪。 */
private fun thinkingLevelForSend(item: ModelInfo?): String {
    if (item == null || item.thinking_status != "verified") return ""
    val levels = item.thinking_levels
    if (levels.isEmpty()) return ""
    if (!Prefs.thinkingEnabled(item.id)) return ""
    val pick = Prefs.thinkingLevel(item.id, levels, item.thinking_default)
    return if (levels.contains(pick)) pick else ""
}

/* §5.2：回落要能复盘。"点了档位没生效"在服务端只是一条 debug 留痕，客户端看不见，
 * 所以这句必须由这张卡自己说：只有 prefs 记着"开"而状态不许发时才有这一句，
 * 否则常驻一句警告等于没有警告。措辞与网页 thinkingInactiveNote 同句，受 §0 禁句清单
 * 约束——只说"参数不生效"，不许写成「思考已关闭」那种今天没有对照支持的话。 */
private fun thinkingInactiveNote(item: ModelInfo?): String {
    if (item == null) return ""
    if (!Prefs.thinkingEnabled(item.id)) return ""
    if (item.thinking_status == "verified") return ""
    val level = Prefs.thinkingLevel(item.id, item.thinking_levels, item.thinking_default)
    return "这台设备记着你要开思考（档位「${level.ifEmpty { "默认档" }}」），但" +
        (if (item.thinking_status == "unverified") "这条记录未核实" else "这条记录不支持思考") +
        "，参数不生效：这一轮请求里不会带上档位，发出去的回答与开关无关。"
}

/* §5.3：prefs 里的标签在这条记录当前的清单里找不到 ⇒ 回到默认档，并把这件事说出来。
 * 13A 复审 Finding 2 的原生不复现版：那句"这一轮按默认档发"只许在闸真的产出标签时说
 * （willSend 直接取自 thinkingLevelForSend，不自己判一份真相），发不出去就老实说不发这一格。
 * 与网页的差集登记：网页用 state.thinkingStaleLevel 记"这句已经印过"，原生这张卡是点开
 * 才有的弹层，说明随条件常驻在卡上，所以这边没有那份一次性状态。 */
private fun thinkingStaleLevelNote(item: ModelInfo?): String {
    if (item == null) return ""
    val levels = item.thinking_levels
    val saved = Prefs.thinkingLevelSaved(item.id)
    if (saved.isEmpty() || levels.contains(saved)) return ""
    val level = Prefs.thinkingLevel(item.id, levels, item.thinking_default)
    val willSend = thinkingLevelForSend(item)
    val head = "偏好里存的档位「$saved」在这条记录当前的清单里已经没有了，"
    if (willSend.isEmpty()) {
        var why = "这条记录当前的清单里没有可发的档位"
        if (!Prefs.thinkingEnabled(item.id)) why = "本机开关没开"
        else if (item.thinking_status != "verified") why = "这条记录未核实"
        return head + "界面回到默认档「${level.ifEmpty { "无" }}」，但这一轮不发档位这一格（$why）。"
    }
    return head + "这一轮按默认档「$willSend」发（且只在服务端说这条记录已核实时才发）。"
}

/* 档位标签：只清洗（去空/去重）**不截断**——界面悄悄砍掉第 4 档等于把"没配上"演成
 * "配上了"，长度上限由服务端拒收并把那句理由写在卡上。分隔符与后端 _clean_levels 同尺：
 * 后端拿到的已经是列表、对每项只 strip，从不按空格劈开一项，所以这里也不能把 \s 当分隔符
 * （网页 Task 9 的 Minor 7：「快速 思考」被劈成两档，管理员填两个、库里存四个）。 */
private fun parseThinkingLevels(text: String): List<String> {
    val out = mutableListOf<String>()
    text.split(Regex("[,，、;；]+")).forEach { raw ->
        val t = raw.trim()
        if (t.isNotEmpty() && out.none { it == t }) out.add(t)
    }
    return out
}

/** 上限夹小的那句人话（与网页 budgetClampNoteK 同一件事，措辞按手机重排）。
 *  写成块体而不是表达式体：本仓那把剥注释尺子配的是"锚点到第一个 `{`"，
 *  表达式体里的 `${to}` 会被当成函数体抓走（锁 test_cap_lowering_... 读的就是这块）。 */
private fun budgetClampNote(modelName: String, from: Int, to: Int): String {
    return "$modelName 的上限降到了 ${to}K：这台设备上原本记着的预算是 ${from}K，" +
        "已经按上限夹小，多出来的那部分不会带上。要把窗口放大，先把上限调回去、" +
        "再拖这只滑杆（原来那个数已经被夹掉，不会自己回来）。"
}

/* 打哪扇门只由归属决定（服务端那份 can_edit 已经算过角色，这里不再猜第二次）：
 * 共享条目 → 管理员面 /v1/providers（真门是 RequireAdmin + 二次验证），
 * 自己的条目 → 自助面 /v1/me/providers（真门是属主闸）。 */
private fun providerCapabilityScope(rec: JsonObject): String {
    val shared = rec["shared"]?.jsonPrimitive?.booleanOrNull == true
    return if (shared) "admin" else "mine"
}

/* 全量 PUT 的 body：每一格都从 /v1/me/providers 那条**完整记录**里取——/v1/models 的
 * 目录项没有 base_url，拿它凑等于把上游地址洗掉。三格不许省：
 *   api_key 传空串 → 服务端按占位符保留原密钥（掩码永不出服务端，回显不了）；
 *   is_default 原样带上 → 否则一次改上限就把全站那颗 ★ 洗掉；
 *   thinking_profile 原样带上 → 否则已核实的配方被洗回 none。
 * pricing 缺席（未定价）时不发这一格：没带=保留，显式 null=主动取消定价。
 * 这里**没有** paid_by，也不是遗漏：main.ProviderRequest 就没这一格，客户端发了也会被
 * Pydantic 丢掉，写进 body 只会让下一个读代码的人以为"计费归属是界面改得动的"；真正
 * 保住它的是 providers.ProviderStore.upsert 那份"请求没带就沿用库里"的保留。
 * 也不发 id——路由按 path 钉这一条。 */
private fun capabilityBody(rec: JsonObject, patch: JsonObject): JsonObject {
    fun str(key: String) = rec[key]?.jsonPrimitive?.contentOrNull ?: ""
    fun flag(key: String) = rec[key]?.jsonPrimitive?.booleanOrNull ?: false
    return buildJsonObject {
        put("label", str("label"))
        put("base_url", str("base_url"))
        put("model", str("model"))
        put("api_key", "")
        put("supports_vision", flag("supports_vision"))
        put("is_default", flag("is_default"))
        put("max_context_k", rec["max_context_k"]?.jsonPrimitive?.intOrNull ?: 64)
        put("supports_thinking", flag("supports_thinking"))
        put("thinking_levels", rec["thinking_levels"] ?: JsonArray(emptyList()))
        put("thinking_default", str("thinking_default"))
        put("thinking_profile", str("thinking_profile").ifEmpty { "none" })
        (rec["pricing"] as? JsonObject)?.let { put("pricing", it) }
        patch.forEach { (key, value) -> put(key, value) }
    }
}

/** 模型卡的画布态：一次最多一张卡展开（窄屏），加上写口/提示的四格外部状态。 */
private data class ModelCardUi(
    val records: Map<String, JsonObject>, val openId: String, val manage: Boolean,
    val saving: Boolean, val savedId: String, val savedText: String, val error: String,
    val clampId: String, val clampFrom: Int, val clampTo: Int,
)

/* 卡上的小胶囊钮：禁用态必须**真的**点不动（clickable(enabled=false)），
 * 不是把颜色调淡骗人；选中态吃 primary 描边。一族钮同一只手筋，与 ActionPill 同源。
 * 修复轮 Minor 5：读屏念不出"颜色变淡了"，所以禁用态要念得出「不可用：原因」。
 * 原因由调用方给 `disabledHint`——这里至少有三种"为什么点不动"（思考参数未核实 /
 * 完整记录还没读回来 / 共享模型要管理员二次验证），写死一句通用的等于又造一个假实话。
 * 名字不另加 contentDescription：钮上的 Text 本身就是可读标签，再加一份就是双读。 */
@Composable
private fun ModelMiniPill(text: String, enabled: Boolean, selected: Boolean = false,
                          disabledHint: String = "", onClick: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val ink = when {
        !enabled -> scheme.onSurfaceVariant.copy(alpha = 0.5f)
        selected -> scheme.primary
        else -> scheme.onSurface
    }
    Box(Modifier.heightIn(min = 32.dp)
        .semantics {
            stateDescription = when {
                !enabled -> if (disabledHint.isEmpty()) "不可用" else "不可用：$disabledHint"
                selected -> "已选中"
                else -> "未选中"
            }
        }
        .background(if (selected) scheme.primaryContainer else scheme.surfaceVariant,
            CircleShape)
        .border(BorderStroke(1.dp, if (selected) scheme.primary else scheme.outline),
            CircleShape)
        .clickable(enabled = enabled, onClick = onClick)
        .padding(horizontal = 11.dp, vertical = 6.dp)) {
        Text(text, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis, color = ink)
    }
}

@Composable
private fun ModelPickerScreen(models: List<ModelInfo>, currentId: String?, card: ModelCardUi,
                              onOpenCard: (String) -> Unit, onToggleManage: (Boolean) -> Unit,
                              onBudgetTouched: () -> Unit,
                              onSaveCaps: (String, JsonObject) -> Unit,
                              onClose: () -> Unit, onPick: (String) -> Unit) {
    val scheme = MaterialTheme.colorScheme
    Column(Modifier.fillMaxSize().background(scheme.background).statusBarsPadding()
        .clickable(interactionSource = remember { MutableInteractionSource() },
            indication = null) {}) {
        Box(Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 10.dp)) {
            Text("选择模型", fontSize = 18.sp, fontWeight = FontWeight.SemiBold,
                color = scheme.onSurface, modifier = Modifier.align(Alignment.Center))
            Box(Modifier.align(Alignment.CenterEnd)
                .clickable(onClick = onClose).padding(8.dp)) {
                FenverIcon(FenverIcon.Close, scheme.onSurface, Modifier.size(22.dp))
            }
        }
        // 清单 + 展开的卡都在这一列里滚：卡片撑不破视口，靠的就是"不给它固定高度"。
        Column(Modifier.fillMaxWidth().weight(1f).verticalScroll(rememberScrollState())) {
            models.forEach { m ->
                val cur = m.id == currentId
                val open = m.id == card.openId
                val status = m.thinking_status
                val statusInk = when (status) {
                    "verified" -> scheme.primary
                    "unverified" -> scheme.onSurfaceVariant
                    else -> text3Color()
                }
                Column(Modifier.fillMaxWidth()
                    .background(if (open) hoverBg() else scheme.background,
                        RoundedCornerShape(14.dp))) {
                    Row(Modifier.fillMaxWidth().heightIn(min = 56.dp)
                        .clickable { onOpenCard(m.id) }
                        .padding(horizontal = 16.dp, vertical = 8.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                        Box(Modifier.size(40.dp).background(scheme.surfaceVariant,
                            RoundedCornerShape(12.dp)), contentAlignment = Alignment.Center) {
                            Text(m.name.trim().take(1).ifEmpty { "?" }.uppercase(),
                                fontSize = 16.sp, fontWeight = FontWeight.SemiBold,
                                color = scheme.onSurfaceVariant)
                        }
                        // 一行装不下五件事（名/归属/三态/上限/倍率），窄屏改两行、各自省略
                        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                            Text(m.name, fontSize = 15.sp, maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                                color = if (cur) scheme.primary else scheme.onSurface,
                                fontWeight = if (cur) FontWeight.SemiBold else FontWeight.Normal)
                            Text(thinkingStatusLabel(status), fontSize = 11.5.sp,
                                maxLines = 2, overflow = TextOverflow.Ellipsis,
                                color = statusInk)
                            Text("${if (m.shared) "共享" else "我的"} · " +
                                "${if (m.max_context_k > 0) m.max_context_k else 64}K · " +
                                // 修复轮 I-1：multiplier 是可空（服务端对 per_call 定价回
                                // null），兜底写法与网页同串（app.js 的 `item.multiplier || "?x"`）
                                "${if (m.priced) (m.multiplier ?: "?x") else "未定价"}",
                                fontSize = 11.5.sp, color = text3Color(), maxLines = 1,
                                overflow = TextOverflow.Ellipsis)
                        }
                        if (cur) FenverIcon(FenverIcon.Check, scheme.primary, Modifier.size(18.dp))
                    }
                    if (open) ModelCard(item = m, card = card, onToggleManage = onToggleManage,
                        onBudgetTouched = onBudgetTouched, onSaveCaps = onSaveCaps, onPick = onPick)
                }
            }
            if (models.isEmpty())
                Text("没有可用的模型", fontSize = 13.sp, color = text3Color(),
                    modifier = Modifier.padding(horizontal = 20.dp, vertical = 12.dp))
        }
    }
}

/* 模型卡：能力读数 + 本会话预算 + 思考三态 + 上限（can_edit 才给写口）+ 设为这条。
 * 顺序有理由：预算那栏排在 can_edit 那道门**之前**——它是这台设备的设置，共享模型
 * 的用户照样能改（spec §4.2「can_edit 只约束能力字段与上限」），把门开在它前面
 * 就是"改不动别人的配置，连自己的窗口也调不了"。
 * 动态文本全走 Text(：模型名、档位标签、服务端报错原文都可能是别人写的字。 */
@Composable
private fun ModelCard(item: ModelInfo, card: ModelCardUi, onToggleManage: (Boolean) -> Unit,
                      onBudgetTouched: () -> Unit,
                      onSaveCaps: (String, JsonObject) -> Unit, onPick: (String) -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val rec = card.records[item.id]
    val canEdit = item.can_edit
    /* 修复轮 I-3（说实话，不补 CookieJar）：管理员改**共享**条目的能力字段，服务端那道门
     * 是 RequireAdmin + RequireAdminReauth，而它判的是 `request.cookies` 里那张二次验证票
     * （authz.py 的 `_admin_reauth_valid`）。原生这条通路**结构上没有**：两个 OkHttpClient
     * 都没设 cookieJar（OkHttp 默认 NO_COOKIES），`Api.request()` 只加 Authorization: Bearer
     * ——所以这一格按下去必回 428。网页那边真有那条链（api.js 收到 428 弹 #reauthModal、
     * POST /v1/auth/admin-reauth 换票再重打）。真正的接线另立 **#228**，本单不做，
     * 只做两件事：把这句实话写在管理区里 + 把那颗必失败的「保存能力」钮禁用。
     * 判据取 `canEdit && item.shared`：can_edit 服务端已经算过角色，只有管理员才为 true，
     * 再放宽成只看 shared 就会把这句话印到根本没管理区的用户卡上。 */
    val reauthBlocked = canEdit && item.shared
    // Minor 5：管理区这几颗钮至少有三种"为什么点不动"，原因在这里一次算清给读屏念
    val capsHint = when {
        reauthBlocked -> "共享模型要管理员二次验证，本版没接"
        rec == null -> "这条模型的完整记录还没读回来"
        card.saving -> "正在保存"
        else -> ""
    }
    val ctlEnabled = item.thinking_status == "verified"
    val capK = if (item.max_context_k > 0) item.max_context_k else 64
    val hi = maxOf(4, capK)
    val step = if (hi <= 64) 2 else if (hi <= 256) 8 else 32
    val budgetNow = Prefs.contextBudgetK(item.id)
    var budgetK by remember(item.id, budgetNow, hi) {
        mutableIntStateOf(budgetNow.coerceIn(2, hi))
    }
    val levels = item.thinking_levels
    var thinkingOn by remember(item.id, item.thinking_status) {
        mutableStateOf(Prefs.thinkingEnabled(item.id))
    }
    var levelPick by remember(item.id, item.thinking_default, levels.joinToString("|")) {
        mutableStateOf(Prefs.thinkingLevel(item.id, levels, item.thinking_default))
    }
    // 能力编辑草稿：初值只吃服务端那份记录（本机偏好不是能力字段，别混当原料）
    val levelsText = levels.joinToString("，")
    var capDraft by remember(item.id, card.manage, capK) { mutableStateOf(capK.toString()) }
    var supDraft by remember(item.id, card.manage, item.supports_thinking) {
        mutableStateOf(item.supports_thinking)
    }
    var levelsDraft by remember(item.id, card.manage, levelsText) { mutableStateOf(levelsText) }
    var defaultDraft by remember(item.id, card.manage, levelsText, item.thinking_default) {
        mutableStateOf(item.thinking_default)
    }

    Surface(shape = RoundedCornerShape(16.dp), color = scheme.surface,
        border = BorderStroke(1.dp, scheme.outline),
        modifier = Modifier.fillMaxWidth().padding(horizontal = 10.dp, vertical = 6.dp)) {
        Column(Modifier.fillMaxWidth().padding(horizontal = 14.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(item.name, fontSize = 15.sp, fontWeight = FontWeight.SemiBold,
                color = scheme.onSurface, maxLines = 1, overflow = TextOverflow.Ellipsis)
            Text("上游 ${item.model.ifEmpty { "未填" }} · ${if (item.shared) "共享模型" else "我的模型"} · " +
                "${if (item.priced) (item.multiplier ?: "?x") else "未定价"}",
                fontSize = 12.sp, color = text3Color(), maxLines = 2,
                overflow = TextOverflow.Ellipsis)
            Text("${thinkingStatusLabel(item.thinking_status)} · 模型上限 $capK K · " +
                "${if (item.supports_vision) "支持图片" else "只收文字"}",
                fontSize = 12.sp, color = scheme.onSurface, maxLines = 2,
                overflow = TextOverflow.Ellipsis)

            // 本会话预算：与上下文账本那只滑杆读写同一份 map（Prefs，卡片不另存）
            Text("本会话预算 $budgetK/$hi K", fontSize = 13.sp, color = scheme.onSurface)
            Slider(value = budgetK.toFloat(),
                onValueChange = { v ->
                    val raw = ((v - 2) / step).toInt() * step + 2
                    budgetK = raw.coerceIn(2, hi)
                },
                valueRange = 2f..hi.toFloat(),
                onValueChangeFinished = {
                    Prefs.setContextBudget(item.id, budgetK)
                    onBudgetTouched()
                },
                // 修复轮 Minor 5：滑杆自己不带文字，读屏只能念出"滑块"——给它名字和当前格。
                // 既有的 ContextPanel 那只同缺，按审查口径不在本单范围，已登记进报告。
                modifier = Modifier.semantics {
                    contentDescription = "本会话预算"
                    stateDescription = "$budgetK / $hi K"
                })
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                ModelMiniPill("用满 $hi K", enabled = true,
                    selected = budgetK >= hi) {
                    budgetK = hi
                    Prefs.setContextBudget(item.id, hi)
                    onBudgetTouched()
                }
            }
            // 上限被调小、这一格的预算因此被夹下来：说一句人话（提示绑着那张卡）
            if (card.clampId == item.id && card.clampFrom > card.clampTo) {
                Text(budgetClampNote(item.name, card.clampFrom, card.clampTo),
                    fontSize = 12.sp, color = scheme.error)
            }

            // 思考：本机偏好开关 + 档位。三态里只有 verified 给点，其余禁用并说明原因。
            Row(verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("思考（这台设备自己的偏好）", fontSize = 12.sp,
                    color = if (ctlEnabled) scheme.onSurface else scheme.onSurfaceVariant,
                    modifier = Modifier.weight(1f), maxLines = 2)
                ModelMiniPill(if (thinkingOn) "开" else "关", enabled = ctlEnabled,
                    selected = ctlEnabled && thinkingOn,
                    // Minor 5：禁用态要念得出原因，这里的原因就是那一枚三态标签本身
                    disabledHint = if (ctlEnabled) "" else thinkingStatusLabel(item.thinking_status)) {
                    thinkingOn = !thinkingOn
                    Prefs.setThinkingEnabled(item.id, thinkingOn)
                }
            }
            levels.forEach { lv ->
                // 档位候选同样只在 verified 才给点：未核实点了也只是存一个发不出去的值
                ModelMiniPill(lv, enabled = ctlEnabled,
                    selected = ctlEnabled && thinkingOn && levelPick == lv,
                    disabledHint = if (ctlEnabled) "" else thinkingStatusLabel(item.thinking_status)) {
                    levelPick = lv
                    Prefs.setThinkingLevel(item.id, lv)
                }
            }
            // 「本轮会带上什么」问的是发送路径上那同一个判据，不是卡片自己再算一遍
            // （网页 app.js 同一纪律）：卡上说会带上、请求里没有那一格，就是界面说谎。
            val willSendLevel = thinkingLevelForSend(item)
            Text(if (ctlEnabled)
                    "本轮会带上「${willSendLevel.ifEmpty { "不带上思考参数" }}」：" +
                        // 这一段与网页 app.js 逐字对齐（跨端抠串比对见本仓 :384 那枚锁）。
                        // 13B 之后这一格确实进了请求体，旧那句"还没接进请求体"已是假话，撤掉。
                        "开关与档位是这台设备自己的偏好，服务端不存，换设备不同步。"
                else thinkingStateReason(item.thinking_status),
                fontSize = 11.5.sp, color = text3Color(), maxLines = 4)

            // §5.2 回落要能复盘 + §5.3 旧标签被清单甩掉要说得清归位：两句都由同一个闸回答。
            val inactiveNote = thinkingInactiveNote(item)
            if (inactiveNote.isNotEmpty())
                Text(inactiveNote, fontSize = 11.5.sp, color = text3Color(), maxLines = 4)
            val staleNote = thinkingStaleLevelNote(item)
            if (staleNote.isNotEmpty())
                Text(staleNote, fontSize = 11.5.sp, color = text3Color(), maxLines = 4)

            Text("模型上限 $capK K · 发送按本会话预算截断（预算是本机设置，上限由服务端存）",
                fontSize = 11.5.sp, color = text3Color(), maxLines = 3)

            if (canEdit) {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(if (card.manage) "模型上限与思考能力（保存到服务端）" else "",
                        fontSize = 12.5.sp, fontWeight = FontWeight.SemiBold,
                        color = scheme.onSurface)
                    if (card.manage) {
                        // 修复轮 I-3：管理员改共享条目今天必 428（原生没有 Cookie 通道接
                        // 二次验证票），这条实话要在动手前说，别等失败那句英文令牌冒出来。
                        if (reauthBlocked) {
                            Text("共享模型的这项改动需要管理员二次验证，手机本版没接，" +
                                "请到网页管理台改（这条改动只有网页那条路今天走得通）。",
                                fontSize = 12.sp, color = scheme.error, maxLines = 3)
                        }
                        FenverTextField(value = capDraft, onValueChange = { capDraft = it },
                            placeholder = "模型上限（K token）：1..10000，越界由服务端钳住",
                            keyboardType = KeyboardType.Number,
                            enabled = rec != null && !card.saving)
                        Row(verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            ModelMiniPill(if (supDraft) "支持思考：开" else "支持思考：关",
                                enabled = rec != null && !card.saving, selected = supDraft,
                                disabledHint = capsHint) {
                                supDraft = !supDraft
                            }
                        }
                        FenverTextField(value = levelsDraft,
                            onValueChange = { levelsDraft = it },
                            placeholder = "档位标签，最多 3 个，用逗号分开",
                            enabled = rec != null && !card.saving)
                        val candidates = parseThinkingLevels(levelsDraft)
                        candidates.forEach { c ->
                            ModelMiniPill("默认档：$c", enabled = rec != null && !card.saving,
                                selected = defaultDraft == c, disabledHint = capsHint) { defaultDraft = c }
                        }
                        if (candidates.isNotEmpty() && !candidates.contains(defaultDraft)) {
                            Text("默认档只能是候选之一：现在保存会落「${candidates.first()}」。",
                                fontSize = 11.5.sp, color = text3Color())
                        }
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            // 修复轮 I-3：`!reauthBlocked` 这一枚是这一格唯一"按下去只会拿到
                            // 428"的钮，禁用它并在上面写清为什么；草稿输入框照旧能填
                            // （它们不发请求，最小改动只收这颗必失败的按钮）。
                            ModelMiniPill(if (card.saving) "保存中…" else "保存能力",
                                enabled = rec != null && !card.saving && !reauthBlocked,
                                disabledHint = capsHint) {
                                val patch = buildJsonObject {
                                    val k = capDraft.trim().toIntOrNull()
                                    if (k != null && k > 0) put("max_context_k", k)
                                    put("supports_thinking", supDraft)
                                    put("thinking_levels",
                                        JsonArray(candidates.map { JsonPrimitive(it) }))
                                    put("thinking_default",
                                        if (candidates.contains(defaultDraft)) defaultDraft
                                        else candidates.firstOrNull() ?: "")
                                }
                                onSaveCaps(item.id, patch)
                            }
                            ModelMiniPill("收起管理", enabled = true) { onToggleManage(false) }
                        }
                        Text("参数配方保持「${rec?.get("thinking_profile")
                            ?.jsonPrimitive?.contentOrNull ?: "none"}」：本版服务端白名单只有 none，" +
                            "没有可选项，所以能力改完思考状态仍是「未核实」。越界与超限由服务端判" +
                            "（钳 1..10000、档位最多 3 个），那句理由会写在这里。",
                            fontSize = 11.5.sp, color = text3Color(), maxLines = 5)
                        if (rec == null) {
                            Text("这条模型的完整记录还没读回来，保存键是禁用的：" +
                                "全量 PUT 缺了 base_url 会洗掉上游地址。",
                                fontSize = 12.sp, color = scheme.error, maxLines = 3)
                        }
                    } else {
                        ModelMiniPill("管理此模型", enabled = true) { onToggleManage(true) }
                    }
                }
            } else {
                // 只读要说清谁能改、以及"你自己那一栏照样归你改"——不然是白挂一个禁用的控件
                Text("这一条是共享模型：思考能力与模型上限由管理员维护，你这里只能读。" +
                    "上面那栏的本会话预算仍然归你改——那是这台设备自己的设置，不动别人的配置。",
                    fontSize = 11.5.sp, color = text3Color(), maxLines = 4)
            }

            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                ModelMiniPill("设为这条", enabled = true) { onPick(item.id) }
            }
            if (card.error.isNotEmpty()) {
                Text(card.error, fontSize = 12.sp, color = scheme.error, maxLines = 5)
            } else if (card.savedId == item.id && card.savedText.isNotEmpty()) {
                Text(card.savedText, fontSize = 12.sp, color = scheme.primary, maxLines = 2)
            }
        }
    }
}

/* .attach-tile：32px 图标方块（bg-hover 底、圆角 10）+ 标签。图标位收 composable，
 * 附件面板与输入栏用同一族自绘线性图标（第 5 轮）。 */
@Composable
private fun AttachTile(ico: @Composable () -> Unit, label: String, onClick: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    Row(Modifier.clip(RoundedCornerShape(14.dp))
        .background(scheme.surfaceVariant, RoundedCornerShape(14.dp))
        .clickable(onClick = onClick)
        .heightIn(min = 48.dp).padding(start = 12.dp, end = 16.dp, top = 8.dp, bottom = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        Box(Modifier.size(32.dp).background(hoverBg(), RoundedCornerShape(10.dp)),
            contentAlignment = Alignment.Center) {
            ico()
        }
        Text(label, fontSize = 14.sp, color = scheme.onSurface)
    }
}

/* ---------------- 消息行：正文、附件、回应徽标；操作统一收进长按菜单 ----------------
 * 「重新生成」只在最后一条助手消息上出现，👍/👎 反馈只属于助手。
 * 正在编辑时保留保存/取消，退回阅读态后不再占用消息下面的空间。 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun MessageRow(m: UiMsg, active: Boolean, isLastAssistant: Boolean, editing: Boolean,
                       streaming: Boolean, seedDraft: String?,
                       copyTip: String?,
                       thumbnailCache: android.util.LruCache<AttachmentPreviewKey, android.graphics.Bitmap>,
                       thumbnailIdentity: RenewalIdentity, thumbnailEligible: Boolean,
                       thumbnailCurrent: () -> Boolean,
                       onStartEdit: () -> Unit, onCancelEdit: () -> Unit,
                       onSaveEdit: (String) -> Unit,
                       reactionPending: Boolean, onReply: () -> Unit, onReaction: (String) -> Unit,
                       onCopy: (Boolean) -> Unit, onDelete: () -> Unit,
                       onRegen: () -> Unit, onFeedback: (Int) -> Unit,
                       onToggleTrace: () -> Unit, onOpenUrl: (String) -> Unit) {
    val mine = m.role == "user"
    val scheme = MaterialTheme.colorScheme
    val clipboard = LocalClipboardManager.current
    var draft by remember(editing) { mutableStateOf(seedDraft ?: m.content) }
    var menuOpen by remember(m.localId, active) { mutableStateOf(false) }
    var selectionOpen by remember(m.localId, active) { mutableStateOf(false) }
    fun copyText() {
        val ok = runCatching { clipboard.setText(AnnotatedString(m.content)); true }.getOrDefault(false)
        onCopy(ok)
    }
    // The menu is intentionally long-press only: a tap simply leaves the message alone.
    // Feed pointer and accessibility long-click into the same state, without a fake click.
    // detectTapGestures cancels a pending hold when scrolling consumes pointer movement.
    val messageGesture = if (active && !editing) Modifier
        .pointerInput(m.localId) {
            detectTapGestures(onLongPress = { menuOpen = true })
        }
        .semantics(mergeDescendants = true) {
            onLongClick(label = "消息操作") { menuOpen = true; true }
        } else Modifier
    Column(Modifier.fillMaxWidth(),
        horizontalAlignment = if (mine) Alignment.End else Alignment.Start,
        verticalArrangement = Arrangement.spacedBy(5.dp)) {
        ConversationRoleLabel(if (mine) "我" else "助手" + (m.model?.let { " · $it" } ?: ""), mine)
        m.replyTo?.let { quoted ->
            Text((if (quoted.role == "user") "回复你自己：" else "回复助手：") + quoted.excerpt,
                color = scheme.onSurfaceVariant, fontSize = 12.sp, maxLines = 3,
                overflow = TextOverflow.Ellipsis, modifier = Modifier.padding(horizontal = 12.dp))
        }
        if (editing) {
            // .edit-box：accent 描边、圆角 10、surface 底；Enter 保存 / Esc 取消
            // 第 15 轮：编辑框同款工具条（和聊天输入框一个病、一个药）；
            // 第 17 轮：同款换紧凑胶囊壳、跟光标（配色也走 inverseSurface 对）
            // LocalView.current 是组合读取，必须留在 remember 计算体外（CI 编译判例）
            val editView = LocalView.current
            val editTbBg = scheme.inverseSurface.toArgb()
            val editTbFg = scheme.inverseOnSurface.toArgb()
            CompositionLocalProvider(LocalTextToolbar provides
                remember(editView, editTbBg, editTbFg) {
                    PopupTextToolbar(editView, editTbBg, editTbFg)
                }) {
            BasicTextField(
                value = draft, onValueChange = { draft = it },
                textStyle = TextStyle(fontSize = 15.sp, lineHeight = 24.sp,
                    color = scheme.onSurface),
                cursorBrush = SolidColor(scheme.primary),
                modifier = Modifier.fillMaxWidth().widthIn(max = 320.dp)
                    .background(scheme.surface, RoundedCornerShape(10.dp))
                    .border(BorderStroke(1.dp, scheme.primary), RoundedCornerShape(10.dp))
                    .padding(horizontal = 12.dp, vertical = 9.dp),
                // 网页 Enter 保存/Esc 取消；手机对位 Done 键保存（空稿=取消）
                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
                keyboardActions = KeyboardActions(onDone = {
                    val t = draft.trim()
                    if (t.isNotEmpty()) onSaveEdit(t) else onCancelEdit()
                }),
            )
            }
        } else {
            // 两种消息都有实体气泡；助手使用较低饱和的 surface，与用户底色区分。
            if (mine) {
                FenverCard(
                    modifier = Modifier.widthIn(max = 320.dp).then(messageGesture),
                    color = scheme.surfaceVariant,
                    shape = RoundedCornerShape(24.dp),
                    contentPadding = PaddingValues(horizontal = 16.dp, vertical = 12.dp),
                ) {
                    Text(m.content, style = MaterialTheme.typography.bodyLarge,
                        color = scheme.onSurface)
                }
            } else {
                // 过程面板仍在正文上方，保持独立点击和滚动，不属于气泡的长按区域。
                if (m.trace.isNotEmpty())
                    TracePanel(m.trace, m.traceExpanded, null, onToggleTrace, onOpenUrl)
                WorkspaceResponse(messageGesture) {
                    RichText(m.content, scheme.onSurface)
                }
            }
        }
        // .msg-atts：图片缩略（≤240×168，圆角 10 描边）或 📄 胶囊；只挂在用户侧
        if (m.attachments.isNotEmpty()) {
            Row(Modifier.fillMaxWidth().padding(horizontal = 4.dp)
                .horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                m.attachments.forEach { a ->
                    AttPreview(a, thumbnailCache, thumbnailIdentity, thumbnailEligible, thumbnailCurrent)
                }
            }
        }
        // The selected emoji is a read-only badge; changing or removing it is a long-press action.
        m.reaction?.takeIf { it in MESSAGE_REACTIONS }?.let { emoji ->
            Text(emoji, fontSize = 14.sp, modifier = Modifier
                .background(scheme.primaryContainer, CircleShape)
                .padding(horizontal = 9.dp, vertical = 4.dp)
                .semantics { contentDescription = "表情回应 $emoji" })
        }
        copyTip?.let { tip ->
            Text(tip, fontSize = 12.sp, color = scheme.onSurfaceVariant)
        }
        if (mine && editing) {
            Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                ToolBtn("保存", enabled = !streaming && active) {
                    val t = draft.trim(); if (t.isNotEmpty()) onSaveEdit(t) else onCancelEdit()
                }
                ToolBtn("取消", onClick = onCancelEdit)
            }
        }
    }
    if (active && menuOpen && !editing) {
        MessageActionsDialog(m, streaming, reactionPending, isLastAssistant,
            onReply = { menuOpen = false; onReply() },
            onReaction = { emoji -> menuOpen = false; onReaction(emoji) },
            onClose = { menuOpen = false },
            onSelect = { menuOpen = false; selectionOpen = true },
            onCopy = { menuOpen = false; copyText() },
            onEdit = { menuOpen = false; onStartEdit() },
            onDelete = { menuOpen = false; onDelete() },
            onRegen = { menuOpen = false; onRegen() },
            onFeedback = { rating -> menuOpen = false; onFeedback(rating) })
    }
    if (active && selectionOpen && !editing) {
        Dialog(onDismissRequest = { selectionOpen = false }) {
            Surface(shape = RoundedCornerShape(20.dp), color = scheme.surface) {
                Column(Modifier.fillMaxWidth().padding(16.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("选择文本", style = MaterialTheme.typography.titleMedium, color = scheme.onSurface)
                    SelectionContainer {
                        Column(Modifier.heightIn(max = 360.dp).verticalScroll(rememberScrollState())) {
                            if (mine) Text(m.content, color = scheme.onSurface)
                            else RichText(m.content, scheme.onSurface)
                        }
                    }
                    ToolBtn("完成") { selectionOpen = false }
                }
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun MessageActionsDialog(m: UiMsg, streaming: Boolean, reactionPending: Boolean,
                                 isLastAssistant: Boolean, onReply: () -> Unit, onReaction: (String) -> Unit,
                                 onClose: () -> Unit, onSelect: () -> Unit,
                                 onCopy: () -> Unit, onEdit: () -> Unit,
                                 onDelete: () -> Unit, onRegen: () -> Unit,
                                 onFeedback: (Int) -> Unit) {
    val scheme = MaterialTheme.colorScheme
    Dialog(onDismissRequest = onClose) {
        Surface(shape = RoundedCornerShape(24.dp), color = scheme.surface,
            border = BorderStroke(1.dp, scheme.outline)) {
            Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("消息操作", style = MaterialTheme.typography.titleMedium, color = scheme.onSurface)
                val supported = !m.transient && !m.messageRef.isNullOrBlank()
                FlowRow(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                    MESSAGE_REACTIONS.forEach { emoji ->
                        ToolBtn(emoji, on = m.reaction == emoji,
                            enabled = supported && !reactionPending) { onReaction(emoji) }
                    }
                }
                if (!supported) Text("此消息暂不支持引用回复和表情回应，请刷新会话或更新服务端。",
                    style = MaterialTheme.typography.bodySmall, color = scheme.onSurfaceVariant)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                    ToolBtn("回复", enabled = supported && !streaming, onClick = onReply)
                    ToolBtn("复制", onClick = onCopy)
                    ToolBtn("选择文本", enabled = m.content.isNotEmpty(), onClick = onSelect)
                    if (m.role == "user" && !m.transient) {
                        ToolBtn("编辑", enabled = !streaming, onClick = onEdit)
                        ToolBtn("删除", enabled = !streaming, onClick = onDelete)
                    }
                    if (m.role == "assistant") {
                        if (isLastAssistant) ToolBtn("重新生成", enabled = !streaming, onClick = onRegen)
                        if (!m.messageId.isNullOrBlank()) {
                            // Model feedback is not the same as an emoji reaction.
                            ToolBtn(icon = FenverIcon.ThumbUp, on = m.feedback == 1) { onFeedback(1) }
                            ToolBtn(icon = FenverIcon.ThumbDown, on = m.feedback == -1) { onFeedback(-1) }
                        }
                    }
                }
                ToolBtn("取消", onClick = onClose)
            }
        }
    }
}

/** Shared reading bubble: wrap short replies, constrain long/code replies to the viewport. */
@Composable
private fun WorkspaceResponse(modifier: Modifier = Modifier,
                              content: @Composable androidx.compose.foundation.layout.ColumnScope.() -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val shape = RoundedCornerShape(topStart = 6.dp, topEnd = 20.dp,
        bottomStart = 20.dp, bottomEnd = 20.dp)
    Column(Modifier.widthIn(max = 560.dp).clip(shape)
        .background(scheme.surface, shape)
        .border(BorderStroke(1.dp, scheme.outline), shape)
        .then(modifier)
        .padding(horizontal = 16.dp, vertical = 12.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp), content = content)
}

@Composable
private fun ConversationRoleLabel(label: String, mine: Boolean) {
    val scheme = MaterialTheme.colorScheme
    Row(Modifier.padding(horizontal = 4.dp),
        horizontalArrangement = Arrangement.spacedBy(7.dp),
        verticalAlignment = Alignment.CenterVertically) {
        if (!mine) Box(Modifier.width(12.dp).height(3.dp)
            .background(scheme.primary, RoundedCornerShape(3.dp)))
        Text(label, style = MaterialTheme.typography.labelMedium,
            color = if (mine) scheme.onSurfaceVariant else scheme.onSurface)
    }
}

private fun UiMsg.textOrEmpty(): String = content


/* .msg-tools button：无边、透明底、12px text-3、padding 3/8、圆角 7；.on 吃强调色对。
 * enabled=false 是 R1 的"流式中编辑置灰"：字色再淡一档、不吃点击，按钮还在原位。
 * icon 非空时这一枚是纯图标钮（👍/👎 那两枚换进 Fenver 图标语言后就是 ThumbUp/ThumbDown），
 * 文字钮照旧：同一语义全 App 只用 FenverIcon 里那一枚。 */
@Composable
private fun ToolBtn(label: String = "", icon: FenverIcon? = null,
                    on: Boolean = false, enabled: Boolean = true,
                    onClick: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val ink = when {
        !enabled -> text3Color().copy(alpha = 0.35f)
        on -> scheme.primary
        else -> text3Color()
    }
    Box(Modifier.heightIn(min = 48.dp).widthIn(min = 48.dp)
        .clip(RoundedCornerShape(12.dp))
        .background(if (on) scheme.primaryContainer else Color.Transparent)
        .clickable(enabled = enabled, onClick = onClick)
        .then(if (icon != null) Modifier.semantics {
            contentDescription = when (icon) {
                FenverIcon.ThumbUp -> "赞"
                FenverIcon.ThumbDown -> "踩"
                else -> label
            }
        } else Modifier)
        .padding(horizontal = 8.dp, vertical = 5.dp),
        contentAlignment = Alignment.Center) {
        if (icon != null) FenverIcon(icon, ink, Modifier.size(20.dp))
        else Text(label, style = MaterialTheme.typography.labelMedium, color = ink)
    }
}

/* 流式中的那条助手气泡：网页 = .msg.assistant.typing，body 里实时长字 + 呼吸光标。
 * v0.29.0：正文上方先挂过程面板（流式期间默认展开，判据在 ChatScreen 的 streamTrace*）。
 * v0.30：面板在"还在想、一个字都没发"的那几十秒也要出现——原来 trace 为空就整块不挂，
 * 用户看到的只有一个光标（真机截图：气泡里就一个方块）。现在正文还没开口就先给
 * 一行「正在思考 •••」，等第一步落了地再换成带秒数的实时状态条。 */
@Composable
private fun StreamingBubble(text: String, trace: List<TraceItem>, traceExpanded: Boolean,
                            onToggleTrace: () -> Unit, onOpenUrl: (String) -> Unit,
                            approval: ApprovalState? = null,
                            onApprovalDecision: ((String) -> Unit)? = null) {
    val scheme = MaterialTheme.colorScheme
    Column(Modifier.fillMaxWidth(),
        horizontalAlignment = Alignment.Start,
        verticalArrangement = Arrangement.spacedBy(5.dp)) {
        ConversationRoleLabel("助手", false)
        if (trace.isNotEmpty())
            TracePanel(trace, traceExpanded,
                if (text.isEmpty()) "正在思考" else "正在生成", onToggleTrace, onOpenUrl)
        // v0.31 审批卡片：与 PWA .msg-approval 同一套视觉语言与文案。
        if (approval != null)
            ApprovalCard(approval, onApprovalDecision)
        WorkspaceResponse {
            if (trace.isEmpty() && text.isEmpty()) TraceThinkingNow()
            if (text.isEmpty()) BlinkCursor()
            // v0.39 性能 A 包：流式期显示原始 Markdown（早退不吃解析），落定后
            // 消息行仍走完整解析恢复排版——取舍与网页流式同一句话。
            else { RichText(text, scheme.onSurface, streaming = true); BlinkCursor() }
        }
    }
}

/* 一个字都还没有的那几秒：只有呼吸三点 + 「正在思考」。
 * 与面板里的实时状态条同款动画，但这里不报秒数——还没开始跑任何一步。 */
@Composable
private fun TraceThinkingNow() {
    Row(verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        FenverIcon(FenverIcon.ThinkingDots, text3Color(), Modifier.size(22.dp), phaseState = thinkingPhase())
        Text("正在思考", fontSize = 12.sp, color = text3Color())
    }
}

/* 三点呼吸的相位：0→1 无限跑。单独抽出来，面板与"还没开始"那行共用一套节奏。 */
@Composable
private fun thinkingPhase(): State<Float> {
    val tr = rememberInfiniteTransition(label = "thinkdots")
    return tr.animateFloat(0f, 1f,
        infiniteRepeatable(tween(1200), RepeatMode.Restart), label = "phase")
}

/* ---------------- 过程面板（v0.29.0 · 网页 .msg-trace 的原生对位；v0.30 改版） ----------------
 * 全部手搓 Column/Row/Text/clickable + Icons.kt 里的 Canvas 直绘图标 —— 本工程没有
 * markdown 库，也不为这一个面板加依赖。配色只吃文件里现成的档位（scheme + text3Color）。
 * 改版要点（对着用户给的两张参考图）：标题行说"查看 N 个步骤"、当前那一步单独一条
 * 实时状态条带秒数、步前标记一律画（字形缺了就变豆腐块）。 */

/** 客户端侧的最后一道闸：只放行 http(s)，其余（含空串）一律按纯文本处理。
 *  搜索标题/摘要/网址是别人写的网页内容——服务端过滤过一轮，这里仍不互信（纵深防御）。 */
private fun safeTraceUrl(url: String): String {
    val u = url.trim()
    val lower = u.lowercase()
    return if (lower.startsWith("http://") || lower.startsWith("https://")) u else ""
}

/** 毫秒 → 一位小数的秒：面板里所有时长同一个口径（参考图就是 "18.7s"）。 */
private fun fmtTraceSecs(ms: Int): String = "%.1fs".format(ms / 1000.0)

/** 折叠着也能读的那一行标题 + 正在跑的那一步的实时状态条。
 *
 * liveLabel=null（历史落定态）只剩标题行 + 展开后的步列表；
 * liveLabel 非空（流式中，调用方给"正在思考/正在生成"）时底部那条状态条一直在——
 * 收起着也看得见"它现在在干什么、干了多久"，这正是用户提的
 * "复杂任务我看不出想到哪一步"的答案。 */
@Composable
private fun TracePanel(items: List<TraceItem>, expanded: Boolean, liveLabel: String?,
                       onToggle: () -> Unit, onOpenUrl: (String) -> Unit) {
    val pages = items.filter { it.kind == "search" }.sumOf { it.results.size }
    val steps = items.count { it.kind != "omitted" }
    // 当前在跑的那一步：工具发出去了还没等到结果 → 报这一步的名字；否则报调用方给的态。
    val running = items.lastOrNull { it.kind == "tool" && it.pending }
    val status = if (running != null)
        running.label.ifEmpty { running.name.ifEmpty { "处理中" } }
    else liveLabel.orEmpty()
    // 计时起点挂在"是哪一步"上：换步归零，同一步反复重组不重置。
    // 服务端只有 tool_result 带 elapsed_ms，进行中的这一步没人报进度，只能客户端数。
    val clockKey = running?.id?.ifEmpty { running.label } ?: "live"
    val chevron = animateFloatAsState(if (expanded) 180f else 0f, label = "chevron")
    FenverSurface(
        modifier = Modifier.fillMaxWidth().padding(bottom = 8.dp),
        color = MaterialTheme.colorScheme.surfaceVariant,
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outline),
        shape = RoundedCornerShape(12.dp),
        contentPadding = PaddingValues(horizontal = 10.dp, vertical = 8.dp),
    ) {
        Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Row(Modifier.fillMaxWidth().clickable(onClick = onToggle).padding(vertical = 2.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                FenverIcon(FenverIcon.TraceEye, text3Color(), Modifier.size(14.dp))
                Text((if (expanded) "收起 " else "查看 ") + "$steps 个步骤" +
                        if (pages > 0) " · $pages 个网页" else "",
                    fontSize = 12.sp, color = text3Color(),
                    modifier = Modifier.weight(1f))
                FenverIcon(FenverIcon.ChevronDown, text3Color(), Modifier.size(14.dp)
                    .graphicsLayer { rotationZ = chevron.value })
            }
            if (expanded) items.forEach { TraceStepRow(it, onOpenUrl, live = liveLabel != null) }
            if (liveLabel != null) {
                val startedAt = remember(clockKey) { android.os.SystemClock.elapsedRealtime() }
                TraceLiveBar(status, startedAt)
            }
        }
    }
}

/* 当前这一步的实时状态条（参考图："阅读中…  18.7s"）。
 * 秒数每 100ms 走一格：只重组这一条 Row，不去碰整张列表的贴底跟随。 */
@Composable
private fun TraceLiveBar(label: String, startedAt: Long) {
    val scheme = MaterialTheme.colorScheme
    val spin = rememberInfiniteTransition(label = "livebar")
        .animateFloat(0f, 360f,
            infiniteRepeatable(tween(900), RepeatMode.Restart), label = "spin")
    var now by remember(startedAt) {
        mutableStateOf(android.os.SystemClock.elapsedRealtime())
    }
    LaunchedEffect(startedAt) {
        while (true) {
            now = android.os.SystemClock.elapsedRealtime()
            delay(100)
        }
    }
    Row(Modifier.fillMaxWidth().padding(top = 2.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        FenverIcon(FenverIcon.StepBusy, scheme.primary, Modifier.size(14.dp), rotationState = spin)
        Text(label, fontSize = 12.sp, color = scheme.onSurfaceVariant,
            maxLines = 1, overflow = TextOverflow.Ellipsis,
            modifier = Modifier.weight(1f))
        Text(fmtTraceSecs((now - startedAt).toInt()), fontSize = 11.sp,
            color = text3Color())
    }
}

/* ---------- v0.31 审批确认卡片 ----------
 * 与 PWA .msg-approval 同一套视觉语言（沿用状态条画法：圆角、边框、淡底）与文案。
 * 文案由契约测试钉死，漂一个字就红：
 *   标题：「执行代码确认」
 *   正文：plan_summary（服务端已生成）
 *   按钮：「允许」/「拒绝」
 * 三条出路：允许 → POST confirm → 卡片置灰；拒绝 → 同 → 本轮熔断；
 * 超时 → 票据 60s 后作废，卡片自动置灰（不重复弹）。 */

// 双端契约文案常量（与 backend/app/core/approval.py 逐字对齐）
private const val APPROVAL_TITLE = "执行代码确认"
private const val APPROVAL_ALLOW_TEXT = "允许"
private const val APPROVAL_REJECT_TEXT = "拒绝"

@Composable
private fun ApprovalCard(state: ApprovalState,
                         onDecision: ((String) -> Unit)?) {
    val scheme = MaterialTheme.colorScheme
    val resolved = state.resolved || state.submitting
    // 超时自动置灰：票据 expires_at 到点后卡片不再可操作（不重复弹）。
    LaunchedEffect(state.ticketId, state.expiresAt, state.resolved, state.submitting) {
        if (resolved) return@LaunchedEffect
        val remainingMs = ((state.expiresAt * 1000) - System.currentTimeMillis()).toLong()
        if (remainingMs > 0) {
            kotlinx.coroutines.delay(remainingMs)
        }
        // 到期后如果还没决定，标记为已解决（超时作废）
        if (!state.resolved && !state.submitting) {
            onDecision?.invoke("__timeout__")
        }
    }
    FenverCard(
        modifier = Modifier.fillMaxWidth(),
        color = scheme.surfaceVariant,
        shape = RoundedCornerShape(12.dp),
        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 10.dp),
    ) {
        Text(APPROVAL_TITLE, style = MaterialTheme.typography.labelLarge,
            color = scheme.onSurface)
        Spacer(Modifier.height(4.dp))
        Text(state.planSummary, style = MaterialTheme.typography.bodySmall,
            color = scheme.onSurfaceVariant,
            maxLines = 1, overflow = TextOverflow.Ellipsis)
        if (state.submitting || state.decision == "unknown") {
            Text(if (state.submitting) "正在确认…" else "审批结果未确认，请勿重复提交",
                style = MaterialTheme.typography.bodySmall, color = scheme.onSurfaceVariant)
        }
        Spacer(Modifier.height(8.dp))
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            FenverButton(
                text = APPROVAL_REJECT_TEXT,
                onClick = { onDecision?.invoke("reject") },
                kind = FenverButtonKind.Secondary,
                enabled = !resolved,
                modifier = Modifier.weight(1f),
            )
            FenverButton(
                text = APPROVAL_ALLOW_TEXT,
                onClick = { onDecision?.invoke("allow") },
                kind = FenverButtonKind.Primary,
                enabled = !resolved,
                modifier = Modifier.weight(1f),
            )
        }
    }
}

/* ---------- v0.35 #99「需要你输入」卡片 ----------
 * 形状照 v0.31 的 ApprovalCard（同一档底色/描边/圆角与字号），内容与 PWA 的
 * .msg-task 同一套文案：标题、问题原文、进度/等待那一行、回答输入、状态句与错误句。
 * 服务端文本一律当字面量渲染，不拼 HTML；按钮只有一枚「提交」，在途时输入和按钮一起
 * 置灰——同一枚断点只许一个答案接走（服务端 _claim_execution 的闸），双击送出的
 * 第二枪只会拿到一句"没接住"，白等一次长阻塞。 */
@Composable
internal fun TaskWaitingCard(view: TaskCard.View, draft: String, busy: Boolean,
                            error: String, onDraft: (String) -> Unit,
                            onSubmit: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val canSubmit = view.canAnswer && !busy && draft.trim().isNotEmpty()
    FenverCard(
        modifier = Modifier.fillMaxWidth(),
        color = scheme.surfaceVariant,
        shape = RoundedCornerShape(12.dp),
        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 10.dp),
    ) {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Text(TaskCard.TITLE, style = MaterialTheme.typography.labelLarge,
                color = scheme.onSurface, modifier = Modifier.weight(1f))
            if (view.state.isNotEmpty())
                Text(view.state, style = MaterialTheme.typography.labelSmall,
                    color = text3Color())
        }
        if (view.question.isNotEmpty())
            Text(view.question, style = MaterialTheme.typography.bodyMedium,
                color = scheme.onSurfaceVariant)
        val meta = listOf(view.progress, view.waiting)
            .filter { it.isNotEmpty() }.joinToString(" · ")
        if (meta.isNotEmpty())
            Text(meta, style = MaterialTheme.typography.labelSmall, color = text3Color())
        Spacer(Modifier.height(4.dp))
        BasicTextField(
            value = draft, onValueChange = onDraft, enabled = !busy,
            textStyle = TextStyle(fontSize = 14.sp, lineHeight = 21.sp,
                color = scheme.onSurface),
            cursorBrush = SolidColor(scheme.primary),
            modifier = Modifier.fillMaxWidth()
                .background(scheme.surface, RoundedCornerShape(12.dp))
                .border(BorderStroke(1.dp, scheme.outline), RoundedCornerShape(12.dp))
                .padding(horizontal = 10.dp, vertical = 8.dp),
            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Send),
            keyboardActions = KeyboardActions(onSend = { if (canSubmit) onSubmit() }),
            decorationBox = { inner ->
                Box {
                    if (draft.isEmpty())
                        Text(if (busy) "正在提交…" else "在这里输入你的回答",
                            fontSize = 14.sp, color = text3Color())
                    inner()
                }
            })
        if (error.isNotEmpty())
            Text(error, fontSize = 11.sp, lineHeight = 16.sp, color = scheme.error)
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.End) {
            FenverButton(
                text = if (busy) "提交中…" else "提交",
                onClick = onSubmit,
                kind = FenverButtonKind.Primary,
                enabled = canSubmit,
                modifier = Modifier.width(104.dp),
            )
        }
    }
}

/* 搜索源名的上屏口径（v0.32 W3）。与 PWA app.js、backend/app/core/stream_events.py
 * 同一张映射表、同一句连接词——三端逐字互锁，谁也不许自己另写一套。 */
private const val SEARCH_SOURCE_PREFIX = " · 来自 "
private val SEARCH_SOURCE_LABELS =
    mapOf("bocha" to "博查", "tavily" to "Tavily", "bing" to "必应")

internal fun searchSourceName(source: String): String {
    val s = source.trim()
    if (s.isEmpty()) return ""
    return SEARCH_SOURCE_LABELS[s] ?: s
}

@Composable
private fun TraceStepRow(t: TraceItem, onOpenUrl: (String) -> Unit, live: Boolean) {
    val scheme = MaterialTheme.colorScheme
    when (t.kind) {
        // 思考文本与答案一眼分开：矮一档墨色 + 左边一道竖线（参考图的排版）。
        // 原来靠斜体区分，斜体在中文里没有字形、只会合成拉伸，读着更累。
        "thinking" -> Text(t.text, fontSize = 13.sp, lineHeight = 20.sp,
            color = scheme.onSurfaceVariant,
            modifier = Modifier
                .drawBehind {
                    drawLine(scheme.outline, Offset(0f, 0f), Offset(0f, size.height),
                        strokeWidth = 2.dp.toPx())
                }
                .padding(start = 10.dp)
                .fillMaxWidth())
        "omitted" -> Text("…中间 ${t.omitted} 步已省略…",
            fontSize = 12.sp, color = text3Color(),
            modifier = Modifier.fillMaxWidth().padding(vertical = 2.dp))
        "tool" -> Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                // 状态标记改成画出来的：✓/✗/▋ 这些字形在部分设备上没有，
                // 缺字就成实心方块（v0.30 用户截图里那条"只有方块的气泡"）。
                when {
                    t.pending -> {
                        // Historical snapshots never spin, even with a legacy pending flag.
                        if (live) {
                            val spin = rememberInfiniteTransition(label = "stepicon").animateFloat(0f, 360f,
                                infiniteRepeatable(tween(900), RepeatMode.Restart), label = "spin")
                            FenverIcon(FenverIcon.StepBusy, text3Color(), Modifier.size(14.dp), rotationState = spin)
                        } else FenverIcon(FenverIcon.StepBusy, text3Color(), Modifier.size(14.dp))
                    }
                    t.ok -> FenverIcon(FenverIcon.StepDone, scheme.primary, Modifier.size(14.dp))
                    else -> FenverIcon(FenverIcon.StepFailed, scheme.error, Modifier.size(14.dp))
                }
                Text(t.label.ifEmpty { t.name.ifEmpty { "工具调用" } },
                    fontSize = 13.sp, color = scheme.onSurface,
                    modifier = Modifier.weight(1f))
                if (!t.pending && t.elapsedMs > 0)
                    Text(fmtTraceSecs(t.elapsedMs), fontSize = 11.sp, color = text3Color())
            }
            if (!t.pending && t.summary.isNotEmpty())
                Text(t.summary, fontSize = 12.sp, lineHeight = 18.sp,
                    color = scheme.onSurfaceVariant)
            if (t.truncated)
                Text("输出过长，给模型的那一份已截断", fontSize = 11.sp, color = text3Color())
        }
        "search" -> Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                FenverIcon(FenverIcon.TraceEye, scheme.primary, Modifier.size(14.dp))
                // W3：步带 source 时在标题行尾追加「 · 来自 X」；没有就连前缀一起省，
                // 与 PWA traceStepNode 的 search 臂逐字同文案。
                val src = searchSourceName(t.source)
                Text("搜索：${t.query}" + if (src.isEmpty()) "" else SEARCH_SOURCE_PREFIX + src,
                    fontSize = 12.sp, color = text3Color())
            }
            t.results.forEach { TraceResultRow(it, onOpenUrl) }
        }
        // 认不出的步（服务端以后加的新 kind）：能给字就给字，猜形状是错的方向
        else -> if (t.text.isNotEmpty())
            Text(t.text, fontSize = 12.sp, color = text3Color())
    }
}

/* 一条命中网页：标题 + 站点名一行、摘要下一行。标题只有过了 safeTraceUrl 那道闸
 * 才挂点击（走 ChatScreen 既有的 onOpenUrl 出口），否则整行都是死的纯文本。 */
@Composable
private fun TraceResultRow(r: TraceHit, onOpenUrl: (String) -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val url = safeTraceUrl(r.url)
    Column(Modifier.fillMaxWidth()) {
        Row(verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            Text(r.title.ifEmpty { url.ifEmpty { "（无标题）" } },
                fontSize = 13.sp, maxLines = 2, overflow = TextOverflow.Ellipsis,
                color = if (url.isNotEmpty()) scheme.primary else scheme.onSurfaceVariant,
                modifier = if (url.isNotEmpty())
                    Modifier.weight(1f).clickable { onOpenUrl(url) }
                else Modifier.weight(1f))
            // 站点名从已过闸的 url 里解析；解析不出就空着，绝不拿原 url 充数
            val host = if (url.isNotEmpty())
                runCatching { java.net.URI(url).host }.getOrNull().orEmpty() else ""
            if (host.isNotEmpty())
                Text(host, fontSize = 11.sp, color = text3Color(), maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.widthIn(max = 110.dp))
        }
        if (r.snippet.isNotEmpty())
            Text(r.snippet, fontSize = 12.sp, lineHeight = 17.sp,
                maxLines = 3, overflow = TextOverflow.Ellipsis, color = text3Color())
    }
}

/* .typing .msg-body::after { content:"▋"; animation: blink 1s steps(2) } —— 两帧硬切。
 * v0.30 改成画出来的竖条：网页上 ▋ 有字体兜着，原生这边这台设备根本没这个字形，
 * 真机截图中那条空气泡里就剩一块实心绿方块（缺字渲染）。不再赌字体覆盖。 */
@Composable
private fun BlinkCursor() {
    val tr = rememberInfiniteTransition(label = "cursor")
    val alpha = tr.animateFloat(1f, 0f,
        infiniteRepeatable(tween(500), RepeatMode.Reverse), label = "blink")
    val ink = MaterialTheme.colorScheme.primary
    Canvas(Modifier.width(3.dp).height(16.dp)) {
        drawRoundRect(ink.copy(alpha = alpha.value), cornerRadius = CornerRadius(1.5.dp.toPx()))
    }
}

/* ---------------- 附件缩略图：按 id 现取字节（网页 fileBlobUrl 的原生对位） ----------------
 * LruCache 32 张；取不到 → 📄 文件名胶囊（hydrateImageUrls 的 catch 就是这句"只显示文件名"）。 */
private data class AttachmentPreviewKey(val identity: RenewalIdentity, val id: String)

@Composable
private fun AttPreview(a: AttItem,
                       cache: android.util.LruCache<AttachmentPreviewKey, android.graphics.Bitmap>,
                       identity: RenewalIdentity, eligible: Boolean, current: () -> Boolean) {
    val scheme = MaterialTheme.colorScheme
    val tag: @Composable () -> Unit = {
        Row(Modifier.background(scheme.surfaceVariant, CircleShape)
            .border(BorderStroke(1.dp, scheme.outline), CircleShape)
            .padding(horizontal = 10.dp, vertical = 2.dp),
            verticalAlignment = Alignment.CenterVertically) {
            // 📄 字形换进图标语言：File 一枚 + 文件名（取不到缩略图时的降级胶囊原语义）
            FenverIcon(FenverIcon.File, scheme.onSurfaceVariant, Modifier.size(14.dp))
            Spacer(Modifier.width(6.dp))
            Text(a.name, fontSize = 12.sp, color = scheme.onSurfaceVariant)
        }
    }
    if (a.kind != "image" || Prefs.requestIdentity() != identity) { tag(); return }
    val cacheKey = AttachmentPreviewKey(identity, a.id)
    var bmp by remember(cache, cacheKey) { mutableStateOf(cache.get(cacheKey)) }
    LaunchedEffect(cache, cacheKey, eligible) {
        if (bmp != null || !eligible || !current() || Prefs.requestIdentity() != identity) return@LaunchedEffect
        val scope = Api.messageScope(identity.owner, identity.server)
        if (scope.renewal?.identity != identity || !scope.current()) return@LaunchedEffect
        try {
            val bytes = Api.uploadBytes(a.id, scope)
            if (!current() || !scope.current()) return@LaunchedEffect
            // Decode private bytes off Main; validate scope again before cache/UI.
            val b = withContext(Dispatchers.Default) {
                val opts = android.graphics.BitmapFactory.Options().apply { inSampleSize = 2 }
                android.graphics.BitmapFactory.decodeByteArray(bytes, 0, bytes.size, opts)
            }
            if (b != null && current() && scope.current()) { cache.put(cacheKey, b); bmp = b }
        } catch (e: CancellationException) {
            throw e
        } catch (_: Exception) { /* Keep the filename fallback. */ }
    }
    val b = bmp
    if (b == null) { tag(); return }
    Image(b.asImageBitmap(), contentDescription = a.name,
        contentScale = ContentScale.Fit,
        modifier = Modifier.widthIn(max = 240.dp).heightIn(max = 168.dp)
            .clip(RoundedCornerShape(10.dp))
            .border(BorderStroke(1.dp, scheme.outline), RoundedCornerShape(10.dp)))
}

/* 轻量 Markdown：``` 围栏内是代码卡（--code-bg 深底、line 描边、圆角 14、等宽 13/1.6，
 * 横向可滚），围栏之外再认 **加粗**。完整 MD 排版留给网页版；原生保证可读、形状对得上。
 *
 * 加粗这一层是 2026-10-03 用户点名补的：满屏的 `**` 号。原因不是正则写错，也不是
 * emoji / 全角括号不匹配——是**从来就没有实现过**：整个 RichText 只切 ``` 围栏，
 * 其余一律当纯文本吐给 Text()。所以模型按 Markdown 写的每一条加粗，在原生端都
 * 带着星号原样上屏，而网页版（marked + DOMPurify）一直是正常的。
 *
 * 只认成对的 `**`：单个 `*` 留给算术（"2 * 3 * 4"不许变斜体，那是另一种坏）。
 * 流式期间遇到只开了头还没闭合的 `**`，按原样显示——宁可晚一帧变粗，也不许把
 * 已经到手的字吞掉。 */
internal fun boldSegments(src: String): List<Pair<String, Boolean>> {
    val out = ArrayList<Pair<String, Boolean>>()
    var rest = src
    while (true) {
        val open = rest.indexOf("**")
        if (open < 0) { if (rest.isNotEmpty()) out.add(rest to false); break }
        if (open > 0) out.add(rest.substring(0, open) to false)
        rest = rest.substring(open + 2)
        val close = rest.indexOf("**")
        if (close < 0) { out.add("**" + rest to false); break }
        out.add(rest.substring(0, close) to true)
        rest = rest.substring(close + 2)
    }
    return out
}

private fun boldAnnotated(src: String, color: Color): AnnotatedString {
    val b = AnnotatedString.Builder()
    b.pushStyle(SpanStyle(color = color))
    for ((seg, isBold) in boldSegments(src)) {
        if (isBold) {
            b.pushStyle(SpanStyle(fontWeight = FontWeight.Bold))
            b.append(seg)
            b.pop()
        } else {
            b.append(seg)
        }
    }
    return b.toAnnotatedString()
}

/* 围栏切分从组合里抽出来：同一段文本只在它变化时解析一次（remember(text)），
 * 流式追加才重新切，其余重组不再对全文重扫。判定规则与抽出来之前逐字一致：
 * 围栏后第一行若在 40 字符内当语言标记吞掉，闭合围栏后同规则吞掉换行。 */
internal fun parseRichTextParts(text: String): List<Pair<String, Boolean>> {
    val parts = ArrayList<Pair<String, Boolean>>()
    var rest = text
    while (true) {
        val open = rest.indexOf("```")
        if (open < 0) { parts.add(rest to false); break }
        if (open > 0) parts.add(rest.substring(0, open) to false)
        rest = rest.substring(open + 3)
        val nl = rest.indexOf('\n').takeIf { it >= 0 && it < 40 } ?: 0
        if (nl > 0) rest = rest.substring(nl + 1)
        val close = rest.indexOf("```")
        if (close < 0) { parts.add(rest to true); break }
        parts.add(rest.substring(0, close) to true)
        rest = rest.substring((close + 3).let {
            val after = rest.indexOf('\n', it)
            if (after >= 0 && after - it < 40) after + 1 else it
        })
    }
    return parts
}

/** 正文渲染。streaming=true（流式期）时**早退**：一条裸 Text 直接上屏——
 *  半截围栏、半截加粗都还没定形，逐 token 重切全文就是"每帧整页重组"的 CPU 大头；
 *  代价是流式期屏幕上看得到原始 Markdown 标记（`**`、``` ），终稿落进 messages 后
 *  消息行按默认 streaming=false 走完整解析恢复排版。判据见
 *  test_v0390_native_stream_perf.py 与 test_native_bold_markdown_v0292.py。 */
@Composable
internal fun RichText(text: String, color: Color, streaming: Boolean = false) {
    if (streaming) {
        Text(text, fontSize = 16.sp, lineHeight = 24.sp, color = color)
        return
    }
    val parts = remember(text) { parseRichTextParts(text) }
    Column {
        parts.forEach { (seg, code) ->
            if (code) {
                val preShape = RoundedCornerShape(14.dp)
                Text(seg.trimEnd('\n'),
                    fontFamily = androidx.compose.ui.text.font.FontFamily.Monospace,
                    fontSize = 13.sp, lineHeight = 21.sp,
                    color = FenverTokens.Text,
                    modifier = Modifier.fillMaxWidth()
                        .padding(vertical = 4.dp)
                        .background(FenverTokens.CodeBg, preShape)
                        .border(1.dp, FenverTokens.Line, preShape)
                        .padding(horizontal = 14.dp, vertical = 12.dp)
                        .horizontalScroll(rememberScrollState()))
            } else if (seg.isNotBlank()) {
                // 同一段文本每次重组都重拼一遍 AnnotatedString 是白烧：按段 + 颜色缓存。
                val annotated = remember(seg, color) { boldAnnotated(seg, color) }
                Text(annotated, fontSize = 16.sp, lineHeight = 24.sp)
            }
        }
    }
}

/* ---------------- 第 11 轮：输入框恢复系统默认文字工具条 ----------------
 * 第 9 轮的空壳工具条整块退役——用户点名「要和deepseek一模一样」：键盘起着时
 * 长按输入框要在光标旁出复制/粘贴/全选。键盘没起的窗口里输入位是占位条（闸门
 * 分支），单点不挂框、不冒菜单；长按归语音。两头各走各的，不再需要扣壳。 */


