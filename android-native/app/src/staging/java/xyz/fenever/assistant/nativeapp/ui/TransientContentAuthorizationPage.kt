package xyz.fenever.assistant.nativeapp.ui

import android.content.Context
import android.content.Intent
import android.os.Handler
import android.os.Looper
import androidx.activity.compose.BackHandler
import androidx.activity.compose.LocalActivityResultRegistryOwner
import androidx.activity.result.ActivityResult
import androidx.activity.result.ActivityResultLauncher
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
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
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import java.util.UUID
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicLong
import xyz.fenever.assistant.nativeapp.BuildConfig
import xyz.fenever.assistant.nativeapp.Prefs
import xyz.fenever.assistant.nativeapp.RenewalIdentity
import xyz.fenever.assistant.nativeapp.StagingNetwork
import xyz.fenever.assistant.nativeapp.retrieval.ExplicitPickerRoundtripGate
import xyz.fenever.assistant.nativeapp.retrieval.PickerRoundtripTicket
import xyz.fenever.assistant.nativeapp.retrieval.TransientContentMode
import xyz.fenever.assistant.nativeapp.retrieval.TransientContentParse
import xyz.fenever.assistant.nativeapp.retrieval.TransientContentPicker
import xyz.fenever.assistant.nativeapp.retrieval.TransientContentTicket
import xyz.fenever.assistant.nativeapp.retrieval.TransientContentHandoff
import xyz.fenever.assistant.nativeapp.retrieval.AndroidTransientContentMetadataResolver
import xyz.fenever.assistant.nativeapp.retrieval.SelectedDocumentMetadata
import xyz.fenever.assistant.nativeapp.retrieval.isB3FixtureName

// Shared with strict SAF: a hung provider cannot accumulate workers across the two mounts.
private val compatMetadataWorker = b3SharedMetadataWorker()
private const val WORKER_DEADLINE_MILLIS = 15_000L
private const val PICKER_DEADLINE_MILLIS = 120_000L

private enum class CompatDocumentTestStep { Start, Picker, Confirm, Reading, Scoped, Searching, Display, Cleared }
// Fixed stage-only reason codes. No provider, URI, filename, exception text,
// flags, identity, or response contents may enter these diagnostics.
private enum class CompatMountRefusal {
    USER_CLEARED, ROUTE_SCOPE, REGISTRY_UNAVAILABLE, PICKER_TIMEOUT, WORKER_TIMEOUT,
    LIFECYCLE_RESUME, LIFECYCLE_PAUSE, LIFECYCLE_STOP, DISPOSED,
    PICKER_UNAVAILABLE, GATE_BEGIN, HANDOFF_BEGIN, RECEIPT_SLOT, GATE_LAUNCH,
    LAUNCH_FAILED, CALLBACK_SCOPE, GATE_RECEIPT, HANDOFF_REJECTED,
    CONFIRM_SCOPE, METADATA_REFUSED, METADATA_SCOPE, GATE_METADATA,
    SEARCH_SCOPE, SEARCH_REFUSED, GATE_SEARCH, WORKER_BUSY
}
private data class CompatPickerTickets(val lifecycle: PickerRoundtripTicket, val handoff: TransientContentTicket) {
    override fun toString() = "CompatPickerTickets(redacted)"
}

/** One staging page mount/attempt. All visible state transitions run on main.
 * Provider work is separately approved and never runs in the activity callback.
 * No URI is returned to the UI, saved in a bundle or sent to a model. */
private class TransientContentTestMount(
    context: Context, private val identity: RenewalIdentity,
    private val mode: TransientContentMode,
    private val routeCurrent: () -> Boolean,
) {
    private val mounted = AtomicBoolean(true)
    private val workerUntil = AtomicLong(0L)
    private val routeLease = B3MountLease(actualRouteCurrent())
    private val main = Handler(Looper.getMainLooper())
    private val slot = B3SingleReceiptSlot<CompatPickerTickets>()
    private lateinit var handoff: TransientContentHandoff
    private val gate = ExplicitPickerRoundtripGate(
        currentScope = ::currentScope,
        retire = { if (::handoff.isInitialized) handoff.close() },
        initiallyResumed = false,
        nowMillis = android.os.SystemClock::elapsedRealtime,
    )
    init {
        handoff = TransientContentHandoff(
            resolver = AndroidTransientContentMetadataResolver(context.applicationContext, mode = mode) { currentScope() && gate.workerScope() && compatMetadataWorker.isWorker() && workerDeadlineLive() },
            currentScope = { currentScope() && gate.scope() },
            workerAllowed = { compatMetadataWorker.isWorker() && workerDeadlineLive() && gate.workerScope() },
            mode = mode)
    }

    // Unique per mounted page, intentionally NOT rememberSaveable. A result for
    // an unregistered key cannot attach to a new attempt after navigation or recreation.
    val registrationKey = (if (mode == TransientContentMode.CHOOSER_COMPAT)
        "fenver-stage-b3-chooser-content-" else "fenver-stage-b3-get-content-") + UUID.randomUUID().toString()
    private var launcher: ActivityResultLauncher<Intent>? = null
    private var current: CompatPickerTickets? = null
    private var timeout: Runnable? = null
    var step by mutableStateOf(CompatDocumentTestStep.Start)
        private set
    var resumed by mutableStateOf(false)
        private set
    var registered by mutableStateOf(false)
        private set
    var display by mutableStateOf<SelectedDocumentMetadata?>(null)
        private set

    // Only assigned from fixed typed reasons; first refusal is sticky for this
    // mount so a later resume/disposal cannot hide the diagnostic.
    var refusalCode by mutableStateOf<String?>(null)
        private set

    // The parent route callback owns Compose/main-only navigation state. Workers
    // read only the mount's irrevocable route lease and synchronized identity,
    // never call that callback or wait for the main dispatcher. All explicit
    // exits retire before navigation, disposal closes the lease, and actual
    // current route is checked on main again before any publication.
    private fun identityCurrent(): Boolean = BuildConfig.STAGING_ONLY &&
        identity.owner.isNotBlank() && Prefs.requestIdentity() == identity &&
        StagingNetwork.origin?.let { StagingNetwork.permits(it) } == true
    private fun actualRouteCurrent(): Boolean = try { routeCurrent() && identityCurrent() }
        catch (_: RuntimeException) { false }
    private fun currentScope(): Boolean = mounted.get() && routeLease.isLive() && identityCurrent()
    private fun mainScopeCurrent(): Boolean = currentScope() && routeLease.allowsPublication(actualRouteCurrent())
    fun verifyRoute() {
        if (mounted.get() && !actualRouteCurrent()) refuse(CompatMountRefusal.ROUTE_SCOPE)
    }

    fun register(value: ActivityResultLauncher<Intent>) {
        if (mounted.get()) { launcher = value; registered = true }
    }
    private fun workerDeadlineLive(): Boolean = android.os.SystemClock.elapsedRealtime() < workerUntil.get()
    private fun beginWorkerDeadline(vararg expected: CompatDocumentTestStep) {
        workerUntil.set(android.os.SystemClock.elapsedRealtime() + WORKER_DEADLINE_MILLIS)
        deadline(WORKER_DEADLINE_MILLIS, *expected)
    }
    private fun cancelTimeout() { timeout?.let(main::removeCallbacks); timeout = null }
    private fun deadline(millis: Long, vararg expected: CompatDocumentTestStep) {
        cancelTimeout()
        val action = Runnable {
            if (mounted.get() && step in expected) refuse(
                if (millis == PICKER_DEADLINE_MILLIS) CompatMountRefusal.PICKER_TIMEOUT
                else CompatMountRefusal.WORKER_TIMEOUT)
        }
        timeout = action
        main.postDelayed(action, millis)
    }
    // Cancellation invalidates only this application-side temporary lease. It
    // does not claim to revoke the OS's transient capability itself.
    fun clear() = refuse(CompatMountRefusal.USER_CLEARED)
    fun registryUnavailable() = refuse(CompatMountRefusal.REGISTRY_UNAVAILABLE)
    private fun refuse(reason: CompatMountRefusal) = clearWithCode("HOST_" + reason.name)
    private fun refuse(reason: TransientContentParse.Refused) = clearWithCode("RECEIPT_" + reason.diagnosticCode())
    private fun clearWithCode(code: String) {
        routeLease.retire()
        workerUntil.set(0L)
        cancelTimeout()
        slot.close(); current = null
        gate.close(); handoff.close()
        display = null
        if (refusalCode == null) refusalCode = code
        step = CompatDocumentTestStep.Cleared
    }
    fun dispose() {
        mounted.set(false)
        refuse(CompatMountRefusal.DISPOSED)
        launcher = null
        registered = false
    }
    fun onLifecycle(event: Lifecycle.Event) {
        verifyRoute()
        when (event) {
            Lifecycle.Event.ON_RESUME -> {
                resumed = true
                gate.resumed()
                if (!gate.scope()) refuse(CompatMountRefusal.LIFECYCLE_RESUME)
            }
            Lifecycle.Event.ON_PAUSE -> {
                resumed = false
                gate.paused()
                if (!gate.scope()) refuse(CompatMountRefusal.LIFECYCLE_PAUSE)
            }
            Lifecycle.Event.ON_STOP -> {
                resumed = false
                gate.stopped()
                if (!gate.scope()) refuse(CompatMountRefusal.LIFECYCLE_STOP)
            }
            Lifecycle.Event.ON_DESTROY -> { resumed = false; dispose() }
            else -> Unit
        }
    }
    fun available(): Boolean = resumed && mainScopeCurrent() && gate.scope()
    fun canApproveMetadata(): Boolean = current?.let {
        available() && step == CompatDocumentTestStep.Confirm && gate.canApproveMetadata(it.lifecycle)
    } == true

    /** Only this explicit UI action constructs and launches one transient-content request. */
    fun launchPicker() {
        if (step != CompatDocumentTestStep.Start || !available() || !registered) return
        val intent = TransientContentPicker.newIntent(true, mode) ?: run { refuse(CompatMountRefusal.PICKER_UNAVAILABLE); return }
        val actualLauncher = launcher ?: run { refuse(CompatMountRefusal.REGISTRY_UNAVAILABLE); return }
        val ticket = gate.begin(true) ?: run { refuse(CompatMountRefusal.GATE_BEGIN); return }
        val handoffTicket = handoff.begin(true) ?: run { refuse(CompatMountRefusal.HANDOFF_BEGIN); return }
        val both = CompatPickerTickets(ticket, handoffTicket)
        if (!slot.arm(both)) { refuse(CompatMountRefusal.RECEIPT_SLOT); return }
        if (!gate.markLaunched(ticket)) { refuse(CompatMountRefusal.GATE_LAUNCH); return }
        current = both
        step = CompatDocumentTestStep.Picker
        deadline(PICKER_DEADLINE_MILLIS, CompatDocumentTestStep.Picker, CompatDocumentTestStep.Confirm)
        try { actualLauncher.launch(intent) } catch (_: RuntimeException) { refuse(CompatMountRefusal.LAUNCH_FAILED) }
    }

    /** Metadata-free callback. Transient single picker parser rejects contradictory
     * clips, prefix grants, cancellation or malformed data. No query in callback. */
    fun onResult(result: ActivityResult) {
        val both = slot.take() ?: return
        if (step != CompatDocumentTestStep.Picker || current !== both || !mainScopeCurrent()) {
            refuse(CompatMountRefusal.CALLBACK_SCOPE); return
        }
        val parsed = TransientContentPicker.resultDiagnostic(result.resultCode, result.data, mode)
        val gateAccepted = gate.acceptReceipt(both.lifecycle, parsed is TransientContentParse.Accepted)
        when (parsed) {
            is TransientContentParse.Refused -> { refuse(parsed); return }
            is TransientContentParse.Accepted -> {
                if (!gateAccepted) { refuse(CompatMountRefusal.GATE_RECEIPT); return }
                if (!handoff.accept(both.handoff, parsed.receipt)) {
                    refuse(CompatMountRefusal.HANDOFF_REJECTED); return
                }
            }
        }
        // Keep the original picker deadline through the confirmation screen.
        step = CompatDocumentTestStep.Confirm
    }

    /** Separate user attestation and explicit permission to read metadata only. */
    fun approveMetadata() {
        val both = current ?: return
        if (!canApproveMetadata() || !gate.approveMetadata(both.lifecycle, true)) { refuse(CompatMountRefusal.CONFIRM_SCOPE); return }
        step = CompatDocumentTestStep.Reading
        beginWorkerDeadline(CompatDocumentTestStep.Reading)
        val submitted = compatMetadataWorker.tryExecute {
            val ready = try {
                handoff.complete(both.handoff, true)
            } catch (_: Exception) { false }
            main.post {
                if (mounted.get() && current === both && step == CompatDocumentTestStep.Reading) {
                    val withinDeadline = workerDeadlineLive()
                    workerUntil.set(0L)
                    cancelTimeout()
                    when {
                        !withinDeadline -> refuse(CompatMountRefusal.WORKER_TIMEOUT)
                        !ready -> refuse(CompatMountRefusal.METADATA_REFUSED)
                        !mainScopeCurrent() -> refuse(CompatMountRefusal.METADATA_SCOPE)
                        !gate.metadataReady(both.lifecycle, ready) -> refuse(CompatMountRefusal.GATE_METADATA)
                        else -> step = CompatDocumentTestStep.Scoped
                    }
                }
            }
        }
        if (!submitted) refuse(CompatMountRefusal.WORKER_BUSY)
    }

    /** One fixed local query, never arbitrary user input. A name match is a test
     * convention only. Unknown/wrong names and revoked grants fail without display. */
    fun searchFixture() {
        val both = current ?: return
        if (step != CompatDocumentTestStep.Scoped || !available() || !gate.canPublish(both.lifecycle)) { refuse(CompatMountRefusal.SEARCH_SCOPE); return }
        step = CompatDocumentTestStep.Searching
        beginWorkerDeadline(CompatDocumentTestStep.Searching)
        val submitted = compatMetadataWorker.tryExecute {
            val result = try {
                handoff.searchFixture(both.handoff, true)?.takeIf {
                    isB3FixtureName(it.displayName) &&
                        (mode == TransientContentMode.DIRECT ||
                            (it.displayName == "Fenver-B3-Test.txt" && it.mimeType == "text/plain"))
                }
            } catch (_: Exception) { null }
            main.post {
                if (mounted.get() && current === both && step == CompatDocumentTestStep.Searching) {
                    val withinDeadline = workerDeadlineLive()
                    workerUntil.set(0L)
                    cancelTimeout()
                    when {
                        !withinDeadline -> refuse(CompatMountRefusal.WORKER_TIMEOUT)
                        result == null -> refuse(CompatMountRefusal.SEARCH_REFUSED)
                        !mainScopeCurrent() -> refuse(CompatMountRefusal.SEARCH_SCOPE)
                        !gate.canPublish(both.lifecycle) -> refuse(CompatMountRefusal.GATE_SEARCH)
                        else -> { display = result; step = CompatDocumentTestStep.Display }
                    }
                }
            }
        }
        if (!submitted) refuse(CompatMountRefusal.WORKER_BUSY)
    }
}

@Composable
internal fun TransientContentAuthorizationPage(routeToken: Any, identity: RenewalIdentity,
    routeCurrent: () -> Boolean, onBack: () -> Unit, onClose: () -> Unit,
    mode: TransientContentMode = TransientContentMode.DIRECT) {
    val context = LocalContext.current
    val owner = LocalLifecycleOwner.current
    val registry = LocalActivityResultRegistryOwner.current?.activityResultRegistry
    val latestRoute by rememberUpdatedState(routeCurrent)
    val mount = remember(routeToken, identity, owner, registry, mode) {
        TransientContentTestMount(context.applicationContext, identity, mode) { latestRoute() }
    }
    DisposableEffect(mount, owner, registry) {
        val observer = LifecycleEventObserver { _, event -> mount.onLifecycle(event) }
        val launcher = try {
            registry?.register(mount.registrationKey,
                ActivityResultContracts.StartActivityForResult()) { result -> mount.onResult(result) }
        } catch (_: RuntimeException) { null }
        if (launcher != null) mount.register(launcher) else mount.registryUnavailable()
        owner.lifecycle.addObserver(observer)
        onDispose {
            owner.lifecycle.removeObserver(observer)
            mount.dispose()
            launcher?.unregister()
        }
    }
    SideEffect { mount.verifyRoute() }
    BackHandler { mount.clear(); onBack() }
    val chooser = mode == TransientContentMode.CHOOSER_COMPAT
    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        if (chooser) {
            Text("系统应用选择兼容验证（独立测试）", style = MaterialTheme.typography.titleLarge)
            Text("仅用于独立测试环境。请选择自行制作的虚构文本文件 Fenver-B3-Test.txt，不得选取个人资料。文件名称只是测试约定，不证明资料来源。", style = MaterialTheme.typography.bodyMedium)
            Text("由你明确选择系统处理应用及一个测试文本文件，不替代原 SAF 或直接 GET_CONTENT 验证，不证明资料来自本地。即使系统提供可持久化授权选项，本应用也不会领取持久权限或保存 URI；写入及前缀授权一律拒绝。再次确认后只核验本次临时读取权限并获取名称、声明类型和大小。不会读取文件内容、打开、保存 URI 或上传。退出、切换账号或普通退后台即清除应用内临时范围。", style = MaterialTheme.typography.bodySmall)
        } else {
            Text("临时内容选择兼容验证（独立测试）", style = MaterialTheme.typography.titleLarge)
            Text("仅用于独立测试环境。请先自行制作一个名为 Fenver-B3-Test 的虚构测试文档（可有文件扩展名），不得选取个人资料。名称只是测试约定，不能证明资料来源。",
                style = MaterialTheme.typography.bodyMedium)
            Text("这是独立的 GET_CONTENT 选择方式，不替代原 SAF 验证，不证明资料来自本地。只选一个测试文档；确认后仅核验本次选择 URI 的临时读取权限并获取名称、声明类型和大小，不读取内容、不打开、不保存 URI、不上传。切换账号、退出或普通退后台即清除本应用的临时范围。",
                style = MaterialTheme.typography.bodySmall)
        }
        when (mount.step) {
            CompatDocumentTestStep.Start -> FenverButton(
                if (chooser) "通过系统选择器挑选测试文本文件" else "临时选择我自行制作的测试文档", mount::launchPicker,
                enabled = mount.available() && mount.registered, modifier = Modifier.fillMaxWidth())
            CompatDocumentTestStep.Picker -> Text("等待本次系统选择结果；未读取任何元数据。")
            CompatDocumentTestStep.Confirm -> {
                Text(if (chooser) "已收到单个选择结果，尚未读取元数据；即使系统提供可持久化授权选项，本应用也不会领取持久权限或保存 URI。再次确认这是你自行制作的虚构文本文件 Fenver-B3-Test.txt。" else
                    "已收到单个选择结果，尚未读取元数据。再次确认这只是你自行制作的虚构测试文档。")
                FenverButton("确认仅读取本次测试文档元数据", mount::approveMetadata,
                    enabled = mount.canApproveMetadata(), modifier = Modifier.fillMaxWidth())
            }
            CompatDocumentTestStep.Reading -> Text("正在核验本次临时授权及读取所选文档元数据…")
            CompatDocumentTestStep.Scoped -> {
                Text("本次单文档元数据范围已确认，不会自动打开或检索其他资料。")
                FenverButton("按固定测试名检索本次授权", mount::searchFixture,
                    enabled = mount.available(), modifier = Modifier.fillMaxWidth())
            }
            CompatDocumentTestStep.Searching -> Text("正在复验授权并在本地检索固定测试名…")
            CompatDocumentTestStep.Display -> if (mount.available()) mount.display?.let { value ->
                Text("仅本次临时选择的固定测试文档（不证明文件来源）")
                Text("名称：${value.displayName}")
                Text("声明类型：${value.mimeType ?: "未知"}")
                Text("大小：${value.sizeBytes?.let { "$it B" } ?: "未知"}")
                Text("修改日期：未知")
            }
            CompatDocumentTestStep.Cleared -> {
                Text("未获得有效测试范围或测试已结束，临时资料已清除。返回后重新进入才可再次选择。")
                mount.refusalCode?.let { Text("测试状态码：$it", style = MaterialTheme.typography.bodySmall) }
            }
        }
        if (mount.step != CompatDocumentTestStep.Start && mount.step != CompatDocumentTestStep.Cleared) {
            FenverButton("撤销本次应用内授权并清除", mount::clear, kind = FenverButtonKind.Secondary,
                modifier = Modifier.fillMaxWidth())
        }
        FenverButton("返回合成设备验证", { mount.clear(); onBack() },
            kind = FenverButtonKind.Secondary, modifier = Modifier.fillMaxWidth())
        FenverButton("退出测试", { mount.clear(); if (routeCurrent()) onClose() },
            kind = FenverButtonKind.Ghost, modifier = Modifier.fillMaxWidth())
    }
}
