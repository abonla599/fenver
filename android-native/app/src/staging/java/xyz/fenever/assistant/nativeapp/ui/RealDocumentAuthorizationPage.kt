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
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.TimeZone
import java.util.UUID
import java.util.concurrent.atomic.AtomicBoolean
import xyz.fenever.assistant.nativeapp.BuildConfig
import xyz.fenever.assistant.nativeapp.Prefs
import xyz.fenever.assistant.nativeapp.RenewalIdentity
import xyz.fenever.assistant.nativeapp.StagingNetwork
import xyz.fenever.assistant.nativeapp.retrieval.B3FixtureMetadataResolver
import xyz.fenever.assistant.nativeapp.retrieval.DocumentSelectionSource
import xyz.fenever.assistant.nativeapp.retrieval.DormantRetrievalHandoff
import xyz.fenever.assistant.nativeapp.retrieval.DormantSafMetadataResolver
import xyz.fenever.assistant.nativeapp.retrieval.DormantSafPicker
import xyz.fenever.assistant.nativeapp.retrieval.ExactDocumentBatchResult
import xyz.fenever.assistant.nativeapp.retrieval.ExplicitPickerRoundtripGate
import xyz.fenever.assistant.nativeapp.retrieval.PickerRoundtripTicket
import xyz.fenever.assistant.nativeapp.retrieval.RetrievalHandoffTicket
import xyz.fenever.assistant.nativeapp.retrieval.RetrievalQuery
import xyz.fenever.assistant.nativeapp.retrieval.RetrievalSelectionKind
import xyz.fenever.assistant.nativeapp.retrieval.RetrievalSessionAuthority
import xyz.fenever.assistant.nativeapp.retrieval.SelectionResult

// Deliberately process-wide: a blocked provider cannot accumulate worker queues
// or threads by navigating away and repeatedly re-entering the staging test.
private val realMetadataWorker = B3BoundedMetadataWorker()
internal fun b3SharedMetadataWorker(): B3BoundedMetadataWorker = realMetadataWorker
private const val WORKER_DEADLINE_MILLIS = 15_000L
private const val PICKER_DEADLINE_MILLIS = 120_000L

private enum class DocumentTestStep { Start, Picker, Confirm, Reading, Scoped, Searching, Display, Cleared }
private data class PickerTickets(val lifecycle: PickerRoundtripTicket, val handoff: RetrievalHandoffTicket) {
    override fun toString() = "PickerTickets(redacted)"
}

/** One staging page mount/attempt. All visible state transitions run on main.
 * Provider work is separately approved and never runs in the activity callback.
 * No URI is returned to the UI, saved in a bundle or sent to a model. */
private class RealDocumentTestMount(
    context: Context, private val identity: RenewalIdentity,
    private val routeCurrent: () -> Boolean,
) {
    private val mounted = AtomicBoolean(true)
    private val routeLease = B3MountLease(actualRouteCurrent())
    private val main = Handler(Looper.getMainLooper())
    private val slot = B3SingleReceiptSlot<PickerTickets>()
    private val authority = RetrievalSessionAuthority(identity.owner, identity.server,
        "staging-b3-document-test", "isolated-settings-mount", identity.generation, Any())
    private lateinit var handoff: DormantRetrievalHandoff
    private val gate = ExplicitPickerRoundtripGate(
        currentScope = ::currentScope,
        retire = { if (::handoff.isInitialized) handoff.close() },
        initiallyResumed = false,
        nowMillis = android.os.SystemClock::elapsedRealtime,
    )
    init {
        handoff = DormantRetrievalHandoff(authority,
            currentAuthority = { authority.takeIf { currentScope() && gate.scope() } },
            resolver = B3FixtureMetadataResolver(DormantSafMetadataResolver(context.applicationContext)),
            workerAllowed = { realMetadataWorker.isWorker() && gate.workerScope() })
    }

    // Unique per mounted page, intentionally NOT rememberSaveable. A result for
    // an unregistered key cannot attach to a new attempt after navigation or recreation.
    val registrationKey = "fenver-stage-b3-" + UUID.randomUUID().toString()
    private var launcher: ActivityResultLauncher<Intent>? = null
    private var current: PickerTickets? = null
    private var timeout: Runnable? = null
    var step by mutableStateOf(DocumentTestStep.Start)
        private set
    var resumed by mutableStateOf(false)
        private set
    var registered by mutableStateOf(false)
        private set
    var display by mutableStateOf<B3FixtureDisplay?>(null)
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
        if (mounted.get() && !actualRouteCurrent()) clear()
    }

    fun register(value: ActivityResultLauncher<Intent>) {
        if (mounted.get()) { launcher = value; registered = true }
    }
    private fun cancelTimeout() { timeout?.let(main::removeCallbacks); timeout = null }
    private fun deadline(millis: Long, vararg expected: DocumentTestStep) {
        cancelTimeout()
        val action = Runnable { if (mounted.get() && step in expected) clear() }
        timeout = action
        main.postDelayed(action, millis)
    }
    // Cancellation invalidates only this application-side temporary lease. It
    // does not claim to revoke the OS's transient capability itself.
    fun clear() {
        routeLease.retire()
        cancelTimeout()
        slot.close(); current = null
        gate.close(); handoff.close()
        display = null
        step = DocumentTestStep.Cleared
    }
    fun dispose() {
        mounted.set(false)
        clear()
        launcher = null
        registered = false
    }
    fun onLifecycle(event: Lifecycle.Event) {
        verifyRoute()
        when (event) {
            Lifecycle.Event.ON_RESUME -> {
                resumed = true
                gate.resumed()
                if (!gate.scope()) clear()
            }
            Lifecycle.Event.ON_PAUSE -> {
                resumed = false
                gate.paused()
                if (!gate.scope()) clear()
            }
            Lifecycle.Event.ON_STOP -> {
                resumed = false
                gate.stopped()
                if (!gate.scope()) clear()
            }
            Lifecycle.Event.ON_DESTROY -> { resumed = false; dispose() }
            else -> Unit
        }
    }
    fun available(): Boolean = resumed && mainScopeCurrent() && gate.scope()
    fun canApproveMetadata(): Boolean = current?.let {
        available() && step == DocumentTestStep.Confirm && gate.canApproveMetadata(it.lifecycle)
    } == true

    /** Only this explicit UI action constructs and launches one exact-document request. */
    fun launchPicker() {
        if (step != DocumentTestStep.Start || !available() || !registered) return
        val intent = DormantSafPicker.newIntent(true) ?: run { clear(); return }
        val actualLauncher = launcher ?: run { clear(); return }
        val ticket = gate.begin(true) ?: run { clear(); return }
        val handoffTicket = handoff.begin(RetrievalSelectionKind.PICK, true) ?: run { clear(); return }
        val both = PickerTickets(ticket, handoffTicket)
        if (!slot.arm(both) || !gate.markLaunched(ticket)) { clear(); return }
        current = both
        step = DocumentTestStep.Picker
        deadline(PICKER_DEADLINE_MILLIS, DocumentTestStep.Picker, DocumentTestStep.Confirm)
        try { actualLauncher.launch(intent) } catch (_: RuntimeException) { clear() }
    }

    /** Metadata-free callback. Exact single picker parser rejects contradictory
     * clips, prefix grants, cancellation or malformed data. No query in callback. */
    fun onResult(result: ActivityResult) {
        val both = slot.take() ?: return
        if (step != DocumentTestStep.Picker || current !== both || !mainScopeCurrent()) { clear(); return }
        val one = DormantSafPicker.result(result.resultCode, result.data)
        val envelope = one?.let { ExactDocumentBatchResult.validate(DocumentSelectionSource.OPEN_DOCUMENT, listOf(it)) }
        if (!gate.acceptReceipt(both.lifecycle, envelope != null) ||
            !handoff.accept(both.handoff, envelope)) { clear(); return }
        // Keep the original picker deadline through the confirmation screen.
        step = DocumentTestStep.Confirm
    }

    /** Separate user attestation and explicit permission to read metadata only. */
    fun approveMetadata() {
        val both = current ?: return
        if (!canApproveMetadata() || !gate.approveMetadata(both.lifecycle, true)) { clear(); return }
        step = DocumentTestStep.Reading
        deadline(WORKER_DEADLINE_MILLIS, DocumentTestStep.Reading)
        val submitted = realMetadataWorker.tryExecute {
            val ready = try {
                val value = handoff.complete(both.handoff, true)
                value is SelectionResult.Ready && value.count == 1
            } catch (_: Exception) { false }
            main.post {
                if (mounted.get() && current === both && step == DocumentTestStep.Reading) {
                    cancelTimeout()
                    if (!ready || !mainScopeCurrent() || !gate.metadataReady(both.lifecycle, ready)) clear()
                    else step = DocumentTestStep.Scoped
                }
            }
        }
        if (!submitted) clear()
    }

    /** One fixed local query, never arbitrary user input. A name match is a test
     * convention only. Unknown/wrong names and revoked grants fail without display. */
    fun searchFixture() {
        val both = current ?: return
        if (step != DocumentTestStep.Scoped || !available() || !gate.canPublish(both.lifecycle)) { clear(); return }
        step = DocumentTestStep.Searching
        deadline(WORKER_DEADLINE_MILLIS, DocumentTestStep.Searching)
        val submitted = realMetadataWorker.tryExecute {
            val result = try {
                b3FixtureDisplay(handoff.search(RetrievalQuery(filenameFragment = B3_FIXTURE_STEM)))
            } catch (_: Exception) { null }
            main.post {
                if (mounted.get() && current === both && step == DocumentTestStep.Searching) {
                    cancelTimeout()
                    if (result == null || !mainScopeCurrent() || !gate.canPublish(both.lifecycle)) clear()
                    else { display = result; step = DocumentTestStep.Display }
                }
            }
        }
        if (!submitted) clear()
    }
}

@Composable
internal fun RealDocumentAuthorizationPage(routeToken: Any, identity: RenewalIdentity,
    routeCurrent: () -> Boolean, onBack: () -> Unit, onClose: () -> Unit) {
    val context = LocalContext.current
    val owner = LocalLifecycleOwner.current
    val registry = LocalActivityResultRegistryOwner.current?.activityResultRegistry
    val latestRoute by rememberUpdatedState(routeCurrent)
    val mount = remember(routeToken, identity, owner, registry) {
        RealDocumentTestMount(context.applicationContext, identity) { latestRoute() }
    }
    DisposableEffect(mount, owner, registry) {
        val observer = LifecycleEventObserver { _, event -> mount.onLifecycle(event) }
        val launcher = try {
            registry?.register(mount.registrationKey,
                ActivityResultContracts.StartActivityForResult()) { result -> mount.onResult(result) }
        } catch (_: RuntimeException) { null }
        if (launcher != null) mount.register(launcher) else mount.clear()
        owner.lifecycle.addObserver(observer)
        onDispose {
            owner.lifecycle.removeObserver(observer)
            mount.dispose()
            launcher?.unregister()
        }
    }
    SideEffect { mount.verifyRoute() }
    BackHandler { mount.clear(); onBack() }
    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text("真实系统授权验证（仅测试文档）", style = MaterialTheme.typography.titleLarge)
        Text("仅用于独立测试环境。请先自行制作一个名为 Fenver-B3-Test 的虚构测试文档（可有文件扩展名），不得选取个人资料。名称只是测试约定，不能证明资料来源。",
            style = MaterialTheme.typography.bodyMedium)
        Text("系统选择器只选一个具体文档；本应用仅临时核验读取授权并读取名称、类型、大小和修改日期，不读取文件内容、不打开、不保存 URI、不上传。切换账号、退出或普通退后台即清除本应用的临时授权。",
            style = MaterialTheme.typography.bodySmall)
        when (mount.step) {
            DocumentTestStep.Start -> FenverButton("选择我自行制作的测试文档", mount::launchPicker,
                enabled = mount.available() && mount.registered, modifier = Modifier.fillMaxWidth())
            DocumentTestStep.Picker -> Text("等待本次系统选择结果；未读取任何元数据。")
            DocumentTestStep.Confirm -> {
                Text("已收到单个选择结果，尚未读取元数据。再次确认这只是你自行制作的虚构测试文档。")
                FenverButton("确认仅读取本次测试文档元数据", mount::approveMetadata,
                    enabled = mount.canApproveMetadata(), modifier = Modifier.fillMaxWidth())
            }
            DocumentTestStep.Reading -> Text("正在核验本次临时授权及读取所选文档元数据…")
            DocumentTestStep.Scoped -> {
                Text("本次单文档元数据范围已确认，不会自动打开或检索其他资料。")
                FenverButton("按固定测试名检索本次授权", mount::searchFixture,
                    enabled = mount.available(), modifier = Modifier.fillMaxWidth())
            }
            DocumentTestStep.Searching -> Text("正在复验授权并在本地检索固定测试名…")
            DocumentTestStep.Display -> if (mount.available()) mount.display?.let { value ->
                Text("仅本次授权的固定测试文档（不证明文件来源）")
                Text("名称：${value.name}")
                Text("声明类型：${value.type?.name ?: "未知"}")
                Text("大小：${value.sizeBytes?.let { "$it B" } ?: "未知"}")
                val modified = value.modifiedAtMillis?.let {
                    SimpleDateFormat("yyyy-MM-dd HH:mm:ss 'UTC'", Locale.ROOT).apply {
                        timeZone = TimeZone.getTimeZone("UTC")
                    }.format(Date(it))
                } ?: "未知"
                Text("修改日期：$modified")
            }
            DocumentTestStep.Cleared -> Text("未获得有效测试范围或测试已结束，临时资料已清除。返回后重新进入才可再次选择。")
        }
        if (mount.step != DocumentTestStep.Start && mount.step != DocumentTestStep.Cleared) {
            FenverButton("撤销本次应用内授权并清除", mount::clear, kind = FenverButtonKind.Secondary,
                modifier = Modifier.fillMaxWidth())
        }
        FenverButton("返回合成设备验证", { mount.clear(); onBack() },
            kind = FenverButtonKind.Secondary, modifier = Modifier.fillMaxWidth())
        FenverButton("退出测试", { mount.clear(); if (routeCurrent()) onClose() },
            kind = FenverButtonKind.Ghost, modifier = Modifier.fillMaxWidth())
    }
}
