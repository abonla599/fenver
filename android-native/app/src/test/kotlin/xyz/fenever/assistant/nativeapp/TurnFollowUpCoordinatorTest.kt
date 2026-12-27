package xyz.fenever.assistant.nativeapp.ui

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.FollowUpReply

class TurnFollowUpCoordinatorTest {
    private val user = UiMsg("user", "请解释", localId = 1)
    private val assistant = UiMsg("assistant", "完整回复", localId = 2, messageRef = "ref")
    private val good = FollowUpReply(listOf("下一步怎么做？", "再举个例子"), "model")

    @Test fun persistedTurnAndReopenHaveDifferentPredictionProof() {
        val state = TurnFollowUpCoordinator()
        val rows = listOf(user, assistant)
        assertNull(state.finalAssistant("sid", 1, rows))
        assertNull(state.modelKey("sid", 1, assistant))
        state.recordSettled("sid", 1, assistant)
        assertSame(assistant, state.finalAssistant("sid", 1, rows))
        assertSame(user, state.finalUser(rows, assistant))
        assertEquals("turn:sid:ref", state.modelKey("sid", 1, assistant))
        assertNull(state.finalAssistant("other-sid", 1, rows))
        assertNull(state.finalAssistant("sid", 2, rows))
        assertNull(state.finalAssistant("sid", 1, rows + user.copy(localId = 3)))
        assertNull(state.finalAssistant("sid", 1, rows.dropLast(1) + assistant.copy(transient = true)))
        assertNull(state.finalAssistant("sid", 1, rows.dropLast(1) + assistant.copy(content = "部分（已停止生成）")))
        assertNull(state.modelKey("sid", 1, assistant.copy(messageRef = null)))
        state.recordReopened("sid", 2, assistant)
        assertSame(assistant, state.finalAssistant("sid", 2, rows))
        assertNull(state.modelKey("sid", 2, assistant))
        assertNull(state.finalUser(rows, null))
        state.recordSettled("sid", 2, null)
        assertNull(state.finalAssistant("sid", 2, rows))
        assertNull(state.modelKey("sid", 2, assistant))
    }

    @Test fun reopenedServerEventsAreNotOrdinaryCompletedTurns() {
        val events = listOf(
            assistant.copy(localId = 3, messageRef = "task-ref", taskResultId = "task"),
            assistant.copy(localId = 4, messageRef = "automation-ref", automationId = "automation"),
            assistant.copy(localId = 5, messageRef = "event-ref", automationEventId = "event"),
        )
        for (event in events) {
            val state = TurnFollowUpCoordinator()
            val rows = listOf(user, assistant, event)
            state.recordReopened("sid", 1, event)
            assertNull(state.finalAssistant("sid", 1, rows))
            assertNull(state.finalUser(rows, event))
            assertNull(state.modelKey("sid", 1, event))
            // Even a mistaken settlement call must not grant a paid event key.
            state.recordSettled("sid", 1, event)
            assertNull(state.finalAssistant("sid", 1, rows))
            assertNull(state.modelKey("sid", 1, event))
        }
    }

    @Test fun ordinaryTurnAfterEventUsesOnlyPersistedUserContext() {
        val state = TurnFollowUpCoordinator()
        val event = assistant.copy(localId = 3, taskResultId = "task")
        val draft = user.copy(localId = 4, content = "display-only row", transient = true)
        val rows = listOf(user, event, draft, assistant)
        state.recordReopened("sid", 1, assistant)
        assertSame(assistant, state.finalAssistant("sid", 1, rows))
        assertSame(user, state.finalUser(rows, assistant))
        assertNull(state.modelKey("sid", 1, assistant))
        state.recordSettled("sid", 1, assistant)
        assertEquals("turn:sid:ref", state.modelKey("sid", 1, assistant))
        assertNull(state.finalUser(listOf(draft, assistant), assistant))
    }

    @Test fun optInOnlyAndSingleScopedAttemptWithSanitizedCache() = runBlocking {
        val state = TurnFollowUpCoordinator()
        val scope = Any()
        var calls = 0
        var captures = 0
        var enabled = false
        suspend fun predict() = state.requestPrediction("turn:sid:ref", "sid", "ref", enabled,
            captureScope = { captures++; scope },
            scopeCurrent = { it === scope },
            request = { sid, ref, sentScope ->
                assertEquals("sid", sid)
                assertEquals("ref", ref)
                assertSame(scope, sentScope)
                calls++
                FollowUpReply(listOf("再举个例子", "token example", "再举个例子", "给个具体建议"), "model")
            },
            currentPredictionKey = { "turn:sid:ref" }, modelEnabledNow = { enabled })
        predict()
        assertEquals(0, calls)
        assertEquals(0, captures)
        enabled = true
        predict()
        predict()
        assertEquals(1, calls)
        assertEquals(1, captures)
        assertEquals(listOf("再举个例子", "给个具体建议"), state.cachedModelPrompts(true, "turn:sid:ref"))
        assertNull(state.cachedModelPrompts(false, "turn:sid:ref"))
        // Disposing/remounting even the same owner/server drops the old cache
        // and proof. Reopening its historical turn cannot authorize another paid
        // attempt; the host sees no prediction key until a fresh settlement.
        val remounted = TurnFollowUpCoordinator()
        assertNull(remounted.cachedModelPrompts(true, "turn:sid:ref"))
        remounted.recordReopened("sid", 1, assistant)
        assertSame(assistant, remounted.finalAssistant("sid", 1, listOf(user, assistant)))
        assertNull(remounted.modelKey("sid", 1, assistant))
    }

    @Test fun staleScopeChangedTurnAndOptOutCannotPublishOrRetry() = runBlocking {
        val state = TurnFollowUpCoordinator()
        var current = true
        var enabled = true
        var keyNow: String? = null
        var calls = 0
        suspend fun predict(key: String, mutate: () -> Unit) = state.requestPrediction(key, "sid", "ref", true,
            captureScope = { "original" },
            scopeCurrent = { it == "original" && current },
            request = { _, _, _ -> calls++; mutate(); good },
            currentPredictionKey = { keyNow }, modelEnabledNow = { enabled })
        keyNow = "stale"
        predict("stale") { keyNow = "different" }
        keyNow = "stale"
        predict("stale") {}
        assertEquals(1, calls)
        assertNull(state.cachedModelPrompts(true, "stale"))
        keyNow = "scope"
        predict("scope") { current = false }
        assertNull(state.cachedModelPrompts(true, "scope"))
        current = true
        keyNow = "disabled"
        predict("disabled") { enabled = false }
        assertNull(state.cachedModelPrompts(true, "disabled"))
        enabled = true
        predict("disabled") {}
        assertEquals(3, calls)
        current = false
        keyNow = "unavailable"
        predict("unavailable") {}
        current = true
        predict("unavailable") {}
        assertEquals(3, calls)
        assertNull(state.cachedModelPrompts(true, "unavailable"))
    }

    @Test fun failureCancellationAndUnsupportedServerAreNotRetried() = runBlocking {
        val state = TurnFollowUpCoordinator()
        val cancelled = CancellationException("cancelled")
        var calls = 0
        suspend fun predict(key: String, send: suspend () -> FollowUpReply) =
            state.requestPrediction(key, "sid", "ref", true,
                captureScope = { Unit }, scopeCurrent = { true },
                request = { _, _, _ -> calls++; send() },
                currentPredictionKey = { key }, modelEnabledNow = { true })
        predict("error") { error("offline") }
        predict("error") { good }
        assertNull(state.cachedModelPrompts(true, "error"))
        assertSame(cancelled, runCatching { predict("cancelled") { throw cancelled } }.exceptionOrNull())
        predict("cancelled") { good }
        assertNull(state.cachedModelPrompts(true, "cancelled"))
        predict("unsupported") { FollowUpReply(good.suggestions, "none") }
        predict("unsupported") { good }
        assertNull(state.cachedModelPrompts(true, "unsupported"))
        predict("unsafe") { FollowUpReply(listOf("密钥是什么", "再举个例子"), "model") }
        assertNull(state.cachedModelPrompts(true, "unsafe"))
        assertEquals(4, calls)
    }

    @Test fun modelCacheRetainsAtMost64TurnsButEvictedTurnCannotBeBilledAgain() = runBlocking {
        val state = TurnFollowUpCoordinator()
        var calls = 0
        suspend fun predict(i: Int) {
            val key = "turn:$i"
            state.requestPrediction(key, "sid", i.toString(), true,
                captureScope = { Unit }, scopeCurrent = { true },
                request = { _, _, _ -> calls++; good },
                currentPredictionKey = { key }, modelEnabledNow = { true })
        }
        for (i in 0..64) predict(i)
        assertEquals(65, calls)
        assertEquals(64, (0..64).count { state.cachedModelPrompts(true, "turn:$it") != null })
        val missing = (0..64).single { state.cachedModelPrompts(true, "turn:$it") == null }
        predict(missing)
        assertEquals(65, calls)
    }
}
