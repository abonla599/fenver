package xyz.fenever.assistant.nativeapp.ui

import android.content.Context
import android.content.Intent
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import androidx.activity.compose.BackHandler
import androidx.activity.compose.LocalActivityResultRegistryOwner
import androidx.activity.result.ActivityResult
import androidx.activity.result.ActivityResultLauncher
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalLifecycleOwner
import androidx.compose.ui.platform.LocalSoftwareKeyboardController
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.compose.ui.window.SecureFlagPolicy
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import java.util.UUID
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicLong
import xyz.fenever.assistant.nativeapp.Prefs
import xyz.fenever.assistant.nativeapp.RenewalIdentity
import xyz.fenever.assistant.nativeapp.retrieval.AndroidSingleFileMetadataResolver
import xyz.fenever.assistant.nativeapp.retrieval.SingleFileMetadata
import xyz.fenever.assistant.nativeapp.retrieval.SingleFileMetadataHandoff
import xyz.fenever.assistant.nativeapp.retrieval.SingleFileMetadataPicker
import xyz.fenever.assistant.nativeapp.retrieval.SingleFileQuery
import xyz.fenever.assistant.nativeapp.retrieval.SingleFileRoundtripGate
import xyz.fenever.assistant.nativeapp.retrieval.SingleFileRoundtripTicket
import xyz.fenever.assistant.nativeapp.retrieval.SingleFileSearchResult
import xyz.fenever.assistant.nativeapp.retrieval.SingleFileTicket
import xyz.fenever.assistant.nativeapp.retrieval.singleFileMetadataWorker

private const val FILE_PICKER_TIMEOUT = 120_000L
private const val FILE_WORKER_TIMEOUT = 15_000L
private const val QUERY_LIMIT = 128

private enum class FileStep { Start, Picker, Confirm, Reading, Ready, Searching, Cleared }
private enum class FileQueryMode { Fragment, Suffix }
private enum class FileNotice { Cancelled, Unavailable, Expired, Busy, Refused, NoMatch, InvalidQuery }

/** Parent invalidates synchronously before any navigation mutation; workers
 * see only this monotonic atomic flag plus identity, never Compose navigation. */
internal class SingleFileMetadataRoute(val identity: RenewalIdentity, val navigation: SessionReadTicket) {
    private val live = AtomicBoolean(true)
    fun isLive() = live.get()
    fun retire() { live.set(false) }
}

private data class FileTickets(val roundtrip: SingleFileRoundtripTicket, val metadata: SingleFileTicket) {
    override fun toString() = "FileTickets(redacted)"
}

/** One unsaved, session-bound modal. Only main observes the actual route or
 * updates Compose state; the worker sees a retired-once atomic lease and a
 * synchronous identity check. Provider callbacks never publish directly. */
private class SingleFileMetadataMount(
    context: Context,
    private val route: SingleFileMetadataRoute,
    private val routeCurrent: () -> Boolean,
) {
    private val active = AtomicBoolean(actualRouteCurrent())
    private val workerUntil = AtomicLong(0L)
    private val main = Handler(Looper.getMainLooper())
    private var used = false
    private var pending: FileTickets? = null
    private var tickets: FileTickets? = null
    private var generation = 0L
    private var timeout: Runnable? = null
    private var launcher: ActivityResultLauncher<Intent>? = null
    private lateinit var handoff: SingleFileMetadataHandoff
    private val gate = SingleFileRoundtripGate(
        currentScope = ::currentScope,
        retire = { if (::handoff.isInitialized) handoff.close() },
        initiallyResumed = false,
        nowMillis = SystemClock::elapsedRealtime,
    )

    init {
        handoff = SingleFileMetadataHandoff(
            resolver = AndroidSingleFileMetadataResolver(context.applicationContext) { workerScope() },
            currentScope = { currentScope() && gate.scope() },
            workerAllowed = ::workerScope,
        )
    }

    val registrationKey = "fenver-single-file-" + UUID.randomUUID().toString()
    var step by mutableStateOf(FileStep.Start)
        private set
    var registered by mutableStateOf(false)
        private set
    var resumed by mutableStateOf(false)
        private set
    var query by mutableStateOf("")
        private set
    var queryMode by mutableStateOf(FileQueryMode.Fragment)
        private set
    var metadata by mutableStateOf<SingleFileMetadata?>(null)
        private set
    var notice by mutableStateOf<FileNotice?>(null)
        private set

    private fun identityCurrent(): Boolean = route.identity.owner.isNotBlank() && Prefs.requestIdentity() == route.identity
    private fun actualRouteCurrent(): Boolean = try { route.isLive() && routeCurrent() && identityCurrent() }
        catch (_: RuntimeException) { false }
    private fun currentScope() = active.get() && route.isLive() && identityCurrent()
    private fun mainScope(): Boolean = currentScope() && actualRouteCurrent()
    private fun beforeDeadline() = SystemClock.elapsedRealtime() < workerUntil.get()
    private fun workerScope() = singleFileMetadataWorker.isWorker() && beforeDeadline() &&
        currentScope() && gate.workerScope()

    fun verifyRoute() { if (active.get() && !mainScope()) clear() }
    fun register(value: ActivityResultLauncher<Intent>) {
        if (active.get()) { launcher = value; registered = true }
    }
    fun registryUnavailable() = clear(FileNotice.Unavailable)
    private fun cancelTimeout() { timeout?.let(main::removeCallbacks); timeout = null }
    private fun deadline(delay: Long, vararg expected: FileStep) {
        cancelTimeout()
        val work = Runnable { if (active.get() && step in expected) clear(FileNotice.Expired) }
        timeout = work
        main.postDelayed(work, delay)
    }
    private fun workerDeadline(expected: FileStep) {
        workerUntil.set(SystemClock.elapsedRealtime() + FILE_WORKER_TIMEOUT)
        deadline(FILE_WORKER_TIMEOUT, expected)
    }

    // Retire before changing any presentation state; no OS persistence API is used.
    fun clear() = clear(FileNotice.Cancelled)
    private fun clear(reason: FileNotice) {
        active.set(false)
        workerUntil.set(0L)
        cancelTimeout()
        used = true
        pending = null
        tickets = null
        generation++
        gate.close()
        handoff.close()
        query = ""
        metadata = null
        if (step != FileStep.Cleared) notice = reason
        step = FileStep.Cleared
    }
    fun dispose() {
        clear()
        launcher = null
        registered = false
    }
    fun lifecycle(event: Lifecycle.Event) {
        verifyRoute()
        when (event) {
            Lifecycle.Event.ON_RESUME -> {
                resumed = true; gate.resumed()
                if (!gate.scope()) clear()
            }
            Lifecycle.Event.ON_PAUSE -> {
                resumed = false; gate.paused()
                if (!gate.scope()) clear()
            }
            Lifecycle.Event.ON_STOP -> {
                resumed = false; gate.stopped()
                if (!gate.scope()) clear()
            }
            Lifecycle.Event.ON_DESTROY -> { resumed = false; dispose() }
            else -> Unit
        }
    }
    fun available() = resumed && mainScope() && gate.scope()
    fun canApprove() = tickets?.let {
        available() && step == FileStep.Confirm && gate.canApproveMetadata(it.roundtrip)
    } == true

    fun selectFile() {
        if (step != FileStep.Start || used || !available() || !registered) return
        val intent = SingleFileMetadataPicker.newIntent(true) ?: run { clear(FileNotice.Unavailable); return }
        val actualLauncher = launcher ?: run { clear(FileNotice.Unavailable); return }
        val roundtrip = gate.begin(true) ?: run { clear(); return }
        val request = handoff.begin(true) ?: run { clear(); return }
        val both = FileTickets(roundtrip, request)
        used = true
        pending = both
        tickets = both
        if (!gate.markLaunched(roundtrip)) { clear(); return }
        step = FileStep.Picker
        deadline(FILE_PICKER_TIMEOUT, FileStep.Picker, FileStep.Confirm)
        try { actualLauncher.launch(intent) } catch (_: RuntimeException) { clear(FileNotice.Unavailable) }
    }

    /** No provider access, query, metadata display or automatic action here. */
    fun result(result: ActivityResult) {
        val both = pending ?: return
        pending = null
        if (step != FileStep.Picker || tickets !== both || !mainScope()) { clear(); return }
        val receipt = SingleFileMetadataPicker.result(result.resultCode, result.data)
        if (!gate.acceptReceipt(both.roundtrip, receipt != null) ||
            receipt == null || !handoff.accept(both.metadata, receipt)) {
            clear(FileNotice.Refused); return
        }
        step = FileStep.Confirm
    }

    /** Separate explicit approval before provider IPC, with bounded worker + timeout. */
    fun approve() {
        val both = tickets ?: return
        if (!canApprove() || !gate.approveMetadata(both.roundtrip, true)) { clear(); return }
        step = FileStep.Reading
        workerDeadline(FileStep.Reading)
        val submitted = singleFileMetadataWorker.tryExecute {
            val ready = try { handoff.complete(both.metadata, true) } catch (_: Exception) { false }
            main.post {
                if (active.get() && tickets === both && step == FileStep.Reading) {
                    val timely = beforeDeadline()
                    workerUntil.set(0L)
                    cancelTimeout()
                    when {
                        !timely -> clear(FileNotice.Expired)
                        !mainScope() -> clear()
                        !ready || !gate.metadataReady(both.roundtrip, ready) -> clear(FileNotice.Refused)
                        else -> step = FileStep.Ready
                    }
                }
            }
        }
        if (!submitted) clear(FileNotice.Busy)
    }

    fun edit(value: String) {
        if (step != FileStep.Ready || !available() || value.length > QUERY_LIMIT) return
        generation++
        query = value
        metadata = null
        notice = null
    }
    fun mode(value: FileQueryMode) {
        if (step != FileStep.Ready || !available()) return
        generation++
        queryMode = value
        metadata = null
        notice = null
    }

    fun search() {
        val both = tickets ?: return
        if (step != FileStep.Ready || !available() || !gate.canPublish(both.roundtrip)) { clear(); return }
        if (query.isBlank()) { metadata = null; notice = FileNotice.InvalidQuery; return }
        val request = when (queryMode) {
            FileQueryMode.Fragment -> SingleFileQuery(filenameFragment = query)
            FileQueryMode.Suffix -> SingleFileQuery(stemSuffix = query)
        }
        val requestGeneration = ++generation
        metadata = null
        notice = null
        step = FileStep.Searching
        workerDeadline(FileStep.Searching)
        val submitted = singleFileMetadataWorker.tryExecute {
            val result = try { handoff.search(both.metadata, request, true) }
                catch (_: Exception) { SingleFileSearchResult.NoAuthorizedScope }
            main.post {
                if (active.get() && tickets === both && generation == requestGeneration && step == FileStep.Searching) {
                    val timely = beforeDeadline()
                    workerUntil.set(0L)
                    cancelTimeout()
                    if (!timely) clear(FileNotice.Expired)
                    else if (!mainScope() || !gate.canPublish(both.roundtrip)) clear()
                    else when (result) {
                        is SingleFileSearchResult.Match -> { metadata = result.metadata; step = FileStep.Ready }
                        SingleFileSearchResult.NoMatch -> { notice = FileNotice.NoMatch; step = FileStep.Ready }
                        SingleFileSearchResult.InvalidQuery -> { notice = FileNotice.InvalidQuery; step = FileStep.Ready }
                        SingleFileSearchResult.NoAuthorizedScope -> clear(FileNotice.Refused)
                    }
                }
            }
        }
        if (!submitted) clear(FileNotice.Busy)
    }
}

@Composable
internal fun SingleFileMetadataDialog(
    routeToken: SingleFileMetadataRoute,
    routeCurrent: () -> Boolean,
    onClose: () -> Unit,
) {
    val context = LocalContext.current
    val owner = LocalLifecycleOwner.current
    val registry = LocalActivityResultRegistryOwner.current?.activityResultRegistry
    val latestRoute by rememberUpdatedState(routeCurrent)
    val mount = remember(routeToken, owner, registry) {
        SingleFileMetadataMount(context.applicationContext, routeToken) { latestRoute() }
    }
    DisposableEffect(mount, owner, registry) {
        val observer = LifecycleEventObserver { _, event -> mount.lifecycle(event) }
        val launcher = try {
            registry?.register(mount.registrationKey,
                ActivityResultContracts.StartActivityForResult()) { result -> mount.result(result) }
        } catch (_: RuntimeException) { null }
        if (launcher != null) mount.register(launcher) else mount.registryUnavailable()
        owner.lifecycle.addObserver(observer)
        onDispose {
            routeToken.retire()
            mount.dispose()
            owner.lifecycle.removeObserver(observer)
            launcher?.unregister()
        }
    }
    SideEffect { mount.verifyRoute() }
    fun close() { mount.clear(); onClose() }
    // Protect the private metadata surface without changing unrelated Activity
    // windows. The user explicitly opens the system picker from this page.
    Dialog(onDismissRequest = { close() },
        properties = DialogProperties(usePlatformDefaultWidth = false, dismissOnClickOutside = false,
            dismissOnBackPress = false, securePolicy = SecureFlagPolicy.SecureOn)) {
        val keyboard = LocalSoftwareKeyboardController.current
        BackHandler { close() }
        Column(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background)
            .safeDrawingPadding().imePadding()) {
            FenverTopBar("查找已选文件", onBack = { close() })
            Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(18.dp),
                verticalArrangement = Arrangement.spacedBy(14.dp)) {
                Text("只核对本次所选文件的名称、类型和大小，不扫描设备或其他应用，不读取内容、不发送附件，也不保存授权。",
                    style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
                when (mount.step) {
                    FileStep.Start -> FenverButton("选择一个文件", mount::selectFile,
                        enabled = mount.available() && mount.registered, modifier = Modifier.fillMaxWidth())
                    FileStep.Picker -> Text("等待系统选择结果…")
                    FileStep.Confirm -> {
                        Text("允许本次读取文件名称、类型和大小？", style = MaterialTheme.typography.titleMedium)
                        Text("核对结果仅在当前页面显示。退出、切换会话或退到后台时清除；不会领取持久权限。",
                            style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        FenverButton("允许读取元数据", mount::approve, enabled = mount.canApprove(),
                            modifier = Modifier.fillMaxWidth())
                    }
                    FileStep.Reading -> Text("正在核验读取权限…")
                    FileStep.Ready, FileStep.Searching -> {
                        val enabled = mount.step == FileStep.Ready && mount.available()
                        Text("按文件名查找", style = MaterialTheme.typography.titleMedium)
                        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            FenverButton("包含", { mount.mode(FileQueryMode.Fragment) },
                                kind = if (mount.queryMode == FileQueryMode.Fragment) FenverButtonKind.Primary else FenverButtonKind.Secondary,
                                enabled = enabled, modifier = Modifier.weight(1f))
                            FenverButton("末尾", { mount.mode(FileQueryMode.Suffix) },
                                kind = if (mount.queryMode == FileQueryMode.Suffix) FenverButtonKind.Primary else FenverButtonKind.Secondary,
                                enabled = enabled, modifier = Modifier.weight(1f))
                        }
                        FenverTextField(value = mount.query, onValueChange = mount::edit,
                            placeholder = if (mount.queryMode == FileQueryMode.Fragment) "记得的文件名片段" else "文件名末尾（不含扩展名）",
                            enabled = enabled)
                        FenverButton(if (mount.step == FileStep.Searching) "正在核对…" else "查找",
                            { keyboard?.hide(); mount.search() },
                            enabled = enabled && mount.query.isNotBlank(), modifier = Modifier.fillMaxWidth())
                        if (mount.available()) mount.metadata?.let { value ->
                            FenverSurface(modifier = Modifier.fillMaxWidth()) {
                                Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                    Text("匹配结果", style = MaterialTheme.typography.labelMedium,
                                        color = MaterialTheme.colorScheme.primary)
                                    Text(value.name, style = MaterialTheme.typography.titleMedium)
                                    Text("声明类型：${value.declaredMime ?: "未知"}")
                                    Text("大小：${value.sizeBytes?.let { "$it B" } ?: "未知"}")
                                }
                            }
                        }
                    }
                    FileStep.Cleared -> FenverButton("返回对话", { close() }, modifier = Modifier.fillMaxWidth())
                }
                if (mount.step == FileStep.Cleared || mount.available()) mount.notice?.let { notice ->
                    Text(when (notice) {
                        FileNotice.Cancelled -> "本次临时范围已清除。"
                        FileNotice.Unavailable -> "无法打开系统文件选择器，请返回后重试。"
                        FileNotice.Expired -> "本次操作已超时，临时范围已清除。"
                        FileNotice.Busy -> "读取服务暂时繁忙，临时范围已清除。"
                        FileNotice.Refused -> "未获得有效文件选择或读取权限，也可能是该文件来源暂不支持。"
                        FileNotice.NoMatch -> "未找到匹配的文件。仅核对本次所选文件。"
                        FileNotice.InvalidQuery -> "请输入有效的文件名片段。"
                    }, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
                if (mount.step != FileStep.Start && mount.step != FileStep.Cleared) {
                    FenverButton("清除本次授权", { keyboard?.hide(); mount.clear() },
                        kind = FenverButtonKind.Secondary, modifier = Modifier.fillMaxWidth())
                }
            }
        }
    }
}
