package xyz.fenever.assistant.nativeapp

import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.ui.InlineTaskCardState
import xyz.fenever.assistant.nativeapp.ui.TaskCardUi
import kotlin.coroutines.*

class InlineTaskCardStateTest {
    private val a = RenewalIdentity("u1", "https://fixture.invalid", 1)
    private val list = """{"tasks":[{"task_id":"T1","status":"waiting_user","user_id":"u1"}]}"""
    private fun detail(stamp: String = "2026-12-22T08:00:00.123456", owner: String = "u1") =
        """{"task_id":"T1","user_id":"$owner","status":"waiting_user","waiting_since":"$stamp","can_resume":true,"resume_cursor":{"question":"fixture"}}"""
    private class Harness(identity: RenewalIdentity) {
        var now = identity
        var shown: TaskCardUi? = null
        val state = InlineTaskCardState(identity) { shown = it }
        var authCalls = 0
        fun refresh(listRaw: suspend () -> String, detailRaw: suspend (String) -> String) {
            suspend { state.refresh({ now }, listRaw, detailRaw, { authCalls++; false }, { "read failed" }) }
                .startCoroutine(object : Continuation<Unit> {
                    override val context = EmptyCoroutineContext
                    override fun resumeWith(result: Result<Unit>) { result.getOrThrow() }
                })
        }
    }
    @Test fun sameQuestionRetainsDraftAndNewQuestionRejectsOldEditor() {
        val h = Harness(a)
        h.refresh({ list }, { detail() })
        val first = h.shown!!
        h.state.edit(first, "fixture answer", a)
        h.refresh({ list }, { detail() })
        assertSame(first.questionLease, h.shown!!.questionLease)
        assertEquals("fixture answer", h.shown!!.draft)
        h.refresh({ list }, { detail("2026-12-22T08:00:00.123457") })
        h.state.edit(first, "stale", a)
        assertEquals("", h.shown!!.draft)
        assertNull(h.state.rendered(first, a))
    }
    @Test fun staleReadAndStaleAuthCannotOverwriteLatest() {
        val h = Harness(a)
        lateinit var pending: Continuation<String>
        h.refresh({ list }, { suspendCoroutine { pending = it } })
        h.refresh({ list }, { detail("new") })
        val newest = h.shown!!
        pending.resumeWithException(IllegalStateException("late"))
        assertSame(newest, h.shown)
        assertEquals(0, h.authCalls)
    }
    @Test fun newGenerationAndDisposeRejectLatePublication() {
        val h = Harness(a)
        lateinit var pending: Continuation<String>
        h.refresh({ suspendCoroutine { pending = it } }, { error("stale detail") })
        h.now = a.copy(generation = 3)
        pending.resume(list)
        assertNull(h.shown)
        val d = Harness(a)
        lateinit var late: Continuation<String>
        d.refresh({ list }, { suspendCoroutine { late = it } })
        d.state.dispose()
        late.resume(detail())
        assertNull(d.shown)
    }
    @Test fun errorRetainsLastDraftAndOwnerMismatchClears() {
        val h = Harness(a)
        h.refresh({ list }, { detail() })
        val first = h.shown!!
        h.state.edit(first, "draft", a)
        h.refresh({ list }, { error("offline") })
        assertEquals("draft", h.shown!!.draft)
        assertEquals("read failed", h.shown!!.error)
        h.refresh({ list }, { detail(owner = "other") })
        assertNull(h.shown)
    }
    @Test fun legacyWithoutStampCannotGuessAndBusyBlocksEditor() {
        val h = Harness(a)
        h.refresh({ list }, { detail("") })
        val first = h.shown!!
        h.state.edit(first, "draft", a)
        h.refresh({ list }, { detail("") })
        val latest = h.shown!!
        assertNotSame(first.questionLease, latest.questionLease)
        assertEquals("", latest.draft)
        assertTrue(h.state.replaceAnswerCard(latest, latest.copy(answerAttempt = Any()), a))
        h.state.edit(latest, "stale", a)
        assertEquals("", h.shown!!.draft)
    }
}
