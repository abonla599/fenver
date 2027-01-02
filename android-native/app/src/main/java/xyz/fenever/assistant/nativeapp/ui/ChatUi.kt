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
import androidx.compose.animation.core.animateFloatAsState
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
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.awaitFirstDown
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
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.ime
import androidx.compose.foundation.layout.imeAnimationSource
import androidx.compose.foundation.layout.imeAnimationTarget
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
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
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateListOf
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
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.input.pointer.PointerInputChange
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.CustomAccessibilityAction
import androidx.compose.ui.semantics.customActions
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.layout.boundsInRoot
import androidx.compose.ui.layout.Layout
import androidx.compose.ui.unit.Constraints
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.platform.LocalSoftwareKeyboardController
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.platform.LocalTextToolbar
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.platform.TextToolbar
import androidx.compose.ui.platform.TextToolbarStatus
import androidx.compose.ui.text.TextRange
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.PlatformTextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.TextFieldValue
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.compose.ui.window.DialogWindowProvider
import androidx.compose.ui.zIndex
import androidx.core.view.WindowCompat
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
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.ensureActive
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
import xyz.fenever.assistant.nativeapp.HistoryRevision
import xyz.fenever.assistant.nativeapp.CURRENT_CHAT_POLICY
import xyz.fenever.assistant.nativeapp.isCurrentChatVersion
import xyz.fenever.assistant.nativeapp.RegenerationCall
import xyz.fenever.assistant.nativeapp.AnswerReplacementCall
import xyz.fenever.assistant.nativeapp.AnswerReplacementIntent
import xyz.fenever.assistant.nativeapp.isSafeEditedText
import xyz.fenever.assistant.nativeapp.SessionDetail
import xyz.fenever.assistant.nativeapp.retryRef
import xyz.fenever.assistant.nativeapp.ReplyTarget
import xyz.fenever.assistant.nativeapp.MessageScope
import xyz.fenever.assistant.nativeapp.RenewalIdentity
import xyz.fenever.assistant.nativeapp.MESSAGE_REACTIONS
import xyz.fenever.assistant.nativeapp.StreamNeedHistoryException
import xyz.fenever.assistant.nativeapp.Usage
import xyz.fenever.assistant.nativeapp.TaskFollowupTarget
import xyz.fenever.assistant.nativeapp.TaskFollowupRoute
import xyz.fenever.assistant.nativeapp.TaskFollowupAssociation
import xyz.fenever.assistant.nativeapp.TaskFollowupRepository
import xyz.fenever.assistant.nativeapp.TaskFollowupStartLatch
import xyz.fenever.assistant.nativeapp.TaskFollowupOutcome
import xyz.fenever.assistant.nativeapp.TaskFollowupStatus
import xyz.fenever.assistant.core.AnswerMarkdownPayload
import xyz.fenever.assistant.core.TaskCard
import xyz.fenever.assistant.core.TaskCenter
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

/* 待发消息按会话驻留内存，正常结束并核验后才自动接力。进程退出不持久化。 */
internal data class QueuedMsg(val id: String, val text: String,
                    val attachments: List<AttItem>, val k: Int,
                    val taskFollowup: TaskFollowupRoute? = null)

/** Separate selection identity so clearing an older send cannot clear a new
 * explicit choice of the same target. No automatic conversational classifier. */
private class SelectedTaskFollowup(val target: TaskFollowupTarget)
private class TaskFollowupNotice(val text: String, val error: Boolean = false)

// 会话还没建出来（sessionId 为空）时队列挂在这枚哨兵桶上：草稿期的待发也不许丢。
private const val QUEUE_DRAFT_KEY = "__draft__"
private fun queueKeyOf(sid: String): String = sid.ifEmpty { QUEUE_DRAFT_KEY }

/* 接力/插话的图片闸：带图那条只许交给支持视觉的模型（网页 relayImageBlocked 同判据）。 */
private fun relayImageBlocked(atts: List<AttItem>, vision: Boolean): Boolean =
    atts.any { it.kind == "image" } && !vision

/* 已落地消息：transient 只显示、不过持久化或外发；traceExpanded 随消息保存以跨列表回收。没有服务端 message_id 时使用稳定唯一 localId，避免重复内容产生相同键。 */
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
                 val replyTo: ReplyTarget? = null, val taskResultId: String? = null,
                 val replyUserRef: String? = null, val automationId: String? = null,
                 val automationEventId: String? = null, val localSend: LocalSendPresentation? = null,
                 val createdAtMillis: Long? = null,
                 val readonlyDisplaySource: String? = null) {
    val isServerEvent: Boolean get() = taskResultId != null || automationId != null || automationEventId != null
}

private data class LocalAnswerDocumentLease(val origin: VoiceOrigin, val payload: AnswerMarkdownPayload)

/** token 原值 → K（四舍五入，与网页 Math.round(used/1000) 同一口径）。 */
private fun roundK(tokens: Int): Int = Math.round(tokens / 1000.0).toInt()

/* 使用超出条目高度的 offset 让 LazyList 夹到滚动边界；条目晚于测量长高时也保持底边可见。 */
private const val MAX_SCROLL_OFFSET = Int.MAX_VALUE / 2

/* 落定后贴底只做有界帧校正：最多 MAX_BOTTOM_CORRECTIONS 次，不允许布局结果延长校正循环。 */
private const val MAX_BOTTOM_CORRECTIONS = 3

/* 流式正文由有界 ticker 发布，避免逐 token 重组；跟随滚动独立节流，只有近底及内容变化时才滚。 */
private const val STREAM_PUBLISH_MS = 40L
private const val STREAM_FOLLOW_MS = 80L

/* 会话切换仅动画化消息卡；新卡滑入、缩放和淡入，旧卡退出。变换由 AnimatedContent 的绘制通道完成。 */
private const val SESSION_SWAP_ENTER_MS = 260
private const val SESSION_SWAP_EXIT_MS = 220
private val SESSION_SWAP_EASING = CubicBezierEasing(0.2f, 0f, 0f, 1f)

/** 会话切换转场快照：contentKey 只认 sid，流式内容更新不触发切换；退出卡只读切换时的消息快照。 */
private class SwapTarget(val sid: String, val msgs: List<UiMsg>, val loading: Boolean)

/* 键盘显示时保留系统文本工具条；语音长按的门控保证两种手势互斥。 */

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
    val avatarController = remember(navigationStore) { AvatarController(catalogIdentity) }
    DisposableEffect(avatarController) { onDispose { avatarController.dispose() } }
    LaunchedEffect(avatarController) { avatarController.load() }
    // Thumbnails are authenticated private bytes, never a process-global id cache.
    val thumbnailCache = remember(navigationStore) {
        object : android.util.LruCache<AttachmentPreviewKey, android.graphics.Bitmap>(ATTACHMENT_PREVIEW_CACHE_BYTES) {
            override fun sizeOf(key: AttachmentPreviewKey, value: android.graphics.Bitmap): Int =
                value.allocationByteCount.coerceAtLeast(1)
        }
    }
    DisposableEffect(thumbnailCache) { onDispose { thumbnailCache.evictAll() } }
    var sessionId by navigation.sessionId
    var sessionEpoch by navigation.epoch
    var sessionLoading by navigation.loading
    // 冷启动先加载按身份隔离的本机会话快照；异步刷新标题、排序和可用性，无快照则保持空表。
    val bootOwner = catalogIdentity.owner
    val bootSnapshot = remember(navigationStore) { Prefs.snapshot(bootOwner) }
    val warmSessions = canWarmSessionSnapshot(bootSnapshot.owner, bootSnapshot.sessionsOrigin, catalogIdentity)
    val catalogVm = remember(navigationStore) {
        SessionCatalogViewModel.obtain(navigationStore, catalogIdentity, warmSessions, bootSnapshot.sessions)
    }
    val sessionCatalog = catalogVm.catalog
    val sessions by catalogVm.sessionsState
    var messages by navigation.messages
    // Same mounted owner/server lifetime as the former continuation state.
    val followUps = remember(identityId, Prefs.baseUrl) { TurnFollowUpCoordinator() }
    // 切换转场只按 sid 换卡；消息、加载态和流式内容可以更新同一张卡的快照。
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
    val composerVm = remember(navigationStore) { ComposerViewModel.obtain(navigationStore, catalogIdentity, sessionId) }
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
    var historyConflict by remember(navigationStore, sessionEpoch, sessionId) { mutableStateOf<SessionReadTicket?>(null) }
    var refreshingConflict by remember(navigationStore, sessionEpoch, sessionId) { mutableStateOf(false) }
    // A reopen is only authoritative after its GET succeeds, not when the drawer is tapped.
    var historyAwaitingLoad by navigation.historyAwaitingLoad
    val reactionsPending = remember(identityId, navigationServer, sessionEpoch, sessionId) { mutableStateMapOf<String, Boolean>() }
    val modelFeedbackPending = remember(identityId, navigationServer, sessionEpoch, sessionId) {
        mutableStateMapOf<Long, ModelFeedbackTarget>()
    }
    val modelFeedbackUnconfirmed = remember(identityId, navigationServer, sessionEpoch, sessionId) {
        mutableStateMapOf<Long, Boolean>()
    }
    // 同一份快照也给模型清单：顶栏模型芯片与设置页首帧都不再空一拍。
    val bootProviderScope = remember(identityId, navigationServer) { currentProviderScope() }
    val bootModelsValid = canWarmProviderSnapshot(bootSnapshot.owner, bootSnapshot.modelsOrigin,
        bootSnapshot.modelsAdmin, bootProviderScope)
    var providers by remember(bootProviderScope) { mutableStateOf(if (bootModelsValid) bootSnapshot.models else emptyList()) }
    var serverDefault by remember(bootProviderScope) { mutableStateOf(if (bootModelsValid) bootSnapshot.serverDefault else null) }
    var providerProvenance by remember(bootProviderScope) { mutableStateOf(bootProviderScope.takeIf { bootModelsValid }) }
    var pending by composer.attachments
    fun hasDraftAttachments() = composer.rows.isNotEmpty()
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
    // 审批请求独立显示；允许、拒绝或超时后置 resolved。
    val streamApproval by executionVm.approvalState
    val actions = executionVm.actions
    // 任务卡只使用当前 waiting_user 任务的服务端详情；流上的挂起前缀仅触发刷新。
    val taskCardVm = remember(navigationStore) { InlineTaskCardViewModel.obtain(navigationStore, Prefs.requestIdentity()) }
    val taskCards = taskCardVm.cards
    val taskCard by taskCardVm.cardState
    val taskFollowupRepository = remember(navigationStore) {
        TaskFollowupRepository(Api.tasks(catalogIdentity))
    }
    var selectedTaskFollowup by remember(navigationStore, sessionId, sessionEpoch) {
        mutableStateOf<SelectedTaskFollowup?>(null)
    }
    val taskReceipts = remember(navigationStore, sessionId, sessionEpoch) {
        mutableStateListOf<TaskCenter.Followup?>()
    }
    var taskFollowupNotice by remember(navigationStore, sessionId, sessionEpoch) {
        mutableStateOf<TaskFollowupNotice?>(null)
    }
    /* 用量、校准及整理随身份隔离；usage 以会话与模型为键，整理按会话记前缀丢弃量，发送与读数共用表，历史消息自身不修改。 */
    val lastUsageByKey = remember(identityId) { mutableStateMapOf<String, Usage>() }
    val lastClientKByKey = remember(identityId) { mutableStateMapOf<String, Int>() }
    val contextDropBySession = remember(identityId) { mutableStateMapOf<String, Int>() }
    /* 队列按会话和身份隔离，使用不可变值触发重组；只有已核验的正常终态才自动接力。内存状态不跨进程持久化。 */
    val relayQueueVm = remember(navigationStore) { RelayQueueViewModel.obtain(navigationStore) }
    val relayQueue = relayQueueVm.queue
    val relayDispatch = relayQueueVm.dispatch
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
    // Metadata retrieval is intentionally separate from attachment upload.
    var fileMetadataRoute by remember(navigationStore) { mutableStateOf<SingleFileMetadataRoute?>(null) }
    DisposableEffect(navigationStore) { onDispose { fileMetadataRoute?.retire() } }
    fun retireFileMetadataRoute() {
        fileMetadataRoute?.retire()
        fileMetadataRoute = null
    }
    var modelMenuOpen by remember { mutableStateOf(false) }
    /* 模型记录与目录分离：全量 PUT 以 /v1/me/providers 的所有者范围完整记录为准；目录不能补齐未知字段。窄屏仅展开一张卡，关闭弹层不退出管理态；预算夹取通知在关闭时消费，避免组合期写状态。 */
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
    /* 所有退出弹层的入口共享 closeModelMenu，清除一次性卡片快照和提示但保留管理态；不写持久化偏好。 */
    fun closeModelMenu() {
        modelMenuOpen = false
        modelMenuGeneration++
        modelCardOpen = ""
        budgetClamped = null
        modelSaved = null
        modelCardError = ""
    }
    var drawerTick by remember { mutableStateOf(0) }
    var settingsRoute by remember(navigationStore) { mutableStateOf<SettingsRoute?>(null) }
    val settingsPage by remember(navigationStore) { derivedStateOf { settingsRoute?.page } }
    fun setSettingsPage(page: String?) {
        if (page != null) retireFileMetadataRoute()
        settingsRoute = page?.let { SettingsRoute(it) }
    }

    // 这一轮的 run_id：从 start 帧/onRun 抓来存着——"停止"要打服务端 cancel 就认它，
    // 断线续播也认它。没有它就退化成只能本地断连（等于没停生产）。
    var editingLocalId by remember(navigationStore) { mutableStateOf<Long?>(null) }
    var editingOffer by remember(navigationStore) { mutableStateOf<AnsweredReplacementOffer?>(null) }
    val retainedEditDrafts = remember(navigationStore) { mutableStateMapOf<Pair<String, String>, String>() }
    // 编辑提交失败保留父层草稿供重试初始化；成功后清空。
    var editingDraft by remember(navigationStore) { mutableStateOf<String?>(null) }
    var copyTip by remember { mutableStateOf<Pair<Int, String>?>(null) }
    // 语音模式使用独立按住说话控件，不依赖键盘状态的隐式手势。
    var voiceMode by remember { mutableStateOf(false) }
    // 识别服务拒绝录音时使用其实际包名与应用名提示权限入口，区别服务和本应用权限。
    var voiceServicePkg by remember(navigationStore, sessionId, sessionEpoch) { mutableStateOf<String?>(null) }
    var voiceServiceLabel by remember(navigationStore, sessionId, sessionEpoch) { mutableStateOf<String?>(null) }
    // Engine diagnostics are an explicit settings action, never a persistent composer control.
    var enginePickerOpen by remember(navigationStore, sessionId, sessionEpoch) { mutableStateOf(false) }
    var voiceAdvancedOpen by remember(navigationStore, sessionId, sessionEpoch) { mutableStateOf(false) }
    var engineDeadStreak by remember { mutableStateOf(0) }
    // Enumerate only after the user expands advanced settings, away from composition.
    var engineCands by remember(navigationStore, sessionId, sessionEpoch) { mutableStateOf<List<SpeechServiceInfo>?>(null) }
    LaunchedEffect(enginePickerOpen, voiceAdvancedOpen, navigationStore, sessionId, sessionEpoch) {
        if (!enginePickerOpen || !voiceAdvancedOpen) return@LaunchedEffect
        engineCands = withContext(Dispatchers.IO) { speechServiceCandidates(ctx) }
    }
    // Voice diagnostics are scoped to the same chat/identity as the recorder.
    var voiceCheckOpen by remember(navigationStore, sessionId, sessionEpoch) { mutableStateOf(false) }
    var voiceCheck by remember(navigationStore, sessionId, sessionEpoch) { mutableStateOf<VoiceCheckup?>(null) }
    val listState = rememberLazyListState()
    var readingAboveIdleTail by remember(sessionId, sessionEpoch) { mutableStateOf<Long?>(null) }
    val inputFocus = remember { FocusRequester() }
    val focusManager = LocalFocusManager.current

    fun setStatus(t: String, err: Boolean = false) { streamUi.setStatus(t, err) }
    // The identity was resolved by currentEntry on host mount. Compare its
    // stored selector without decoding all identities (or selecting a fallback) per message row.
    fun identityCurrent() = identityId.isNotBlank() && Prefs.currentId == identityId &&
        Prefs.baseUrl == navigationServer
    fun hostCurrent() = navigation.isMountedCurrent(::identityCurrent)
    // A silent stream may not emit another frame after navigation. Retire its
    // bubble before changing selection, leaving the job and terminal owner intact.
    fun retireStreamPresentation() {
        val owner = actions.active ?: return
        streamUi.hideOrphan()
        actions.clearApproval(owner)
    }
    fun turnScope() = TurnScope(outgoingIdentity, sessionId, sessionEpoch)
    fun historyWritesBlocked() = !hostCurrent() ||
        outgoingPreflight.historyLocked(turnScope()) ||
        metadataRefreshBlocked || historyAwaitingLoad == (sessionId to sessionEpoch)
    fun historyWriteStatus() {
        setStatus("会话历史未确认，已暂停发送和修改。请重新打开会话；输入框草稿会保留。" +
            if (editingLocalId != null) "编辑中的文字请先复制。" else "", true)
    }
    fun allowHistoryWrite(): Boolean {
        if (!hostCurrent()) return false
        if (!historyWritesBlocked()) return true
        historyWriteStatus()
        return false
    }

    // 提示六秒自动收起；生成流程的状态由相应流程清除。
    LaunchedEffect(status) {
        if (status.isEmpty()) return@LaunchedEffect
        delay(6000)
        streamUi.setStatus("")
    }

    /* 单令牌失效时仅遗忘当前身份；其他身份、模型和会话偏好必须保留。 */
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

    suspend fun refreshTaskCard() = taskCardVm.actions.refresh(::hostCurrent, ::logoutIf401)

    /* app.js 的同一组纯函数：serverDefaultProvider / currentProvider / modelCapK。
     * 选中的那条不可用（新身份 providerId 是空的）→ 退回服务端默认，不拦发送键。 */
    fun serverDefaultProvider(): ModelInfo? =
        providers.firstOrNull { it.id == serverDefault && it.usable }

    fun currentProvider(): ModelInfo? {
        // Resolve the persisted identity once, not once per model inspected.
        val preferredId = Prefs.defaultProviderId
        val listed = providers.firstOrNull { it.id == preferredId }
        return if (listed != null && listed.usable) listed else serverDefaultProvider()
    }

    fun modelCapK(): Int = currentProvider()?.max_context_k?.takeIf { it > 0 } ?: 64

    /* 预算夹取以未夹取的原始偏好为准，区分未设值与超过模型上限。记录前后数值；返回是否已写状态提示，避免调用方同帧覆盖。 */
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

    /* 仅缓存个人完整模型记录；共享模型配置不进入消费者写入状态。 */
    suspend fun loadProviderRecordsNow() {
        loadFullProviderRecords(bootProviderScope, modelRecords, ::hostCurrent,
            ::currentProviderScope, recordsPresent = { providerRecords.isNotEmpty() },
            invalidateProviderRecords = ::invalidateProviderRecords,
            onPublished = { providerRecords = it })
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
                // 仅在预算夹取未写入提示时清理状态；有效提示交由定时清理。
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

    /* 个人模型能力写入使用当前身份的完整个人记录。共享模型始终只读；
     * 服务端所有者权限仍是最终写操作边界。 */
    fun saveModelCapabilities(id: String, patch: JsonObject) {
        val active = currentProviderScope()?.takeIf { it.sameMountAs(bootProviderScope) } ?: return
        if (!hostCurrent() || providerProvenance != active || !modelMenuOpen || !modelManage || modelCardOpen != id || modelSaving) return
        val item = providers.singleOrNull { it.id == id } ?: return
        if (!consumerCanEditModel(item.shared, item.can_edit)) return
        val rec = providerRecords[id].takeIf { modelRecords.provenFor(active) }
        if (rec == null) {
            modelCardError = "没拿到这条模型的完整记录，保存已禁用：模型目录里没有 base_url，拿它 PUT 等于把上游地址洗掉。请先开一次「设置 → 模型服务」再回来。"
            return
        }
        val record = consumerProviderRef(rec)
        if (!consumerMatchesOwnModelRecord(id, item.shared, item.can_edit, record)) return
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
                val currentItem = providers.singleOrNull { it.id == id } ?: return@launch
                if (!consumerMatchesOwnModelRecord(id, currentItem.shared, currentItem.can_edit, record)) return@launch
                Api.updateMyProvider(id, body, credential)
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
    // Dedicated server proposals are keyed to the canonical assistant ID.
    // A stale session's cards cannot create tasks or leak into the new chat.
    val scheduledOrigin = navigation.capture()
    val scheduledCards = rememberScheduledChatCards(catalogIdentity, sessionId, sessionEpoch,
        messages.lastOrNull { it.role == "assistant" && !it.transient }?.messageId,
        enabled = !sessionLoading && !historyWritesBlocked()) {
        drawerCurrent() && navigation.current(scheduledOrigin, ::identityCurrent) &&
            !sessionLoading && !historyWritesBlocked()
    }
    var scheduledTarget by remember(catalogIdentity) {
        mutableStateOf<xyz.fenever.assistant.nativeapp.ScheduledAutomationTarget?>(null)
    }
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
            composer.drop(ticket.sessionId)
            if (intent.shouldResetSelection(navigation, Prefs.requestIdentity())) {
                composer.freshLocal()
                swappedOnce = true
                retireStreamPresentation()
                retireFileMetadataRoute()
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
    val history = remember(navigationStore) { HistoryRevision<UiMsg>() }
    var retryOffer by remember(navigationStore) { mutableStateOf<HistoryRevision.Retry?>(null) }
    var retryActive by remember(navigationStore) { mutableStateOf<Pair<TurnTicket, RegenerationCall>?>(null) }
    var retryStop by remember(navigationStore) { mutableStateOf<RegenerationCall?>(null) }
    var replacementCapability by remember(navigationStore) { mutableStateOf<TurnScope?>(null) }
    var editCapability by remember(navigationStore) { mutableStateOf<TurnScope?>(null) }
    var replacementRead by remember(navigationStore) { mutableStateOf<AnswerReplacementMenuLease?>(null) }
    var replacementOffer by remember(navigationStore) { mutableStateOf<AnsweredReplacementOffer?>(null) }
    var currentChatConsent by remember(navigationStore) { mutableStateOf<CurrentChatConsentRequest?>(null) }
    var replacementActive by remember(navigationStore) { mutableStateOf<Pair<TurnTicket, AnswerReplacementCall>?>(null) }
    var replacementStop by remember(navigationStore) { mutableStateOf<AnswerReplacementCall?>(null) }
    DisposableEffect(navigationStore, sessionId, sessionEpoch) {
        val route = turnScope()
        onDispose {
            retryActive?.takeIf { it.first.scope == route }?.second?.retire()
            replacementActive?.takeIf { it.first.scope == route }?.second?.retire()
            if (replacementRead?.route == route) replacementRead = null
            if (replacementOffer?.lease?.route == route) replacementOffer = null
            if (currentChatConsent?.offer?.lease?.route == route) currentChatConsent = null
            if (replacementCapability == route) replacementCapability = null
            if (editCapability == route) editCapability = null
        }
    }
    fun historyRows() = messages.filterNot { it.transient }.map {
        it.copy(feedback = null, traceExpanded = false)
    }

    fun retireReplacementMenu() {
        replacementRead = null
        replacementOffer = null
        currentChatConsent = null
    }
    fun dismissReplacementMenu(menuToken: Any) {
        if (replacementRead?.menuToken === menuToken) replacementRead = null
        if (replacementOffer?.lease?.menuToken === menuToken) replacementOffer = null
    }

    // Only a long-pressed assistant on an advertised session can request
    // eligibility. Refresh the canonical history and ask the real owner/revision
    // endpoint; no local row order is a permission. No paid request here.
    suspend fun requestReplacementMenu(menuToken: Any, localId: Long, ref: String,
                                       stillHere: () -> Boolean, edit: Boolean = false) {
        val route = turnScope()
        if ((if (edit) editCapability else replacementCapability) != route || !stillHere() || !foreground ||
            !drawerCurrent() || !allowHistoryWrite() || busy || preparingSend || streamVisible ||
            awaitingReplySync || sessionLoading || reactionsPending.isNotEmpty() ||
            messages.any { it.transient || it.localSend != null }) return
        val fixed = Api.messageScope(identityId, navigationServer)
        val identity = fixed.renewal?.identity ?: return
        if (!fixed.current() || identity != catalogIdentity) return
        val job = kotlin.coroutines.coroutineContext[Job]!!
        val lease = AnswerReplacementMenuLease(route, localId, ref, menuToken, edit)
        replacementRead = lease
        replacementOffer = null
        currentChatConsent = null
        retryOffer = null
        val read = history.beginRead()
        val snapshot = historyRows()
        val visibleAtRead = messages.filterNot { it.transient }
        fun selected() = job.isActive && replacementRead === lease && stillHere() && foreground &&
            drawerCurrent() && fixed.current() && turnScope() == route && !busy && !preparingSend &&
            !streamVisible && !awaitingReplySync && !sessionLoading && reactionsPending.isEmpty() &&
            outgoingPreflight.activeTicket == null
        try {
            val detail = Api.getMessageMetadata(route.sessionId, fixed)
            if (!selected() || historyRows() != snapshot) return
            val taskScope = TaskResultScope(fixed.owner, route.sessionId)
            if (!replacementCanonicalSnapshotMatches(detail, snapshot, taskScope)) {
                // An exact-scope but disagreeing read is not authority to
                // replace the visible transcript or retarget its metadata.
                val comparison = reconcileMessageMetadata(visibleAtRead, messages, detail.messages, taskScope)
                if (comparison is MetadataReconciliation.Conflict) {
                    metadataRefreshBlocked = true
                    historyConflict = navigation.capture()
                    historyWriteStatus()
                    messages = comparison.rows
                    composerVm.reply.clearCurrent(currentQuoteOrigin())
                }
                // A newly arrived verified task/event alone is not a conflict;
                // leave it to the idle authoritative metadata reconciliation.
                return
            }
            retryOffer = history.reconcile(read, identity, route.sessionId, route.epoch,
                snapshot, detail.historyRevision, detail.retryRef())
            replacementCapability = route.takeIf { (detail.replacementSession == route.sessionId || detail.currentChatSession == route.sessionId) &&
                detail.historyRevision != null }
            editCapability = route.takeIf { (detail.editSession == route.sessionId || detail.currentChatSession == route.sessionId) && detail.historyRevision != null }
            if ((if (edit) editCapability else replacementCapability) != route || !history.ready(identity, route.sessionId, route.epoch, snapshot))
                return
            val receipt = Api.answerReplacement.readEligibility(detail, fixed, ::selected, edit = edit) ?: return
            if (!selected() || historyRows() != snapshot || !receipt.eligible ||
                (if (edit) receipt.userRef else receipt.assistantRef) != ref ||
                snapshot.none { it.localId == localId && it.messageRef == ref &&
                    it.role == (if (edit) "user" else "assistant") && !it.isServerEvent } ||
                snapshot.none { it.role == "user" && it.messageRef == receipt.userRef } ||
                snapshot.none { it.role == "assistant" && it.messageRef == receipt.assistantRef }) return
            val grant = history.bindReplacement(read, identity, route.sessionId, route.epoch,
                snapshot, receipt) ?: return
            replacementOffer = AnsweredReplacementOffer(lease, grant, detail, snapshot)
        } catch (e: CancellationException) {
            throw e
        } catch (_: Exception) {
            // A missing capability, stale proof or network failure only hides
            // the optional action. Other long-press actions stay available.
        } finally {
            if (replacementRead === lease) replacementRead = null
        }
    }

    fun openSession(id: String) {
        if (!drawerCurrent()) return
        val mayResolveMutationLock = !busy && !preparingSend
        val priorSameSessionRows = messages.takeIf { id == sessionId && !sessionLoading }
        retireStreamPresentation()
        attachOpen = false
        retireFileMetadataRoute()
        composer.select(id)
        val ticket = navigation.beginRead(id)
        swappedOnce = true   // Subsequent switches use the session transition.
        Prefs.lastSessionId = id
        editingLocalId = null; editingDraft = null; editingOffer = null
        // Correct original generation and preserve confirmed-401 recovery.
        retryOffer = null
        retireReplacementMenu()
        replacementCapability = null
        editCapability = null
        val read = history.beginRead()
        var revision: String? = null
        var legacyWire: JsonArray? = null
        var retryRef: String? = null
        var replacementAdvertised = false
        var editAdvertised = false
        val repository = SessionReadRepository<UiMsg> { request ->
            val d = Api.getSession(request.sessionId, catalogIdentity)
            legacyWire = d.legacyWire
            revision = d.historyRevision
            retryRef = d.retryRef()
            replacementAdvertised = (d.replacementSession == request.sessionId || d.currentChatSession == request.sessionId) && revision != null
            editAdvertised = (d.editSession == request.sessionId || d.currentChatSession == request.sessionId) && revision != null
            SessionReadResult(d.session_id, projectCanonicalHistory(d.messages,
                TaskResultScope(catalogIdentity.owner, request.sessionId)))
        }
        scope.launch {
            when (val outcome = navigation.load(ticket, repository, ::drawerCurrent)) {
                SessionReadOutcome.Applied -> {
                    // A read begun while a PUT is pending cannot settle that operation.
                    if (mayResolveMutationLock && drawerCurrent() &&
                        navigation.current(ticket, ::identityCurrent)) {
                        retryOffer = history.reconcile(read, catalogIdentity, id, ticket.epoch, historyRows(), revision, retryRef, legacyWire)
                        val current = turnScope()
                        replacementCapability = current.takeIf { replacementAdvertised &&
                            history.ready(catalogIdentity, id, ticket.epoch, historyRows()) }
                        editCapability = current.takeIf { editAdvertised &&
                            history.ready(catalogIdentity, id, ticket.epoch, historyRows()) }
                        outgoingPreflight.resolveHistory(current, current, id, verifiedSettled = true)
                    }
                    followUps.recordReopened(id, ticket.epoch, messages.lastOrNull())
                    if (outgoingPreflight.historyLocked(turnScope())) historyWriteStatus()
                    else if (status.startsWith("会话历史未确认")) setStatus("")
                }
                SessionReadOutcome.MismatchedSession -> historyWriteStatus()
                is SessionReadOutcome.Failed -> {
                    if (outcome.error is CanonicalHistoryIntegrityException && priorSameSessionRows != null &&
                        navigation.current(ticket, ::identityCurrent) && drawerCurrent()) {
                        // Keep last known same-session content only. The failed read still
                        // owns historyAwaitingLoad, so no history writes or quote actions.
                        messages = invalidateCanonicalMessageMetadata(priorSameSessionRows)
                        setStatus("会话历史校验未通过；已保留原内容，请重新打开会话。", true)
                        return@launch
                    }
                    if (outcome.error is ApiException && outcome.error.status == 404 &&
                        navigation.current(ticket, ::identityCurrent) && drawerCurrent()) composer.drop(id)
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

    // 流式期间仅近底才跟随，阅读旧消息不被打断。目标为 LazyList 滚动边界而非旧高度，保证落定后延迟挂载的操作行也可见。落定效果的 key 仅使用流式活跃与过程变化摘要，不在组合期逐 token 读取正文；流式滚动由独立节流循环处理。
    LaunchedEffect(messages.size, streamActive, streamTraceStats.size, streamTraceStats.chars, busy) {
        // Do not pull a reader away from older messages after an idle append.
        val preservePosition = readingAboveIdleTail
        readingAboveIdleTail = null
        if (preservePosition != null && preservePosition == messages.lastOrNull()?.localId &&
            !busy && !streamActive) return@LaunchedEffect
        // The canonical read can release busy after the terminal row and
        // streamActive have already changed. Wait for that release and the
        // next layout before resolving the actual tail; don't fight a drag.
        if (streamText != null || busy || listState.isScrollInProgress) return@LaunchedEffect
        withFrameNanos { }
        if (listState.isScrollInProgress) return@LaunchedEffect
        val first = listState.layoutInfo
        val total = first.totalItemsCount
        if (total == 0) return@LaunchedEffect

        if (streamText == null && !busy) {
            // 落定后先将尾项拉入视口；最多 MAX_BOTTOM_CORRECTIONS 次检查底边，未到边界才补滚。用户离开尾项时停止校正，循环不按布局结果续期。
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

    // STREAM_FOLLOW_MS 周期内只在正文长度、过程步数或思考长度变化时考虑滚动。更新变化标记后再检查近底；静默或离开底部不滚。流式状态读取留在协程内。
    LaunchedEffect(streamActive) {
        var lastTextLen = streamText?.length ?: -1
        var lastTraceSize = streamTrace.size
        var lastTraceChars = streamTrace.sumOf { it.text.length }
        while (streamActive && streamText != null) {
            delay(STREAM_FOLLOW_MS)
            val text = streamText ?: break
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

    // 最后一项底边是否位于视口决定回底按钮状态。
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
            composer.ownsActiveEditor(ticket.editorLease) &&
            ticket.scope.renewal?.identity == attachmentIdentity && ticket.scope.current()
    fun beginAttachment(slot: ExternalInputSlot<AttachmentLaunch>, imageHint: Boolean = false, launch: () -> Unit) {
        val ticket = AttachmentLaunch(navigation.capture(), Api.messageScope(identityId, navigationServer),
            imageHint, composer.active.state.editorLease)
        launchAttachmentPicker(slot, ticket, ::attachmentCurrent, launch) { e ->
            setStatus("无法打开附件选择：" + e.message, true)
        }
    }
    // Keep at most one selected payload in IO per mounted identity. Selection
    // returns immediately to the UI; each accepted row belongs to its original
    // conversation even if the user navigates while bytes are being uploaded.
    val attachmentSerial = remember(navigationStore) { Mutex() }
    fun uploadPicked(ticket: AttachmentLaunch, reads: List<AttachmentPick>) {
        // Platform results are one-shot and cannot be accepted after a switch.
        if (!attachmentCurrent(ticket) || reads.isEmpty()) return
        val bucket = composer.active
        val tokens = composer.reserve(bucket, reads.map { it.label to it.image })
        if (tokens == null) {
            setStatus("每次最多 5 个附件；请移除附件或等待其他会话上传完成后重选", true)
            return
        }
        scope.launch {
            try {
                attachmentSerial.withLock {
                    for ((index, picked) in reads.withIndex()) {
                        coroutineContext.ensureActive()
                        val token = tokens[index]
                        // Navigation may change AFTER the initial explicit selection;
                        // the task publishes solely into the still-mounted origin bucket.
                        fun rowCurrent(t: AttachmentLaunch) = t === ticket && bucket.owns(token) &&
                            ticket.scope.renewal?.identity == attachmentIdentity && ticket.scope.current()
                        // IO accesses only the immutable ticket and atomic token.
                        fun ioCurrent() = token.alive() && ticket.scope.current()
                        fun transportCurrent() = ioCurrent() && picked.grantCurrent()
                        try {
                            bucket.beginRead(token)
                            completeAttachmentUpload(ticket, ::rowCurrent,
                                read = {
                                    if (!picked.grantCurrent()) throw SecurityException("attachment grant retired")
                                    picked.read(::ioCurrent)
                                },
                                grantCurrent = picked.grantCurrent,
                                onAccepted = { bucket.complete(token, it) },
                                onFailure = { error ->
                                    bucket.fail(token, when (error) {
                                        is AttachmentTooLargeException -> DraftAttachmentFailure.TOO_LARGE
                                        is SecurityException -> DraftAttachmentFailure.PERMISSION
                                        is java.io.IOException -> DraftAttachmentFailure.UNAVAILABLE
                                        else -> DraftAttachmentFailure.UPLOAD
                                    })
                                },
                                scopeCurrent = { it === ticket.scope && ioCurrent() },
                                transport = { payload, originalScope ->
                                    Api.upload(payload.bytes, payload.name, payload.mime, originalScope, ::transportCurrent)
                                },
                                onPrepared = { payload ->
                                    bucket.identify(token, payload.name, payload.mime.startsWith("image/"))
                                })
                        } catch (_: CancellationException) {
                            // A retired selection is not an upload retry. A canceled
                            // host coroutine must still propagate its cancellation.
                            coroutineContext.ensureActive()
                        } finally {
                            // A revoked lease can silently fail closed in the transport.
                            // Mark only this still-visible origin row, never a new draft.
                            if (bucket.owns(token)) bucket.fail(token)
                        }
                    }
                }
            } finally {
                tokens.forEach { if (bucket.owns(it)) bucket.fail(it) }
            }
        }
    }
    val picker = key(navigationStore) {
        rememberLauncherForActivityResult(ActivityResultContracts.GetMultipleContents()) { uris ->
            val ticket = pickerSlot.consume()
            if (ticket != null && attachmentCurrent(ticket) && uris.isNotEmpty()) {
                val selected = uris.distinct()
                if (selected.size > MAX_DRAFT_ATTACHMENTS) {
                    setStatus("一次草稿最多添加 5 个附件，请重新选择", true)
                } else uploadPicked(ticket, selected.map { uri ->
                    // Only an exact content URI granted by the explicit system
                    // selection can be read; no filesystem fallback or grant expansion.
                    val hasGrant = {
                        uri.scheme == "content" && runCatching {
                            ctx.checkUriPermission(uri, android.os.Process.myPid(), android.os.Process.myUid(),
                                Intent.FLAG_GRANT_READ_URI_PERMISSION) == android.content.pm.PackageManager.PERMISSION_GRANTED
                        }.getOrDefault(false)
                    }
                    AttachmentPick(if (ticket.imageHint) "图片" else "附件", ticket.imageHint, hasGrant) { current ->
                        if (!current()) throw CancellationException("attachment selection retired")
                        var name = "file.bin"
                        var declaredSize: Long? = null
                        ctx.contentResolver.query(uri,
                            arrayOf(android.provider.OpenableColumns.DISPLAY_NAME, android.provider.OpenableColumns.SIZE),
                            null, null, null)?.use { c ->
                            if (c.moveToFirst()) {
                                if (!c.isNull(0)) name = c.getString(0)?.take(180)?.ifBlank { "file.bin" } ?: name
                                if (!c.isNull(1)) declaredSize = c.getLong(1).takeIf { it >= 0 }
                            }
                        }
                        if (declaredSize?.let { it > MAX_ATTACHMENT_BYTES } == true)
                            throw AttachmentTooLargeException()
                        if (!current()) throw CancellationException("attachment selection retired")
                        val mime = ctx.contentResolver.getType(uri) ?: "application/octet-stream"
                        if (!current()) throw CancellationException("attachment selection retired")
                        if (!hasGrant()) throw SecurityException("attachment grant retired")
                        val bytes = ctx.contentResolver.openInputStream(uri)?.use { readBoundedAttachment(it) { current() && hasGrant() } }
                            ?: throw java.io.IOException("读取附件失败")
                        if (!hasGrant()) throw SecurityException("attachment grant retired")
                        AttachmentPayload(bytes, name, mime)
                    }
                })
            }
        }
    }
    val camera = key(navigationStore) {
        rememberLauncherForActivityResult(ActivityResultContracts.TakePicturePreview()) { bmp ->
            val ticket = cameraSlot.consume()
            if (bmp != null && ticket != null) uploadPicked(ticket, listOf(
                AttachmentPick("相机照片", true, grantCurrent = { true }) { current ->
                    val out = BoundedAttachmentBuffer(current = current)
                    if (!bmp.compress(android.graphics.Bitmap.CompressFormat.JPEG, 90, out))
                        throw java.io.IOException("读取照片失败")
                    AttachmentPayload(out.toByteArray(), "camera.jpg", "image/jpeg")
                }
            ))
        }
    }

    // ---------- 持久化与出站（app.js replaceMessages / outbound 的原生对位） ----------
    /** 手动修改须收到确认。流结束时只进入后续 GET 对账。 */
    suspend fun persist(list: List<UiMsg>, messageScope: MessageScope): Boolean {
        if (!messageScope.current() || !allowHistoryWrite()) return false
        if (sessionId.isEmpty()) return false
        // Stream settlement passes the displayed rows themselves. No replacement
        // is pending there: proceed directly to the caller's canonical GET.
        if (list === messages) return true
        val ticket = navigation.capture()
        val identity = messageScope.renewal?.identity ?: return false
        retryOffer = null
        retireReplacementMenu()
        replacementCapability = null
        val permit = history.consume(identity, ticket.sessionId, ticket.epoch, historyRows()) ?: return false
        val writeScope = MessageScope(messageScope.owner, messageScope.server, messageScope.renewal, permit)
        return try {
            // 历史全量替换必须保留每条消息的 trace，避免抹掉服务端已落地过程。
            Api.replaceMessages(ticket.sessionId, list.filter { !it.transient }
                .map { StoredMessage(it.role, it.content, it.messageId, it.model,
                    trace = traceToJson(it.trace), message_ref = it.messageRef) }, writeScope)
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
                    attachOpen = false
                    retireStreamPresentation()
                    retireFileMetadataRoute()
                    sessionEpoch++   // In-flight reads and writes are invalid after deletion.
                    composer.drop(sessionId)
                    composer.freshLocal()
                    sessionId = ""
                    Prefs.lastSessionId = ""
                    messages = emptyList()
                    sessionLoading = false
                    editingLocalId = null; editingDraft = null; editingOffer = null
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

    // Idle appends require an exact prefix. Settled turns retain their own proofs.
    // A concurrent edit/other device append must not attach a different message's ref.
    suspend fun refreshMessageMetadata(canonicalReplyScope: MessageScope? = null,
                                       scopedRead: MessageScope? = null,
                                       publishCurrent: () -> Boolean = { true },
                                       expectedReplyRef: String? = null,
                                       expectedReplyUserRef: String? = null,
                                       acceptedTurn: AcceptedTurnProof? = null): Boolean {
        if (!hostCurrent() || !publishCurrent()) return false
        val sid = sessionId
        val epoch = sessionEpoch
        val idleRead = canonicalReplyScope == null && scopedRead == null && acceptedTurn == null
        val requestScope = canonicalReplyScope ?: scopedRead ?: Api.messageScope(identityId, Prefs.baseUrl)
        val snapshot = messages.filter { !it.transient }
        if (sid.isBlank() || (canonicalReplyScope == null && metadataRefreshBlocked)) return false
        retryOffer = null
        retireReplacementMenu()
        replacementCapability = null
        editCapability = null
        val read = history.beginRead()
        val detail = try {
            Api.getMessageMetadata(sid, requestScope)
        } catch (e: CancellationException) {
            throw e
        } catch (_: Exception) {
            return false
        }
        if (!hostCurrent() || !requestScope.current() || sid != sessionId || epoch != sessionEpoch ||
            detail.session_id != sid) return false
        if (!publishCurrent()) return false
        if (idleRead && !history.isCurrentRead(read)) return false
        val readIdentity = requestScope.renewal?.identity ?: return false
        val taskResultScope = TaskResultScope(requestScope.owner, sid)
        val prefix = history.legacyPrefix(read, readIdentity, sid, epoch, historyRows())
        fun bindHistory() {
            // Matching refs alone is insufficient for replacement. Also compare
            // model, attachments, trace and all other persisted row fields.
            val rows = historyRows()
            val revision = detail.historyRevision?.takeIf {
                val canonical = try { projectCanonicalHistory(detail.messages, taskResultScope) }
                    catch (_: CanonicalHistoryIntegrityException) { return@takeIf false }
                rows.size == canonical.size && rows.indices.all { i ->
                    rows[i].copy(localId = canonical[i].localId, localSend = null) == canonical[i]
                }
            }
            retryOffer = history.reconcile(read, readIdentity, sid, epoch, rows, revision, detail.retryRef(),
                detail.legacyWire?.takeIf { !idleRead || it.extendsPrefix(prefix, snapshot.size) })
            replacementCapability = turnScope().takeIf { (detail.replacementSession == sid || detail.currentChatSession == sid) &&
                revision != null && history.ready(readIdentity, sid, epoch, rows) }
            editCapability = turnScope().takeIf { (detail.editSession == sid || detail.currentChatSession == sid) &&
                revision != null && history.ready(readIdentity, sid, epoch, rows) }
        }
        // A quoted turn is already persisted by the server, including attachment text.
        // Take canonical history directly rather than replacing it with the local approximation.
        if (canonicalReplyScope != null) {
            val rows = reconcileCanonicalReplyHistory(snapshot, messages, detail.messages, taskResultScope,
                expectedReplyRef, expectedReplyUserRef) ?: return false
            messages = rows
            bindHistory()
            awaitingReplySync = false
            metadataRefreshBlocked = false
            currentReply()?.let { selected ->
                if (rows.count { !it.transient && it.messageRef == selected.target.message_ref } != 1)
                    composerVm.reply.clear(selected)
            }
            return true
        }
        if (acceptedTurn != null) {
            val rows = reconcileCanonicalAcceptedTurn(snapshot, messages, detail.messages, taskResultScope,
                acceptedTurn)
            if (rows == null) {
                // A changed snapshot is stale, not authority to overwrite the
                // current screen. An unchanged but contradictory read locks writes.
                if (messages.filter { !it.transient } == snapshot) {
                    metadataRefreshBlocked = true
                    historyWriteStatus()
                    messages = invalidateCanonicalMessageMetadata(messages)
                    composerVm.reply.clearCurrent(currentQuoteOrigin())
                }
                return false
            }
            messages = rows
            bindHistory()
            metadataRefreshBlocked = false
            currentReply()?.let { selected ->
                if (rows.count { !it.transient && it.messageRef == selected.target.message_ref } != 1)
                    composerVm.reply.clear(selected)
            }
            return true
        }
        when (val projection = if (idleRead) reconcileIdleHistory(snapshot, messages, detail, taskResultScope, prefix)
            else reconcileMessageMetadata(snapshot, messages, detail.messages, taskResultScope)) {
            MetadataReconciliation.Stale -> return false
            is MetadataReconciliation.Conflict -> {
                // Proven disagreement: block both positional metadata and legacy
                // whole-history PUT until an authoritative reopen.
                metadataRefreshBlocked = true
                historyWriteStatus()
                if (idleRead) historyConflict = navigation.capture()
                messages = projection.rows
                composerVm.reply.clearCurrent(currentQuoteOrigin())
                return false
            }
            is MetadataReconciliation.Matched -> {
                if (idleRead && projection.rows.size > messages.size && listState.canScrollForward)
                    readingAboveIdleTail = projection.rows.last().localId
                if (messages != projection.rows) messages = projection.rows
                bindHistory()
            }
        }
        currentReply()?.let { selected ->
            if (messages.none { it.messageRef == selected.target.message_ref }) composerVm.reply.clear(selected)
        }
        return true
    }

    // Background task results are appended by the server, independently of chat streams.
    // Read the current session only while idle and visible. A send or edit taking its
    // reservation during this GET invalidates the poll without touching history or draft.
    LaunchedEffect(identityId, navigationServer, sessionId, sessionEpoch, foreground) {
        if (!foreground || sessionId.isBlank()) return@LaunchedEffect
        val pollTicket = navigation.capture()
        fun pollCurrent() = foreground && hostCurrent() &&
            navigation.current(pollTicket, ::identityCurrent) && !sessionLoading &&
            outgoingPreflight.activeTicket == null && !busy && !preparingSend && !streamVisible &&
            !awaitingReplySync && !historyWritesBlocked() && reactionsPending.isEmpty() &&
            editingLocalId == null && settingsPage == null && replacementRead == null && replacementOffer == null &&
            currentChatConsent == null
        while (true) {
            delay(8_000)
            if (!hostCurrent() || !navigation.current(pollTicket, ::identityCurrent)) break
            if (pollCurrent()) refreshMessageMetadata(publishCurrent = ::pollCurrent)
        }
    }

    /* 会话/模型选择与 Prefs 读取留在屏幕；切片、估算和投影只由 ContextWindow.kt 决定。 */
    fun clientCtx(persona: String = Prefs.persona(sessionId)): ClientCtx {
        return clientContext(messages, contextDropBySession[sessionId] ?: 0, persona)
    }

    fun outboundMsgs(providerId: String): List<ChatMessageDto> {
        return outboundContext(messages, contextDropBySession[sessionId] ?: 0,
            Prefs.persona(sessionId), Prefs.contextBudgetK(providerId), modelCapK())
    }

    fun contextRingInfo(ctx: ClientCtx, inputTokens: Int): ContextRingInfo {
        ringTick   // 预算写在 SharedPreferences 里，快照看不见：每次落笔手动敲一拍
        val cm = currentProvider()
        val pid = cm?.id ?: Prefs.defaultProviderId
        val last = lastUsageByKey["$sessionId:$pid"]
        val lastClient = lastClientKByKey["$sessionId:$pid"] ?: 0
        val capK = modelCapK()
        val budgetK = if (cm != null) Prefs.contextBudgetK(pid) else 0
        return projectContextRing(ctx, inputTokens, cm, pid, budgetK, capK, last,
            lastClient, contextDropBySession[sessionId] ?: 0)
    }

    /* 轻量整理：按当前模型的预算算出要吐掉几条最早的历史，条数累加进本会话的 drop。
     * 只改这张表，绝不删 messages——历史原文是用户资产；outboundMsgs/clientCtx 都读
     * 同一张表，所以省下来的每一 K 都是真不发出去的。 */
    fun applyContextTidy() {
        val cm = currentProvider() ?: return
        val ctx = clientCtx()
        val dropped = planContextTidy(ctx, Prefs.contextBudgetK(cm.id))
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
                              requestCurrent: () -> Boolean = { true },
                              onPublishedForSend: ((SessionReadTicket) -> Unit)? = null): Boolean {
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
            if (created.session_id.isBlank() || !composer.canAdoptLocal(created.session_id) ||
                sessions.any { it.session_id == created.session_id }) {
                setStatus("会话创建结果未确认，请刷新会话列表", true)
                return false
            }
            if (onCreatedForSend != null && !onCreatedForSend(created.session_id)) return false
            val summary = SessionSummary(created.session_id, created.title, created.created_at, created.model)
            if (!sessionCatalog.recordCreated(creation, sessions, summary, Prefs.requestIdentity()) { it.session_id }) return false
            retireStreamPresentation()
            retireFileMetadataRoute()
            composer.adoptLocal(created.session_id)
            sessionId = created.session_id
            Prefs.lastSessionId = created.session_id
            messages = emptyList()
            val createdTicket = navigation.capture()
            // A reservation alone does not prove adoption. Only this published
            // navigation, after the catalogue accepted it, can carry draft recovery.
            onPublishedForSend?.invoke(createdTicket)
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
    /* ---------------- runStream ----------------
     * 增量只更新当前气泡；completed/cancelled 按终态落地，cannot_resume/断线续播失败读会话历史，模型错误显示本地占位。绝不重新 POST 整轮；停止先取消精确服务端 run，本地取消仅兜底。 */
    /* 接力触发槽：Kotlin 局部函数不能前向引用，streamInto 够不到后面才定义的
     * maybeRelay/sendNow——先声明空槽，sendNow/maybeRelay 全部就位后再接线。 */
    var afterStreamEnd: (String, Int, Boolean, Boolean, TurnTicket) -> Unit = { _, _, _, _, _ -> }
    // An idle but unpaused backlog still owns FIFO order. The normal handoff
    // callback (wired below) retains the original history/identity checks.
    var resumePendingAfterUserSend: () -> Unit = {}
    fun streamInto(replyRef: String? = null, replyScope: MessageScope? = null,
                   preparation: TurnTicket? = null, onAccepted: (() -> Unit)? = null,
                   onUndispatched: (() -> Unit)? = null,
                   onTransportMarked: (() -> Unit)? = null,
                   queuedDispatch: RelayDispatch<QueuedMsg, QueueOrigin>? = null,
                   requestIdentity: RenewalIdentity = Prefs.requestIdentity(),
                   runScope: MessageScope = replyScope ?: Api.messageScope(identityId, navigationServer),
                   canonicalTextAppend: Boolean = false,
                   taskFollowup: TaskFollowupRoute? = null,
                   localUserRowId: Long? = null): Boolean {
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
            // 流式回调以发起时请求与会话身份为界，旧会话帧不能追加或持久化到新会话。切换视图不硬取消后台流，服务端正常保存原会话，返回时读取历史。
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
                // Once the marker is set, recovery must fail closed even if
                // the owning coroutine exits before streamInto returns.
                onTransportMarked?.invoke()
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
            var sawServerFrame = false
            var transientFailureRowId: Long? = null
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
            var supplementStartObserved = false
            var replyStartObserved = false
            var replyUserReceipt: String? = null
            val acceptedReceipt = AcceptedTurnReceiptTracker()
            var terminalOutcome = TurnOutcome.NOT_STARTED
            val explicitSupplement = taskFollowup?.association == TaskFollowupAssociation.EXPLICIT
            val awaitingSupplementReceipt = if (explicitSupplement)
                TaskFollowupNotice("正在提交补充…") else null
            // 错帧只扫一次屏：孤儿流的临时气泡不必每帧都清一遍
            var staleSwept = false
            // 发布 ticker 在 try 内启动；finally 先取消后清理流槽。
            var publishJob: Job? = null
            // 模型、附件和载荷构造也位于 try，异常必须进入 catch/finally 清理 busy 与流槽。
            try {
                streamUi.begin()
                setStatus("生成中…")
                val pid = currentProvider()?.id
                val supplementLatch = taskFollowup?.takeIf {
                    it.association == TaskFollowupAssociation.EXPLICIT &&
                        it.target.matches(requestIdentity, sidAtSend, pid.orEmpty())
                }?.let(::TaskFollowupStartLatch)
                if (awaitingSupplementReceipt != null && mine())
                    taskFollowupNotice = awaitingSupplementReceipt
                // 用量与校准锚点只写回发起时模型和会话。
                val usageKey = "$sidAtSend:${pid.orEmpty()}"
                val clientKAtSend = clientCtx().let { it.personaTokens + it.historyTokens }
                val atts = messages.lastOrNull { it.role == "user" }?.attachments
                    ?.map { it.id } ?: emptyList()
                // 档位这一格走发送路径上那同一个闸（pid 与它读的是同一条 currentProvider()
                // 记录，两次读数中间没有挂起点，不会分叉）。空串在这里转成 null——
                // Api.chatPayload 的 obj() 跳过 null 键，于是"不发"是整格省略而不是发个空值。
                val freshUser = localUserRowId?.let { rowId ->
                    messages.singleOrNull { it.localId == rowId && it.role == "user" }
                }
                val outbound = appendAttachmentOnlyAcceptedUser(outboundMsgs(pid.orEmpty()), freshUser)
                val payload = Api.chatPayload(pid, pid, outbound, atts, sidAtSend,
                    thinkingLevelForSend(currentProvider()).takeIf { it.isNotEmpty() }, replyTo = replyRef)
                // 增量帧只入累加器，由 ticker 发布快照；每次写入前核验发起时身份、会话与请求。
                publishJob = launch {
                    val snapshots = AppendOnlySnapshot()
                    while (isActive) {
                        delay(STREAM_PUBLISH_MS)
                        if (!mine()) break
                        // Thinking-only streams must publish even when content has not changed.
                        if (traceBuffer.hasUnpublishedChanges) streamUi.publishTrace(traceBuffer)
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
                    requestAttempt = queuedDispatch?.requestAttempt,
                    onRun = {
                        // Publish immediately on IO, without reading Compose or navigation.
                        if (runScope.identityCurrent()) actions.observeRun(control, it)
                    }
                ).collect { ev ->
                    sawServerFrame = true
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
                        is ChatEvent.Start -> {
                            actions.observeRun(control, ev.runId)
                            if (localUserRowId != null && replyRef == null)
                                acceptedReceipt.observe(ev.messageId, ev.userMessageRef)
                            // Start's durable user_message_ref is read-only
                            // delivery evidence for this exact locally accepted row.
                            if (localUserRowId != null && ev.userMessageRef != null) {
                                messages = messages.map { row ->
                                    if (row.localId == localUserRowId && row.role == "user" && row.localSend != null)
                                        row.copy(localSend = row.localSend.observeStart(ev.userMessageRef))
                                    else row
                                }
                            }
                            if (replyRef != null && !replyStartObserved) {
                                replyStartObserved = true
                                replyUserReceipt = ev.userMessageRef
                            }
                            // A real server-generated reference only comes from a
                            // successfully persisted user row on this exact stream.
                            // Dispatch the separately selected task without suspending
                            // collection, stopping the chat, or replaying its POST.
                            if (supplementLatch != null && !supplementStartObserved) {
                                supplementStartObserved = true
                                val supplement = supplementLatch.take(ev.runId, ev.userMessageRef)
                                if (supplement != null && mine()) {
                                    // Auto sends only candidate context. No
                                    // synthetic acknowledgement or claim that
                                    // the task found it relevant.
                                    val notice = if (explicitSupplement)
                                        TaskFollowupNotice("正在补充任务…") else null
                                    if (notice != null) taskFollowupNotice = notice
                                    // Reserve send order before asynchronous acknowledgements can race.
                                    val slot = taskReceipts.size
                                    if (notice != null) taskReceipts.add(null)
                                    scope.launch {
                                        val outcome = taskFollowupRepository.deliver(supplement) {
                                            mine() && Prefs.requestIdentity() == supplement.target.identity
                                        }
                                        if (notice != null && mine() && Prefs.requestIdentity() == supplement.target.identity) {
                                            val status = when (outcome) {
                                                is TaskFollowupOutcome.Confirmed ->
                                                    if (outcome.receipt.status == TaskFollowupStatus.INCLUDED) "included" else "recorded"
                                                TaskFollowupOutcome.Unconfirmed -> "unknown"
                                                else -> null
                                            }
                                            if (status != null) {
                                                val target = supplement.target
                                                taskReceipts[slot] = TaskCenter.Followup(target.taskId, target.sessionId,
                                                    target.providerId, target.attemptId, supplement.messageRef, supplement.requestId, status)
                                            }
                                        }
                                        if (notice != null && mine() && taskFollowupNotice === notice) {
                                            taskFollowupNotice = when (outcome) {
                                                is TaskFollowupOutcome.Confirmed -> TaskFollowupNotice(
                                                    if (outcome.receipt.status == TaskFollowupStatus.INCLUDED)
                                                        "补充已交给任务" else "补充已记录")
                                                TaskFollowupOutcome.NotSent ->
                                                    TaskFollowupNotice("任务状态已变化，补充未送达", true)
                                                TaskFollowupOutcome.Unconfirmed ->
                                                    TaskFollowupNotice("任务补充结果未确认，请查看任务进度", true)
                                                TaskFollowupOutcome.Stale -> null
                                            }
                                        }
                                    }
                                } else if (explicitSupplement && mine()) {
                                    taskFollowupNotice = TaskFollowupNotice("服务端未确认补充所需消息，聊天照常进行", true)
                                }
                            }
                        }
                        is ChatEvent.Content -> acc.append(ev.text)
                        is ChatEvent.Thinking -> {
                            if (traceBuffer.acceptThinkingForPublication(ev)) streamUi.publishTrace(traceBuffer)
                        }
                        is ChatEvent.ToolCall, is ChatEvent.ToolResult, is ChatEvent.Search -> {
                            if (traceBuffer.accept(ev)) streamUi.publishTrace(traceBuffer)
                        }
                        // 审批帧独立确认卡展示，不进入过程面板。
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
                terminalOutcome = outcome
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
                    val failureRow = UiMsg("assistant", row.content,
                        transient = row.transient, trace = settledTrace(),
                        traceExpanded = settledExpanded())
                    transientFailureRowId = failureRow.localId
                    messages = messages + failureRow
                    if (!logoutIf401(e)) setStatus(msg, true)
                }
            } finally {
                // 流结束时先取消发布 ticker，再释放控制及流槽，防止延迟发布覆盖终态。
                publishJob?.cancel()
                actions.end(control)
                streamUi.finish()
                if (!supplementStartObserved && awaitingSupplementReceipt != null &&
                    taskFollowupNotice === awaitingSupplementReceipt && mine())
                    taskFollowupNotice = TaskFollowupNotice("任务补充未获得消息确认，请查看当前会话", true)
            }
            outgoingPreflight.enterLegacyReconciliation(operation)
            // 取回也是落地：切了会话目标就作废——不能对着 B 去取回「这一轮」的结果。
            // A claim accepted by the UI may still fail before the network
            // interceptor. Restore only that exact claim once, atomically
            // sealing its request against late network entry. Never replay an
            // ambiguous or attempted HTTP exchange; retain its unconfirmed row.
            val retainedBeforeNetwork = needHistory && !sawServerFrame && queuedDispatch != null &&
                sameIdentity() && relayQueueVm.restoreBeforeNetwork(queuedDispatch)
            if (retainedBeforeNetwork && mine()) {
                messages = messages.filterNot { row ->
                    row.localId == localUserRowId || row.localId == transientFailureRowId
                }
                setStatus("这条消息尚未发送，可长按重试。", true)
            }
            if (needHistory && !retainedBeforeNetwork && mine()) {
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
                            suggestionHistoryReady = refreshMessageMetadata(settledScope,
                                expectedReplyRef = replyRef, expectedReplyUserRef = replyUserReceipt)
                            if (!suggestionHistoryReady && mine())
                                setStatus("引用回复未被服务端确认，请重新打开会话；旧服务端可能不支持引用。", true)
                        } else if (localUserRowId != null && (acceptedReceipt.sawUserReceipt || acceptedReceipt.conflicted)) {
                            // Fresh attachments, normal messages and cancelled turns
                            // all use the actual accepted user + same stream's Done.
                            // Display-only stopped suffix/normalized attachment text
                            // never becomes history PUT; a read may include other clients.
                            val proof = acceptedReceipt.proof(localUserRowId, doneId, terminalOutcome,
                                doneFullText.ifEmpty { acc.toString() })
                            if (!acceptedReceipt.conflicted && proof != null) {
                                suggestionHistoryReady = refreshMessageMetadata(scopedRead = settledScope,
                                    acceptedTurn = proof)
                                if (!suggestionHistoryReady && mine() && settledScope.current() && !historyWritesBlocked()) {
                                    delay(120)
                                    if (mine() && settledScope.current() && !historyWritesBlocked())
                                        suggestionHistoryReady = refreshMessageMetadata(scopedRead = settledScope,
                                            acceptedTurn = proof)
                                }
                            }
                            if (mine()) {
                                if (suggestionHistoryReady) NetMinder.noteSuccess()
                                else {
                                    metadataRefreshBlocked = true
                                    setStatus("会话同步未确认，请重新打开会话查看。", true)
                                }
                            }
                        } else if (canonicalTextAppend && doneStatus == "completed" &&
                            !doneId.isNullOrBlank() && !failed && !stopped &&
                            !control.detachRequested && !control.stopClaimed) {
                            // The server already persisted a normally completed stream. First
                            // verify the exact canonical snapshot instead of redundantly PUTting
                            // the full history (a lost write response must not pause a valid relay).
                            suggestionHistoryReady = refreshMessageMetadata(scopedRead = settledScope)
                            // One fresh, read-only retry is safe on the exact same scoped turn.
                            // Never replay a send or write, and never cross a history conflict.
                            if (!suggestionHistoryReady && mine() && settledScope.current() && !historyWritesBlocked()) {
                                delay(120)
                                if (mine() && settledScope.current() && !historyWritesBlocked())
                                    suggestionHistoryReady = refreshMessageMetadata(scopedRead = settledScope)
                            }
                            if (mine()) {
                                if (suggestionHistoryReady) NetMinder.noteSuccess()
                                else {
                                    // No exact canonical history: keep the queued intents but never
                                    // overwrite an ambiguous history or auto-dispatch another turn.
                                    metadataRefreshBlocked = true
                                    setStatus("会话同步未确认，请重新打开会话查看。", true)
                                }
                            }
                        } else if (localUserRowId != null) {
                            // No modern receipt. Older servers already save the
                            // stream; confirm only an exact snapshot, never PUT a
                            // normalized or cancelled local approximation.
                            suggestionHistoryReady = refreshMessageMetadata(scopedRead = settledScope)
                            if (!suggestionHistoryReady && mine()) {
                                metadataRefreshBlocked = true
                                setStatus("会话同步未确认，请重新打开会话查看。", true)
                            }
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
                // otherwise the pending send's terminal handoff would be skipped.
                if (traceBuffer.sawSuspend && sameIdentity())
                    runCatching { refreshTaskCard() }
                if (!historyWritesBlocked()) {
                    if (mine() && !failed && !stopped && !needHistory && !awaitingReplySync) setStatus("")
                }
                // 收尾同一 job 内触发接力。normal 只认「真的好好说完了」：停止/失败/
                // 断线取回/服务端 cancelled、cannot_resume 全算异常——异常时不该在用户
                // 没留神的地方替他接着发消息（maybeRelay 收到 false 会把队列暂停）。
                // GET success is not proof of THIS turn, especially canonical quoted history.
                // A real task result may land before or after this turn's saved answer.
                // Only an ordinary, independently verified done row can prove this turn.
                val latestCanonical = messages.lastOrNull { !it.transient && !it.isServerEvent }
                val thisTurnInHistory = canonicalHistoryMatchesThisTurn(doneId,
                    latestCanonical?.role, latestCanonical?.messageId) &&
                    (replyRef == null || canonicalQuotedAnswerMatchesReceipt(latestCanonical, replyRef, replyUserReceipt))
                normal = suggestionHistoryReady && thisTurnInHistory && !failed && !stopped && !needHistory && !control.detachRequested && !control.stopClaimed && !awaitingReplySync &&
                    doneStatus != "cancelled" && doneStatus != "cannot_resume" && !historyWritesBlocked()
                if (mine() && normal && suggestionHistoryReady) {
                    followUps.recordSettled(sidAtSend, epochAtSend, latestCanonical)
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
                    if (mine() && localUserRowId != null) {
                        messages = messages.map { row ->
                            if (row.localId == localUserRowId && row.localSend != null)
                                row.copy(localSend = row.localSend.unresolved())
                            else row
                        }
                    }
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

    // Regeneration never writes the transcript. Only a new canonical GET
    // publishes an answer. A transport failure leaves the original rows locked.
    fun retryUnanswered(offer: HistoryRevision.Retry, ref: String) {
        if (retryOffer !== offer || !foreground || !drawerCurrent() || !allowHistoryWrite() || awaitingReplySync ||
            busy || preparingSend || streamVisible || reactionsPending.isNotEmpty() ||
            sessionLoading || messages.any { it.transient || it.localSend != null }) return
        val route = turnScope()
        val sid = route.sessionId
        val fixed = Api.messageScope(identityId, navigationServer)
        if (!fixed.current() || fixed.renewal?.identity != catalogIdentity) return
        val ticket = outgoingPreflight.reserve(route, historyReady = true, foreground = true) ?: return
        scope.launch(start = CoroutineStart.UNDISPATCHED) {
            val job = coroutineContext[Job]!!
            fun selected() = job.isActive && drawerCurrent() && turnScope() == route
            var operation: RegenerationCall? = null
            var settled = false
            try {
                val grant = history.consumeRetry(offer, catalogIdentity, sid, route.epoch, historyRows(), ref)
                    ?: return@launch
                retryOffer = null
                retireReplacementMenu()
                replacementCapability = null
                val call = Api.regeneration.prepare(sid, grant, fixed, ::selected)
                operation = call
                if (!outgoingPreflight.lockHistoryAfterMutation(ticket)) return@launch
                retryActive = ticket to call
                relayQueue.pause(queueKeyOf(sid))
                setStatus("正在重试未回答的消息…")
                val terminal = withContext(Dispatchers.IO) {
                    call.readTerminal {
                        withContext(Dispatchers.Main.immediate) {
                            if (selected() && fixed.current()) retryStop = call
                        }
                    }
                }
                if (selected() && fixed.current()) {
                    settled = true
                    setStatus(if (terminal == "cancelled") "已停止生成，正在核对会话。" else "")
                }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                if (selected()) setStatus(when ((e as? ApiException)?.status) {
                    410 -> "重试已过期，请重新打开会话。"
                    409 -> "会话已变化，请重新打开会话。"
                    404 -> "当前服务不支持重试，请重新打开会话。"
                    else -> "重试结果未确认，请重新打开会话。"
                }, true)
            } finally {
                operation?.retire()
                if (retryActive?.first == ticket) { retryActive = null; retryStop = null }
                outgoingPreflight.abandonPreparation(ticket)
                if (settled && selected() && fixed.current()) openSession(sid)
            }
        }
    }

    /** A separate paid v2 operation. Keep the old answer on screen while
     * generating, on cancel/failure or any unknown terminal. Only a confirmed
     * fresh canonical GET can publish a replacement. */
    fun replaceAnswered(offer: AnsweredReplacementOffer, ref: String, stillHere: () -> Boolean,
                        editedContent: String? = null, consent: CurrentChatConsentRequest? = null) {
        val edit = editedContent != null
        val fresh = isCurrentChatVersion(offer.grant.version)
        val accepted = fresh && consent != null && currentChatConsent === consent &&
            consent.offer === offer && consent.ref == ref && consent.editedContent == editedContent
        if (consent != null && !accepted) return
        val selectedOffer = if (edit) editingOffer === offer else replacementOffer === offer || accepted
        if (offer.lease.edit != edit || !selectedOffer || !stillHere() || !foreground || !drawerCurrent() ||
            !allowHistoryWrite() || awaitingReplySync || busy || preparingSend || streamVisible ||
            sessionLoading || reactionsPending.isNotEmpty() || (!edit && editingLocalId != null) ||
            messages.any { it.transient || it.localSend != null } || historyRows() != offer.snapshot ||
            offer.lease.ref != ref || offer.lease.route != turnScope()) return
        val route = turnScope()
        val sid = route.sessionId
        val draftKey = sid to ref
        if (editedContent != null) {
            if (!isSafeEditedText(editedContent) || offer.before.messages.singleOrNull {
                    it.message_ref == ref && it.role == "user"
                }?.content.let { it == null || it == editedContent }) return
            retainedEditDrafts[draftKey] = editedContent
        }
        if (fresh && !accepted) {
            if (currentChatConsent == null)
                currentChatConsent = CurrentChatConsentRequest(offer, ref, stillHere, editedContent)
            return
        }
        val contextPolicy = if (accepted) CURRENT_CHAT_POLICY else null
        if (accepted) currentChatConsent = null
        val fixed = Api.messageScope(identityId, navigationServer)
        val identity = fixed.renewal?.identity ?: return
        if (!fixed.current() || identity != catalogIdentity) return
        val ticket = outgoingPreflight.reserve(route, historyReady = true, foreground = true) ?: return
        scope.launch(start = CoroutineStart.UNDISPATCHED) {
            val job = coroutineContext[Job]!!
            fun routeCurrent() = job.isActive && drawerCurrent() && fixed.current() && turnScope() == route
            fun selected() = routeCurrent() && outgoingPreflight.activeTicket == ticket && stillHere()
            var operation: AnswerReplacementCall? = null
            var confirmed: Pair<Long, SessionDetail>? = null
            var cancelled = false
            try {
                if (!selected()) return@launch
                val grant = (if (edit) history.consumeEdit(offer.grant, identity, sid, route.epoch,
                    historyRows(), ref, contextPolicy) else history.consumeReplacement(offer.grant, identity, sid, route.epoch,
                    historyRows(), ref, contextPolicy)) ?: return@launch
                if (edit) {
                    editingLocalId = null; editingDraft = null; editingOffer = null
                }
                retireReplacementMenu()
                replacementCapability = null
                editCapability = null
                retryOffer = null
                val call = Api.answerReplacement.prepare(sid, grant, fixed, ::selected, editedContent)
                operation = call
                if (call.target.baseRevision != offer.before.historyRevision ||
                    !outgoingPreflight.lockHistoryAfterMutation(ticket)) return@launch
                replacementActive = ticket to call
                relayQueue.pause(queueKeyOf(sid))
                val terminal = withContext(Dispatchers.IO) {
                    call.readTerminal {
                        withContext(Dispatchers.Main.immediate) {
                            if (selected()) replacementStop = call
                        }
                    }
                }
                if (!selected()) return@launch
                // Stop is not available once the transport has a terminal.
                replacementStop = null
                if (terminal === AnswerReplacementIntent.Terminal.Unknown) {
                    historyWriteStatus()
                    return@launch
                }
                val read = history.beginRead()
                val fresh = Api.getMessageMetadata(sid, fixed)
                if (!selected() || historyRows() != offer.snapshot) return@launch
                val rows = confirmedAnswerReplacementRows(offer.before, fresh, call.target, terminal,
                    TaskResultScope(fixed.owner, sid), messages, editedContent, ::selected)
                if (rows == null) {
                    historyWriteStatus()
                    return@launch
                }
                // Unchanged rows retain local keys and presentation; new answer
                // gets its own server identity and a new UI key.
                messages = rows
                confirmed = read to fresh
                cancelled = terminal === AnswerReplacementIntent.Terminal.Cancelled
                if (edit && !cancelled && retainedEditDrafts[draftKey] == editedContent) retainedEditDrafts.remove(draftKey)
                currentReply()?.let { quote ->
                    if (rows.none { it.messageRef == quote.target.message_ref }) composerVm.reply.clear(quote)
                }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                if (routeCurrent()) setStatus(when ((e as? ApiException)?.status) {
                    410 -> "重新生成状态无法确认，请刷新会话。"
                    409 -> "回答上下文已变化，请刷新会话。"
                    404 -> "当前服务不支持安全重新生成。"
                    else -> "重新生成结果未确认，请刷新会话。"
                }, true)
            } finally {
                operation?.retire()
                if (replacementActive?.first == ticket) {
                    replacementActive = null
                    replacementStop = null
                }
                val released = outgoingPreflight.abandonPreparation(ticket)
                confirmed?.let { (read, fresh) ->
                    if (released && routeCurrent() &&
                        outgoingPreflight.resolveHistory(route, turnScope(), sid, verifiedSettled = true)) {
                        metadataRefreshBlocked = false
                        retryOffer = history.reconcile(read, identity, sid, route.epoch,
                            historyRows(), fresh.historyRevision, fresh.retryRef())
                        replacementCapability = route.takeIf { (fresh.replacementSession == sid || fresh.currentChatSession == sid) &&
                            fresh.historyRevision != null &&
                            history.ready(identity, sid, route.epoch, historyRows()) }
                        editCapability = route.takeIf { (fresh.editSession == sid || fresh.currentChatSession == sid) &&
                            fresh.historyRevision != null &&
                            history.ready(identity, sid, route.epoch, historyRows()) }
                        setStatus(if (cancelled && edit) "原消息和编辑草稿已保留。"
                            else if (cancelled) "原回答已保留。" else "")
                    }
                }
            }
        }
    }

    /** Only explicit deletion uses a whole-history write. */
    suspend fun applyHistoryMutation(next: List<UiMsg>, requestIdentity: RenewalIdentity,
                                     runScope: MessageScope, stillHere: () -> Boolean,
                                     publish: () -> Unit): Boolean {
        if (!stillHere() || !drawerCurrent() || requestIdentity != catalogIdentity ||
            runScope.renewal?.identity != requestIdentity || !runScope.current() ||
            !allowHistoryWrite() || sessionId.isBlank() || reactionsPending.isNotEmpty()) return false
        if (next === messages || !history.ready(requestIdentity, sessionId, sessionEpoch, historyRows())) {
            setStatus("当前历史缺少匹配的版本。请重新打开会话；旧版服务不支持安全修改。", true)
            return false
        }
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
        // Local detachment must not claim server cancellation or advance pending delivery.
        if (hostCurrent() && owner.scope.identityCurrent())
            actions.detach(owner)?.cancel()
    }

    /* IME 压制包含清焦点、隐藏窗口输入法及有界重复隐藏，覆盖与键盘显示动画之间的竞态。 */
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
        composerHadFocus[0] = false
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

    /* 空输入不发送；模型清单未加载时先刷新，无可用模型时引导个人模型设置。 */
    fun sendNow(text: String, reply: ReplyTarget? = currentReply()?.target,
                queuedDispatch: RelayDispatch<QueuedMsg, QueueOrigin>? = null,
                voiceSource: VoiceOrigin? = null) {
        val queuedItem = queuedDispatch?.item
        // An explicit supplement belongs to the ordinary composer. Entering
        // reply focus does not consume it, display it, or attach it to a quote.
        val supplementSelectionAtClick = if (queuedItem == null && voiceSource == null && reply == null)
            selectedTaskFollowup else null
        val selectedRouteAtClick = queuedItem?.taskFollowup ?: supplementSelectionAtClick?.target?.let {
            TaskFollowupRoute(it, TaskFollowupAssociation.EXPLICIT)
        }
        val origin = turnScope()
        // A delayed recognition result is not a new user send. Its exact
        // generation/navigation ticket must survive the callback-to-send handoff.
        val originNavigation = voiceSource?.navigation ?: navigation.capture()
        val requestIdentity = voiceSource?.identity ?: Prefs.requestIdentity()
        fun sameRequest() = requestIdentity == Prefs.requestIdentity() && hostCurrent()
        if (voiceSource != null && (queuedDispatch != null || !voiceSource.current(Prefs.requestIdentity()) {
                navigation.current(it, ::identityCurrent)
            })) return
        fun keepVoiceDraft() {
            if (voiceSource == null || !voiceSource.current(Prefs.requestIdentity()) {
                    navigation.current(it, ::identityCurrent)
                }) return
            val retained = retainVoiceTranscript(input.text, text)
            if (retained != input.text) input = TextFieldValue(retained, selection = TextRange(retained.length))
        }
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
        if (queuedDispatch != null && currentReply() != null) {
            retainUnsentQueue()
            return
        }
        if (!sameRequest() || !allowHistoryWrite()) {
            if (voiceSource != null) { keepVoiceDraft(); return }
            if (sameRequest() && queuedItem == null && input.text.isEmpty() && text.isNotBlank())
                input = TextFieldValue(text, selection = TextRange(text.length))
            retainUnsentQueue()
            return
        }
        if (awaitingReplySync) {
            setStatus("引用回复的同步未确认，请重新打开会话后再发送", true)
            keepVoiceDraft()
            retainUnsentQueue()
            return
        }
        if (preparingSend) {
            if (voiceSource != null) {
                keepVoiceDraft()
                setStatus("正在准备发送，请稍等，语音已保留在输入框")
                return
            }
            if (queuedItem == null && input.text.isEmpty() && text.isNotBlank())
                input = TextFieldValue(text, selection = TextRange(text.length))
            setStatus("正在准备发送，请稍等，草稿已保留")
            retainUnsentQueue()
            return
        }
        // A system voice result can arrive after a separate turn started.
        // Unlike an explicit manual send, that stale action must not enqueue or
        // consume the current composer attachments. Keep the transcript editable.
        if (voiceSource != null && (busy || streamVisible)) {
            keepVoiceDraft()
            setStatus("上一轮正在运行，这条语音已保留在输入框")
            return
        }
        val replyLease = if (reply != null) currentReply()?.takeIf { it.target == reply } else null
        val replyScope = replyLease?.let { selection ->
            // Reuse this exact selected ref; a normal token renewal may replace only
            // its credential lease, never its owner, session, or user intent.
            if (selection.scope.current()) selection.scope
            else Api.messageScope(identityId, navigationServer).takeIf {
                it.current() && it.renewal?.identity == selection.origin.identity
            }
        }
        val runScope = replyScope ?: Api.messageScope(identityId, navigationServer)
        if (!sameRequest() || runScope.renewal?.identity != requestIdentity || !runScope.current()) {
            keepVoiceDraft(); retainUnsentQueue(); return
        }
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
            composer.isReplyActive(replySid, reply.message_ref) &&
            messages.count { it.messageRef == reply.message_ref && !it.transient } == 1)
        if (!validReply()) {
            setStatus("引用的消息已变化，请重新选择", true)
            keepVoiceDraft()
            retainUnsentQueue()
            return
        }
        if (queuedItem == null && pending.size > MAX_DRAFT_ATTACHMENTS) {
            keepVoiceDraft()
            setStatus("请将待发送附件减少至 5 个以内", true)
            return
        }
        if (queuedItem == null && composer.hasUnready) {
            keepVoiceDraft()
            setStatus("请等待附件上传完成，或移除上传失败的附件", true)
            return
        }
        val t = text.trim()
        val intent = OutgoingIntent.capture(t, queuedItem?.attachments ?: pending, reply?.message_ref)
        if (voiceSource != null && reply == null && selectedTaskFollowup != null) {
            // Delayed recognizer callbacks cannot consume an explicit selection.
            keepVoiceDraft()
            setStatus("识别文字已保留，请确认后补充任务")
            return
        }
        // Ordinary messages remain ordinary. Until a typed server decision
        // is verified, only an explicitly selected task may receive its text.
        val supplementAtClick = selectedRouteAtClick?.takeIf {
            it.association == TaskFollowupAssociation.EXPLICIT
        }
        val explicitAtClick = supplementAtClick?.association == TaskFollowupAssociation.EXPLICIT
        if (explicitAtClick && (intent.attachments.isNotEmpty() || reply != null ||
                intent.text.isBlank() || supplementAtClick?.target?.matches(requestIdentity,
                    sessionId, currentProvider()?.id.orEmpty()) != true)) {
            setStatus("补充任务需当前任务模型及纯文字，取消补充后可普通发送", true)
            retainUnsentQueue()
            return
        }
        if (intent.text.isEmpty() && intent.attachments.isEmpty()) {
            retainUnsentQueue()
            return
        }
        if (!busy && streamVisible) {
            keepVoiceDraft()
            retainUnsentQueue()
            setStatus("当前回复尚未收尾，草稿已保留，请稍后发送")
            return
        }
        val waitingBehind = queuedItem == null && reply == null && sessionId.isNotBlank() &&
            relayQueue.items(queueKeyOf(sessionId)).isNotEmpty()
        if (waitingBehind && voiceSource != null) {
            keepVoiceDraft()
            setStatus("前面还有待发送消息，语音已保留")
            return
        }
        if (busy || waitingBehind) {
            // Only a new manual submission may queue. A queue claim is never
            // queued again. A fresh (unnamed) draft cannot use the shared
            // legacy draft key while another conversation owns the stream.
            if (queuedItem != null) { retainUnsentQueue(); return }
            val lane = composerSendLane(
                draftReady = true, current = sameRequest() && foreground,
                historyReady = !historyWritesBlocked(), preparing = preparingSend,
                awaitingReplySync = awaitingReplySync, busy = busy, streamVisible = streamVisible,
                quoted = reply != null, namedSession = sessionId.isNotEmpty(),
                sameActiveScope = outgoingPreflight.activeTicket?.scope == origin,
            )
            if (lane != ComposerSendLane.ENQUEUE && lane != ComposerSendLane.ENQUEUE_PAUSED &&
                !(waitingBehind && lane == ComposerSendLane.DIRECT)) {
                setStatus("当前回复尚未收尾，草稿已保留，请稍后发送")
                return
            }
            val key = queueKeyOf(sessionId)
            val k = roundK(Api.estimateTokens(t)).coerceAtLeast(1)
            val queued = QueuedMsg(java.util.UUID.randomUUID().toString(), intent.text, intent.attachments, k,
                supplementAtClick)
            val queuedDraftCapture = composer.capture()
            if (!relayQueue.enqueue(key, queued)) {
                setStatus("等待发送的消息太多，请先处理前面的消息", true)
                return
            }
            // A different conversation's terminal event must not authorize
            // this new intent. Retain it under its own exact session and
            // require the user to continue the paused queue when ready.
            if (lane == ComposerSendLane.ENQUEUE_PAUSED) relayQueue.pause(key)
            if (selectedTaskFollowup === supplementSelectionAtClick) selectedTaskFollowup = null
            // Consume only this accepted local intent. The draft reducer will
            // retire stale editor callbacks through editor-lease ownership.
            composer.accepted(queuedDraftCapture, intent.text, intent.attachments)
            // The newly displayed user bubble is not a persisted server row.
            val scrollTicket = navigation.capture()
            scope.launch {
                withFrameNanos { }
                if (navigation.current(scrollTicket, ::identityCurrent) && hostCurrent() &&
                    (relayQueue.items(key).any { it.id == queued.id } ||
                        messages.any { it.localSend?.queueIntentId == queued.id } ||
                        relayDispatch.active?.item?.id == queued.id)) {
                    val total = listState.layoutInfo.totalItemsCount
                    if (total > 0) listState.scrollToItem(total - 1, MAX_SCROLL_OFFSET)
                }
            }
            // The queued row already acknowledges a normal submission. Keep
            // an explanation only when another conversation prevents auto-relay.
            setStatus(if (lane == ComposerSendLane.ENQUEUE_PAUSED)
                "另一会话仍在生成，结束后可继续发送" else "")
            if (!busy && !relayQueue.isPaused(key)) resumePendingAfterUserSend()
            return
        }
        val sendBucket = composer.active
        val draftCapture = composer.capture()
        val draftAtClick = draftCapture.value
        val historyAtClick = messages
        val modelAtClick = currentProvider()?.id
        val initialReservation = outgoingPreflight.reserve(origin, historyReady = true, foreground = foreground,
            claim = queuedItem?.let { TurnQueueClaim(it.id, origin) })
        if (initialReservation == null) { keepVoiceDraft(); retainUnsentQueue(); return }
        var reservation: TurnTicket? = initialReservation
        val voiceRecovery = voiceSource?.let { VoicePreparationDraft(it, initialReservation, text) }
        scope.launch(start = CoroutineStart.UNDISPATCHED) {
            var accepted = false
            var transportMayHaveStarted = false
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
                    setStatus("当前没有可用模型：可在「设置 → 模型服务」添加个人模型，或联系服务提供方。", true)
                    if (settingsPage == null) setSettingsPage("providers")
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
                    }, onPublishedForSend = { created ->
                        reservation?.let { bound ->
                            voiceRecovery?.bindCreatedSession(bound, created, Prefs.requestIdentity()) {
                                navigation.current(it, ::identityCurrent)
                            }
                        }
                    })) return@launch
                if (!stillPreparing()) return@launch
                if (!validReply()) { setStatus("引用的消息已变化，请重新选择", true); return@launch }
                if (messages != historyAtClick || currentProvider()?.id != provider.id) {
                    setStatus("会话内容或模型已变化，请确认后再发送，草稿已保留", true)
                    return@launch
                }
                // Attachments added later belong to the next draft; removing an
                // already captured attachment before dispatch cancels this intent.
                if (queuedItem == null && (composer.hasUnready || !intent.attachments.all { it in pending })) {
                    setStatus("附件已变化，请确认后再发送，草稿已保留", true)
                    return@launch
                }
                if (queuedItem != null && relayImageBlocked(intent.attachments, provider.supports_vision)) {
                    setStatus("当前模型不支持图片，请更换模型或移除图片后再发送", true)
                    return@launch
                }
                val validSupplement = supplementAtClick?.takeIf {
                    it.target.matches(requestIdentity, sessionId, provider.id)
                }
                if (explicitAtClick &&
                    (validSupplement == null ||
                        (queuedItem == null && selectedTaskFollowup !== supplementSelectionAtClick))) {
                    setStatus("补充目标已变化，草稿已保留", true)
                    return@launch
                }
                val ticket = reservation ?: return@launch
                val acceptedUserRow = UiMsg("user", intent.text, attachments = intent.attachments,
                    replyTo = reply, localSend = LocalSendPresentation(queuedItem?.id,
                        canonicalRefRequired = reply == null))
                accepted = streamInto(intent.replyRef, replyScope, preparation = ticket,
                    // The legacy no-receipt plain-text case retains its exact read
                    // path. Fresh attachment/cancel uses a real server receipt when
                    // available. Explicit edit/regen remains separately staged.
                    canonicalTextAppend = intent.attachments.isEmpty() && intent.text.isNotBlank(),
                    taskFollowup = validSupplement, localUserRowId = acceptedUserRow.localId,
                    requestIdentity = requestIdentity, runScope = runScope, queuedDispatch = queuedDispatch, onAccepted = {
                    if (queuedItem == null) {
                        composer.accepted(draftCapture, intent.text, intent.attachments)
                    }
                    // The local quote is the exact accepted intent, not a claimed
                    // server receipt. Only the canonical history confirms it.
                    messages = messages + acceptedUserRow
                    if (reply != null) {
                        awaitingReplySync = true
                    } else {
                        runCatching { stashIme() }
                    }
                }, onUndispatched = {
                    if (queuedItem == null && sendBucket.current() && sendBucket.state.owns(draftCapture)) {
                        // Recover into the captured composer, never a different
                        // reply or the ordinary draft restored after exiting focus.
                        var originalDraft by sendBucket.state.draft
                        var originalAttachments by sendBucket.state.attachments
                        if (voiceSource == null && originalDraft.text.isEmpty())
                            originalDraft = if (draftAtClick.text.isNotEmpty()) draftAtClick
                                else TextFieldValue(intent.text, selection = TextRange(intent.text.length))
                        val currentIds = originalAttachments.map { it.id }.toSet()
                        originalAttachments = originalAttachments + intent.attachments.filterNot { it.id in currentIds }
                    }
                }, onTransportMarked = {
                    transportMayHaveStarted = true
                    if (selectedTaskFollowup === supplementSelectionAtClick) selectedTaskFollowup = null
                })
            } finally {
                reservation?.let { outgoingPreflight.abandonPreparation(it) }
                val retainedVoice = voiceRecovery?.restoreBeforeTransport(
                    accepted || transportMayHaveStarted, Prefs.requestIdentity(),
                    { navigation.current(it, ::identityCurrent) }, composer.owns(draftCapture), input.text)
                if (retainedVoice != null && retainedVoice != input.text)
                    input = TextFieldValue(retainedVoice, selection = TextRange(retainedVoice.length))
                if (!accepted) {
                    retainUnsentQueue()
                    // Keep the existing strict recovery rule for ordinary text.
                    // Speech has its own exact-origin, one-shot recovery above.
                    if (voiceSource == null) {
                        if (queuedItem == null && sameRequest() && navigation.current(originNavigation, ::identityCurrent) &&
                            composer.current(draftCapture) && input.text.isEmpty() && intent.text.isNotBlank())
                            input = TextFieldValue(intent.text, selection = TextRange(intent.text.length))
                    }
                }
            }
        }
    }

    fun sendComposer(text: String, rendered: ReplyPresentation<ReplyTarget, QuoteOrigin>?, origin: QuoteOrigin) {
        if (origin != currentQuoteOrigin() || !hostCurrent() ||
            !composerVm.reply.matches(rendered, origin) ||
            (rendered != null && !composer.isReplyActive(origin.navigation.sessionId, rendered.target.message_ref))) {
            if (hostCurrent()) setStatus("引用的消息已变化，请重新选择", true)
            return
        }
        sendNow(text, reply = rendered?.target)
    }

    /* 接力（网页 maybeRelay 的原生对位）：正常收尾且还是出发时那个会话才往下发。
     * 异常或会话不符时保留原发送顺序；只有确知未提交的消息可长按重试。 */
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
        // Claim the pending head before the main dispatcher handles another
        // send tap. A delay after releasing the previous turn let newly sent
        // text bypass the queue. The preceding canonical history checks and
        // every admission guard still apply; cancelled UI scopes cannot dispatch.
        scope.launchRelayHandoff {
            if (relayIdentity != Prefs.requestIdentity() || !hostCurrent()) return@launchRelayHandoff
            val fresh = relayQueue.items(key)
            if (epochAtSend == sessionEpoch && sidAtSend == sessionId && !allowHistoryWrite()) {
                relayQueue.pause(key)
                return@launchRelayHandoff
            }
            if (!canRelay(true, epochAtSend == sessionEpoch && sidAtSend == sessionId,
                    foreground, relayQueue.isPaused(key), busy || preparingSend, fresh.isNotEmpty()) ||
                relayDispatch.active != null) return@launchRelayHandoff
            val item = fresh.first()
            if (relayImageBlocked(item.attachments,
                    currentProvider()?.supports_vision == true)) {
                relayQueue.pause(key)
                setStatus("这条消息含图片，当前模型不支持图片。切换支持图片的模型后长按重试。", true)
                return@launchRelayHandoff
            }
            // 从这里到 sendNow 之间不允许任何挂起点：一 suspend，用户就可能在这空档
            // 又发了一轮，sendNow 的「忙时入队」会把这条重新塞回队列——重复发送。
            // sessions.any 是纯内存判断（零 suspend）：补这道判据是为了 sendNow 里的
            // ensureSession() 走「已在清单」支路立即返回 true，不跌进新建会话的挂起路径。
            if (currentProvider() != null && sessionId.isNotEmpty() &&
                sessions.any { it.session_id == sessionId }) {
                val claim = relayQueueVm.claim(item, QueueOrigin(relayIdentity, navigation.capture(), key), head = true)
                    ?: return@launchRelayHandoff
                // Queue payload goes directly to sendNow, never overwrites composer attachments.
                // Keep the exact claim through preparation and acceptance.
                // Only terminal reconciliation finishes it; a positively
                // unopened preflight may restore the original item once.
                sendNow(item.text, reply = null, queuedDispatch = claim)
            } else {
                relayQueue.pause(key)
            }
        }
    }

    resumePendingAfterUserSend = { maybeRelay(sessionId, sessionEpoch, normal = true) }

    // Only the exact finished turn may promote its confirmed interrupt. Unknown
    // history cannot authorize another dispatch; the original bucket is paused.
    afterStreamEnd = { sid, epoch, normal, verifiedTerminal, operation ->
        when (val result = resolveRelayTerminal(sid, epoch, verifiedTerminal, operation,
            relayDispatch, relayQueue,
            identityAndHostCurrent = { origin -> origin.identity == Prefs.requestIdentity() && hostCurrent() },
            navigationCurrent = { origin -> navigation.current(origin.ticket, ::identityCurrent) },
            selectionMatches = { origin -> origin.ticket.sessionId == sessionId && origin.ticket.epoch == sessionEpoch },
            historyWritesBlocked = ::historyWritesBlocked)) {
            RelayTerminalAction.Automatic -> maybeRelay(sid, epoch, normal)
            RelayTerminalAction.NoAction -> Unit
            RelayTerminalAction.HistoryBlocked -> historyWriteStatus()
            RelayTerminalAction.RetainedAfterSwitch -> setStatus("这条消息已保留在原会话，等待重试。", true)
            is RelayTerminalAction.Send -> sendNow(result.claim.item.text, reply = null, queuedDispatch = result.claim)
        }
    }

    /* ---------------- 按住说话（VoiceUi 接线，放在 sendNow 之后：局部函数不能前向引用） ----------------
     * 只在输入框为空、没在生成时接管长按；松手出字直接 sendNow，上滑取消。 */
    val voiceOrigin = remember(navigationStore, sessionId, sessionEpoch) {
        VoiceOrigin(navigation.capture(), catalogIdentity)
    }
    fun voiceCurrent(origin: VoiceOrigin) = origin.current(Prefs.requestIdentity()) {
        navigation.current(it, ::identityCurrent)
    }
    // The platform picker is an explicit user-chosen destination; this is not
    // the whole-session ticket export and needs no server exchange or storage permission.
    val answerDocumentSlot = remember(navigationStore) { ExternalInputSlot<LocalAnswerDocumentLease>() }
    DisposableEffect(answerDocumentSlot) { onDispose { answerDocumentSlot.dispose() } }
    fun answerDocumentCurrent(lease: LocalAnswerDocumentLease): Boolean {
        if (!voiceCurrent(lease.origin) || !hostCurrent() || busy || preparingSend ||
            streamVisible || sessionLoading || awaitingReplySync || historyWritesBlocked()) return false
        val row = messages.singleOrNull {
            lease.payload.matches(it.role, it.transient, it.isServerEvent, it.localSend != null,
                it.messageRef, it.messageId, it.localId, it.content)
        } ?: return false
        return messages.count { it.messageRef == row.messageRef } == 1 &&
            messages.count { it.messageId == row.messageId } == 1
    }
    val answerDocumentPicker = key(navigationStore) {
        rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("text/markdown")) { uri ->
            // Consume the original registration; a late callback cannot be
            // attached to any new account or different answer.
            val lease = answerDocumentSlot.consume()
            if (lease != null && uri != null && answerDocumentCurrent(lease)) {
                scope.launch(start = CoroutineStart.UNDISPATCHED) {
                    try {
                        val saved = withContext(Dispatchers.IO) {
                            if (!answerDocumentCurrent(lease) || uri.scheme != "content" ||
                                ctx.checkUriPermission(uri, android.os.Process.myPid(), android.os.Process.myUid(),
                                    Intent.FLAG_GRANT_WRITE_URI_PERMISSION) != android.content.pm.PackageManager.PERMISSION_GRANTED)
                                return@withContext false
                            val bytes = lease.payload.bytes()
                            if (!answerDocumentCurrent(lease)) return@withContext false
                            val output = ctx.contentResolver.openOutputStream(uri, "w") ?: return@withContext false
                            output.use {
                                if (!answerDocumentCurrent(lease)) return@withContext false
                                it.write(bytes); it.flush()
                            }
                            true
                        }
                        if (answerDocumentCurrent(lease)) {
                            if (saved) setStatus("回答已保存为文稿") else setStatus("未能保存回答，请重新选择位置", true)
                        }
                    } catch (cancel: CancellationException) { throw cancel }
                    catch (_: Exception) {
                        if (answerDocumentCurrent(lease)) setStatus("未能保存回答，请重新选择位置", true)
                    }
                }
            }
        }
    }
    val voice = key(voiceOrigin) { rememberVoiceRecorder() }
    val readAloud = remember(voiceOrigin) { AndroidReadAloud(ctx) }
    var readingLocalId by remember(voiceOrigin) { mutableStateOf<Long?>(null) }
    DisposableEffect(readAloud, lifecycleOwner) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_PAUSE || event == Lifecycle.Event.ON_STOP) readAloud.stop()
        }
        lifecycleOwner?.lifecycle?.addObserver(observer)
        onDispose {
            lifecycleOwner?.lifecycle?.removeObserver(observer)
            readAloud.stop()
        }
    }
    LaunchedEffect(readAloud, foreground, busy, preparingSend, streamVisible, settingsPage, voice.listening) {
        if (!foreground || busy || preparingSend || streamVisible || settingsPage != null || voice.listening)
            readAloud.stop()
    }
    val pressSlot = remember(voiceOrigin) { ExternalInputSlot<VoiceComposerLease<VoiceOrigin, TextFieldValue, AttItem>>() }
    val micSlot = remember(navigationStore) { ExternalInputSlot<VoiceOrigin>() }
    val systemVoiceSlot = remember(navigationStore) { ExternalInputSlot<VoiceComposerLease<VoiceOrigin, TextFieldValue, AttItem>>() }
    DisposableEffect(pressSlot) { onDispose { pressSlot.dispose() } }
    DisposableEffect(micSlot, systemVoiceSlot) { onDispose { micSlot.dispose(); systemVoiceSlot.dispose() } }
    DisposableEffect(voice, lifecycleOwner, pressSlot) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_STOP) {
                // No release is required to end a press or a pending final result.
                pressSlot.consume()
                voice.finish(false)
            }
        }
        lifecycleOwner?.lifecycle?.addObserver(observer)
        onDispose { lifecycleOwner?.lifecycle?.removeObserver(observer) }
    }
    fun takePress() = pressSlot.consume()?.takeIf { voiceCurrent(it.origin) }
    fun captureVoiceComposer() = VoiceComposerLease(voiceOrigin, composer.capture(),
        composer.rows, currentReply()?.lease)
    fun sendRecognized(t: String, lease: VoiceComposerLease<VoiceOrigin, TextFieldValue, AttItem>) {
        if (!voiceCurrent(lease.origin)) return
        // Voice may return after an upload completes, a quote is reselected or
        // text is edited. That newer payload was not approved with the speech.
        if (!lease.unchanged(composer, currentReply()?.lease)) {
            val retained = retainVoiceTranscript(input.text, t)
            if (retained != input.text) input = TextFieldValue(retained, selection = TextRange(retained.length))
            voiceMode = false
            setStatus("草稿已变化，识别文字已保留，请确认后发送")
            return
        }
        sendNow(t, voiceSource = lease.origin)
    }
    var voiceCancel by remember(voiceOrigin) { mutableStateOf(false) }
    // 记录实际开始录音的计数；粘贴观察器比较按下与抬手时计数，语音成功启动则让位。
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
    // 识别服务拒绝录音时仅提示其权限与引擎入口，不自动拉起外部语音界面；用户明确点击后才切换。
    voice.onFinal = { t ->
        val lease = takePress()
        if (lease != null) {
            voiceServicePkg = null; voiceServiceLabel = null; engineDeadStreak = 0; sendRecognized(t, lease)
        }
    }
    voice.onDeferredFinal = { t, error ->
        if (takePress() != null) {
            val retained = retainVoiceTranscript(input.text, t)
            if (retained != input.text) input = TextFieldValue(retained, selection = TextRange(retained.length))
            voiceMode = false // Show the editable draft without forcing the keyboard open.
            voiceServicePkg = null; voiceServiceLabel = null; engineDeadStreak = 0
            setStatus(error?.let { "$it；已保留文字，请确认后发送" } ?: "已保留识别文字，请确认后发送",
                error != null)
        }
    }
    voice.onError = { m -> if (takePress() != null) setStatus(m, true) }
    voice.onMicServiceDenied = denied@{
        if (takePress() == null) return@denied
        val cands = speechServiceCandidates(ctx)
        voiceServicePkg = voice.engine?.packageName ?: speechServicePackage(ctx) ?: cands.firstOrNull()?.pkg
        voiceServiceLabel = cands.firstOrNull { it.pkg == voiceServicePkg }?.label
        setStatus("系统语音服务没能录音（不是本助手拒绝）；再试一次，或先打字聊。")
    }
    // 引擎连接失败时展示候选切换入口，多次连续失败可轮换候选；权限问题与引擎异常分别处理。
    // Keep the selected engine in screen state, not a frozen startup snapshot.
    // Recomposition (including a newly scoped recorder) must not restore an old choice.
    var selectedVoiceEngine by remember(ctx) {
        val p = Prefs.voiceEnginePkg; val c = Prefs.voiceEngineCls
        mutableStateOf(if (p.isNotEmpty() && c.isNotEmpty()) ComponentName(p, c) else null)
    }
    voice.engine = selectedVoiceEngine
    fun applyEngine(info: SpeechServiceInfo?) {
        Prefs.voiceEnginePkg = info?.pkg.orEmpty()
        Prefs.voiceEngineCls = info?.cls.orEmpty()
        selectedVoiceEngine = info?.cls?.takeIf { it.isNotEmpty() }
            ?.let { ComponentName(info.pkg, it) }
        voice.engine = selectedVoiceEngine
        pressSlot.consume()
        voice.destroy()   // 拆掉旧 binder：下次长按重绑新引擎
        voiceServicePkg = null; voiceServiceLabel = null
        engineDeadStreak = 0
    }
    voice.onEngineDead = dead@{ _ ->
        if (takePress() == null) return@dead
        val cands = speechServiceCandidates(ctx)
        val curPkg = voice.engine?.packageName ?: speechServicePackage(ctx)
        voiceServicePkg = curPkg
        voiceServiceLabel = cands.firstOrNull { it.pkg == curPkg }?.label
        engineDeadStreak++
        val manual = Prefs.voiceEngineCls.isNotEmpty()
        if (!manual && cands.size > 1 && engineDeadStreak >= 2) {
            val i = cands.indexOfFirst { it.pkg == curPkg }
            val nxt = cands[((i + 1) + cands.size) % cands.size]
            applyEngine(nxt)
            setStatus("已自动切到「${nxt.label}」，再按住说一句试试")
        } else {
            setStatus("语音暂时不可用，再按住试一次；仍失败可到设置中检查。", true)
        }
    }
    val launchSystemVoice = key(navigationStore) {
        rememberSystemVoiceFallback(
            onText = { t ->
                val lease = systemVoiceSlot.consume()
                if (lease != null && voiceCurrent(lease.origin)) sendRecognized(t, lease)
            },
            onFail = { m ->
                val lease = systemVoiceSlot.consume()
                if (lease != null && voiceCurrent(lease.origin)) setStatus(m, true)
            })
    }
    fun trySystemVoice() {
        if (voiceCurrent(voiceOrigin) && systemVoiceSlot.begin(captureVoiceComposer())) launchSystemVoice()
    }
    // The system animates the edge-to-edge inset. Do not subscribe this entire
    // screen to each animated integer: only visibility transitions reach composition.
    // Older ROMs still get the measured window fallback from VoiceUi.
    val density = LocalDensity.current
    val imeInsets = WindowInsets.ime
    val imeSource = WindowInsets.imeAnimationSource
    val imeTarget = WindowInsets.imeAnimationTarget
    val imeKeyboardUp by remember(imeInsets, density) {
        derivedStateOf(structuralEqualityPolicy()) { imeInsets.getBottom(density) > 0 }
    }
    val frameKeyboardUp = rememberKeyboardVisible()
    val keyboardUp = imeKeyboardUp || frameKeyboardUp
    // This lambda is consumed only by composer measurement and home graphics layers.
    // Normalize against BOTH animation endpoints so opening and closing are reversible.
    // Older resize-only ROMs still use their measured visibility fallback.
    val configuration = LocalConfiguration.current
    val insetView = LocalView.current
    val imeProgressState = remember(insetView, configuration.orientation, configuration.screenWidthDp, density) {
        ImeVisualProgress()
    }
    val imeProgress = {
        imeProgressState.resolve(imeInsets.getBottom(density), imeSource.getBottom(density),
            imeTarget.getBottom(density), with(density) { 160.dp.roundToPx() },
            frameKeyboardUp, animScaleOff)
    }
    // Keep the field mounted and expand BEFORE the IME begins. Once visible,
    // ownership hands off to the real keyboard signal without a second layout switch.
    val typingSurface = keyboardUp || fieldPending
    val hardwareKeyboardConnected =
        (configuration.keyboard == Configuration.KEYBOARD_QWERTY ||
            configuration.keyboard == Configuration.KEYBOARD_12KEY) &&
            configuration.hardKeyboardHidden != Configuration.HARDKEYBOARDHIDDEN_YES
    // Physical keyboard focus may keep the field mounted; it must never masquerade
    // as visible software IME (which would prevent a dismissed keyboard collapsing).
    val hardwareTyping = hardwareKeyboardConnected && hardwareInputLease
    // AnimatedContent can retain a gesture callback captured before the IME opened.
    // The shared current layer is a stable State read at both render and gesture-up,
    // rather than re-evaluating a stale callback's captured Boolean values.
    val currentBlankDismissTarget by rememberUpdatedState(
        blankDismissTarget(attachOpen, keyboardUp || fieldPending || hardwareTyping))
    val voiceArmed = input.text.isEmpty() && !busy && !voice.listening &&
        !voice.finalizing && !preparingSend && !voiceMode && !keyboardUp && !fieldPending && !hardwareTyping
    LaunchedEffect(fieldPending, keyboardUp) {
        if (!fieldPending) return@LaunchedEffect
        // A fresh typing action cancels all delayed hides from the last send/voice turn.
        imeStash.removeCallbacksAndMessages(null)
        if (keyboardUp) fieldPending = false
        else {
            // Wait for the pending composition to mount/expand the TextField.
            withFrameNanos { }
            if (!fieldPending || !hostCurrent() || voiceMode || voice.listening || settingsPage != null) {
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
    // 长按按当前手势和语音模式判断；已接管的手势保持原焦点状态，成功开始录音才递增 voiceTick。
    val voiceHoldMod = Modifier.voiceHold(
        // 键盘显示时长按保留文本选择；语音从专用按钮或键盘收起时的空框长按进入。
        enabled = { voiceCurrent(voiceOrigin) && settingsPage == null && !busy && !voice.listening && !voice.finalizing && !preparingSend &&
            (voiceMode || (input.text.isEmpty() && !keyboardUp)) &&
            (voiceMode || (!fieldPending && !hardwareTyping)) },
        // 短按释放记录 fieldPending，重新挂载文本框并按明确焦点意图显示键盘。
        onTap = { if (voiceCurrent(voiceOrigin) && !voiceMode && settingsPage == null) fieldPending = true },
        onStart = start@{
            if (!voiceCurrent(voiceOrigin) || busy || preparingSend || voice.listening || voice.finalizing || settingsPage != null) return@start
            if (!voice.available) {
                setStatus("这台设备没有语音识别服务，用不了按住说话", true)
            } else if (ctx.checkSelfPermission(android.Manifest.permission.RECORD_AUDIO)
                != android.content.pm.PackageManager.PERMISSION_GRANTED
            ) {
                requestMicPermission()
            } else {
                if (!pressSlot.begin(captureVoiceComposer())) return@start
                readAloud.stop()
                voiceCancel = false
                // 语音门控生效时文本框不挂载；额外隐藏键盘覆盖重组与 IME 动画间隙。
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
    // 切语音时清焦点并隐藏 IME；切回文字不自动弹键盘，等待明确点击输入。
    fun setVoiceMode(on: Boolean) {
        voiceMode = on
        attachOpen = false
        modelMenuOpen = false
        if (on) readAloud.stop()
        if (on) stashIme()
    }

    fun sendFeedback(rendered: UiMsg, rating: Int) {
        val identity = Prefs.requestIdentity()
        val ticket = navigation.capture()
        if (!hostCurrent() || !navigation.current(ticket, ::identityCurrent) || historyWritesBlocked()) return
        val target = captureModelFeedback(messages, rendered, identity, ticket, rating) ?: return
        if (modelFeedbackPending[target.localId] != null || modelFeedbackUnconfirmed[target.localId] == true) return
        val requestScope = Api.messageScope(identityId, navigationServer)
        if (!requestScope.current() || requestScope.renewal?.identity != identity) return
        modelFeedbackPending[target.localId] = target
        scope.launch(start = CoroutineStart.UNDISPATCHED) {
            fun stillHere() = hostCurrent() && requestScope.current() &&
                navigation.current(ticket, ::identityCurrent) &&
                modelFeedbackPending[target.localId] === target &&
                target.current(messages, Prefs.requestIdentity(), navigation.capture())
            try {
                if (!stillHere()) return@launch
                val receipt = Api.scopedModelFeedback(ticket.sessionId, target.messageRef, target.messageId, rating, requestScope)
                if (!stillHere()) return@launch
                val confirmed = applyModelFeedbackReceipt(messages, target, receipt, Prefs.requestIdentity(), navigation.capture())
                if (confirmed != null) messages = confirmed else {
                    modelFeedbackUnconfirmed[target.localId] = true
                    setStatus("反馈回执未确认，暂不重复提交。", true)
                }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                if (stillHere()) {
                    if (e is ApiException && e.status == 404) setStatus("此消息无法安全反馈，或服务端版本暂不支持。", true)
                    else if (e is ApiException && e.status == 409) setStatus("反馈目标身份不唯一或已变化，请刷新会话。", true)
                    else if (!logoutIf401(e)) {
                        modelFeedbackUnconfirmed[target.localId] = true
                        setStatus("反馈结果未确认，暂不重复提交。", true)
                    }
                }
            } finally {
                if (modelFeedbackPending[target.localId] === target) modelFeedbackPending.remove(target.localId)
            }
        }
    }

    // 顶栏标题 = syncTopTitle：在会话清单里查当前 id，查不到就是「新对话」
    val topTitle = sessions.firstOrNull { it.session_id == sessionId }?.title
        ?.ifBlank { "新对话" } ?: "新对话"

    fun closeDrawer() { scope.launch { drawerState.close() } }
    // The avatar opens profile directly; the drawer gear opens settings root.
    // Both share the same guarded host and drawer shortcuts keep their destinations.
    fun openSettingsCenter(page: String = "", fromDrawer: Boolean = false) {
        if (!drawerCurrent() || voice.listening || settingsPage != null || avatarController.editor != null) return
        val me = synchronized(Prefs) {
            if (drawerCurrent()) Prefs.readIdentities().find { it.userId == catalogIdentity.owner } else null
        }
        if (me == null || !drawerCurrent()) return
        stashIme()
        attachOpen = false; closeModelMenu()
        // Leave an already-open drawer in place for gear-origin return. No
        // deferred reopen can target a different account after logout.
        if (!fromDrawer || drawerState.currentValue != DrawerValue.Open ||
            drawerState.targetValue != DrawerValue.Open) closeDrawer()
        setSettingsPage(page)
    }


    /* 任务卡片的可画字段只在"详情/在途"变了才重算：打字只改 draft，不该每次都把
     * 那份 JSON 再解析一遍。visible 为假就整块不挂——一条不在等人的任务不该占位。 */
    val taskUi = taskCard.takeIf { taskCards.current(Prefs.requestIdentity()) }
    val taskView = remember(taskUi?.detailJson, taskUi?.busy) {
        taskUi?.let { TaskCard.view(it.detailJson, it.busy) }
    }
    // 录音只接管输入区域；上方既有空态仍绘制，手势/推荐写入闸单独判断。
    val homeContentReady = messages.isEmpty() && !sessionLoading && !busy && !preparingSend && !streamVisible &&
        !historyWritesBlocked() && taskView?.visible != true && relayQueue.items(queueKeyOf(sessionId)).isEmpty()
    val homeInputEmpty = input.text.isEmpty() && !hasDraftAttachments() && replyDraft == null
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
    val renderHome = homeContentReady && (voice.listening || (!hasDraftAttachments() && replyDraft == null))
    val replyFocusVisible = !voice.listening && !renderHome && streamApproval == null &&
        taskView?.visible != true && renderedReply?.let { selected ->
        composer.isReplyActive(sessionId, selected.target.message_ref) &&
            messages.count { !it.transient && it.messageRef == selected.target.message_ref } == 1
    } == true
    val homeHeadingOnly = !voice.listening && (hardwareTyping || input.text.isNotEmpty())
    val showHome = homeContentReady && homeInputReady && !voice.listening
    val homeDeckInteractive = showHome && !modelMenuOpen && settingsPage == null &&
        selectedHomeRecommendation == null && !attachOpen &&
        drawerState.currentValue == DrawerValue.Closed && drawerState.targetValue == DrawerValue.Closed
    val currentHomeAllowed by rememberUpdatedState(homeDeckInteractive)
    val homeFocusInteractive = homeContentReady && !preparingSend && selectedHomeRecommendation != null &&
        !hasDraftAttachments() && replyDraft == null && !voice.listening &&
        !modelMenuOpen && !attachOpen && settingsPage == null &&
        drawerState.currentValue == DrawerValue.Closed && drawerState.targetValue == DrawerValue.Closed
    val currentHomeFocusAllowed by rememberUpdatedState(homeFocusInteractive)
    LaunchedEffect(homeContentReady, !hasDraftAttachments(), replyDraft, voice.listening) {
        // Never clear the composer's text here: dispatch, attachment, voice and
        // history/navigation transitions invalidate only the preview lease.
        if (!homeContentReady || hasDraftAttachments() || replyDraft != null || voice.listening)
            homeRecommendationFocus = null
    }
    val finalAssistant = followUps.finalAssistant(sessionId, sessionEpoch, messages)
    val finalUser = followUps.finalUser(messages, finalAssistant)
    val showTurnFollowUps = finalAssistant != null && finalUser != null &&
        !sessionLoading && !busy && !streamVisible && !awaitingReplySync && !historyWritesBlocked() &&
        !keyboardUp && !fieldPending && !hardwareTyping && input.text.isEmpty() && !hasDraftAttachments() && replyDraft == null &&
        !voice.listening && taskView?.visible != true && relayQueue.items(queueKeyOf(sessionId)).isEmpty()
    val currentTurnAllowed by rememberUpdatedState(showTurnFollowUps)
    val rotation = remember(identityId, homeServer, sessionId, sessionEpoch) { LocalTurnRotation() }
    val localTurnPrompts = remember(rotation, finalAssistant?.localId, finalUser?.localId) {
        if (finalAssistant != null && finalUser != null)
            rotation.localTurnFollowUps(finalUser.content, finalAssistant.content, finalAssistant.localId)
        else emptyList()
    }
    // Paid prediction is opt-in, one-shot and non-blocking. Local phrases are immediate.
    val modelSuggestionsOn = Prefs.followUpModelEnabled(identityId, homeServer)
    val turnPredictionKey = followUps.modelKey(sessionId, sessionEpoch, finalAssistant)
    val predictionRequestKey = if (modelSuggestionsOn && foreground && settingsPage == null &&
        !modelMenuOpen && drawerState.currentValue == DrawerValue.Closed) {
        if (showTurnFollowUps) turnPredictionKey else null
    } else null
    val currentPredictionKey by rememberUpdatedState(predictionRequestKey)
    LaunchedEffect(predictionRequestKey, identityId, homeServer) {
        val key = predictionRequestKey ?: return@LaunchedEffect
        val ref = finalAssistant?.messageRef?.takeIf { it.isNotBlank() } ?: return@LaunchedEffect
        val sid = sessionId.takeIf { it.isNotBlank() } ?: return@LaunchedEffect
        val predictionTicket = navigation.capture()
        followUps.requestPrediction<MessageScope>(key, sid, ref, modelSuggestionsOn,
            captureScope = { Api.messageScope(identityId, homeServer) },
            scopeCurrent = { requestScope ->
                // An old host or generation must not borrow fresh credentials, even
                // if the account and server strings still match after relogin.
                drawerCurrent() && navigation.current(predictionTicket, ::identityCurrent) &&
                    predictionTicket.sessionId == sid && requestScope.renewal?.identity == catalogIdentity &&
                    requestScope.current() &&
                    followUps.modelKey(sid, predictionTicket.epoch,
                        followUps.finalAssistant(sid, predictionTicket.epoch, messages)) == key
            },
            request = { session, messageRef, requestScope ->
                Api.followUpSuggestions(session, messageRef,
                    java.util.Calendar.getInstance().get(java.util.Calendar.HOUR_OF_DAY), requestScope)
            },
            currentPredictionKey = { currentPredictionKey },
            modelEnabledNow = { Prefs.followUpModelEnabled(identityId, homeServer) },
        )
    }
    val modelTurnPrompts = followUps.cachedModelPrompts(modelSuggestionsOn, turnPredictionKey)
    fun chooseTurnSuggestion(text: String) {
        if (!currentTurnAllowed || fieldPending || homeEpoch != sessionEpoch ||
            identityId != Prefs.currentEntry()?.userId.orEmpty() || homeServer != Prefs.baseUrl ||
            input.text.isNotEmpty() || busy || streamVisible || sessionLoading || voice.listening ||
            hasDraftAttachments() || currentReply() != null || messages.lastOrNull()?.localId != finalAssistant?.localId) return
        input = TextFieldValue(text, selection = TextRange(text.length))
        if (!voiceMode) fieldPending = true
    }
    fun homeStillCurrent() = currentHomeAllowed && !fieldPending && homeEpoch == sessionEpoch &&
        identityId == Prefs.currentEntry()?.userId.orEmpty() && homeServer == Prefs.baseUrl &&
        messages.isEmpty() && !sessionLoading && !busy && !streamVisible &&
        input.text.isEmpty() && !hasDraftAttachments() && currentReply() == null && !voice.listening &&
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
            readAloud.stop()
            sendComposer(text, rendered, origin)
            return
        }
        // Validate the same reply/navigation lease as ordinary typed sends before
        // touching a draft. Topic body context belongs only to this empty local chat.
        if (origin != currentQuoteOrigin() || !hostCurrent() || !composerVm.reply.matches(rendered, origin) ||
            !currentHomeFocusAllowed || preparingSend || busy || streamVisible || sessionLoading ||
            historyWritesBlocked() || awaitingReplySync || messages.isNotEmpty() ||
            voiceMode || voice.listening || attachOpen || hasDraftAttachments() || currentReply() != null ||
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
        if (expected.canClearDraft(focusScope, input.text) && !hasDraftAttachments() && currentReply() == null)
            input = TextFieldValue("")
        homeRecommendationFocus = null
        stashIme()
    }
    BackHandler(enabled = homeFocusInteractive && !keyboardUp && !fieldPending) {
        homeRecommendationFocus?.let { dismissHomeRecommendation(it) }
    }

    // 键盘显示时长按启用文本工具条，键盘收起或语音模式时由门控决定语音。环与用量估算按实际值缓存而非 map.size；ringTick 覆盖非快照偏好写入。
    val ringProviderId = currentProvider()?.id ?: Prefs.defaultProviderId
    val ringBudget = Prefs.contextBudgetK(ringProviderId)
    val ringPersona = Prefs.persona(sessionId)
    val ringUsage = lastUsageByKey["$sessionId:$ringProviderId"]
    val ringClientK = lastClientKByKey["$sessionId:$ringProviderId"]
    val ringDrop = contextDropBySession[sessionId] ?: 0
    // Typing recomputes the draft estimate only. History tokenization is keyed
    // to the actual mounted history/persona/drop, not to keystrokes or queue edits.
    val ringCtx = remember(identityId, navigationServer, sessionId, sessionEpoch, messages, ringDrop, ringPersona) {
        clientCtx(ringPersona)
    }
    val ringInputTokens = remember(input.text) { Api.estimateTokens(input.text) }
    val ringInfo = remember(ringCtx, ringInputTokens, ringTick, sessionId, sessionEpoch,
        providers, ringProviderId, ringBudget, ringPersona, ringUsage, ringClientK,
        ringDrop) { contextRingInfo(ringCtx, ringInputTokens) }
    LaunchedEffect(foreground, identityId, navigationServer, sessionId, sessionEpoch, settingsPage) {
        val waiting = currentChatConsent
        if (waiting != null && (!foreground || settingsPage != null ||
                waiting.offer.lease.route != turnScope() || !drawerCurrent())) currentChatConsent = null
    }
    currentChatConsent?.takeIf { foreground && settingsPage == null &&
        it.offer.lease.route == turnScope() && drawerCurrent() }?.let { waiting ->
        androidx.compose.material3.AlertDialog(
            onDismissRequest = { if (currentChatConsent === waiting) currentChatConsent = null },
            title = { Text("按当前对话重新生成") },
            text = { Text("仅根据当前对话文字生成新回答，不读取长期记忆和个人偏好，也不调用工具。") },
            confirmButton = { androidx.compose.material3.TextButton(onClick = {
                if (currentChatConsent === waiting) {
                    replaceAnswered(waiting.offer, waiting.ref, waiting.stillHere, waiting.editedContent, waiting)
                    if (currentChatConsent === waiting) currentChatConsent = null
                }
            }) { Text("继续") } },
            dismissButton = { androidx.compose.material3.TextButton(onClick = {
                if (currentChatConsent === waiting) currentChatConsent = null
            }) { Text("取消") } }
        )
    }
    ModalNavigationDrawer(
        drawerState = drawerState,
        // 录音占有手势期间禁止抽屉滑动，结束后恢复；使用当前 Material3 版本参数名。
        gesturesEnabled = !voice.listening && settingsPage == null,
        drawerContent = {
            androidx.compose.runtime.key(catalogIdentity) {
            val archiveTick = drawerTick
            val archiveCurrent = {
                drawerCurrent() && drawerState.currentValue == DrawerValue.Open && drawerTick == archiveTick
            }
            SessionDrawer(
                tick = drawerTick,
                currentId = sessionId,
                currentTitle = topTitle,
                sessions = if (drawerCurrent()) sessions else emptyList(),
                onNewChat = {
                    // 网页 newChat：先清空再 ensureSession —— 新对话立刻建出来
                    scope.launch(start = CoroutineStart.UNDISPATCHED) {
                        if (!drawerCurrent() || sessionCatalog.creationBusy()) return@launch
                        attachOpen = false
                        retireStreamPresentation()
                        retireFileMetadataRoute()
                        composer.freshLocal()
                        sessionId = ""; Prefs.lastSessionId = ""
                        // 新会话先失效在途读取并清旧列表，再执行会话切换转场。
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
                onMemory = { openSettingsCenter("memory") },
                onTasks = { openSettingsCenter("tasks") },
                onSettings = { openSettingsCenter(fromDrawer = true) },
                onModelService = { openSettingsCenter("providers") },
                hostCurrent = ::drawerCurrent,
                onPrepareDelete = ::prepareSessionDelete,
                deleteIntentCurrent = ::pendingSessionDelete,
                onCancelDelete = { sessionCatalog.cancelDelete(it.ticket) },
                onDeleteConfirmed = ::deleteConfirmedSession,
                onRefreshSessions = { refreshSessionsNow() },
                archiveOpened = drawerState.currentValue == DrawerValue.Open,
                archiveCurrent = archiveCurrent,
                onReadArchive = { Api.listSessionArchive(catalogIdentity, archiveCurrent) },
                onWriteArchive = { id, archived -> Api.setSessionArchive(id, archived, catalogIdentity, archiveCurrent) },
                searchIdentity = catalogIdentity,
                onSearchContent = { query ->
                    if (!drawerCurrent()) throw CancellationException("会话已切换")
                    val found = Api.searchSessionContent(query, catalogIdentity)
                    if (!drawerCurrent()) throw CancellationException("会话已切换")
                    found
                },
                onClose = { closeDrawer() },
            )
            }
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
                    avatar = if (drawerCurrent()) avatarController.display else AvatarDisplay(null),
                    onOpenDrawer = { scope.launch { drawerState.open() } },
                    onChooseModel = { modelMenuOpen = true; attachOpen = false; modelMenuGeneration++ },
                    onOpenAccount = { openSettingsCenter(DIRECT_ACCOUNT_DETAILS) },
                )

                // ---------- 会话切换转场 ----------
                // 仅消息区域随 sessionId 改变转场；同会话内容更新不换卡。退场卡只读旧快照且交互受 live 闸门限制，绘制变换由 AnimatedContent 完成。
                AnimatedContent(
                    targetState = swapTarget,
                    contentKey = { it.sid },
                    transitionSpec = {
                        // 首次组合不播（swappedOnce 由真实切换入口打标）；
                        // 系统动画缩放为 0（用户关了动画）时旁路转场，直接换卡。
                        if (animScaleOff || !swappedOnce)
                            EnterTransition.None togetherWith ExitTransition.None
                        else {
                            // Kotlin 中缀 togetherWith 与左值同一行；进入/退出位移分别按卡宽 -12%/+18% 计算为整数。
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
                    val dismissTicket = navigation.capture()
                    // live = sessionId 当前指着的那张卡；旧卡一进入退场就不再 live。
                    val live = card.sid == sessionId
                    // LazyListState 只能挂一枚 LazyColumn：转场那一帧新旧两张共用
                    // listState 会当场炸。live 卡用外层 listState（贴底效果、近底
                    // 判据、悬浮箭头都钉在它上面）；旧卡拿一次性 state——220ms 的
                    // 退场不再关心滚动位置。
                    val areaListState = if (live) listState else rememberLazyListState()
                    val focusReply = renderedReply?.takeIf { live && replyFocusVisible }
                    val focusMessage = focusReply?.let { selected ->
                        card.msgs.singleOrNull { !it.transient && it.messageRef == selected.target.message_ref }
                    }
                    // The foreground thread owns its own observer, including the empty margins.
                    val dismissTarget = currentBlankDismissTarget.takeIf { focusMessage == null }
                    // Display only owner/session-scoped canonical instants. The
                    // passive left-swipe and screen reader action are local view state.
                    val feedbackIds = remember(card.msgs) { uniqueFeedbackMessageIds(card.msgs) }
                    val hasMessageTimes = remember(card.msgs) {
                        card.msgs.any { !it.transient && !it.messageRef.isNullOrBlank() && it.createdAtMillis != null }
                    }
                    val canRevealMessageTimes = live && foreground && hasMessageTimes &&
                        focusMessage == null && editingLocalId == null && !voice.listening &&
                        settingsPage == null && !modelMenuOpen && !attachOpen &&
                        drawerState.currentValue == DrawerValue.Closed && drawerState.targetValue == DrawerValue.Closed
                    var gestureMessageTimes by remember(card.sid, sessionEpoch) { mutableStateOf(false) }
                    var accessibleMessageTimes by remember(card.sid, sessionEpoch) { mutableStateOf(false) }
                    LaunchedEffect(canRevealMessageTimes) {
                        if (!canRevealMessageTimes) {
                            gestureMessageTimes = false
                            accessibleMessageTimes = false
                        }
                    }
                    val showMessageTimes = canRevealMessageTimes && (gestureMessageTimes || accessibleMessageTimes)
                    fun dismissFocusedReply() {
                        val selected = focusReply ?: return
                        if (drawerCurrent() && navigation.current(dismissTicket, ::identityCurrent) &&
                            card.sid == sessionId &&
                            composerVm.reply.matches(selected, currentQuoteOrigin())) {
                            composerVm.reply.clearRendered(selected, currentQuoteOrigin())
                            stashIme()
                        }
                    }
                    fun canDismissFromCard(ticket: SessionReadTicket): Boolean {
                        // Respect the current layer and both the owner and session captured
                        // before the tap. Never dismiss a new route after a delayed up.
                        return drawerCurrent() && navigation.current(ticket, ::identityCurrent) &&
                            card.sid == sessionId && !voice.listening &&
                            !modelMenuOpen && settingsRoute == null && fileMetadataRoute == null &&
                            !contextPanelOpen &&
                            drawerState.currentValue == DrawerValue.Closed &&
                            drawerState.targetValue == DrawerValue.Closed
                    }
                    fun dismissBlankFromCard(ticket: SessionReadTicket, target: BlankTapTarget) {
                        if (!canDismissFromCard(ticket)) return
                        fun dismissLayer(layer: BlankDismissTarget) {
                            when (layer) {
                                BlankDismissTarget.Attachments -> attachOpen = false
                                BlankDismissTarget.Keyboard -> stashIme()
                            }
                        }
                        when (target) {
                            is BlankDismissTarget -> if (target == currentBlankDismissTarget) dismissLayer(target)
                            is ReplyBlankTap -> if (foreground && !preparingSend) {
                                target.dismiss(currentReply()?.lease, currentBlankDismissTarget,
                                    editing = editingLocalId != null || editingDraft != null,
                                    dismissLayer = ::dismissLayer, exitReply = ::dismissFocusedReply)
                            }
                        }
                    }
                    val pendingKey = queueKeyOf(card.sid)
                    val pendingTicket = navigation.capture()
                    val pendingIdentity = Prefs.requestIdentity()
                    fun pendingCurrent() = live && card.sid == sessionId && hostCurrent() &&
                        pendingIdentity == Prefs.requestIdentity() && navigation.current(pendingTicket, ::identityCurrent) &&
                        currentReply() == null && !voice.listening
                    fun pendingRetryCurrent() = pendingCurrent() && foreground && !busy && !preparingSend &&
                        !streamVisible && !awaitingReplySync && !historyWritesBlocked() &&
                        outgoingPreflight.activeTicket == null && relayDispatch.active == null
                    val pendingRows = if (live && renderedReply == null) {
                        val unopened = relayDispatch.active?.takeIf {
                            relayDispatch.current(it) && it.origin.identity == pendingIdentity &&
                                it.origin.key == pendingKey && navigation.current(it.origin.ticket, ::identityCurrent)
                        }?.item ?: relayDispatch.interrupt?.dispatch?.takeIf {
                            it.origin.identity == pendingIdentity && it.origin.key == pendingKey &&
                                navigation.current(it.origin.ticket, ::identityCurrent)
                        }?.item
                        projectPendingChatRows(relayQueue.items(pendingKey), unopened,
                            card.msgs.mapNotNull { it.localSend?.queueIntentId }.toHashSet(),
                            relayQueue.isPaused(pendingKey), pendingRetryCurrent(), QueuedMsg::id)
                    } else emptyList()
                    // 只禁消息区的误触；录音手势锚点在下面独立 composer，不会被拦截。
                    Box(Modifier.fillMaxSize().zIndex(if (live) 1f else 0f)
                        .blockRecordingHistoryTouches(voice.listening)
                        .dismissOnBlankTap(
                            ticket = dismissTicket,
                            target = if (live && !voice.listening) dismissTarget else null,
                            onBlankTap = ::dismissBlankFromCard,
                        )) {
                        // ---------- .messages：padding 14/12/6，条目间 gap 22 ----------
                        LazyColumn(Modifier.fillMaxWidth()
                            .padding(horizontal = 12.dp)
                            .messageTimeReveal(canRevealMessageTimes, card.sid to sessionEpoch) {
                                gestureMessageTimes = it
                            }
                            .then(if (canRevealMessageTimes) Modifier.semantics {
                                customActions = listOf(CustomAccessibilityAction(
                                    if (accessibleMessageTimes) "隐藏消息时间" else "显示消息时间"
                                ) { accessibleMessageTimes = !accessibleMessageTimes; true })
                            } else Modifier)
                            .then(if (focusMessage != null) Modifier.clearAndSetSemantics {} else Modifier),
                            state = areaListState,
                            userScrollEnabled = !voice.listening && focusMessage == null,
                            contentPadding = PaddingValues(top = 14.dp, bottom = 6.dp),
                            verticalArrangement = Arrangement.spacedBy(22.dp)) {
                            if (card.msgs.isEmpty() && (!live || (!busy && !streamVisible))) {
                                if (card.loading) item {
                                    // 加载时清旧消息且不显示空态推荐；同一会话数据完成不触发第二次转场。
                                    Text("正在读取会话…", fontSize = 13.sp, color = text3Color(),
                                        modifier = Modifier.padding(horizontal = 4.dp, vertical = 10.dp))
                                }
                            }
                            itemsIndexed(card.msgs, key = { _, m ->
                                chatMessageRenderKey(m.localId, m.localSend?.queueIntentId)
                            }, contentType = { _, m -> m.role }) { index, m ->
                                val actionEpoch = sessionEpoch
                                val actionServer = navigationServer
                                fun currentRow(): Boolean = live && drawerCurrent() && actionEpoch == sessionEpoch &&
                                    card.sid == sessionId && Prefs.baseUrl == actionServer &&
                                    messages.getOrNull(index)?.localId == m.localId
                                fun editableRow(): Boolean = currentRow() && m.role == "user" &&
                                    !m.transient && !busy && !preparingSend && reactionsPending.isEmpty() &&
                                    !streamVisible && !awaitingReplySync && !historyWritesBlocked()
                                val offer = retryOffer?.takeIf { foreground && editableRow() &&
                                    m.messageRef == it.ref && m.localSend == null && !sessionLoading }
                                fun replacementRow(): Boolean = currentRow() && m.role == "assistant" &&
                                    !m.isServerEvent && !m.transient && !busy && !preparingSend &&
                                    !streamVisible && !awaitingReplySync && !historyWritesBlocked() &&
                                    reactionsPending.isEmpty() && editingLocalId == null && !sessionLoading
                                fun editRow(): Boolean = editableRow() && !m.isServerEvent && m.localSend == null &&
                                    editingLocalId == null && !sessionLoading
                                val editOffer = replacementOffer?.takeIf { foreground && editRow() && it.lease.edit &&
                                    it.lease.route == turnScope() && it.lease.localId == m.localId &&
                                    it.lease.ref == m.messageRef && it.grant.userRef == m.messageRef }
                                val answered = replacementOffer?.takeIf { foreground && replacementRow() && !it.lease.edit &&
                                    it.lease.route == turnScope() && it.lease.localId == m.localId &&
                                    it.lease.ref == m.messageRef && it.grant.assistantRef == m.messageRef }
                                val answerPayload = remember(m.role, m.transient, m.isServerEvent,
                                    m.localSend, m.messageRef, m.messageId, m.localId, m.content) {
                                    AnswerMarkdownPayload.capture(m.role, m.transient, m.isServerEvent,
                                        m.localSend != null, m.messageRef, m.messageId, m.localId, m.content)
                                }
                                MessageRow(
                                    m = m,
                                    active = live && !voice.listening && focusMessage == null,
                                    retryUnanswered = offer != null,
                                    replaceAnswered = answered != null,
                                    currentChatReplacement = answered?.grant?.version?.let(::isCurrentChatVersion) == true,
                                    editAnswered = editOffer != null,
                                    editing = live && m.role == "user" && editingLocalId == m.localId,
                                    streaming = live && (busy || preparingSend || streamVisible || awaitingReplySync || historyWritesBlocked()),
                                    seedDraft = if (live) editingDraft else null,
                                    showMessageTime = showMessageTimes,
                                    copyTip = if (live) copyTip?.takeIf { it.first == index }?.second else null,
                                    thumbnailCache = thumbnailCache,
                                    thumbnailIdentity = catalogIdentity,
                                    thumbnailEligible = live && card.sid == sessionId,
                                    thumbnailCurrent = {
                                        live && drawerCurrent() && actionEpoch == sessionEpoch && card.sid == sessionId &&
                                            messages.any { it.localId == m.localId && it.attachments == m.attachments }
                                    },
                                    onCancelEdit = {
                                        if (currentRow() && editingLocalId == m.localId &&
                                            editingOffer?.lease?.route == turnScope()) {
                                            editingLocalId = null; editingDraft = null; editingOffer = null
                                        }
                                    },
                                    onDraftEdit = { text ->
                                        val editing = editingOffer
                                        if (editing != null && currentRow() && editingLocalId == m.localId &&
                                            editing.lease.route == turnScope()) {
                                            editingDraft = text
                                            if (text != m.content && text.isNotEmpty()) retainedEditDrafts[sessionId to editing.lease.ref] = text
                                            else retainedEditDrafts.remove(sessionId to editing.lease.ref)
                                        }
                                    },
                                    onSaveEdit = { text ->
                                        val editing = editingOffer
                                        if (editing != null && editableRow() && editingLocalId == m.localId &&
                                            editing.lease.route == turnScope()) {
                                            if (!isSafeEditedText(text) || text == m.content)
                                                setStatus("请输入不同且有效的消息内容。", true)
                                            else replaceAnswered(editing, editing.lease.ref, ::currentRow, text)
                                        }
                                    },
                                    onStartEdit = {
                                        if (editOffer != null && replacementOffer === editOffer && editRow()) {
                                            editingOffer = editOffer
                                            editingLocalId = m.localId
                                            editingDraft = retainedEditDrafts[sessionId to editOffer.lease.ref] ?: m.content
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
                                                    if (composerVm.selectReply(ReplyTarget(ref, m.role, m.content.take(180)),
                                                            quoteScope, quoteOrigin)) {
                                                        if (relayQueue.items(queueKeyOf(sessionId)).isNotEmpty())
                                                            relayQueue.pause(queueKeyOf(sessionId))
                                                        setVoiceMode(false)
                                                        fieldPending = true
                                                    }
                                                }
                                            }
                                        }
                                    },
                                    onReaction = { emoji ->
                                        val target = captureMessageReaction(messages, m, emoji)
                                        if (currentRow() && !preparingSend && target != null &&
                                            reactionsPending[target.messageRef] != true) {
                                            val ref = target.messageRef
                                            val ticket = navigation.capture()
                                            val requestIdentity = Prefs.requestIdentity()
                                            val requestScope = Api.messageScope(identityId, actionServer)
                                            if (requestScope.current() && requestScope.renewal?.identity == requestIdentity &&
                                                navigation.current(ticket, ::identityCurrent)) {
                                                reactionsPending[ref] = true
                                                scope.launch(start = CoroutineStart.UNDISPATCHED) {
                                                    fun stillHere() = hostCurrent() && requestScope.current() &&
                                                        requestIdentity == Prefs.requestIdentity() &&
                                                        navigation.current(ticket, ::identityCurrent) && target.current(messages)
                                                    try {
                                                        if (!stillHere()) return@launch
                                                        val result = Api.reactToMessage(ticket.sessionId, ref, target.desired, requestScope)
                                                        if (!stillHere()) return@launch
                                                        val confirmed = applyMessageReactionReceipt(messages, target,
                                                            result.message_ref, result.reaction)
                                                        if (confirmed != null) messages = confirmed
                                                        else setStatus("表情回应未确认，请刷新会话后再试", true)
                                                    } catch (ce: CancellationException) {
                                                        throw ce
                                                    } catch (e: Exception) {
                                                        if (stillHere()) {
                                                            setStatus("表情回应未确认，请刷新会话后再试", true)
                                                            if (e is ApiException && (e.status == 404 || e.status == 409)) {
                                                                messages = invalidateMessageReactionTarget(messages, target)
                                                                currentReply()?.takeIf { it.target.message_ref == ref }
                                                                    ?.let(composerVm.reply::clear)
                                                            }
                                                        }
                                                    } finally {
                                                        reactionsPending.remove(ref)
                                                    }
                                                }
                                            }
                                        }
                                    },
                                    onCopy = { ok ->
                                        if (currentRow()) copyTip = index to (if (ok) "已复制" else "失败")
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
                                                publish = { messages = next })
                                        }
                                    },
                                    onRegen = {
                                        if (offer != null && retryOffer === offer && editableRow() &&
                                            messages.getOrNull(index)?.messageRef == offer.ref)
                                            retryUnanswered(offer, offer.ref)
                                    },
                                    onRequestReplacement = { menuToken ->
                                        val ref = m.messageRef
                                        if (ref != null && replacementRow())
                                            requestReplacementMenu(menuToken, m.localId, ref, ::replacementRow)
                                        else if (ref != null && editRow())
                                            requestReplacementMenu(menuToken, m.localId, ref, ::editRow, edit = true)
                                    },
                                    onDismissReplacement = ::dismissReplacementMenu,
                                    onReplaceAnswer = {
                                        if (answered != null && replacementOffer === answered && replacementRow())
                                            replaceAnswered(answered, answered.lease.ref, ::currentRow)
                                    },
                                    feedbackAvailable = live && feedbackMessageShape(m) &&
                                        m.messageId in feedbackIds && !historyWritesBlocked(),
                                    feedbackEnabled = modelFeedbackPending[m.localId] == null &&
                                        modelFeedbackUnconfirmed[m.localId] != true,
                                    onFeedback = { if (currentRow()) sendFeedback(m, it) },
                                    readAloudAvailable = currentRow() && foreground && !m.isServerEvent &&
                                        m.role == "assistant" && !m.transient && m.content.isNotBlank(),
                                    readingAloud = readingLocalId == m.localId,
                                    onReadAloud = {
                                        fun readCurrent() = currentRow() && foreground && voiceCurrent(voiceOrigin) &&
                                            !busy && !preparingSend && !streamVisible && settingsPage == null &&
                                            !voice.listening && !voice.finalizing && !m.transient && !m.isServerEvent &&
                                            m.role == "assistant" && messages.getOrNull(index)?.content == m.content
                                        if (readCurrent()) {
                                            if (readAloud.active(m.localId)) readAloud.stop()
                                            else if (readAloud.start(m.localId, m.content, ::readCurrent) { error ->
                                                    readingLocalId = null
                                                    if (error != null && readCurrent()) setStatus(error, true)
                                                }) readingLocalId = m.localId
                                        }
                                    },
                                    answerDownloadAvailable = currentRow() && foreground && answerPayload != null &&
                                        answerDocumentCurrent(LocalAnswerDocumentLease(voiceOrigin, answerPayload)),
                                    onDownloadAnswer = {
                                        if (currentRow() && foreground && answerPayload != null) {
                                            val lease = LocalAnswerDocumentLease(voiceOrigin, answerPayload)
                                            if (answerDocumentCurrent(lease) && answerDocumentSlot.begin(lease)) {
                                                try { answerDocumentPicker.launch(AnswerMarkdownPayload.FILE_NAME) }
                                                catch (_: Exception) {
                                                    answerDocumentSlot.cancel(lease)
                                                    if (answerDocumentCurrent(lease)) setStatus("无法打开保存位置", true)
                                                }
                                            }
                                        }
                                    },
                                    onToggleTrace = {
                                        // 人点过就尊重人的选择（落定时的"自动折叠"只没被碰过的面板）
                                        if (currentRow() && !voice.listening) messages = messages.map { x ->
                                            if (x.localId == m.localId)
                                                x.copy(traceExpanded = !x.traceExpanded) else x
                                        }
                                    },
                                    onOpenUrl = { url -> if (!voice.listening) onOpenUrl(url) },
                                )
                                ScheduledCardsForMessage(scheduledCards, card.sid, m.role, m.messageId, m.transient,
                                    enabled = currentRow() && !voice.listening && focusMessage == null &&
                                        !m.isServerEvent && m.messageId in feedbackIds &&
                                        !m.messageRef.isNullOrBlank() && m.createdAtMillis != null) { target ->
                                    if (currentRow() && scheduledCards.current() && target.sessionId == sessionId) {
                                        scheduledTarget = target
                                        openSettingsCenter("automations")
                                    }
                                }
                                // The confirmation message is independently authored by the
                                // durable scheduler, not by model text or optimistic UI state.
                                // Ordinary run notices don't repeat this creation button.
                                val automationScope = TaskResultScope(catalogIdentity.owner, card.sid)
                                val confirmedTarget = remember(automationScope, m) {
                                    automationScope.confirmedAutomationTarget(m)
                                }
                                if (confirmedTarget != null && currentRow() && !voice.listening &&
                                    focusMessage == null && !historyWritesBlocked()) {
                                    FenverButton("查看定时任务", {
                                        val latest = messages.getOrNull(index)
                                        if (currentRow() && !voice.listening && focusMessage == null &&
                                            !historyWritesBlocked() && confirmedTarget.sessionId == sessionId &&
                                            latest != null &&
                                            automationScope.confirmedAutomationTarget(latest) == confirmedTarget) {
                                            scheduledTarget = confirmedTarget
                                            openSettingsCenter("automations")
                                        }
                                    }, FenverButtonKind.Secondary,
                                        modifier = Modifier.padding(top = 6.dp).widthIn(max = 176.dp))
                                }
                            }
                            // 挂载只读 streamVisible 等布尔派生量；正文读取放到气泡内部以局部重组。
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
                            // 任务卡在当前会话消息与流式气泡之后，随 ChatScreen 状态驻留；仅在 live 卡交互。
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
                                        onSubmit = {
                                            scope.launch {
                                                taskCardVm.actions.submit(tc, ::hostCurrent, ::logoutIf401)
                                            }
                                        },
                                    )
                                }
                            }
                            // Pending intents look like user bubbles but never join the
                            // ordinary history, context/model request, or server write list.
                            items(pendingRows, key = { "intent-${it.item.id}" }, contentType = { "user" }) { row ->
                                val item = row.item
                                fun exactPending() = pendingCurrent() && item in relayQueue.items(pendingKey)
                                PendingChatMessage(row, active = pendingCurrent(),
                                    thumbnailCache = thumbnailCache, thumbnailIdentity = catalogIdentity,
                                    thumbnailCurrent = { pendingCurrent() &&
                                        (item in relayQueue.items(pendingKey) ||
                                            relayDispatch.active?.takeIf { relayDispatch.current(it) }?.item == item) },
                                    onEdit = { text ->
                                        if (!exactPending() || (text.isBlank() && item.attachments.isEmpty())) false
                                        else relayQueue.edit(pendingKey, item.id) { it.copy(text = text,
                                            k = roundK(Api.estimateTokens(text)).coerceAtLeast(1)) }
                                    },
                                    onDelete = { if (exactPending()) relayQueue.delete(pendingKey, item.id) },
                                    onRetry = {
                                        // Only positively unsent head may be retried.
                                        // No interrupt, no stop, no leapfrog of earlier intents.
                                        if (pendingRetryCurrent() && relayQueue.isPaused(pendingKey) &&
                                            relayQueue.items(pendingKey).firstOrNull() == item) {
                                            relayQueue.resume(pendingKey)
                                            maybeRelay(card.sid, pendingTicket.epoch, normal = true)
                                        }
                                    })
                            }
                        }
                        // Home is a fixed sibling viewport, not a variable-height lazy item.
                        if (live && renderHome && !card.loading) {
                            HomeImeViewport(
                                typing = typingSurface && !voice.listening,
                                headingOnly = homeHeadingOnly,
                                focusMode = selectedHomeRecommendation != null && !voice.listening,
                                reduceMotion = animScaleOff,
                                imeProgress = imeProgress,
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
                        // Overlay only the arrow's 48dp touch target on the live history;
                        // no full-width rail, no additional composer/list height.
                        val bottomTicket = navigation.capture()
                        androidx.compose.animation.AnimatedVisibility(
                            visible = live && !renderHome && !atBottom && !voice.listening && focusMessage == null &&
                                !modelMenuOpen && !attachOpen && !typingSurface && settingsRoute == null,
                            enter = fadeIn(tween(160)),
                            exit = fadeOut(tween(120)),
                            modifier = Modifier.align(Alignment.BottomEnd).padding(end = 12.dp, bottom = 4.dp)
                                .zIndex(2f),
                        ) {
                            GhostCircleButton(size = 36.dp, fill = MaterialTheme.colorScheme.surfaceVariant, label = "回到底部", onClick = {
                                if (drawerCurrent() && navigation.current(bottomTicket, ::identityCurrent)) {
                                    scope.launch {
                                        if (!drawerCurrent() || !navigation.current(bottomTicket, ::identityCurrent))
                                            return@launch
                                        val t = listState.layoutInfo.totalItemsCount
                                        if (t > 0) listState.scrollToItem(t - 1, MAX_SCROLL_OFFSET)
                                    }
                                }
                            }) {
                                FenverIcon(FenverIcon.ArrowDown, MaterialTheme.colorScheme.onSurface,
                                    Modifier.size(20.dp))
                            }
                        }
                        if (focusMessage != null && focusReply != null) {
                            val tap = ReplyBlankTap(focusReply.lease, currentBlankDismissTarget)
                            Box(Modifier.fillMaxSize().zIndex(3f)
                                .dismissOnBlankTap(dismissTicket, tap, ::dismissBlankFromCard)) {
                                val relatedReplies = remember(card.msgs, focusMessage.messageRef) {
                                    relatedReplyRows(card.msgs, focusMessage)
                                }
                                ReplyFocusOverlay(focusMessage, relatedReplies,
                                    liveText = if (awaitingReplySync && streamVisible) streamText.orEmpty() else null,
                                    pendingConfirmation = awaitingReplySync && !busy,
                                    thumbnailCache = thumbnailCache, thumbnailIdentity = catalogIdentity,
                                    thumbnailCurrent = { row ->
                                        live && drawerCurrent() && navigation.current(dismissTicket, ::identityCurrent) &&
                                            composerVm.reply.matches(focusReply, currentQuoteOrigin()) &&
                                            messages.any { it.localId == row.localId && it.attachments == row.attachments }
                                    },
                                    onDismiss = ::dismissFocusedReply)
                            }
                            BackHandler(enabled = !keyboardUp && !fieldPending && settingsPage == null &&
                                !modelMenuOpen && !attachOpen && drawerState.currentValue == DrawerValue.Closed &&
                                drawerState.targetValue == DrawerValue.Closed) {
                                dismissFocusedReply()
                            }
                        }
                    }
                }

                // ---------- .composer：附件行 / 建议 / 输入卡 / 下挂两张玻璃面板 ----------
                Column(Modifier.fillMaxWidth()
                    // 录音卡顶部有圆角，且识别文字/IME 会改变覆盖范围，不能靠它的高度遮住输入卡。
                    // 只停画整块 composer：保留原测量、布局与按住事件的 Box，结束恢复同一节点。
                    .graphicsLayer { alpha = if (voice.listening) 0f else 1f }
                    .padding(horizontal = 12.dp)
                    .padding(top = 4.dp, bottom = 12.dp)) {
                    if (readingLocalId != null) Row(Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically) {
                        Text("本机朗读", color = MaterialTheme.colorScheme.onSurfaceVariant,
                            fontSize = 12.sp, modifier = Modifier.weight(1f))
                        ToolBtn("停止朗读") { readAloud.stop() }
                    }
                    renderedReply?.takeUnless { replyFocusVisible }?.let { selection ->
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
                    selectedTaskFollowup?.takeIf { renderedReply == null }?.let { selection ->
                        Row(Modifier.fillMaxWidth().padding(horizontal = 4.dp),
                            verticalAlignment = Alignment.CenterVertically) {
                            Text("补充任务 · 下一条文字", color = MaterialTheme.colorScheme.primary,
                                fontSize = 12.sp, modifier = Modifier.weight(1f))
                            GhostCircleButton(onClick = {
                                if (selectedTaskFollowup === selection && currentReply() == null && hostCurrent())
                                    selectedTaskFollowup = null
                            }, size = 26.dp, label = "取消补充任务") {
                                FenverIcon(FenverIcon.Close, MaterialTheme.colorScheme.onSurface,
                                    Modifier.size(14.dp))
                            }
                        }
                    }
                    taskFollowupNotice?.let { notice ->
                        Row(Modifier.fillMaxWidth().padding(horizontal = 4.dp),
                            verticalAlignment = Alignment.CenterVertically) {
                            Text(notice.text, fontSize = 12.sp, maxLines = 2,
                                color = if (notice.error) MaterialTheme.colorScheme.error
                                    else MaterialTheme.colorScheme.onSurfaceVariant,
                                modifier = Modifier.weight(1f))
                            GhostCircleButton(onClick = {
                                if (taskFollowupNotice === notice && hostCurrent()) taskFollowupNotice = null
                            }, size = 26.dp, label = "关闭任务补充状态") {
                                FenverIcon(FenverIcon.Close, MaterialTheme.colorScheme.onSurface,
                                    Modifier.size(14.dp))
                            }
                        }
                    }
                    val bucketAtRender = composer.active
                    val editorLeaseAtRender = bucketAtRender.state.editorLease
                    fun composerRenderCurrent() = bucketAtRender.state.ownsEditor(editorLeaseAtRender) &&
                        composer.isActive(bucketAtRender) &&
                        quoteOriginAtRender == currentQuoteOrigin() && hostCurrent()
                    val rowsAtRender = composer.rows
                    if (rowsAtRender.isNotEmpty())
                        AttRow(rowsAtRender) { row ->
                            if (composerRenderCurrent()) bucketAtRender.remove(row.token)
                        }
                    // Pending messages are rendered only in the conversation stream.
                    if (showTurnFollowUps) {
                        if (modelTurnPrompts == null && finalAssistant != null) {
                            val turnId = finalAssistant.localId
                            SideEffect { rotation.recordShown(turnId, localTurnPrompts) }
                        }
                        FollowUpSuggestions(modelTurnPrompts ?: localTurnPrompts,
                            fromModel = modelTurnPrompts != null, enabled = true,
                            onSuggestion = { text -> chooseTurnSuggestion(text) })
                    }
                    val composerFocusAtRender = homeRecommendationFocus
                    val composerStopTicket = outgoingPreflight.activeTicket
                    val stopRetry = retryStop?.takeIf { retryActive?.second === it &&
                        retryActive?.first == composerStopTicket && composerStopTicket?.scope == turnScope() }
                    val stopReplacement = replacementStop?.takeIf { replacementActive?.second === it &&
                        replacementActive?.first == composerStopTicket && composerStopTicket?.scope == turnScope() }
                    val composerStopOwner = actions.active?.takeIf {
                        composerOwnsStop(composerStopTicket, outgoingPreflight.phase, turnScope()) &&
                            it.sessionId == sessionId && it.epoch == sessionEpoch &&
                            it.scope.identityCurrent()
                    }
                    val draftReady = !composer.hasUnready && pending.size <= MAX_DRAFT_ATTACHMENTS &&
                        (input.text.isNotBlank() || pending.isNotEmpty())
                    val sendLane = composerSendLane(
                        draftReady = draftReady,
                        current = hostCurrent() && foreground, historyReady = !historyWritesBlocked(),
                        preparing = preparingSend, awaitingReplySync = awaitingReplySync,
                        busy = busy, streamVisible = streamVisible, quoted = renderedReply != null,
                        namedSession = sessionId.isNotEmpty(),
                        sameActiveScope = outgoingPreflight.activeTicket?.scope == turnScope(),
                    )
                    val previousEditor = remember(bucketAtRender) { arrayOf(editorLeaseAtRender) }
                    val restoreEditorFocus = previousEditor[0] !== editorLeaseAtRender &&
                        composerHadFocus[0] && (keyboardUp || hardwareTyping)
                    val latestTyping by rememberUpdatedState(keyboardUp || hardwareTyping)
                    LaunchedEffect(bucketAtRender, editorLeaseAtRender) {
                        previousEditor[0] = editorLeaseAtRender
                        if (restoreEditorFocus) {
                            withFrameNanos { }
                            if (composerRenderCurrent() && latestTyping && !voiceMode &&
                                settingsPage == null && foreground) {
                                runCatching { inputFocus.requestFocus() }
                            }
                        }
                    }
                    val conflict = historyConflict
                    if (conflict != null) {
                        fun safeToRefresh() = historyConflict === conflict && metadataRefreshBlocked &&
                            composerRenderCurrent() && drawerCurrent() && foreground &&
                            navigation.current(conflict, ::identityCurrent) && conflict.sessionId.isNotBlank() &&
                            !sessionLoading && historyAwaitingLoad == null && !sessionCatalog.creationBusy() &&
                            !sessionCatalog.deletionBusy() && drawerState.currentValue == DrawerValue.Closed &&
                            drawerState.targetValue == DrawerValue.Closed && settingsPage == null &&
                            fileMetadataRoute == null && !attachOpen && !modelMenuOpen &&
                            !busy && !preparingSend && !streamVisible && !streamActive && !awaitingReplySync &&
                            outgoingPreflight.activeTicket == null && !outgoingPreflight.historyLocked(turnScope()) &&
                            streamApproval == null && taskCard == null && selectedTaskFollowup == null &&
                            currentReply() == null && editingLocalId == null && editingDraft == null &&
                            replacementRead == null && replacementOffer == null && currentChatConsent == null &&
                            retryActive == null && replacementActive == null && reactionsPending.isEmpty() &&
                            modelFeedbackPending.isEmpty() && relayDispatch.active == null &&
                            relayQueue.items(queueKeyOf(sessionId)).isEmpty() &&
                            !voice.listening && !voice.finalizing && !micSlot.occupied && !pressSlot.occupied &&
                            !systemVoiceSlot.occupied && !pickerSlot.occupied && !cameraSlot.occupied &&
                            messages.none { it.transient || (it.localSend != null && it.localSend.phase != LocalSendPhase.CANONICAL) }
                        if (safeToRefresh()) {
                            androidx.compose.material3.TextButton(onClick = {
                                if (refreshingConflict || !safeToRefresh()) return@TextButton
                                val original = messages
                                refreshingConflict = true
                                scope.launch {
                                    try {
                                        val result = recoverHistoryConflict(navigation, conflict, catalogIdentity, history,
                                            current = { safeToRefresh() && messages === original },
                                            fetch = { Api.getSession(it, catalogIdentity) }) { detail, retry ->
                                            if (listState.canScrollForward && original.size != messages.size)
                                                readingAboveIdleTail = messages.lastOrNull()?.localId
                                            retryOffer = retry
                                            val sid = conflict.sessionId
                                            replacementCapability = turnScope().takeIf {
                                                detail.replacementSession == sid || detail.currentChatSession == sid }
                                            editCapability = turnScope().takeIf {
                                                detail.editSession == sid || detail.currentChatSession == sid }
                                            followUps.recordReopened(sid, conflict.epoch, messages.lastOrNull())
                                            metadataRefreshBlocked = false
                                            historyConflict = null
                                            setStatus("已刷新会话，草稿已保留。")
                                        }
                                        if (result is SessionReadOutcome.Failed && logoutIf401(result.error)) return@launch
                                        if (result is SessionReadOutcome.Failed || result == SessionReadOutcome.MismatchedSession)
                                            setStatus("刷新失败，已保留原内容和草稿。", true)
                                    } finally {
                                        refreshingConflict = false
                                    }
                                }
                            }, enabled = !refreshingConflict, modifier = Modifier.fillMaxWidth()) {
                                Text(if (refreshingConflict) "正在刷新会话…" else "历史不一致，刷新会话并保留草稿")
                            }
                        }
                    }
                    // An uncertain edit can become detached from its original ref
                    // after reopening. Never lose its text or silently put it in the
                    // send lane. Offer an explicit, scope-guarded recovery action.
                    val draftRecoveryScope = turnScope()
                    val recovery = retainedEditDrafts.entries.firstOrNull { it.key.first == sessionId }
                    if (recovery != null && editingLocalId == null && !busy && !preparingSend &&
                        !sessionLoading && replacementActive == null && foreground) {
                        val key = recovery.key
                        val text = recovery.value
                        fun recoverCurrent() = composerRenderCurrent() && drawerCurrent() &&
                            turnScope() == draftRecoveryScope && retainedEditDrafts[key] == text
                        Row(Modifier.fillMaxWidth().padding(horizontal = 12.dp),
                            horizontalArrangement = Arrangement.End,
                            verticalAlignment = Alignment.CenterVertically) {
                            ToolBtn("复制编辑草稿") {
                                if (recoverCurrent()) {
                                    val copied = runCatching {
                                        val manager = ctx.getSystemService(android.content.Context.CLIPBOARD_SERVICE)
                                            as android.content.ClipboardManager
                                        manager.setPrimaryClip(android.content.ClipData.newPlainText("Fenver", text))
                                    }.isSuccess
                                    if (copied) setStatus("编辑草稿已复制。")
                                }
                            }
                            GhostCircleButton(size = 32.dp, label = "清除编辑草稿", onClick = {
                                if (recoverCurrent()) retainedEditDrafts.remove(key)
                            }) {
                                FenverIcon(FenverIcon.Close, MaterialTheme.colorScheme.onSurface, Modifier.size(14.dp))
                            }
                        }
                    }
                    // Typed completion is a local suggestion only. It borrows no paid
                    // prediction, editor ownership, reply, task or attachment state.
                    fun completionAllowed(rows: List<UiMsg>) = composerRenderCurrent() && drawerCurrent() && foreground &&
                        !historyWritesBlocked() && !sessionLoading && !busy && !streamVisible && !streamActive &&
                        !preparingSend && !awaitingReplySync && !hasDraftAttachments() && currentReply() == null &&
                        selectedTaskFollowup == null && homeRecommendationFocus == null &&
                        taskView?.visible != true && streamApproval == null &&
                        !voice.listening && !voice.finalizing && !voiceMode && !voiceArmed &&
                        !micSlot.occupied && !pressSlot.occupied && !systemVoiceSlot.occupied &&
                        !pickerSlot.occupied && !cameraSlot.occupied &&
                        !attachOpen && !modelMenuOpen && settingsPage == null && editingLocalId == null &&
                        drawerState.currentValue == DrawerValue.Closed && drawerState.targetValue == DrawerValue.Closed &&
                        relayDispatch.active == null && relayQueue.items(queueKeyOf(sessionId)).isEmpty() &&
                        (if (sessionId.isBlank()) rows.isEmpty()
                        else history.ready(catalogIdentity, sessionId, sessionEpoch, rows))
                    val completionRowsAtRender = messages
                    val completionProposal = if (input.text.length >= 2 && input.composition == null) {
                        val rows = remember(messages) { historyRows() }
                        if (completionAllowed(rows)) localComposerCompletion(input.text, input.selection.start,
                            input.selection.end, input.composition != null,
                            if (turnPredictionKey != null) localTurnPrompts else emptyList(),
                            if (rows.isEmpty()) HOME_QUICK_PROMPT_GROUPS.flatten() else emptyList())
                        else null
                    } else null
                    val completionCapture = if (completionProposal != null) bucketAtRender.state.capture() else null
                    InputCard(
                        input = input, editorLease = editorLeaseAtRender, onInput = { edited ->
                            if (composerRenderCurrent()) {
                                homeRecommendationFocus = homeRecommendationFocus?.recordEdit(input.text, edited.text)
                                input = edited
                            }
                        },
                        completion = completionProposal,
                        onCompletion = { proposal ->
                            val capture = completionCapture
                            if (capture != null && proposal == completionProposal && composerHadFocus[0] &&
                                composerRenderCurrent() && bucketAtRender.state.current(capture) &&
                                completionRowsAtRender == messages && completionAllowed(historyRows())) {
                                proposal.appendIfCurrent(input.text, input.selection.start,
                                    input.selection.end, input.composition != null)?.let { completed ->
                                    input = TextFieldValue(completed, selection = TextRange(completed.length))
                                }
                            }
                        },
                        focusRequester = inputFocus,
                        bodyRecommendationFocus = composerFocusAtRender?.mode == HomeRecommendationMode.BODY,
                        replying = renderedReply != null,
                        onSendKey = {
                            if (composerRenderCurrent())
                                sendFromComposer(input.text, renderedReply, quoteOriginAtRender, composerFocusAtRender)
                        },
                        attachOpen = attachOpen,
                        onToggleAttach = {
                            if (composerRenderCurrent()) { attachOpen = !attachOpen; modelMenuOpen = false }
                        },
                        status = status, statusErr = statusErr,
                        chipModel = currentProvider()?.name ?: "选择模型",
                        chipVisible = providers.any { it.usable },
                        onToggleChip = { modelMenuOpen = true; attachOpen = false; modelMenuGeneration++ },
                        ringPct = ringInfo.pct, ringUsedK = ringInfo.usedK,
                        ringBudgetK = ringInfo.budgetK,
                        onRingClick = { contextPanelOpen = true },
                        // The render must still own this same live run at click time.
                        // In particular, a stale button cannot stop the next run.
                        onStop = {
                            if (stopRetry != null && retryStop === stopRetry &&
                                retryActive?.second === stopRetry && retryActive?.first == composerStopTicket &&
                                composerStopTicket == outgoingPreflight.activeTicket &&
                                composerStopTicket?.scope == turnScope() && drawerCurrent()) {
                                retryStop = null
                                setStatus("正在请求停止重试…")
                                scope.launch {
                                    try {
                                        withContext(Dispatchers.IO) { stopRetry.cancel() }
                                    } catch (e: CancellationException) {
                                        throw e
                                    } catch (_: Exception) {
                                        if (retryActive?.second === stopRetry && drawerCurrent() &&
                                            retryActive?.first == composerStopTicket && composerStopTicket == outgoingPreflight.activeTicket &&
                                            composerStopTicket?.scope == turnScope())
                                            setStatus("停止请求未确认，等待服务端结果。", true)
                                    }
                                }
                            } else if (stopReplacement != null && replacementStop === stopReplacement &&
                                replacementActive?.second === stopReplacement && replacementActive?.first == composerStopTicket &&
                                composerStopTicket == outgoingPreflight.activeTicket &&
                                composerStopTicket?.scope == turnScope() && drawerCurrent()) {
                                replacementStop = null
                                scope.launch {
                                    try {
                                        withContext(Dispatchers.IO) { stopReplacement.cancel() }
                                    } catch (e: CancellationException) {
                                        throw e
                                    } catch (_: Exception) {
                                        if (replacementActive?.second === stopReplacement && drawerCurrent() &&
                                            replacementActive?.first == composerStopTicket && composerStopTicket == outgoingPreflight.activeTicket &&
                                            composerStopTicket?.scope == turnScope())
                                            setStatus("停止请求未确认，等待服务端结果。", true)
                                    }
                                }
                            } else if (composerStopOwner != null && composerStopTicket == outgoingPreflight.activeTicket &&
                                actions.current(composerStopOwner) &&
                                composerOwnsStop(composerStopTicket, outgoingPreflight.phase, turnScope()))
                                stopNow()
                        },
                        showStop = stopRetry != null || stopReplacement != null || composerStopOwner != null,
                        sendLane = sendLane,
                        onSend = {
                            if (composerRenderCurrent())
                                sendFromComposer(input.text, renderedReply, quoteOriginAtRender, composerFocusAtRender)
                        },
                        canSend = draftReady,
                        voiceMod = voiceHoldMod,
                        voiceMode = voiceMode,
                        onToggleVoice = {
                            // Explicit voice mode never inherits a typed topic lease.
                            if (!voiceMode) homeRecommendationFocus = null
                            setVoiceMode(!voiceMode)
                        },
                        keyboardUp = keyboardUp,
                        openingIme = fieldPending,
                        imeProgress = imeProgress,
                        onComposerFocus = focusChanged@{ focused ->
                            if (!composerRenderCurrent()) return@focusChanged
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
                        voiceTick = voiceGestureTick,
                    )
                    // 识别引擎选择提供候选、系统默认及系统语音设置入口。
                    if (enginePickerOpen) {
                        // Reuse FEI-45's exact component selector; advanced choices stay out of chat.
                        val cands = engineCands ?: emptyList()
                        fun isSelectedEngine(info: SpeechServiceInfo) =
                            voiceEngineCandidateSelected(
                                selectedVoiceEngine?.packageName, selectedVoiceEngine?.className,
                                info.pkg, info.cls)
                        Dialog(onDismissRequest = { enginePickerOpen = false }) {
                            Surface(shape = RoundedCornerShape(20.dp),
                                color = MaterialTheme.colorScheme.surface,
                                border = BorderStroke(1.dp, MaterialTheme.colorScheme.outline)) {
                                Column(Modifier.padding(vertical = 14.dp)) {
                                    Text("语音输入", fontSize = 16.sp,
                                        fontWeight = FontWeight.SemiBold,
                                        modifier = Modifier.padding(horizontal = 20.dp, vertical = 4.dp))
                                    Text("按住说话，松手识别。没听清就按住再试一次。",
                                        fontSize = 12.sp, color = text3Color(),
                                        modifier = Modifier.padding(horizontal = 20.dp, vertical = 2.dp))
                                    Column(Modifier.heightIn(max = 320.dp)
                                        .verticalScroll(rememberScrollState())) {
                                        EngineRow("返回聊天重试") {
                                            if (voiceCurrent(voiceOrigin)) enginePickerOpen = false
                                        }
                                        EngineRow("用系统语音输入") {
                                            if (voiceCurrent(voiceOrigin)) {
                                                enginePickerOpen = false
                                                homeRecommendationFocus = null
                                                trySystemVoice()
                                            }
                                        }
                                        EngineRow(if (voiceAdvancedOpen) "收起高级选项" else "高级选项") {
                                            if (voiceCurrent(voiceOrigin)) voiceAdvancedOpen = !voiceAdvancedOpen
                                        }
                                        if (voiceAdvancedOpen) {
                                            Text("换个语音引擎", fontSize = 13.sp, fontWeight = FontWeight.SemiBold,
                                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                                                modifier = Modifier.padding(horizontal = 20.dp, vertical = 6.dp))
                                            Text("选一个语音识别引擎，或跟随系统默认。",
                                                fontSize = 12.sp, color = text3Color(),
                                                modifier = Modifier.padding(horizontal = 20.dp, vertical = 2.dp))
                                            EngineRow("跟随系统默认", selectedVoiceEngine == null) {
                                                if (voiceCurrent(voiceOrigin)) {
                                                    applyEngine(null); enginePickerOpen = false
                                                    setStatus("已切回系统默认，按住说一句试试")
                                                }
                                            }
                                            if (engineCands == null)
                                                Text("正在查找可用引擎…",
                                                    fontSize = 12.sp, color = text3Color(),
                                                    modifier = Modifier.padding(horizontal = 20.dp, vertical = 6.dp))
                                            if (cands.isNotEmpty()) cands.forEach { info ->
                                                EngineRow(info.label, isSelectedEngine(info)) {
                                                    if (voiceCurrent(voiceOrigin)) {
                                                        applyEngine(info); enginePickerOpen = false
                                                        setStatus("已切到「${info.label}」，按住说一句试试")
                                                    }
                                                }
                                            }
                                            if (engineCands != null && cands.isEmpty())
                                                Text("未找到可列出的语音引擎，可在系统应用管理中检查语音服务是否启用。",
                                                    fontSize = 12.sp, color = text3Color(),
                                                    modifier = Modifier.padding(horizontal = 20.dp, vertical = 6.dp))
                                            else if (engineCands != null && selectedVoiceEngine != null &&
                                                cands.none { isSelectedEngine(it) })
                                                Text("当前引擎未出现在候选中，可重新选择或切回系统默认。",
                                                    fontSize = 12.sp, color = text3Color(),
                                                    modifier = Modifier.padding(horizontal = 20.dp, vertical = 6.dp))
                                            EngineRow(if (voiceServiceLabel != null)
                                                "检查「$voiceServiceLabel」麦克风权限" else "检查语音服务权限") {
                                                if (voiceCurrent(voiceOrigin)) {
                                                    enginePickerOpen = false
                                                    val pkg = selectedVoiceEngine?.packageName ?: voiceServicePkg
                                                    if (pkg == null) {
                                                        setStatus("请在系统应用管理中检查语音服务权限。")
                                                    } else runCatching {
                                                        ctx.startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS)
                                                            .setData(Uri.fromParts("package", pkg, null))
                                                            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                                                    }.onFailure { setStatus("无法打开权限设置，请在系统设置中检查。") }
                                                }
                                            }
                                            EngineRow("语音与麦克风检测") {
                                                if (voiceCurrent(voiceOrigin)) {
                                                    enginePickerOpen = false
                                                    voiceCheck = null
                                                    voiceCheckOpen = true
                                                }
                                            }
                                            EngineRow("打开系统语音设置") {
                                                if (voiceCurrent(voiceOrigin)) {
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
                        }
                    }
                    // 语音诊断依次显示识别服务、引擎、权限及上次错误。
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
                            Column(Modifier.fillMaxWidth()) {
                                Row(Modifier.fillMaxWidth().padding(10.dp),
                                    horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                                    val tileInk = MaterialTheme.colorScheme.onSurfaceVariant
                                    AttachTile({ FenverIcon(FenverIcon.Camera, tileInk, Modifier.size(17.dp)) }, "相机") {
                                        if (composerRenderCurrent()) { attachOpen = false; beginAttachment(cameraSlot) { camera.launch(null) } }
                                    }
                                    AttachTile({ FenverIcon(FenverIcon.Image, tileInk, Modifier.size(17.dp)) }, "图片") {
                                        if (composerRenderCurrent()) { attachOpen = false; beginAttachment(pickerSlot, imageHint = true) { picker.launch("image/*") } }
                                    }
                                    AttachTile({ FenverIcon(FenverIcon.File, tileInk, Modifier.size(17.dp)) }, "文件") {
                                        if (composerRenderCurrent()) { attachOpen = false; beginAttachment(pickerSlot) { picker.launch("*/*") } }
                                    }
                                }
                                // Secondary file utility, deliberately separate from
                                // adding or sending an attachment.
                                FenverRow(title = "核对文件信息",
                                    subtitle = "本机核对名称、类型和大小，不发送附件",
                                    leading = { FenverIcon(FenverIcon.File, MaterialTheme.colorScheme.onSurfaceVariant, Modifier.size(20.dp)) },
                                    onClick = {
                                        if (composerRenderCurrent() && drawerCurrent() && fileMetadataRoute == null && settingsRoute == null &&
                                            !voice.listening && !modelMenuOpen) {
                                            attachOpen = false
                                            stashIme()
                                            fileMetadataRoute = SingleFileMetadataRoute(catalogIdentity, navigation.capture())
                                        }
                                    })
                            }
                        }
                    }
                    // .model-menu：模型选择页面位于根层，输入卡不再嵌套弹层。
                }
            }
            // 录音底部卡：composer 只停止绘制、不卸载手势节点；覆盖层不接管手势。底部配色与页面连续且贴屏幕底。
            if (voice.listening) {
                VoiceScreen(voice.heard, { voice.level }, voiceCancel,
                    Modifier.align(Alignment.BottomCenter))
            }
            // 模型选择页只在打开时拦截返回；与关闭按钮共享 closeModelMenu。
            BackHandler(enabled = modelMenuOpen) { closeModelMenu() }
            // 模型入口打开全屏选择界面，包含标题、关闭和当前模型。
            if (modelMenuOpen) {
                ModelPickerScreen(
                    models = providers.filter { it.usable },
                    currentId = currentProvider()?.id,
                    card = ModelCardUi(providerRecords, modelCardOpen, modelManage,
                        modelSaving, modelSaved?.first ?: "", modelSaved?.second ?: "",
                        modelCardError, budgetClamped?.first ?: "",
                        budgetClamped?.second ?: 0, budgetClamped?.third ?: 0),
                    onOpenCard = { id ->
                        // 高级选项独立于选择动作；一次只展开一张卡。
                        // 需要个人能力设置时才读完整记录，普通选模型不提前加载。
                        val next = if (modelCardOpen == id) "" else id
                        modelCardOpen = next
                        if (next.isNotEmpty()) {
                            // 保存提示按 savedId 绑定并由原卡消费；切卡仅清除错误提示。
                            modelCardError = ""
                            val hit = providers.firstOrNull { it.id == next }
                            val active = currentProviderScope()
                            if (!modelRecords.provenFor(active) && providerRecords.isNotEmpty()) invalidateProviderRecords()
                            if (hit != null && consumerCanEditModel(hit.shared, hit.can_edit) &&
                                !modelRecords.provenFor(active)) loadProviderRecords()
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
                        // 换模型共享关闭逻辑，避免保留旧卡展开态或旧提示。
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
            // 上下文面板的整理量与预算均写入实际发送使用的状态。
            if (contextPanelOpen) {
                ContextPanel(
                    info = ringInfo,
                    providerId = currentProvider()?.id ?: "",
                    onBudgetChanged = { ringTick++ },
                    onTidy = { applyContextTidy() },
                    onReset = { resetContextTidy() },
                    onClose = { contextPanelOpen = false },
                )
            }
            // 断网小卡片：顶部居中悬浮，不占布局不推内容；今日静音过就不出
            if (NetMinder.show()) {
                NetMinderCard(Modifier.align(Alignment.TopCenter).statusBarsPadding()
                    .padding(horizontal = 36.dp, vertical = 10.dp))
            }
        }
    }

    // This private modal owns no chat draft, attachment, network, or send authority.
    val displayedFileRoute = fileMetadataRoute
    if (displayedFileRoute != null) {
        fun fileRouteCurrent() = displayedFileRoute.isLive() && fileMetadataRoute === displayedFileRoute && drawerCurrent() &&
            displayedFileRoute.identity == Prefs.requestIdentity() &&
            navigation.current(displayedFileRoute.navigation, ::identityCurrent) &&
            settingsRoute == null && !modelMenuOpen && !voice.listening
        val fileRouteLive = fileRouteCurrent()
        LaunchedEffect(displayedFileRoute, fileRouteLive) {
            if (!fileRouteLive && fileMetadataRoute === displayedFileRoute) retireFileMetadataRoute()
        }
        if (fileRouteLive) SingleFileMetadataDialog(
            routeToken = displayedFileRoute,
            routeCurrent = ::fileRouteCurrent,
            onClose = { if (fileMetadataRoute === displayedFileRoute) retireFileMetadataRoute() },
        )
    }

    val displayedRoute = settingsRoute
    val settingsOwnerCurrent = displayedRoute == null || drawerCurrent()
    if (displayedRoute != null) {
        LaunchedEffect(displayedRoute, settingsOwnerCurrent) {
            if (!settingsOwnerCurrent && settingsRoute === displayedRoute) {
                avatarController.editor?.let { avatarController.closeEditor(it) }
                setSettingsPage(null)
                closeDrawer()
            }
        }
    }

    // The avatar and drawer gear use this single opaque host with distinct entry routes.
    // Keep it mounted across child navigation, including account-details and accounts.
    if (accountPageHostVisible(displayedRoute, settingsOwnerCurrent) && displayedRoute != null) {
        Dialog(onDismissRequest = { /* Route-specific BackHandler owns dismissal. */ },
            properties = DialogProperties(usePlatformDefaultWidth = false,
                dismissOnClickOutside = false, dismissOnBackPress = false,
                decorFitsSystemWindows = false)) {
            val hostView = LocalView.current
            DisposableEffect(hostView) {
                (hostView.parent as? DialogWindowProvider)?.window?.let { window ->
                    window.setWindowAnimations(0)
                    // Match the always-dark Fenver activity palette with visible
                    // light icons; the opaque page draws behind the system bars.
                    window.statusBarColor = android.graphics.Color.TRANSPARENT
                    window.navigationBarColor = android.graphics.Color.TRANSPARENT
                    WindowCompat.getInsetsController(window, hostView).apply {
                        isAppearanceLightStatusBars = false
                        isAppearanceLightNavigationBars = false
                    }
                    // Keep system-managed navigation contrast protection.
                }
                onDispose { }
            }
            BackHandler(enabled = avatarController.editor == null) {
                // A back press may already be dispatched when an editor opens.
                if (avatarController.editor != null || settingsRoute !== displayedRoute) return@BackHandler
                setSettingsPage(settingsBackDestination(displayedRoute.page))
            }
            // A route ticket is never reused, including A -> B -> A or a rapid
            // close/reopen. The editor independently scopes its ticket to owner/server.
            fun avatarRouteCurrent() = settingsRoute === displayedRoute &&
                accountAvatarRouteAllowsEditing(displayedRoute.page) && drawerCurrent()
            fun openAccountAvatar() {
                if (avatarRouteCurrent() && !voice.listening && avatarController.editor == null &&
                    avatarController.editable && !avatarController.loading && !avatarController.saving)
                    avatarController.openEditor()
            }
            fun refreshAccountAvatar() {
                if (avatarRouteCurrent() && !voice.listening && avatarController.editor == null)
                    scope.launch(start = CoroutineStart.UNDISPATCHED) { avatarController.load() }
            }
            Box(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background).safeDrawingPadding()) {
                SettingsSheet(
                    page = settingsContentPage(displayedRoute.page),
                    cachedProviders = providers,
                    cachedProviderScope = providerProvenance,
                    accountIdentity = catalogIdentity, accountHostCurrent = ::drawerCurrent,
                    variantRouteToken = displayedRoute,
                    variantRouteCurrent = { settingsRoute === displayedRoute && drawerCurrent() },
                    accountAvatar = avatarController,
                    scheduledTarget = scheduledTarget.takeIf { displayedRoute.page == "automations" },
                    onOpenRelatedAutomationChat = { targetSid ->
                        val from = navigation.capture()
                        fun sameAutomationRoute() = displayedRoute === settingsRoute && drawerCurrent() &&
                            navigation.current(from, ::identityCurrent) && displayedRoute.page == "automations"
                        if (sameAutomationRoute()) scope.launch {
                            try {
                                val canonical = Api.getSession(targetSid, catalogIdentity)
                                if (sameAutomationRoute() && canonical.session_id == targetSid) {
                                    setSettingsPage(null)
                                    closeDrawer()
                                    scheduledTarget = null
                                    openSession(targetSid)
                                }
                            } catch (ce: CancellationException) { throw ce }
                            catch (e: Exception) {
                                if (sameAutomationRoute()) setStatus("相关聊天不可用，请刷新后重试。", true)
                            }
                        }
                    },
                    taskSessionId = sessionId.takeIf {
                        it.isNotBlank() && !sessionLoading && !historyWritesBlocked()
                    },
                    taskReceiptScope = TaskReceiptScope(catalogIdentity, taskReceipts.filterNotNull()),
                    onSupplementTask = { taskId ->
                        val ticket = navigation.capture()
                        val providerId = currentProvider()?.id.orEmpty()
                        fun sameSelectionRoute() = displayedRoute === settingsRoute && drawerCurrent() &&
                            navigation.current(ticket, ::identityCurrent) &&
                            currentProvider()?.id == providerId && Prefs.requestIdentity() == catalogIdentity
                        fun draftReadyForSupplement() = input.text.isBlank() &&
                            composer.rows.isEmpty() && currentReply() == null &&
                            selectedTaskFollowup == null && !preparingSend && !historyWritesBlocked()
                        if (sameSelectionRoute() && draftReadyForSupplement()) {
                            scope.launch {
                                val target = try {
                                    taskFollowupRepository.select(taskId, ticket.sessionId, providerId) {
                                        sameSelectionRoute()
                                    }
                                } catch (e: CancellationException) { throw e }
                                catch (_: Exception) { null }
                                if (!sameSelectionRoute() || !draftReadyForSupplement()) return@launch
                                setSettingsPage(null)
                                closeDrawer()
                                if (target == null) {
                                    setStatus("任务与当前会话或模型不一致，未选择补充目标", true)
                                } else {
                                    selectedTaskFollowup = SelectedTaskFollowup(target)
                                    taskFollowupNotice = null
                                    fieldPending = true
                                }
                            }
                        } else if (sameSelectionRoute()) {
                            setSettingsPage(null)
                            closeDrawer()
                            setStatus("请先处理当前草稿，再选择补充任务", true)
                        }
                    },
                    onEditAccountAvatar = ::openAccountAvatar,
                    onRefreshAccountAvatar = ::refreshAccountAvatar,
                    onOpenPage = { destination ->
                        if (settingsRoute === displayedRoute && avatarController.editor == null && drawerCurrent()) {
                            if (destination == "voice-input") {
                                if (voiceCurrent(voiceOrigin) && !voice.listening && !voice.finalizing) {
                                    setSettingsPage(null)
                                    closeDrawer()
                                    voiceAdvancedOpen = false
                                    engineCands = null
                                    enginePickerOpen = true
                                }
                            } else {
                                if (destination == "automations") scheduledTarget = null
                                setSettingsPage(if (destination == null) settingsBackDestination(displayedRoute.page)
                                    else settingsDestination(displayedRoute.page, destination))
                            }
                        }
                    },
                    onRequireAuth = { mode ->
                        // TaskCenter clears a rejected login before this callback;
                        // still allow its current-route re-auth flow after that clear.
                        if (settingsRoute === displayedRoute &&
                            avatarController.editor == null && (mode == "login" || drawerCurrent())) {
                            if (mode == "register" && drawerCurrent()) composerVm.captureForAccountAddition()
                            setSettingsPage(null)
                            closeDrawer()
                            onRequireAuth(mode)
                        }
                    },
                    onOpenUrl = onOpenUrl,
                    onModelsChanged = {
                        invalidateProviderRecords()
                        modelListReads.invalidate()
                        scope.launch { loadModelsNow() }
                    },
                    onLoggedOut = {
                        setSettingsPage(null)
                        closeDrawer()
                        onLoggedOut()
                    },
                    // 网页 exportCurrent 的空会话判据：transient 的 ⚠️ 气泡不算话
                    canExport = messages.any { !it.transient },
                )
                // Keep account details underneath the editor; close returns there.
                if (avatarRouteCurrent()) avatarController.editor?.let { ticket ->
                    key(ticket) {
                        AvatarEditor(avatarController, ticket) { acceptedTicket, choice ->
                            if (avatarRouteCurrent() && !voice.listening && avatarController.selectionCurrent(acceptedTicket))
                                scope.launch(start = CoroutineStart.UNDISPATCHED) {
                                    avatarController.save(acceptedTicket, choice)
                                }
                        }
                    }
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

/** Observe only an otherwise unclaimed, short single-finger tap in the message
 * viewport. Children (links, buttons, selection, scroll) see events first; any
 * consumption, drag, multi-touch, long hold or changed route cancels dismissal.
 * Do not put a clickable scrim over content or the text/voice gesture owner. */
@Composable
private fun Modifier.dismissOnBlankTap(
    ticket: SessionReadTicket,
    target: BlankTapTarget?,
    onBlankTap: (SessionReadTicket, BlankTapTarget) -> Unit,
): Modifier {
    val dismissRef = rememberUpdatedState(onBlankTap)
    return if (target == null) this else pointerInput(ticket, target) {
        val slop = viewConfiguration.touchSlop
        val holdMs = viewConfiguration.longPressTimeoutMillis
        awaitEachGesture {
            val down = awaitFirstDown(requireUnconsumed = false, pass = PointerEventPass.Final)
            if (down.isConsumed) return@awaitEachGesture
            while (true) {
                val event = awaitPointerEvent(PointerEventPass.Final)
                val change = event.changes.singleOrNull() ?: break
                when (blankTapStep(
                    samePointer = change.id == down.id,
                    consumed = change.isConsumed,
                    movement = (change.position - down.position).getDistance(),
                    slop = slop,
                    elapsedMs = change.uptimeMillis - down.uptimeMillis,
                    holdMs = holdMs,
                    pressed = change.pressed,
                )) {
                    BlankTapStep.Cancel -> break
                    BlankTapStep.Wait -> Unit
                    BlankTapStep.Dismiss -> {
                        dismissRef.value(ticket, target)
                        break
                    }
                }
            }
        }
    }
}

@Composable
internal fun FollowUpSuggestions(prompts: List<String>, fromModel: Boolean, enabled: Boolean,
                                 modifier: Modifier = Modifier, onSuggestion: (String) -> Unit) {
    if (prompts.isEmpty()) return
    val scheme = MaterialTheme.colorScheme
    // The row itself is transparent. Each chip paints and owns its own touch
    // target; only accessibility needs the hint about the suggestion source.
    Row(modifier.fillMaxWidth().clipToBounds()
        .then(if (enabled) Modifier.semantics {
            stateDescription = if (fromModel) "模型生成的后续建议" else "本地生成的后续建议"
        } else Modifier.clearAndSetSemantics {})
        .horizontalScroll(rememberScrollState(), enabled = enabled)
        .padding(bottom = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        prompts.take(3).forEach { text ->
            Box(Modifier.heightIn(min = 48.dp)
                .clip(RoundedCornerShape(16.dp))
                .background(scheme.surface)
                .then(if (enabled) Modifier.border(1.dp, FenverTokens.ControlOutline, RoundedCornerShape(16.dp))
                    else Modifier)
                .then(if (enabled) Modifier.clickable(onClickLabel = "填入输入框") { onSuggestion(text) }
                    else Modifier.clearAndSetSemantics {})
                .padding(horizontal = 14.dp, vertical = 8.dp),
                contentAlignment = Alignment.Center) {
                Text(text, style = MaterialTheme.typography.labelMedium, color = scheme.onSurface,
                    maxLines = 1)
            }
        }
    }
}

/* ---------------- 待发送附件行（.att-row / .att-chip） ---------------- */
@Composable
private fun AttRow(items: List<DraftAttachmentRow<AttItem>>, onRemove: (DraftAttachmentRow<AttItem>) -> Unit) {
    Row(Modifier.fillMaxWidth().padding(bottom = 8.dp)
        .horizontalScroll(rememberScrollState()),
        horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        items.forEachIndexed { index, a ->
            val feedback = a.feedback(index, items.size)
            Row(Modifier.background(MaterialTheme.colorScheme.surfaceVariant,
                RoundedCornerShape(10.dp))
                .border(BorderStroke(1.dp, MaterialTheme.colorScheme.outline),
                    RoundedCornerShape(10.dp))
                .padding(start = 6.dp, end = 4.dp, top = 1.dp, bottom = 1.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Box(Modifier.size(30.dp).background(hoverBg(), RoundedCornerShape(6.dp)),
                    contentAlignment = Alignment.Center) {
                    val attInk = MaterialTheme.colorScheme.onSurfaceVariant
                    if (a.image) FenverIcon(FenverIcon.Image, attInk, Modifier.size(16.dp))
                    else FenverIcon(FenverIcon.File, attInk, Modifier.size(16.dp))
                }
                Text(a.label, color = MaterialTheme.colorScheme.onSurface,
                    fontSize = 13.sp, maxLines = 1, overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.widthIn(max = 110.dp))
                Text(a.ready?.let { a.feedback(index, items.size, fmtSize(it.size)) } ?: feedback,
                    fontSize = 11.sp, color = if (a.failed) MaterialTheme.colorScheme.error else text3Color())
                Box(Modifier.size(48.dp)
                    .clickable(role = Role.Button, onClickLabel = "移除附件") { onRemove(a) }
                    .semantics {
                        contentDescription = "移除附件：${a.label}"
                        stateDescription = feedback
                    },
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
                              avatar: AvatarDisplay,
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
                if (avatar.hasGraphic) AvatarArt(avatar, Modifier.size(38.dp))
                else FenverIcon(FenverIcon.Profile, scheme.onPrimary, Modifier.size(24.dp))
            }
        }
    }
}

/* ---------------- 输入卡 ----------------
 * 收起与展开复用同一组语音和附件控制，输入态由草稿与焦点决定。录音期间保留原输入手势节点，由底部录音卡绘制反馈。 */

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
            .background(fill ?: if (pressed) scheme.secondaryContainer else scheme.surface, CircleShape)
            .border(1.dp, if (fill == scheme.primary) scheme.primary else FenverTokens.ControlOutline, CircleShape),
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
        .then(if (!filled) Modifier.border(1.dp, FenverTokens.ControlOutline, RoundedCornerShape(12.dp))
            else Modifier)
        .clickable(interactionSource = interaction, indication = null, onClick = onClick)
        .heightIn(min = 48.dp).padding(horizontal = 12.dp, vertical = 7.dp),
        contentAlignment = Alignment.Center) {
        Text(text, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis,
            modifier = Modifier.widthIn(max = 200.dp),
            color = if (filled) scheme.primary else scheme.onSurfaceVariant)
    }
}

/* 识别引擎行使用实心圆点表示当前选项。 */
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

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun InputCard(input: TextFieldValue, editorLease: Any, onInput: (TextFieldValue) -> Unit,
                      completion: ComposerCompletion?, onCompletion: (ComposerCompletion) -> Unit,
                      focusRequester: FocusRequester,
                      bodyRecommendationFocus: Boolean, replying: Boolean,
                      onSendKey: () -> Unit,
                      attachOpen: Boolean, onToggleAttach: () -> Unit,
                      status: String, statusErr: Boolean,
                      chipModel: String, chipVisible: Boolean,
                      onToggleChip: () -> Unit,
                      ringPct: Int, ringUsedK: Int, ringBudgetK: Int,
                      onRingClick: () -> Unit,
                      onStop: () -> Unit, showStop: Boolean, onSend: () -> Unit,
                      sendLane: ComposerSendLane, canSend: Boolean, voiceMod: Modifier,
                      voiceMode: Boolean, onToggleVoice: () -> Unit,
                      keyboardUp: Boolean, openingIme: Boolean,
                      imeProgress: () -> Float,
                      onComposerFocus: (Boolean) -> Unit,
                      voiceArmed: Boolean, voiceLive: Boolean,
                      voiceTick: Int) {
    val scheme = MaterialTheme.colorScheme
    // InputCard fills the viewport minus the composer's two 12dp outside margins.
    // Width sizing, not animated IME height; no per-frame constraint subcomposition.
    val controlMetrics = composerControlsMetrics(LocalConfiguration.current.screenWidthDp - 24)
    val controlSize = controlMetrics.visualDiameterDp.dp
    val controlIconSize = controlMetrics.iconDp.dp
    val controlGap = controlMetrics.gapDp.dp
    val view = LocalView.current
    // 文字工具条使用紧凑光标附近 PopupWindow，仅覆盖此输入区域。
    val toolbarBg = scheme.inverseSurface.toArgb()
    val toolbarFg = scheme.inverseOnSurface.toArgb()
    val nativeToolbar = remember(view, toolbarBg, toolbarFg) {
        PopupTextToolbar(view, toolbarBg, toolbarFg)
    }
    // 键盘显示、空框、语音门控关闭时，文本长按链未弹工具条才由粘贴观察器补位。
    val latestInput by rememberUpdatedState(input)
    val latestCompletion by rememberUpdatedState(completion)
    var predictionFocused by remember(editorLease) { mutableStateOf(false) }
    // The paste popup needs only the latest position on demand. Geometry changes
    // every inset frame but must not write to the Compose snapshot.
    val fieldRect = remember { arrayOfNulls<Rect>(1) }
    // The running reply owns its progress; it must not expand an empty
    // composer. Typing, a draft (including attachment-only) or IME opens it.
    val expanded = composerExpanded(keyboardUp, openingIme, input.text.isNotEmpty() || canSend)
    // 语音门控生效时不挂载文本框，防止抢焦点。
    val gateOn = voiceMode || voiceArmed || voiceLive
    // 收起与展开共享简短输入占位，长按说明由可访问语义提供。
    val inputPlaceholder = if (replying) "回复" else if (bodyRecommendationFocus) "围绕此内容展开对话" else "问问 Fenver"
    // The editable line and hint share the same font metrics and content origin.
    // Keep the field's outer padding only once; an independently padded hint
    // used to appear 7dp below and 6dp to the right of its own caret.
    val composerTextStyle = TextStyle(fontSize = 15.sp, lineHeight = 24.sp,
        color = scheme.onSurface, textAlign = TextAlign.Start,
        platformStyle = PlatformTextStyle(includeFontPadding = false))
    val pasteGuardMod = Modifier.pasteBackstop(
        toolbar = nativeToolbar,
        // 粘贴补位只适用于键盘显示的空文本框、语音门控关闭；voiceTick 变化表示语音已接管。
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
            // 输入锚点在三态共享同一节点，不销毁按下中的语音手势。文本框响应明确焦点意图；按钮随 IME 测量动画移动，不重复布局或引入额外 inset。
            Layout(
                modifier = Modifier.fillMaxWidth(),
                content = {
                    GhostCircleButton(onClick = onToggleVoice, size = controlSize,
                        fill = if (voiceMode) scheme.primaryContainer else null,
                        label = if (voiceMode) "切换到键盘输入" else "切换到语音输入") {
                        if (voiceMode) FenverIcon(FenverIcon.Keyboard, scheme.primary, Modifier.size(controlIconSize))
                        else FenverIcon(FenverIcon.Mic, scheme.onSurface, Modifier.size(controlIconSize))
                    }
                    Box(Modifier.fillMaxWidth().heightIn(min = 42.dp).then(voiceMod)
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
                            key(editorLease) {
                            BasicTextField(
                                value = input, onValueChange = onInput,
                                textStyle = composerTextStyle,
                                cursorBrush = SolidColor(scheme.primary),
                                modifier = Modifier.fillMaxWidth().heightIn(min = 24.dp, max = 200.dp)
                                    .padding(horizontal = 6.dp, vertical = 7.dp)
                                    .focusRequester(focusRequester)
                                    // A newly focused text field (also when a draft already exists)
                                    // cancels older delayed hides. Focus is NOT keyboard visibility.
                                    .onFocusChanged {
                                        predictionFocused = it.isFocused
                                        onComposerFocus(it.isFocused)
                                    }
                                    // 粘贴补位需要输入框根坐标以定位工具条。
                                    .onGloballyPositioned { fieldRect[0] = it.boundsInRoot() },
                                // 网页：Enter 发送、Shift+Enter 换行。手机键盘对位：Send 键=发送，
                                // 键盘上的回车/换行键照常插入换行（Gboard 上 Shift 语义由键面自己给）。
                                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Send),
                                keyboardActions = KeyboardActions(onSend = { onSendKey() }),
                                decorationBox = { inner ->
                                    Box(contentAlignment = Alignment.TopStart,
                                        propagateMinConstraints = true) {
                                        if (input.text.isEmpty())
                                            Text(inputPlaceholder,
                                                style = composerTextStyle, color = text3Color())
                                        inner()
                                    }
                                },
                            )
                            }
                            }
                        }
                    }
                    Row(verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(controlGap)) {
                        // Stop and Send are independent controls. An ordinary
                        // send may join the queue but never claims cancellation.
                        if (showStop) {
                            GhostCircleButton(onClick = onStop, size = controlSize,
                                label = "停止生成") {
                                FenverIcon(FenverIcon.Stop, scheme.onSurface, Modifier.size(controlIconSize))
                            }
                        }
                        GhostCircleButton(onClick = onToggleAttach, size = controlSize,
                            rotation = if (attachOpen) 45f else 0f,
                            fill = if (attachOpen) scheme.primaryContainer else null,
                            label = if (attachOpen) "收起附件" else "添加附件") {
                            FenverIcon(FenverIcon.Plus, if (attachOpen) scheme.primary else scheme.onSurface,
                                Modifier.size(controlIconSize))
                        }
                        if (canSend && expanded && sendLane != ComposerSendLane.BLOCKED) {
                            GhostCircleButton(onClick = onSend, size = controlSize,
                                fill = scheme.primary, label = "发送消息") {
                                FenverIcon(FenverIcon.ArrowUp, scheme.onPrimary, Modifier.size(controlIconSize))
                            }
                        }
                    }
                },
            ) { measurables, constraints ->
                val width = constraints.maxWidth
                val gap = controlGap.roundToPx()
                val rowGap = 2.dp.roundToPx()
                val fraction = composerVisualProgress(input.text.isNotEmpty() || canSend, imeProgress())
                val loose = Constraints(maxWidth = width, maxHeight = constraints.maxHeight)
                val voiceButton = measurables[0].measure(loose)
                val actions = measurables[2].measure(loose)
                val compactLeft = (voiceButton.width + gap).coerceAtMost(width)
                val compactRight = (actions.width + gap).coerceAtMost(width - compactLeft)
                // Let controls clear the text vertically before its width grows.
                val widthFraction = ((fraction - 0.95f) / 0.05f).coerceIn(0f, 1f)
                val left = interpolateImePixel(compactLeft, 0, widthFraction)
                val right = interpolateImePixel(compactRight, 0, widthFraction)
                val field = measurables[1].measure(Constraints(
                    minWidth = (width - left - right).coerceAtLeast(0),
                    maxWidth = (width - left - right).coerceAtLeast(0),
                    maxHeight = constraints.maxHeight,
                ))
                val controlHeight = maxOf(voiceButton.height, actions.height)
                val compactHeight = maxOf(field.height, controlHeight)
                val expandedHeight = field.height + rowGap + controlHeight
                val height = interpolateImePixel(compactHeight, expandedHeight, fraction)
                    .coerceIn(constraints.minHeight, constraints.maxHeight)
                fun controlY(childHeight: Int): Int =
                    interpolateImePixel((compactHeight - childHeight) / 2,
                        field.height + rowGap + (controlHeight - childHeight) / 2, fraction)
                layout(width, height) {
                    field.placeRelative(left, interpolateImePixel((compactHeight - field.height) / 2, 0, fraction))
                    voiceButton.placeRelative(0, controlY(voiceButton.height))
                    actions.placeRelative(width - actions.width, controlY(actions.height))
                }
            }
            // A separate compact touch target keeps the native editor caret, selection
            // and IME composing ranges intact; no pseudo text inside BasicTextField.
            val proposal = completion?.takeIf { predictionFocused && !gateOn &&
                it.appendIfCurrent(input.text, input.selection.start, input.selection.end,
                    input.composition != null) != null }
            if (proposal != null) {
                Row(Modifier.fillMaxWidth().heightIn(min = 48.dp)
                    .clip(RoundedCornerShape(12.dp))
                    .clickable(role = Role.Button) {
                        val current = latestInput
                        if (predictionFocused && !gateOn && latestCompletion == proposal &&
                            proposal.appendIfCurrent(current.text, current.selection.start,
                                current.selection.end, current.composition != null) != null)
                            onCompletion(proposal)
                    }.semantics(mergeDescendants = true) {
                        contentDescription = "补全输入：${proposal.suffix}"
                    }.padding(horizontal = 6.dp, vertical = 4.dp),
                    verticalAlignment = Alignment.CenterVertically) {
                    Text("…${proposal.suffix}", modifier = Modifier.weight(1f).clearAndSetSemantics {},
                        color = scheme.onSurfaceVariant, style = MaterialTheme.typography.bodySmall,
                        maxLines = 2, overflow = TextOverflow.Ellipsis)
                    Spacer(Modifier.width(8.dp))
                    Text("补全", modifier = Modifier.clearAndSetSemantics {}, color = scheme.primary,
                        style = MaterialTheme.typography.labelMedium)
                }
            }
            // 状态提示定时收起。生成进度由助手消息呈现，输入卡仅显示可操作提示及错误。
            if (status.isNotEmpty() && (statusErr || status != "生成中…")) {
                Text(status, Modifier.fillMaxWidth().padding(top = 6.dp),
                    fontSize = 12.sp, maxLines = 2,
                    color = if (statusErr) scheme.error else text3Color())
            }
        }
    }
}

/* 文字工具条使用非 focusable PopupWindow，紧凑横排且保持输入焦点和键盘。按光标或选区末端坐标定位，空间不足则翻到下方。点外部或选择动作后关闭；动作沿用文本框原回调。接口适配当前 Compose TextToolbar。 */
internal class PopupTextToolbar(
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
        // 多行选区 rect 按末端位置定位：横向贴右缘，纵向位于最后一行上方；单光标亦适用。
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

/* 粘贴补位：当前 Compose hasText 只识别标准文本 MIME，非标准文本可能返回空动作。观察器在 PointerEventPass.Final 不消费普通手势；仅在空框长按释放后工具条仍未显示、且语音未接管时，使用平台 coerceToText 与原输入回调定位粘贴。非空选区沿用系统工具条。 */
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
            // 空框长按竞争由实际 voice.start 时递增的计数判定；不依赖两个 pointerInput 看到释放的先后。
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

/* ---------------- 上下文用量 ----------------
 * Canvas 绘制用量弧并提供 semantics；配色来自 colorScheme，模型名及用量以文本展示，不拼接标记语言。 */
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
private fun ContextPanel(info: ContextRingInfo, providerId: String,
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
                    Box(Modifier.size(48.dp).clip(CircleShape)
                        .clickable(role = Role.Button, onClick = onClose)
                        .semantics { contentDescription = "关闭上下文账本" }, contentAlignment = Alignment.Center) {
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

/* 模型切换控件打开根层选择页，使用 FenverChip 与顶栏统一的触控样式。 */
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

/* ---------------- 模型选择与管理 ----------------
 * 思考状态只认服务端派生字段，不按模型名猜测。预算及偏好复用 Prefs，能力全量 PUT 使用当前所有者的完整记录；窄屏管理页使用可滚动布局，不另开嵌套弹窗。 */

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
        "现在把开关打开也发不出去，所以这里禁用，核实通过后这一栏自动能用。"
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

/* 思考档位仅去空与去重，不静默截断。仅按明确分隔符拆分，保留值内部空格；超限由服务端拒绝并显示原因。 */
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

/* 禁用控件使用 clickable(enabled=false) 并提供具体可访问禁用原因。选中态使用主色描边；Text 自身作为标签，避免重复读屏。 */
@Composable
private fun ModelMiniPill(text: String, enabled: Boolean, selected: Boolean = false,
                          disabledHint: String = "", onClick: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val ink = when {
        !enabled -> scheme.onSurfaceVariant.copy(alpha = 0.5f)
        selected -> scheme.primary
        else -> scheme.onSurface
    }
    Box(Modifier.heightIn(min = 48.dp)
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
        .padding(horizontal = 11.dp, vertical = 6.dp), contentAlignment = Alignment.Center) {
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
            Box(Modifier.align(Alignment.CenterEnd).size(48.dp).clip(CircleShape)
                .clickable(role = Role.Button, onClick = onClose)
                .semantics { contentDescription = "关闭模型选择" }, contentAlignment = Alignment.Center) {
                FenverIcon(FenverIcon.Close, scheme.onSurface, Modifier.size(22.dp))
            }
        }
        // 清单 + 展开的卡同列滚动，高级设置不再是选择模型的必经步骤。
        Column(Modifier.align(Alignment.CenterHorizontally).widthIn(max = 560.dp)
            .fillMaxWidth().weight(1f).verticalScroll(rememberScrollState()).selectableGroup()) {
            models.sortedByDescending { it.id == currentId }.forEach { m ->
                key(m.id) {
                    val cur = m.id == currentId
                    val open = m.id == card.openId
                    Column(Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 2.dp)
                        .background(if (open || cur) hoverBg() else scheme.background,
                            RoundedCornerShape(14.dp))) {
                        Row(Modifier.fillMaxWidth(),
                            verticalAlignment = Alignment.CenterVertically) {
                            Row(Modifier.weight(1f).heightIn(min = 64.dp)
                                .clip(RoundedCornerShape(14.dp))
                                .selectable(selected = cur, role = Role.RadioButton,
                                    onClick = { if (cur) onClose() else onPick(m.id) })
                                .padding(start = 14.dp, end = 4.dp, top = 8.dp, bottom = 8.dp),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                                    Text(m.name, fontSize = 16.sp, maxLines = 2,
                                        overflow = TextOverflow.Ellipsis,
                                        color = if (cur) scheme.primary else scheme.onSurface,
                                        fontWeight = if (cur) FontWeight.SemiBold else FontWeight.Medium)
                                    Text(compactModelCapabilityLabel(m.thinking_status, m.supports_vision),
                                        fontSize = 12.sp, color = scheme.onSurfaceVariant,
                                        maxLines = 2, overflow = TextOverflow.Ellipsis)
                                }
                                if (cur) FenverIcon(FenverIcon.Check, scheme.primary, Modifier.size(18.dp))
                            }
                            // 高级按钮与模型选择是兄弟节点；点击它不会切换模型。
                            Row(Modifier.heightIn(min = 48.dp).clip(RoundedCornerShape(12.dp))
                                .clickable(role = Role.Button, onClick = { onOpenCard(m.id) })
                                .semantics {
                                    contentDescription = "${m.name}高级选项"
                                    stateDescription = if (open) "已展开" else "已收起"
                                }.padding(horizontal = 10.dp),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(3.dp)) {
                                Text("高级", fontSize = 12.sp, color = scheme.onSurfaceVariant)
                                FenverIcon(if (open) FenverIcon.ChevronDown else FenverIcon.ChevronRight,
                                    scheme.onSurfaceVariant, Modifier.size(16.dp))
                            }
                        }
                        if (open) ModelCard(item = m, card = card, onToggleManage = onToggleManage,
                            onBudgetTouched = onBudgetTouched, onSaveCaps = onSaveCaps)
                    }
                }
            }
            if (models.isEmpty())
                Text("没有可用的模型", fontSize = 13.sp, color = text3Color(),
                    modifier = Modifier.padding(horizontal = 20.dp, vertical = 12.dp))
        }
    }
}

/* 高级选项：能力读数 + 本会话预算 + 思考三态 + 上限（can_edit 才给写口）。
 * 切换模型直接在列表完成，本卡只有高级配置。
 * 顺序有理由：预算那栏排在 can_edit 那道门**之前**——它是这台设备的设置，共享模型
 * 的用户照样能改（spec §4.2「can_edit 只约束能力字段与上限」），把门开在它前面
 * 就是"改不动别人的配置，连自己的窗口也调不了"。
 * 动态文本全走 Text(：模型名、档位标签、服务端报错原文都可能是别人写的字。 */
@Composable
private fun ModelCard(item: ModelInfo, card: ModelCardUi, onToggleManage: (Boolean) -> Unit,
                      onBudgetTouched: () -> Unit,
                      onSaveCaps: (String, JsonObject) -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val rec = card.records[item.id]
    val canEdit = consumerCanEditModel(item.shared, item.can_edit)
    // 只有个人完整记录能进入能力编辑区。
    val capsHint = when {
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
            Text("高级选项", fontSize = 14.sp, fontWeight = FontWeight.SemiBold,
                color = scheme.onSurface)
            Text("上游 ${item.model.ifEmpty { "未填" }} · ${if (item.shared) "共享模型" else "我的模型"} · " +
                (if (item.priced) item.multiplier?.takeIf { it.isNotBlank() } ?: "倍率未知" else "价格未定"),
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
                // 滑杆提供名称与当前值的可访问语义。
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
                    // 禁用态以具体状态标签作为可访问原因。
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
                    if (card.manage) {
                        Text("模型上限与思考能力（保存到服务端）",
                            fontSize = 12.5.sp, fontWeight = FontWeight.SemiBold,
                            color = scheme.onSurface)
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
                            ModelMiniPill(if (card.saving) "保存中…" else "保存能力",
                                enabled = rec != null && !card.saving,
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
                            ModelMiniPill("结束编辑", enabled = true) { onToggleManage(false) }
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
                        ModelMiniPill("编辑模型能力", enabled = true) { onToggleManage(true) }
                    }
                }
            } else {
                // 上面的本机设置仍然可用；只读仅指能力配置。
                Text(if (item.shared) "共享模型配置只读" else "模型能力配置只读",
                    fontSize = 11.5.sp, color = text3Color(), maxLines = 2)
            }
            if (card.error.isNotEmpty()) {
                Text(card.error, fontSize = 12.sp, color = scheme.error, maxLines = 5)
            } else if (card.savedId == item.id && card.savedText.isNotEmpty()) {
                Text(card.savedText, fontSize = 12.sp, color = scheme.primary, maxLines = 2)
            }
        }
    }
}

/* 附件面板使用统一图标及标签。 */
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

/* ---------------- 文本工具条 ----------------
 * 键盘显示时使用光标附近文本选择工具条；语音门控接管长按时不挂载文本框。 */


