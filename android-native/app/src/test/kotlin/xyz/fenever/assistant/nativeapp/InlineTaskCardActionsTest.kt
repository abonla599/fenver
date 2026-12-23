package xyz.fenever.assistant.nativeapp

import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.ui.InlineTaskCardActions
import xyz.fenever.assistant.nativeapp.ui.InlineTaskCardState
import xyz.fenever.assistant.nativeapp.ui.TaskCardUi

class InlineTaskCardActionsTest {
    private class Fixture {
        val owner = RenewalIdentity("u", "https://fixture.invalid", 2)
        var now = owner
        var mounted = true
        var stamp = "first"
        var authCalls = 0
        var reads = 0
        var writes = 0
        var shown: TaskCardUi? = null
        val cards = InlineTaskCardState(owner) { shown = it }
        var response: suspend () -> String = { "{}" }
        var beforeRead: suspend () -> Unit = {}
        val api = TaskApi(owner, read = { path, identity ->
            assertSame(owner, identity)
            reads++
            beforeRead()
            when (path) {
                "/v1/tasks" -> """{"tasks":[{"task_id":"t","user_id":"u","status":"waiting_user"}]}"""
                "/v1/tasks/t" -> """{"task_id":"t","user_id":"u","status":"waiting_user","background":true,
                    "can_resume":true,"waiting_since":"$stamp","resume_cursor":{"question":"Q"}}"""
                else -> error("unexpected read")
            }
        }, write = { path, _, identity ->
            assertSame(owner, identity)
            assertEquals("/v1/tasks/t/resume", path)
            writes++
            response()
        })
        val actions = InlineTaskCardActions(cards, api) { now }
        fun auth(e: Throwable): Boolean {
            if (e !is ApiException || e.status != 401) return false
            authCalls++
            return true
        }
        suspend fun refresh() = actions.refresh({ mounted }, ::auth)
        suspend fun answer(ui: TaskCardUi) = actions.submit(ui, { mounted }, ::auth)
        suspend fun ready(): TaskCardUi {
            refresh()
            val ui = shown!!
            cards.edit(ui, "draft", now)
            return ui
        }
    }

    @Test fun doubleTapClaimsOnceThenReconcilesFromGet() = runBlocking {
        val f = Fixture()
        val ui = f.ready()
        val hold = CompletableDeferred<String>()
        f.response = { hold.await() }
        val job = launch(start = CoroutineStart.UNDISPATCHED) { f.answer(ui) }
        assertTrue(f.shown!!.busy)
        f.answer(ui)
        assertEquals(1, f.writes)
        hold.complete("{}")
        job.join()
        assertEquals(4, f.reads)
        assertFalse(f.shown!!.busy)
        assertEquals("", f.shown!!.draft)
    }

    @Test fun refusalAndCancellationPreserveTheDraftWithoutReplaying() = runBlocking {
        val f = Fixture()
        val ui = f.ready()
        f.response = { """{"accepted":false}""" }
        f.answer(ui)
        assertTrue(f.shown!!.error.contains("未采用"))
        assertEquals("draft", f.shown!!.draft)
        val hold = CompletableDeferred<String>()
        f.response = { hold.await() }
        val job = launch(start = CoroutineStart.UNDISPATCHED) { f.answer(ui) }
        job.cancelAndJoin()
        assertFalse(f.shown!!.busy)
        assertEquals("draft", f.shown!!.draft)
        assertEquals(4, f.reads)
        assertEquals(2, f.writes)
    }

    @Test fun newerQuestionDoesNotReceiveOldFailureOrDraft() = runBlocking {
        val f = Fixture()
        val ui = f.ready()
        f.response = {
            f.stamp = "next"
            f.refresh()
            throw ApiException(409, "stale")
        }
        f.answer(ui)
        assertNotSame(ui.questionLease, f.shown!!.questionLease)
        assertFalse(f.shown!!.busy)
        assertEquals("", f.shown!!.draft)
        assertEquals("", f.shown!!.error)
        f.answer(ui)
        assertEquals(1, f.writes)
    }

    @Test fun staleReadAndOldGenerationCannotPublishOrLogOut() = runBlocking {
        val f = Fixture()
        f.beforeRead = { f.mounted = false }
        f.refresh()
        assertEquals(1, f.reads)
        assertNull(f.shown)
        f.mounted = true
        f.beforeRead = {}
        val ui = f.ready()
        f.response = {
            f.now = f.owner.copy(generation = 4)
            throw ApiException(401, "stale")
        }
        f.answer(ui)
        assertEquals(0, f.authCalls)
        assertEquals(3, f.reads)
        f.answer(ui)
        assertEquals(1, f.writes)
        f.cards.dispose()
        assertNull(f.shown)
    }

    @Test fun aLateResponseCannotUnlockAReplacementCardWithTheSameTaskId() = runBlocking {
        val f = Fixture()
        val first = f.ready()
        val old = CompletableDeferred<String>()
        f.response = { old.await() }
        val firstJob = launch(start = CoroutineStart.UNDISPATCHED) { f.answer(first) }
        f.cards.clear()
        val second = f.ready()
        val next = CompletableDeferred<String>()
        f.response = { next.await() }
        val nextJob = launch(start = CoroutineStart.UNDISPATCHED) { f.answer(second) }
        old.completeExceptionally(ApiException(401, "stale"))
        firstJob.join()
        assertEquals(0, f.authCalls)
        assertTrue(f.shown!!.busy)
        assertEquals("draft", f.shown!!.draft)
        next.complete("{}")
        nextJob.join()
        assertFalse(f.shown!!.busy)
        assertEquals(2, f.writes)
    }
}
