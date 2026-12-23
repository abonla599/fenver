package xyz.fenever.assistant.nativeapp

import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.ui.TurnOutcome
import xyz.fenever.assistant.nativeapp.ui.canonicalHistoryMatchesThisTurn
import xyz.fenever.assistant.nativeapp.ui.classifyStreamTerminal
import xyz.fenever.assistant.nativeapp.ui.projectStreamTerminal
import xyz.fenever.assistant.nativeapp.ui.requiresCanonicalHistory
import xyz.fenever.assistant.nativeapp.ui.transientStreamFailure

class StreamTerminalProjectionTest {
    @Test fun completedUsesExistingStreamedTextFallbackAndTerminalIdentity() {
        val projected = projectStreamTerminal(TurnOutcome.COMPLETED,
            "streamed", "fallback", "done-id", "model", "")
        val row = requireNotNull(projected.row)
        assertEquals("streamed", row.content)
        assertEquals("done-id", row.messageId)
        assertEquals("model", row.model)
        assertFalse(row.transient)
        assertFalse(projected.stopped)
        assertNull(projected.notice)
        val fallback = requireNotNull(projectStreamTerminal(TurnOutcome.COMPLETED,
            "", "fallback", "other", " ", "").row)
        assertEquals("fallback", fallback.content)
        assertNull(fallback.model)
    }

    @Test fun serverCancelledAloneProducesStoppedRowAndNotice() {
        val outcome = classifyStreamTerminal("cancelled", true, false, false)
        val projected = projectStreamTerminal(outcome, "", "partial", "done", "model", "")
        assertTrue(projected.stopped)
        assertEquals("已停止生成", projected.notice?.text)
        assertEquals("partial\n\n（已停止生成）", projected.row?.content)
        assertEquals("done", projected.row?.messageId)
        assertEquals(false, projected.row?.transient)
        assertFalse(requiresCanonicalHistory(outcome))
    }

    @Test fun serverAndTransportFailuresAreTransientAndHaveNoCanonicalIdentity() {
        val outcome = classifyStreamTerminal(null, false, false, true)
        val projected = projectStreamTerminal(outcome, "partial", "fallback", "forged-id", "model", "reason")
        assertTrue(requiresCanonicalHistory(outcome))
        assertEquals("partial\n\n⚠️ reason", projected.row?.content)
        assertEquals(true, projected.row?.transient)
        assertNull(projected.row?.messageId)
        assertNull(projected.row?.model)
        assertEquals(true, projected.notice?.error)
        assertFalse(projected.stopped)
        assertEquals("⚠️ reason", transientStreamFailure("", "reason").content)
        assertTrue(transientStreamFailure("", "reason").transient)
    }

    @Test fun unknownOrContradictoryTerminalNeverInventsASettledRow() {
        val outcomes = listOf(
            classifyStreamTerminal(null, false, false, false),
            classifyStreamTerminal(null, true, false, false),
            classifyStreamTerminal("completed", true, false, false),
            classifyStreamTerminal("completed", false, false, true),
            classifyStreamTerminal("cannot_resume", false, false, false),
            classifyStreamTerminal("completed", false, true, false),
            TurnOutcome.NOT_STARTED)
        for (outcome in outcomes) {
            val projected = projectStreamTerminal(outcome, "partial", "fallback", "done", "model", "error")
            assertNull("no row for $outcome", projected.row)
            assertNull(projected.notice)
            assertFalse(projected.stopped)
        }
    }

    @Test fun canonicalReadMustMatchExactLatestAssistantWithNonblankDoneId() {
        assertTrue(canonicalHistoryMatchesThisTurn("done", "assistant", "done"))
        assertFalse(canonicalHistoryMatchesThisTurn(null, "assistant", null))
        assertFalse(canonicalHistoryMatchesThisTurn("", "assistant", ""))
        assertFalse(canonicalHistoryMatchesThisTurn(" ", "assistant", " "))
        assertFalse(canonicalHistoryMatchesThisTurn("done", "assistant", "old-id"))
        assertFalse(canonicalHistoryMatchesThisTurn("done", "user", "done"))
        assertFalse(canonicalHistoryMatchesThisTurn("done", null, null))
    }
}
