package xyz.fenever.assistant.nativeapp.ui

import android.content.Context
import android.os.Handler
import android.os.SystemClock
import android.speech.SpeechRecognizer
import org.junit.Assert.*
import org.junit.Before
import org.junit.Test

class VoiceRecorderFakeTest {
    private lateinit var rec: VoiceRecorder
    private lateinit var context: Context
    private val sends = mutableListOf<String>()
    private val drafts = mutableListOf<Pair<String, String?>>()
    private val errors = mutableListOf<String>()
    private val engineErrors = mutableListOf<Int>()
    private var micServiceDenied = 0
    @Before fun reset() {
        Handler.reset()
        SpeechRecognizer.reset()
        context = Context()
        rec = VoiceRecorder(context).apply {
            onFinal = { sends.add(it) }
            onDeferredFinal = { t, error -> drafts.add(t to error) }
            onError = { errors.add(it) }
            onEngineDead = { engineErrors.add(it) }
            onMicServiceDenied = { micServiceDenied++ }
        }
    }
    private fun start(): SpeechRecognizer {
        rec.start()
        assertTrue(rec.listening)
        return SpeechRecognizer.created.last()
    }

    @Test fun finalOnlyServiceStopsWithUiAlreadyGoneAndLateTextIsDraft() {
        val a = start()
        a.onStop = {
            assertFalse(rec.listening)
            assertTrue(rec.finalizing)
            a.result("尾包")
        }
        // Android cancel/destroy may synchronously callback; its listener must be invalid.
        a.onCancel = { a.result("取消回调") }
        rec.finish(true)
        assertFalse(rec.listening)
        assertFalse(rec.finalizing)
        assertEquals(1, a.stopped)
        assertEquals(1, a.canceled)
        assertEquals(1, a.destroyed)
        assertEquals(listOf("尾包" to null), drafts)
        assertTrue(sends.isEmpty())
        assertTrue(errors.isEmpty())
        a.result("重复")
        Handler.advance(2_000)
        assertEquals(1, drafts.size)
    }

    @Test fun knownTextSendsImmediatelyWithoutWaitingOrStop() {
        val a = start()
        a.partial("已识别")
        a.partial(null)
        a.result("  ")
        assertTrue(rec.listening)
        assertEquals("已识别", rec.heard)
        assertTrue(sends.isEmpty())
        rec.finish(true)
        assertEquals(listOf("已识别"), sends)
        assertEquals(0, a.stopped)
        assertFalse(rec.listening)
        assertFalse(rec.finalizing)
        assertTrue(drafts.isEmpty())
    }

    @Test fun asynchronousPartialByReleaseDeadlineIsDraftNotSend() {
        val a = start()
        rec.finish(true)
        assertFalse(rec.listening)
        assertTrue(rec.finalizing)
        rec.start()
        assertEquals(1, SpeechRecognizer.created.size)
        Handler.advance(1_000)
        a.partial("半截")
        Handler.advance(200)
        assertEquals(listOf("半截" to null), drafts)
        assertTrue(sends.isEmpty())
        assertFalse(rec.finalizing)
        a.result("超时后的终包")
        assertEquals(1, drafts.size)
    }

    @Test fun lateCallbackAfterDeadlineCannotExtendAuthorityEvenWithoutTimer() {
        val a = start()
        rec.finish(true)
        SystemClock.now += 1_200
        // Simulate a busy main dispatcher running a binder callback before the timer.
        a.result("已过期")
        assertFalse(rec.finalizing)
        assertTrue(drafts.isEmpty())
        assertTrue(sends.isEmpty())
        assertEquals(1, errors.size)
        Handler.advance(1)
        val b = start()
        a.result("旧按压")
        assertEquals("", rec.heard)
        b.partial("新按压")
        rec.finish(true)
        assertEquals(listOf("新按压"), sends)
    }

    @Test fun cancelWhileHeldOrDrainingNeverPublishes() {
        val a = start()
        a.partial("上滑取消")
        rec.finish(false)
        a.result("取消后")
        assertEquals(0, a.stopped)
        val b = start()
        rec.finish(true)
        rec.finish(false)
        b.result("尾包取消后")
        Handler.advance(2_000)
        assertTrue(sends.isEmpty())
        assertTrue(drafts.isEmpty())
        assertTrue(errors.isEmpty())
        assertFalse(rec.finalizing)
    }

    @Test fun destroyDuringWaitSuppressesLateResultsAndTimeout() {
        val a = start()
        rec.finish(true)
        rec.destroy()
        a.result("页面换走了")
        Handler.advance(2_000)
        assertTrue(sends.isEmpty() && drafts.isEmpty() && errors.isEmpty())
        assertFalse(rec.finalizing)
    }

    @Test fun earlyErrorIsSpecificAtReleaseAndNotAnEmptyResultTimeout() {
        val a = start()
        a.error(SpeechRecognizer.ERROR_AUDIO)
        assertTrue(rec.listening)
        assertTrue(errors.isEmpty())
        rec.finish(true)
        assertEquals(listOf(rec.errText(SpeechRecognizer.ERROR_AUDIO)), errors)
        assertEquals(SpeechRecognizer.ERROR_AUDIO, rec.lastErrorCode)
        assertEquals(0, a.stopped)
    }

    @Test fun partialThenHeldErrorStillSendsOnlyAtRelease() {
        val a = start()
        a.partial("半句")
        a.error(SpeechRecognizer.ERROR_NO_MATCH)
        assertTrue(sends.isEmpty())
        rec.finish(true)
        assertEquals(listOf("半句"), sends)
        assertEquals(0, a.stopped)
    }

    @Test fun releasedPermissionErrorCannotRetryAndKeepsDedicatedRoute() {
        val a = start()
        rec.finish(true)
        a.error(SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS)
        assertEquals(1, SpeechRecognizer.created.size)
        assertEquals(1, micServiceDenied)
        assertFalse(rec.finalizing)
        assertTrue(sends.isEmpty() && drafts.isEmpty())
    }

    @Test fun heldPermissionRetryOldCallbacksCannotUseNewTicket() {
        val a = start()
        a.error(SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS)
        val b = SpeechRecognizer.created.last()
        assertNotSame(a, b)
        a.result("过期")
        assertEquals("", rec.heard)
        rec.finish(true)
        assertEquals(1, b.stopped)
        a.result("旧引擎")
        assertTrue(drafts.isEmpty())
        b.result("当前引擎")
        assertEquals(listOf("当前引擎" to null), drafts)
        assertTrue(sends.isEmpty())
    }

    @Test fun releasedErrorAfterPartialKeepsDraftWithActualReason() {
        val a = start()
        rec.finish(true)
        a.partial("半截")
        a.error(SpeechRecognizer.ERROR_NETWORK)
        assertEquals(listOf("半截" to rec.errText(SpeechRecognizer.ERROR_NETWORK)), drafts)
        assertEquals(SpeechRecognizer.ERROR_NETWORK, rec.lastErrorCode)
        assertTrue(sends.isEmpty())
        assertTrue(engineErrors.isEmpty())
    }

    @Test fun engineDeadAfterReleaseWithNoWordsUsesDedicatedRoute() {
        val a = start()
        rec.finish(true)
        a.error(SpeechRecognizer.ERROR_NETWORK)
        assertEquals(listOf(SpeechRecognizer.ERROR_NETWORK), engineErrors)
        assertTrue(drafts.isEmpty() && sends.isEmpty())
    }

    @Test fun earlyFinalStaysVisibleUntilReleaseAndSilenceDoesNotRebind() {
        val a = start()
        a.result("")
        assertTrue(rec.listening)
        rec.finish(true)
        assertFalse(rec.listening)
        assertFalse(rec.finalizing)
        assertEquals(0, a.stopped)
        assertEquals(1, errors.size)
    }

    @Test fun stopThrowsAfterReentrantResultDoesNotDoubleComplete() {
        val a = start()
        a.onStop = {
            a.result("结果")
            throw IllegalStateException("reentrant")
        }
        rec.finish(true)
        assertEquals(listOf("结果" to null), drafts)
        assertTrue(errors.isEmpty() && sends.isEmpty())
    }

    @Test fun stopThrowsBeforeResultEndsWait() {
        val a = start()
        a.onStop = { throw IllegalStateException("binder") }
        rec.finish(true)
        assertFalse(rec.finalizing)
        assertEquals(listOf("语音识别没有正常结束，再按住试一次"), errors)
        a.result("过期")
        Handler.advance(1_200)
        assertTrue(drafts.isEmpty() && sends.isEmpty())
    }

    @Test fun lostPhysicalUpWatchdogNeverSendsWithoutRelease() {
        start().partial("未松手")
        Handler.advance(60_000)
        assertFalse(rec.listening)
        assertFalse(rec.finalizing)
        assertTrue(sends.isEmpty() && drafts.isEmpty())
        assertTrue(errors.single().contains("没有发送"))
    }

    @Test fun earlyClientErrorRebindsOnceAfterDelayAndIgnoresOldCallbacks() {
        val a = start()
        a.onCancel = { a.result("旧引擎取消回调") }
        a.error(SpeechRecognizer.ERROR_CLIENT)
        assertTrue(rec.listening)
        assertEquals(1, SpeechRecognizer.created.size)
        Handler.advance(199)
        assertEquals(1, SpeechRecognizer.created.size)
        Handler.advance(1)
        val b = SpeechRecognizer.created.last()
        assertNotSame(a, b)
        assertEquals(1, a.destroyed)
        a.result("旧引擎")
        assertEquals("", rec.heard)
        b.partial("恢复识别")
        assertTrue(sends.isEmpty())
        rec.finish(true)
        assertEquals(listOf("恢复识别"), sends)
        Handler.advance(1_000)
        assertEquals(2, SpeechRecognizer.created.size)
    }

    @Test fun persistentClientErrorDoesNotLoopOrSilentlyChangeEngine() {
        val a = start()
        a.error(SpeechRecognizer.ERROR_CLIENT)
        Handler.advance(200)
        val b = SpeechRecognizer.created.last()
        assertNotSame(a, b)
        b.error(SpeechRecognizer.ERROR_CLIENT)
        Handler.advance(1_000)
        assertEquals(2, SpeechRecognizer.created.size)
        assertTrue(sends.isEmpty())
        rec.finish(true)
        assertEquals(listOf(rec.errText(SpeechRecognizer.ERROR_CLIENT)), errors)
        assertTrue(engineErrors.isEmpty())
    }

    @Test fun releaseBeforeClientRetryNeverStartsAnotherRecorderOrSends() {
        val a = start()
        a.error(SpeechRecognizer.ERROR_CLIENT)
        rec.finish(true)
        Handler.advance(200)
        assertEquals(1, SpeechRecognizer.created.size)
        assertEquals(listOf(rec.errText(SpeechRecognizer.ERROR_CLIENT)), errors)
        assertTrue(sends.isEmpty() && drafts.isEmpty())
        assertFalse(rec.listening)
    }

    @Test fun cancellationAndDisposalInvalidatePendingClientRetry() {
        start().error(SpeechRecognizer.ERROR_CLIENT)
        rec.finish(false)
        Handler.advance(200)
        assertEquals(1, SpeechRecognizer.created.size)
        start().error(SpeechRecognizer.ERROR_CLIENT)
        rec.destroy()
        Handler.advance(200)
        assertEquals(2, SpeechRecognizer.created.size)
        assertTrue(errors.isEmpty() && sends.isEmpty() && drafts.isEmpty())
    }

    @Test fun clientErrorAfterSpeechBeginsCannotDiscardAnInProgressUtterance() {
        val a = start()
        a.listener.onBeginningOfSpeech()
        a.error(SpeechRecognizer.ERROR_CLIENT)
        Handler.advance(200)
        assertEquals(1, SpeechRecognizer.created.size)
        rec.finish(true)
        assertEquals(listOf(rec.errText(SpeechRecognizer.ERROR_CLIENT)), errors)
        assertTrue(sends.isEmpty())
    }

    @Test fun clientErrorWithPartialTextPreservesWordsAndWaitsForRelease() {
        val a = start()
        a.partial("已经识别")
        a.error(SpeechRecognizer.ERROR_CLIENT)
        Handler.advance(200)
        assertEquals(1, SpeechRecognizer.created.size)
        assertTrue(sends.isEmpty())
        rec.finish(true)
        assertEquals(listOf("已经识别"), sends)
    }

    @Test fun micRevokedBeforeClientRetryPreventsRebinding() {
        start().error(SpeechRecognizer.ERROR_CLIENT)
        context.micGranted = false
        Handler.advance(200)
        assertEquals(1, SpeechRecognizer.created.size)
        assertFalse(rec.listening)
        assertEquals(listOf(rec.errText(SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS)), errors)
        assertTrue(sends.isEmpty())
    }

    @Test fun releasedClientErrorDoesNotRetry() {
        val a = start()
        rec.finish(true)
        a.error(SpeechRecognizer.ERROR_CLIENT)
        Handler.advance(1_000)
        assertEquals(1, SpeechRecognizer.created.size)
        assertEquals(listOf(rec.errText(SpeechRecognizer.ERROR_CLIENT)), errors)
        assertTrue(sends.isEmpty() && drafts.isEmpty())
    }

    // Synthetic recognizer callbacks only: this does not measure acoustic sensitivity.
    @Test fun earlySpeechTimeoutWhileHoldingRebindsOnceAndSendsOnlyOnRelease() {
        val a = start()
        a.listener.onRmsChanged(-8f)
        a.onCancel = { a.result("stale cancellation text") }
        a.error(SpeechRecognizer.ERROR_SPEECH_TIMEOUT)
        assertTrue(rec.listening)
        assertEquals(1, a.destroyed)
        assertTrue(sends.isEmpty() && drafts.isEmpty() && errors.isEmpty())
        Handler.advance(199)
        assertEquals(1, SpeechRecognizer.created.size)
        Handler.advance(1)
        val b = SpeechRecognizer.created.last()
        assertNotSame(a, b)
        a.result("late original text")
        a.error(SpeechRecognizer.ERROR_NO_MATCH)
        assertEquals("", rec.heard)
        b.partial("恢复后的当前文字")
        assertTrue(sends.isEmpty() && drafts.isEmpty())
        rec.finish(true)
        assertEquals(listOf("恢复后的当前文字"), sends)
        assertEquals(2, SpeechRecognizer.created.size)
        Handler.advance(1_000)
        assertEquals(2, SpeechRecognizer.created.size)
    }

    @Test fun earlyNoMatchThenFinalOnlyAfterReleaseIsDraftNotSend() {
        val a = start()
        a.error(SpeechRecognizer.ERROR_NO_MATCH)
        Handler.advance(200)
        val b = SpeechRecognizer.created.last()
        assertNotSame(a, b)
        rec.finish(true)
        assertFalse(rec.listening)
        assertTrue(rec.finalizing)
        a.result("旧尝试迟到")
        b.result("新尝试最终文本")
        b.result("重复最终文本")
        assertEquals(listOf("新尝试最终文本" to null), drafts)
        assertTrue(sends.isEmpty() && errors.isEmpty())
    }

    @Test fun releaseBeforeNoMatchRetryReportsOriginalErrorAndNeverRestarts() {
        val a = start()
        a.error(SpeechRecognizer.ERROR_NO_MATCH)
        rec.finish(true)
        Handler.advance(200)
        a.result("释放后的旧文本")
        assertEquals(1, SpeechRecognizer.created.size)
        assertEquals(listOf(rec.errText(SpeechRecognizer.ERROR_NO_MATCH)), errors)
        assertTrue(sends.isEmpty() && drafts.isEmpty())
        assertFalse(rec.listening)
    }

    @Test fun cancellationAndSessionDisposalInvalidatePendingSilenceRetry() {
        val a = start()
        a.error(SpeechRecognizer.ERROR_NO_MATCH)
        rec.finish(false)
        a.result("取消后")
        Handler.advance(200)
        assertEquals(1, SpeechRecognizer.created.size)
        val b = start()
        b.error(SpeechRecognizer.ERROR_SPEECH_TIMEOUT)
        rec.destroy()
        b.result("会话关闭后")
        Handler.advance(200)
        assertEquals(2, SpeechRecognizer.created.size)
        assertTrue(sends.isEmpty() && drafts.isEmpty() && errors.isEmpty())
        assertFalse(rec.listening)
    }

    @Test fun micRevokedBeforeSilenceRetryPreventsRebinding() {
        start().error(SpeechRecognizer.ERROR_NO_MATCH)
        context.micGranted = false
        Handler.advance(200)
        assertEquals(1, SpeechRecognizer.created.size)
        assertFalse(rec.listening)
        assertEquals(listOf(rec.errText(SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS)), errors)
        assertTrue(sends.isEmpty() && drafts.isEmpty())
    }

    @Test fun noSilenceRetryAfterSpeechBeginsEvenWithoutPartialText() {
        for (code in listOf(SpeechRecognizer.ERROR_NO_MATCH, SpeechRecognizer.ERROR_SPEECH_TIMEOUT)) {
            val before = SpeechRecognizer.created.size
            val a = start()
            a.listener.onBeginningOfSpeech()
            a.error(code)
            Handler.advance(200)
            assertEquals(before + 1, SpeechRecognizer.created.size)
            rec.finish(true)
            assertEquals(rec.errText(code), errors.last())
            assertTrue(sends.isEmpty() && drafts.isEmpty())
        }
        assertEquals(2, errors.size)
    }

    @Test fun noSilenceRetryAfterPartialTextAndNoSendBeforeRelease() {
        for (code in listOf(SpeechRecognizer.ERROR_NO_MATCH, SpeechRecognizer.ERROR_SPEECH_TIMEOUT)) {
            val before = SpeechRecognizer.created.size
            val sendCount = sends.size
            val a = start()
            a.partial("已有文字")
            a.error(code)
            Handler.advance(200)
            assertEquals(before + 1, SpeechRecognizer.created.size)
            assertEquals(sendCount, sends.size)
            rec.finish(true)
            assertEquals(sendCount + 1, sends.size)
            assertEquals("已有文字", sends.last())
        }
        assertTrue(errors.isEmpty() && drafts.isEmpty())
    }

    @Test fun secondSilenceFailureEndsNormallyWithoutThirdAttempt() {
        val a = start()
        a.error(SpeechRecognizer.ERROR_NO_MATCH)
        Handler.advance(200)
        val b = SpeechRecognizer.created.last()
        assertNotSame(a, b)
        b.error(SpeechRecognizer.ERROR_SPEECH_TIMEOUT)
        Handler.advance(1_000)
        assertEquals(2, SpeechRecognizer.created.size)
        assertTrue(rec.listening)
        assertTrue(sends.isEmpty() && drafts.isEmpty() && errors.isEmpty())
        rec.finish(true)
        assertEquals(listOf(rec.errText(SpeechRecognizer.ERROR_SPEECH_TIMEOUT)), errors)
        assertFalse(rec.listening)
        assertEquals(2, SpeechRecognizer.created.size)
    }

    @Test fun releasedSilenceFailureNeverRetries() {
        val a = start()
        rec.finish(true)
        a.error(SpeechRecognizer.ERROR_NO_MATCH)
        Handler.advance(1_000)
        assertEquals(1, SpeechRecognizer.created.size)
        assertEquals(listOf(rec.errText(SpeechRecognizer.ERROR_NO_MATCH)), errors)
        assertTrue(sends.isEmpty() && drafts.isEmpty())
    }

    @Test fun silenceRetryCannotExtendOriginalPhysicalPressDeadline() {
        val a = start()
        Handler.advance(59_000)
        a.error(SpeechRecognizer.ERROR_SPEECH_TIMEOUT)
        Handler.advance(200)
        assertEquals(2, SpeechRecognizer.created.size)
        Handler.advance(800)
        assertFalse(rec.listening)
        assertFalse(rec.finalizing)
        assertTrue(errors.single().contains("没有发送"))
        assertTrue(sends.isEmpty() && drafts.isEmpty())
    }

    @Test fun silenceRetryPendingAtDeadlineNeverStartsNewRecorder() {
        val a = start()
        Handler.advance(59_900)
        a.error(SpeechRecognizer.ERROR_NO_MATCH)
        Handler.advance(500) // Simulate resumed main looper past both deadlines.
        assertEquals(1, SpeechRecognizer.created.size)
        assertFalse(rec.listening)
        assertTrue(errors.single().contains("没有发送"))
        assertTrue(sends.isEmpty() && drafts.isEmpty())
    }
}
