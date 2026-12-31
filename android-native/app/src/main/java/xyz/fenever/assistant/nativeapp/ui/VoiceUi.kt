package xyz.fenever.assistant.nativeapp.ui

import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.graphics.Rect
import android.os.Bundle
import android.os.SystemClock
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.view.View
import android.view.ViewTreeObserver
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.Stable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlin.math.abs

/* 按住说话：空输入框上长按启动系统语音识别，松手把识别文字直接发出，按住时
 * 上滑进取消区。识别走 SpeechRecognizer（免弹窗的边说边出字），设备上没有识别
 * 服务时退化为状态条提示。第 12 轮起录音界面是豆包式全屏接管（VoiceScreen）。 */

/** 「语音自检」的一次快照（第 19 轮）：设备有没有识别服务、现在绑的哪个引擎、
 *  麦克风授权给没给、最近一次失败长什么样。四个问题各占一行，界面只管照着说人话。
 *  这是只读诊断——不读声音、不存声音、不改任何设置。 */
data class VoiceCheckup(
    val recognizerAvailable: Boolean,
    val manualEngine: ComponentName?,
    val enginePkg: String?,
    val engineLabel: String?,
    val candidateCount: Int,
    val micGranted: Boolean,
    val lastErrorCode: Int?,
    val lastErrorWords: String,
)

/** 一次识别会话的状态容器。回调都在主线程（SpeechRecognizer 的约定）。 */
@Stable
class VoiceRecorder(context: Context) {
    private val appCtx = context.applicationContext
    val available: Boolean = SpeechRecognizer.isRecognitionAvailable(appCtx)

    var listening by mutableStateOf(false); private set
    /** Draining a final-only recognizer is not a recording UI state. */
    var finalizing by mutableStateOf(false); private set
    var heard by mutableStateOf(""); private set
    var level by mutableFloatStateOf(0.15f); private set
    var onFinal: ((String) -> Unit)? = null
    // A late text-only result is NEVER a new send; the host retains it as an editable draft.
    var onDeferredFinal: ((String, String?) -> Unit)? = null
    var onError: ((String) -> Unit)? = null
    // 权限明明给了、识别服务还是回"权限不足"（部分 ROM 的识别服务查的是它自己的
    // 录音授权）：这时候喊用户"去系统设置"是误导。交给接线方说人话兜底——
    // 2026-09-28 第 3 轮真机反馈后不再自动拉系统语音界面（它会弹服务自己的
    // 白框错误「似乎出错了呢(2)」），只给一句日常提示。
    var onMicServiceDenied: (() -> Unit)? = null
    // 引擎层面的死亡错误（第 6 轮真机反馈）：默认「系统语音引擎」一长按就回
    // 11=SERVER_TERMINATED、系统语音界面弹白框「似乎出错了呢(2)」——那是引擎
    // 连不上**它自己的**服务器，跟麦克风权限无关，再开权限也没用。把错码交给
    // 接线方：它决定自动轮换下一个引擎，还是弹「换个语音引擎」让用户挑。
    var onEngineDead: ((Int) -> Unit)? = null
    // 手动指定的识别引擎（下次新建识别器时生效）；null = 跟随系统默认。
    var engine: ComponentName? = null
    // 第 19 轮（小米真机：「虽然我同意了他对我的话筒权限，但是长按输入框还是不能
    // 接收到声音」）：用户说不出卡在哪一层，我们也答不上来——从这一轮起把引擎回的
    // 真实错码留下来，交给「语音自检」逐层摊开：设备有没有识别服务、跑的是哪个引擎、
    // 麦克风授权、上一次失败长什么样。只记一个整数，不记声音。
    var lastErrorCode by mutableStateOf<Int?>(null); private set

    private var keepSend = true
    private var holding = false        // 手指是否还按着：错误自动重试只发生在按住期间
    private var speechStarted = false // Do not restart an utterance that has already begun.
    private val attempts = VoiceAttemptGate()
    // 第 13 轮（用户点名「还没松手就发送了」）：手指还按着时引擎提前回了终包/
    // 提前报错——绝不当场发送、绝不当场退场，把结果暂存这里，UI 原地留住，
    // 等松手的 finish() 一次性收尾。松手发送是铁律。
    private var pending: String? = null
    private var pendingError: Int? = null
    private var rec: SpeechRecognizer? = null
    private val mainHandler = android.os.Handler(android.os.Looper.getMainLooper())
    // 第 13 轮第二道保险：万一抬手事件整个没送进手势循环（ROM 抽风吞事件），
    // finally 兜底也够不着——会话硬顶闹钟到点无条件收尾，UI 绝不挂死过夜。
    // 松手时有字仍立即发送、UI 立即退出。只有当前 binder 从未给出文字时，
    // 才允许极短的无 UI 尾包读取，避免只在 stopListening 后提供终包的服务被直接取消。
    private var watchdog: Runnable? = null
    private var finalTimeout: Runnable? = null
    private var retryStart: Runnable? = null
    // A new recognizer ticket never extends the original physical press.
    private var pressDeadlineMs = 0L

    private fun clearRetryStart() {
        retryStart?.let { mainHandler.removeCallbacks(it) }
        retryStart = null
    }

    private fun clearFinalTimeout() {
        finalTimeout?.let { mainHandler.removeCallbacks(it) }
        finalTimeout = null
    }

    private fun clearWatchdog() {
        watchdog?.let { mainHandler.removeCallbacks(it) }
        watchdog = null
    }

    @Suppress("DEPRECATION")
    fun start() {
        if (listening || finalizing || !available) return
        val ticket = attempts.begin() ?: return
        listening = true; holding = true; heard = ""; level = 0.15f; keepSend = true
        pending = null; pendingError = null
        pressDeadlineMs = SystemClock.uptimeMillis() + MAX_SESSION_MS
        startAttempt(ticket)
    }

    /** The listener belongs to one new recognizer; never relabel delayed callbacks. */
    @Suppress("DEPRECATION")
    private fun startAttempt(ticket: VoiceAttemptGate.Ticket) {
        if (!attempts.accepts(ticket)) return
        // If the main queue was busy beyond the press deadline, close before
        // creating a recorder, even if the retry callback is dispatched first.
        armWatchdog(ticket)
        if (!attempts.accepts(ticket)) return
        // Permission may disappear between the gesture and a service retry.
        if (!requireMicForPress()) return
        speechStarted = false
        val r = try {
            (engine?.let { e ->
                runCatching { SpeechRecognizer.createSpeechRecognizer(appCtx, e) }.getOrNull()
            } ?: SpeechRecognizer.createSpeechRecognizer(appCtx))
                .also { rec = it; it.setRecognitionListener(listener(ticket)) }
        } catch (_: Exception) { null }
        if (!attempts.isCurrent(ticket)) return
        if (!attempts.accepts(ticket)) {
            armWatchdog(ticket)
            return
        }
        if (r == null) {
            closePress()
            onError?.invoke("这台设备没有可用的语音识别服务")
            return
        }
        try {
            r.startListening(Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
                .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL,
                    RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                .putExtra(RecognizerIntent.EXTRA_LANGUAGE, "zh-CN")
                .putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
                .putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)
                .putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, appCtx.packageName))
        } catch (_: Exception) {
            // A reentrant old listener may have already retried or finished the press.
            if (!attempts.isCurrent(ticket)) return
            if (!attempts.accepts(ticket)) {
                armWatchdog(ticket)
                return
            }
            closePress()
            onError?.invoke("语音识别没能启动，再按住试一次")
            return
        }
        armWatchdog(ticket)
    }

    private fun armWatchdog(ticket: VoiceAttemptGate.Ticket) {
        if (!attempts.isCurrent(ticket)) return
        clearWatchdog()
        val wd = Runnable {
            if (!attempts.isCurrent(ticket) || !listening) return@Runnable
            watchdog = null
            // No physical release was observed. Never turn a timeout into a send.
            closePress()
            onError?.invoke("这轮语音到时自动结束了，没有发送，再按住试一次")
        }
        watchdog = wd
        val remaining = (pressDeadlineMs - SystemClock.uptimeMillis()).coerceAtLeast(0L)
        if (remaining == 0L || !mainHandler.postDelayed(wd, remaining)) wd.run()
    }

    /** Call only after the recognition ticket is invalidated or replaced. */
    private fun releaseRecognizer() {
        val old = rec
        rec = null
        runCatching { old?.cancel() }
        runCatching { old?.destroy() }
    }

    private fun closePress() {
        attempts.close()
        clearRetryStart()
        clearWatchdog()
        clearFinalTimeout()
        pressDeadlineMs = 0L
        pending = null; pendingError = null
        listening = false; holding = false; heard = ""; level = 0.15f
        finalizing = false
        releaseRecognizer()
    }

    private fun requireMicForPress(): Boolean {
        if (micGranted()) return true
        closePress()
        onError?.invoke(errText(SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS))
        return false
    }

    /** Immediate send for already-known text; an empty live attempt can recover
     * a final-only transcript without delaying UI exit or automatically sending it. */
    fun finish(send: Boolean) {
        if (!listening) {
            if (!send && finalizing) {
                keepSend = false
                closePress()
            }
            return
        }
        holding = false
        clearWatchdog()
        if (send) {
            if (!requireMicForPress()) return
            keepSend = true
            val t = (pending?.takeIf { it.isNotBlank() } ?: heard).orEmpty()
            if (t.isNotBlank()) {
                closePress()
                onFinal?.invoke(t)
                return
            }
            val error = pendingError
            if (error == null && rec != null) {
                val ticket = attempts.beginFinalWait(SystemClock.uptimeMillis(), FINAL_RESULT_WAIT_MS)
                if (ticket != null) {
                    awaitFinalResult(ticket)
                    return
                }
            }
            closePress()
            onError?.invoke(error?.let(::errText) ?: "没听到说话，这次先不收")
        } else {
            keepSend = false
            closePress()
        }
    }

    private fun awaitFinalResult(ticket: VoiceAttemptGate.Ticket) {
        // Close the recording UI *before* stopListening (which may callback reentrantly).
        listening = false; holding = false; finalizing = true
        level = 0.15f
        val timeout = Runnable {
            if (!attempts.accepts(ticket) || !attempts.isFinalWait(ticket)) return@Runnable
            completeFinalWait(ticket)
        }
        finalTimeout = timeout
        if (!mainHandler.postDelayed(timeout, FINAL_RESULT_WAIT_MS)) {
            completeFinalWait(ticket)
            return
        }
        val active = rec
        if (active == null) {
            completeFinalWait(ticket)
            return
        }
        try {
            active.stopListening()
        } catch (_: Exception) {
            // stopListening may already have delivered a terminal result. Do not close
            // a replacement press or issue a second completion.
            if (attempts.accepts(ticket) && attempts.isFinalWait(ticket))
                completeFinalWait(ticket, "语音识别没有正常结束，再按住试一次")
        }
    }

    /** Expiration is checked by callbacks too, so a busy main thread cannot extend authority. */
    private fun expireFinalWait(ticket: VoiceAttemptGate.Ticket): Boolean {
        if (!attempts.finalWaitExpired(ticket, SystemClock.uptimeMillis())) return false
        completeFinalWait(ticket)
        return true
    }

    private fun completeFinalWait(ticket: VoiceAttemptGate.Ticket, error: String? = null) {
        if (!attempts.isFinalWait(ticket)) return
        if (!requireMicForPress()) return
        val t = heard.takeIf { it.isNotBlank() }.orEmpty()
        closePress() // Invalidates before any recognizer/binder cancellation callback.
        if (!keepSend) return
        if (t.isNotBlank()) onDeferredFinal?.invoke(t, error)
        else onError?.invoke(error ?: "没听到说话，这次先不收")
    }

    fun destroy() {
        keepSend = false
        closePress()
    }

    private fun listener(ticket: VoiceAttemptGate.Ticket) = object : RecognitionListener {
        override fun onReadyForSpeech(params: Bundle?) = Unit
        override fun onBeginningOfSpeech() {
            if (attempts.accepts(ticket) && holding) speechStarted = true
        }
        override fun onEndOfSpeech() = Unit
        override fun onRmsChanged(rmsdB: Float) {
            if (!attempts.accepts(ticket)) return
            if (!listening) return
            level = ((rmsdB + 2f) / 12f).coerceIn(0f, 1f)
        }
        override fun onBufferReceived(buffer: ByteArray?) = Unit
        override fun onEvent(eventType: Int, params: Bundle?) = Unit
        override fun onPartialResults(partialResults: Bundle?) {
            if (!attempts.accepts(ticket)) return
            if (expireFinalWait(ticket)) return
            heard = VoiceTextResult.latest(heard, firstText(partialResults))
        }
        override fun onResults(results: Bundle?) {
            if (!attempts.accepts(ticket) || expireFinalWait(ticket)) return
            if (!attempts.terminal(ticket)) return
            val t = VoiceTextResult.latest(heard, firstText(results))
            heard = t
            if (attempts.isFinalWait(ticket)) {
                completeFinalWait(ticket)
                return
            }
            if (holding) {
                pending = t
                releaseRecognizer()
                return
            }
            // Only finish() can authorize sending. A callback is never a release.
            closePress()
        }
        override fun onError(error: Int) {
            if (!attempts.accepts(ticket) || expireFinalWait(ticket)) return
            lastErrorCode = error
            pendingError = error
            if (attempts.isFinalWait(ticket)) {
                if (!attempts.terminal(ticket)) return
                // Never retry after release. If the service has yielded any text, retain
                // it in the original draft and report the actual error instead of sending.
                if (heard.isNotBlank()) {
                    completeFinalWait(ticket, errText(error))
                    return
                }
                closePress()
                reportError(error)
                return
            }
            // Some system recognizers terminate before any speech or text:
            // client/binder interruption, no match, or speech timeout. Only a
            // still-held physical press may rebind once. This does not change
            // microphone gain, and never restarts a known partial utterance.
            val earlyNoSpeechError = (error == SpeechRecognizer.ERROR_CLIENT ||
                error == SpeechRecognizer.ERROR_NO_MATCH ||
                error == SpeechRecognizer.ERROR_SPEECH_TIMEOUT) &&
                !speechStarted && heard.isBlank() && pending.isNullOrBlank()
            if ((error == SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS || earlyNoSpeechError) &&
                keepSend && holding) {
                val retry = attempts.retry(ticket)
                if (retry != null) {
                    releaseRecognizer()
                    clearWatchdog()
                    pending = null; heard = ""; level = 0.15f
                    if (earlyNoSpeechError) {
                        // Give the old binder time to release. Keep the actual
                        // error until the new attempt starts, so release during
                        // this window reports the interruption rather than sending.
                        val resume = Runnable {
                            retryStart = null
                            if (!attempts.accepts(retry) || !holding || !keepSend) return@Runnable
                            pendingError = null
                            startAttempt(retry)
                        }
                        retryStart = resume
                        if (!mainHandler.postDelayed(resume, CLIENT_RETRY_DELAY_MS)) {
                            closePress()
                            reportError(error)
                        } else {
                            // Also cover the gap while the old binder is gone.
                            armWatchdog(retry)
                        }
                    } else {
                        pendingError = null
                        startAttempt(retry)
                    }
                    return
                }
            }
            if (!attempts.terminal(ticket)) return
            if (holding && keepSend && error !in ENGINE_DEAD_CODES &&
                error != SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS) {
                pending = heard
                releaseRecognizer()
                return
            }
            closePress()
            reportError(error)
        }
    }

    private fun reportError(error: Int) {
        if (!keepSend) return
        if (error == SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS && micGranted()) {
            onMicServiceDenied?.invoke()
            return
        }
        if (error in ENGINE_DEAD_CODES) {
            onEngineDead?.invoke(error)
            return
        }
        onError?.invoke(errText(error))
    }

    /** 语音自检（第 19 轮）：四件事各取一次真实值——设备有没有识别服务、现在绑的
     *  哪个引擎、本 App 的麦克风授权、上一次失败长什么样。要碰 PackageManager
     *  （两次 queryIntentServices + 逐个读应用名，是同步 binder 往返），调用方在
     *  IO 线程喊它，别在组合阶段打这一枪。 */
    fun checkup(): VoiceCheckup {
        val manual = engine
        val cands = speechServiceCandidates(appCtx)
        val curPkg = manual?.packageName ?: speechServicePackage(appCtx)
        return VoiceCheckup(
            recognizerAvailable = SpeechRecognizer.isRecognitionAvailable(appCtx),
            manualEngine = manual,
            enginePkg = curPkg,
            engineLabel = cands.firstOrNull { it.pkg == curPkg }?.label,
            candidateCount = cands.size,
            micGranted = micGranted(),
            lastErrorCode = lastErrorCode,
            lastErrorWords = lastErrorCode?.let { errText(it) }.orEmpty(),
        )
    }

    /** 麦克风授权给没给（自检与拒权分流共用同一把尺子）。 */
    fun micGranted(): Boolean =
        appCtx.checkSelfPermission(android.Manifest.permission.RECORD_AUDIO) ==
            android.content.pm.PackageManager.PERMISSION_GRANTED

    private fun firstText(b: Bundle?): String? =
        b?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull()

    /* 文案口径（2026-09-28 真机反馈：说法要像日常说话，别像系统日志）：
     * 一句说清"怎么了"，一句说清"下一步做什么"，不出现"生效/ insufficient"这种机器词。 */
    /** 错码 → 一句日常话。自检界面也读它，别在两处各写一份说法。 */
    fun errText(code: Int): String = when (code) {
        SpeechRecognizer.ERROR_AUDIO -> "没收到声音，凑近麦克风再说一次"
        SpeechRecognizer.ERROR_CLIENT -> "语音识别中断了，再按住试一次"
        SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS ->
            "还没允许用麦克风，点「允许」之后就能按住说话"
        SpeechRecognizer.ERROR_NETWORK, SpeechRecognizer.ERROR_NETWORK_TIMEOUT ->
            "网络不太稳，没识别出来，再试一次"
        SpeechRecognizer.ERROR_NO_MATCH, SpeechRecognizer.ERROR_SPEECH_TIMEOUT -> "没听清，再说一遍"
        SpeechRecognizer.ERROR_RECOGNIZER_BUSY -> "上一条还在识别，稍等一下"
        SpeechRecognizer.ERROR_SERVER -> "识别服务开了个小差，稍后再试"
        else -> "语音没识别成功，再试一次"
    }

    companion object {
        /** "引擎本身不行"类错误码（第 6 轮）：网络到不了引擎服务器、引擎进程自杀、
         * 语言包缺失——这些不是权限问题，换引擎才有用。
         * 10/11 用字面量：ERROR_LANGUAGE_UNAVAILABLE / ERROR_SERVER_TERMINATED
         * 不在 compileSdk 34 的 android.jar 常量表里（CI 实测 Unresolved），
         * 但服务回包就是这两个码——真机 11（SERVER_TERMINATED）是本轮病根本体。 */
        val ENGINE_DEAD_CODES = setOf(
            SpeechRecognizer.ERROR_NETWORK, SpeechRecognizer.ERROR_NETWORK_TIMEOUT,
            SpeechRecognizer.ERROR_SERVER,
            10,  // ERROR_LANGUAGE_UNAVAILABLE
            11)  // ERROR_SERVER_TERMINATED

        /** 抬手丢失时关闭录音，不发送未经明确松手确认的内容。 */
        const val MAX_SESSION_MS = 60_000L
        const val FINAL_RESULT_WAIT_MS = 1_200L
        const val CLIENT_RETRY_DELAY_MS = 200L
    }
}

@Composable
fun rememberVoiceRecorder(): VoiceRecorder {
    val ctx = LocalContext.current
    val rec = remember(ctx) { VoiceRecorder(ctx) }
    DisposableEffect(rec) { onDispose { rec.destroy() } }
    return rec
}

/** 把自检快照说成人话：四条，一条一层，哪一层坏了就直说哪一层——用户下次遇到
 *  「同意过麦克风还是听不见」，照着这四条念给我们听就够定位了。
 *  文案照本仓口径：像日常说话，不出现「生效 / insufficient」这类机器词。 */
fun voiceCheckupWords(c: VoiceCheckup): String {
    val who = c.engineLabel
    val lines = ArrayList<String>(4)
    // ① 设备有没有识别服务
    lines += if (!c.recognizerAvailable)
        "① 这台手机上没找到能用的语音识别服务。按住说话靠的就是它——先去系统设置里" +
            "确认手机自带的语音助手（小米是「小爱」，别的机型多叫「语音服务」）没被停用。"
    else "① 手机上能找到语音识别服务，一共 " + c.candidateCount + " 个，可以换着试。"
    // ② 现在用的是哪个引擎
    lines += when {
        c.manualEngine != null && who != null -> "② 现在固定用的是「" + who + "」。"
        c.manualEngine != null -> "② 现在固定用着你上次选的那个语音引擎（" + c.enginePkg + "）。"
        who != null -> "② 现在跟着系统默认走，实际用的是「" + who + "」。"
        else -> "② 现在跟着系统默认走，但认不出具体是哪个 App 在识别。"
    }
    // ③ 本 App 的麦克风授权
    lines += if (c.micGranted) "③ 本 App（Fenver）的麦克风权限是开着的。"
    else "③ 本 App（Fenver）的麦克风还没允许——长按输入框后点「允许」，再按住说一句。"
    // ④ 上一次失败长什么样
    val code = c.lastErrorCode
    if (code == null) {
        lines += "④ 这一轮还没失败过。按住说一句再回来看这条。"
    } else {
        val tail = if (code == SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS && c.micGranted)
            "可本 App 的麦克风明明开着，所以不是本 App 的事：说话要走" +
                (if (who != null) "「" + who + "」" else "语音服务") +
                "那个 App 自己的麦克风授权，得去它那儿开。"
        else "照那句话说一遍通常就好了；一直这样的话，把第 ② 条的引擎换一个再试。"
        lines += "④ 上一次失败：" + c.lastErrorWords + "（错误码 " + code + "）。" + tail
    }
    return lines.joinToString("\n")
}

/** 系统语音识别服务是哪个 App：部分 ROM 上「我们权限明明给了、服务还说不许录音」
 * 的根因是那个语音服务 App 自己的麦克风授权被关了——它不在本 App 的设置页里，
 * 只能把用户送到那个应用的系统详情页去开（2026-09-28 第 4 轮真机反馈）。
 * 第 5 轮再修：resolveService 在部分 ROM 上返回 null（入口直接消失），兜底改成
 * 枚举两个识别动作的全部候选服务；且入口必须报出目标 App 的名字——用户会拿
 * 本 App（就叫「Fenver」）的设置页来对答案，不说名字分不清开的是谁的权限。 */
fun speechServicePackage(context: Context): String? =
    runCatching {
        @Suppress("DEPRECATION")
        context.packageManager.resolveService(
            Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH), 0)?.serviceInfo?.packageName
    }.getOrNull() ?: speechServiceCandidates(context).firstOrNull()?.pkg

/** 一个提供语音识别的服务 App：包名 + 用户看得懂的应用名 + 服务类名
 *（第 6 轮：换引擎要用 ComponentName(pkg, cls) 直绑识别服务，光有包名不够）。 */
data class SpeechServiceInfo(val pkg: String, val label: String, val cls: String = "")

/** 枚举设备上所有语音识别服务候选（两条标准动作都查，按包去重）。 */
@Suppress("DEPRECATION")
fun speechServiceCandidates(context: Context): List<SpeechServiceInfo> = runCatching {
    val pm = context.packageManager
    val seen = LinkedHashMap<String, SpeechServiceInfo>()
    for (act in listOf(RecognizerIntent.ACTION_RECOGNIZE_SPEECH,
                       "android.speech.RecognitionService")) {
        pm.queryIntentServices(Intent(act), 0)?.forEach { ri ->
            val si = ri.serviceInfo ?: return@forEach
            val pkg = si.packageName
            if (pkg !in seen) {
                val label = runCatching {
                    pm.getApplicationLabel(pm.getApplicationInfo(pkg, 0)).toString()
                }.getOrDefault(pkg)
                seen[pkg] = SpeechServiceInfo(pkg, label, si.name.orEmpty())
            }
        }
    }
    seen.values.toList()
}.getOrDefault(emptyList())

/**
 * 手动版「系统语音输入」备用通路（第 5 轮真机反馈：用户开了本 App 的麦克风仍
 * 录不了，需要一个不依赖我们绑定识别器的路径）。走 RecognizerIntent 活动，
 * 在识别服务自己的进程里起界面——**只在用户点按钮时拉起，绝不自动弹**
 * （第 3 轮的白框错误就是自动拉起吓到人）。成了回文字，砸了回一句人话。
 */
@Composable
fun rememberSystemVoiceFallback(onText: (String) -> Unit, onFail: (String) -> Unit): () -> Unit {
    val ctx = LocalContext.current
    val launcher = rememberLauncherForActivityResult(
        ActivityResultContracts.StartActivityForResult()) { res ->
        val txt = res.data?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)?.firstOrNull()
        if (res.resultCode == android.app.Activity.RESULT_OK && !txt.isNullOrBlank()) onText(txt)
        // 第 6 轮改口径：这条路和长按用的是**同一个**识别引擎，它挂了这里也挂——
        // 再喊"去开麦克风"就是误导（真机：开完权限照样白框「似乎出错了呢(2)」）。
        else onFail("系统语音输入也没识别成功；它和长按用的是同一个引擎，可在设置中检查。")
    }
    return {
        runCatching {
            launcher.launch(Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
                .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL,
                    RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                .putExtra(RecognizerIntent.EXTRA_LANGUAGE, "zh-CN")
                .putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1))
        }.onFailure { onFail("系统语音输入打不开，请在设置中检查，或先打字。") }
    }
}

/** 键盘弹没弹，实测窗口可见区。第 9 轮换公式：本 App 是 adjustResize，键盘把整
 *  个窗口顶扁，root.height 和可见区 frame 高一起缩——旧式"根视图高减可见区高"
 *  在这永远≈0，检测根本没扳机（真机「键盘语音同屏」的一条根因）。换成屏幕坐标差：
 *  可见区底边 与 根视图屏幕底边 的距离。键盘弹出时这个差就是键盘高（resize 下
 *  窗底被顶到键盘上沿，pan 不缩窗时 frame 底边被抬到键盘上沿，两种模式都成立）。
 *  差超 1/5 屏判键盘在。
 *  第 15 轮再补一路（用户真机：「键盘收起来之后输入框要立刻换回胶囊样式」）：
 *  坐标差那路在个别 ROM 上会被贴边抹平，而 adjustResize 下**窗口绝对高度缩水**
 *  是物理事实、抹不掉——键盘起窗被顶扁、键盘收窗弹回，跟焦点无关（第 14 轮
 *  拿焦点当键盘代理，收键盘不收焦点，信号永远卡在"有键盘"）。取历史最高窗高
 *  maxH，现高比它矮 1/5 判键盘在；宽度一变（旋转/分屏）旧基线作废，重立。
 *  第 16 轮方向改判（真机 v0.23.14：键盘全开着，占位符照写「发消息或按住
 *  说话…」、长按照进录音——两路几何信号全哑结案）：这台 ROM 窗口压根不缩——
 *  第 14 轮「窗底被顶到键盘上沿」把证据读反了，真实物理是**全屏窗 + IME 悬
 *  浮**：DecorView 恒占满屏（maxH−h≡0），可见区 frame 底边被 IME 抬到键盘上
 *  沿。于是第 9 轮那路减法算出来是负的（frame.bottom − 窗底 = −键盘高），永远
 *  够不着阈值。翻正：窗底 − frame.bottom 才是键盘高，超 1/5 屏判键盘在；
 *  顶扁式机型上该差≈0 不误报，由 maxH 那路兜底。两路取或，悬浮/顶扁通吃。
 *  第 16 轮再补两件套（同一真机两路全哑的另一条嫌疑：监听器本身死了）：
 *  ① 第三路自校准信号——frame 底边自己的历史最低点 maxFB（键盘收着的时刻
 *  采得），现值比它高 1/5 屏判键盘在。这路不依赖窗口缩不缩，只要键盘起落时
 *  可见区底边会动（第 14 轮截图已实证会动）就扳得响；
 *  ② 僵尸观察者自愈——ViewTreeObserver 会随窗口树重建整个作废，旧实例上挂
 *  的监听器从此一声不吭，几何信号全哑的现场和它完全吻合。每次回调先验
 *  isAlive，死了就抓当前新 OIV 重挂；另挂 OnAttachStateChangeListener，视图
 *  重新入窗时同样补挂一遍；
 *  ③ 轮询兜底——悬浮式 IME 的机型上键盘起落可能压根不触发布局，监听器一次
 *  都不回调，公式再对也是死的。LaunchedEffect 每 250ms 主动量一次，信号最迟
 *  四分之一秒必刷新，从此不存在"卡死在旧值"这条路。 */
@Composable
fun rememberKeyboardVisible(): Boolean {
    val view = LocalView.current
    var visible by remember { mutableStateOf(false) }
    val polled = remember { arrayOfNulls<() -> Unit>(1) }
    DisposableEffect(view) {
        val root = view.rootView
        var oiv = root.viewTreeObserver
        val loc = IntArray(2)
        val frame = Rect()
        var lastMeasureAt = -100L
        var maxH = 0
        var lastW = -1
        var maxFB = 0
        var lastFBW = -1
        lateinit var listener: ViewTreeObserver.OnGlobalLayoutListener
        fun measure() {
            if (!oiv.isAlive) {
                oiv = root.viewTreeObserver
                oiv.addOnGlobalLayoutListener(listener)
            }
            if (!root.isAttachedToWindow) return
            val rootInsets = ViewCompat.getRootWindowInsets(root)
            if (rootInsets != null &&
                (rootInsets.getInsets(WindowInsetsCompat.Type.ime()).bottom > 0 ||
                    rootInsets.isVisible(WindowInsetsCompat.Type.ime()))) {
                // A platform-reported IME is conclusive, even if its floating
                // form does not occupy the bottom edge. No geometry walk needed.
                visible = true
                return
            }
            root.getWindowVisibleDisplayFrame(frame)
            root.getLocationOnScreen(loc)
            val h = root.height
            val w = root.width
            if (w != lastW) { lastW = w; maxH = h }
            else if (h > maxH) maxH = h
            if (w != lastFBW) { lastFBW = w; maxFB = frame.bottom }
            else if (frame.bottom > maxFB) maxFB = frame.bottom
            // The full edge-to-edge root now includes the system navigation bar. A
            // visible system bar alone must never be misclassified as a keyboard.
            val systemBottom = rootInsets
                ?.getInsetsIgnoringVisibility(WindowInsetsCompat.Type.systemBars())?.bottom ?: 0
            visible = (loc[1] + root.height) - frame.bottom - systemBottom > root.height / 5 ||
                (maxH - h > maxH / 5) ||
                (maxFB - frame.bottom > maxFB / 5)
        }
        listener = ViewTreeObserver.OnGlobalLayoutListener {
            // Repeated resize/layout dispatch during one IME animation must not
            // walk the window and InsetsCompat for every frame. The independent
            // 250ms poll remains unthrottled for OEMs with missing callbacks.
            val now = SystemClock.uptimeMillis()
            if (now - lastMeasureAt >= 64L) {
                lastMeasureAt = now
                measure()
            }
        }
        val rehook = object : View.OnAttachStateChangeListener {
            override fun onViewAttachedToWindow(v: View) {
                if (!oiv.isAlive) {
                    oiv = root.viewTreeObserver
                    oiv.addOnGlobalLayoutListener(listener)
                }
            }
            override fun onViewDetachedFromWindow(v: View) = Unit
        }
        root.addOnAttachStateChangeListener(rehook)
        oiv.addOnGlobalLayoutListener(listener)
        polled[0] = { measure() }
        measure()
        onDispose {
            polled[0] = null
            root.removeOnAttachStateChangeListener(rehook)
            if (oiv.isAlive) oiv.removeOnGlobalLayoutListener(listener)
        }
    }
    LaunchedEffect(view) {
        while (true) {
            delay(250)
            polled[0]?.invoke()
        }
    }
    return visible
}

/** 「按住说话」的判定线（毫秒）。第 19 轮抽成常量：这是「长按」这件事在本 App 里
 *  唯一的时长口径，别处要判同一件事就读它，别再各写一个数。 */
const val VOICE_HOLD_MS = 260L

/**
 * 长按手势修饰符：按住 [holdMs] 毫秒不滑动即判定「按住说话」，
 * 上滑超过 [cancelUp] 进取消区，抬手回调结果。
 * [enabled] 每次按下时现算（输入框非空/生成中就不接管触摸，行为照常编辑）。
 *
 * 两点不显然的：
 * - 不用 detectTapGestures(onLongPress)：它的 slop 不可配，判定语义也不同，
 *   索性手写状态机；
 * - 事件用 PointerEventPass.Final 收：文本框会在 Initial 段消费掉 change，
 *   Final 段拿到的事件与 pressed 状态不受消费先后影响，抬手一定看得见。
 */
@Composable
fun Modifier.voiceHold(enabled: () -> Boolean, holdMs: Long = VOICE_HOLD_MS, cancelUp: Dp = 100.dp,
                       onTap: () -> Unit = {},
                       onStart: () -> Unit, onZone: (Boolean) -> Unit,
                       onFinish: (Boolean) -> Unit): Modifier {
    val slopPx = with(LocalDensity.current) { 12.dp.toPx() }
    val cancelPx = with(LocalDensity.current) { cancelUp.toPx() }
    // 第 8 轮总根因：pointerInput 只在 keys 变化时重启协程，协程一直吃第 1 次组合
    // 传进来的 enabled 闭包——那里面 keyboardUp 是普通 Boolean 快照，永远冻在 false。
    // 于是"键盘起了不接管语音"的门控在真机上从来没生效过（第 4~8 轮反复复发的病根）。
    // rememberUpdatedState 让每次按下现取最新那份 lambda，键盘态才吃得上。
    val enabledRef = rememberUpdatedState(enabled)
    val tapRef = rememberUpdatedState(onTap)
    val startRef = rememberUpdatedState(onStart)
    val zoneRef = rememberUpdatedState(onZone)
    val finishRef = rememberUpdatedState(onFinish)
    return pointerInput(holdMs, cancelUp) {
        // PointerGestureScope 本身不是 CoroutineScope（1.6 实测 launch 报接收者
        // 类型不匹配），长按定时器要挂在外面这层 coroutineScope 上。
        coroutineScope {
        awaitEachGesture {
            val down = awaitFirstDown(requireUnconsumed = false)
            if (!enabledRef.value()) return@awaitEachGesture
            // Bind this press to the callbacks rendered at its down event;
            // recomposition must not retarget release to a new chat or recorder.
            val start = startRef.value
            val zone = zoneRef.value
            val finish = finishRef.value
            val tap = tapRef.value
            // 第 10 轮（豆包/DeepSeek 式接管）：闸门生效就把按下在 Initial 段一口吃掉
            // ——本分支下文本框压根没挂载，消费只是把"绝不冒键盘"钉死在源头。
            down.consume()
            var started = false
            var cancelling = false
            var movedOut = false
            // 第 13 轮（用户点名「不说话松手后语音 UI 依然在」）：onFinish 必须
            // 一次且仅一次交到状态机手里——正常抬手走循环出口，协程被掐/异常
            // 退出走 finally 兜底。漏掉一次，录音状态就没人收尾，UI 挂死在屏上。
            var settled = false
            var released = false
            // 抬手/手势终止时显式掐掉定时器：定时器挂在 pointerInput 级的作用域上，
            // 不会随手势自己收摊——不掐就是"手指都离开了还凭空开始录音"。
            val timer = launch {
                delay(holdMs)
                if (!movedOut && enabledRef.value()) { started = true; start() }
            }
            try {
                while (true) {
                    val event = awaitPointerEvent(PointerEventPass.Final)
                    val c = event.changes.firstOrNull { it.id == down.id } ?: break
                    val upShift = down.position.y - c.position.y
                    if (!started &&
                        (abs(upShift) > slopPx || abs(c.position.x - down.position.x) > slopPx))
                        movedOut = true
                    if (started) {
                        val nowCancel = upShift > cancelPx
                        if (nowCancel != cancelling) { cancelling = nowCancel; zone(nowCancel) }
                    }
                    if (!c.pressed) { released = true; break }
                }
                if (started) { settled = true; finish(cancelling || !released) }
                else if (!movedOut && released) { settled = true; tap() }
            } finally {
                timer.cancel()
                if (started && !settled) finish(true)
            }
        }
        }
    }
}

/* ---------------- 录音界面（第 13 轮：输入位上方的紧凑卡片） ----------------
 * 第 12 轮的全屏接管被真机判「占据整个屏幕很不美观，大小比输入框大点就行」——
 * 本轮收小：一张底部弹层贴在屏幕底部，正好盖住输入卡（输入框、模型钮、＋全部
 * 藏进卡片后面），高度只比输入卡大一圈。壳用 FenverSheet 的中性表面 + 顶部 24
 * 圆角；录音态只吃 primary，上滑取消态吃 danger。
 * 手势锚点仍在输入位那个 Box 上：本卡片不挂 pointerInput、不吃事件，录音状态
 * 机照常走；卡片出现也不影响已按下手指的事件分发——所以壳必须 inline 渲染，
 * Dialog 会另开窗口、把按下中的触摸序列从锚点上抢走。 */

@Composable
fun VoiceScreen(heard: String, level: () -> Float, cancelling: Boolean,
                modifier: Modifier = Modifier) {
    val scheme = MaterialTheme.colorScheme
    val ink = if (cancelling) scheme.error else scheme.onSurface
    val waveInk = if (cancelling) scheme.error else scheme.primary
    // v0.41：壳底用页面底色而不是 surface。录音卡贴在屏幕底部，底下那条导轨是窗口底色，
    // 两者同色才不会在卡片下沿露出一道「没铺满」的缝（见 FenverSheet 的 color 参数）。
    // 以实际父布局可用高度为准，不让长转写/字体放大把对话区整个盖掉。
    BoxWithConstraints(modifier.fillMaxWidth()) {
        val panelMaxHeight = minOf(176.dp, maxHeight * 0.36f)
        FenverSheet(onDismiss = { /* 录音卡不吃点击，没有点外面关掉这一路 */ },
            modifier = Modifier.heightIn(max = panelMaxHeight), inline = true,
            color = MaterialTheme.colorScheme.background) {
            Column(Modifier.fillMaxWidth(),
                horizontalAlignment = Alignment.CenterHorizontally) {
                Text(if (cancelling) "松手取消" else "松手发送，上移取消",
                    style = MaterialTheme.typography.labelLarge, color = ink)
                Spacer(Modifier.height(8.dp))
                WaveBars(level, waveInk, bars = 24)
                if (heard.isNotEmpty()) {
                    Spacer(Modifier.height(8.dp))
                    Text(heard, style = MaterialTheme.typography.bodyLarge, color = ink,
                        maxLines = 2, overflow = TextOverflow.Ellipsis,
                        textAlign = TextAlign.Center)
                }
            }
        }
    }
}

/* 波纹条：高度 = 实时音量(level) × 每根柱子的固定权重 × 一个呼吸脉冲。
 * 颜色由外层传入（录音 primary、取消 danger），宽版 30 根。 */
@Composable
private fun WaveBars(level: () -> Float, barColor: Color, bars: Int = 30) {
    val pulse = rememberInfiniteTransition(label = "voicePulse").animateFloat(
        0.85f, 1.15f, infiniteRepeatable(tween(360), RepeatMode.Reverse), label = "v")
    val weights = remember(bars) { voiceWaveWeights(bars) }
    // Same fixed 3dp bars + 3dp gaps, 30dp row with 8dp top inset.
    // Original row constrained each child to the remaining 22dp height.
    // Audio level and animated pulse are read here in the draw pass only.
    Canvas(Modifier.width((bars.coerceAtLeast(1) * 6 - 3).dp)
        .height(30.dp).padding(top = 8.dp)) {
        val width = 3.dp.toPx()
        val gap = 3.dp.toPx()
        val levelNow = level()
        val pulseNow = pulse.value
        weights.forEachIndexed { i, weight ->
            val h = weight.height(levelNow, pulseNow).dp.toPx().coerceAtMost(size.height)
            val x = i * (width + gap)
            val top = (size.height - h) / 2f
            val corner = minOf(2.dp.toPx(), width / 2f, h / 2f)
            drawRoundRect(barColor.copy(alpha = weight.alpha), topLeft = Offset(x, top),
                size = Size(width, h), cornerRadius = CornerRadius(corner))
        }
    }
}
