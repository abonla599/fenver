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
    private val sends = mutableListOf<String>()
    private val drafts = mutableListOf<Pair<String, String?>>()
    private val errors = mutableListOf<String>()
    private val engineErrors = mutableListOf<Int>()
    private var micServiceDenied = 0
    @Before fun reset() {
        Handler.reset()
        SpeechRecognizer.reset()
        rec = VoiceRecorder(Context()).apply {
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
}
