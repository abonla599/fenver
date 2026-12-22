package xyz.fenever.assistant.nativeapp.ui

import org.junit.Assert.*
import org.junit.Test

class StreamExecutionActionsTest {
    @Test fun stopDetachAndReleaseAreOnlyForExactOriginalJob() {
        val actions = StreamExecutionActions<String, Any> {}
        val first = actions.begin("scope", Any(), "a", 1)
        assertTrue(actions.observeRun(first, "run1"))
        assertTrue(actions.claimStop(first))
        assertFalse(actions.claimStop(first))
        assertSame(first.job, actions.detach(first))
        assertTrue(first.detachRequested)
        assertNull(actions.detach(first))
        actions.end(first)
        val second = actions.begin("scope", Any(), "b", 2)
        assertFalse(actions.observeRun(first, "old"))
        assertFalse(actions.claimStop(first))
        assertNull(actions.detach(first))
        actions.end(first)
        assertSame(second, actions.active)
        actions.dispose()
        assertNull(actions.active)
    }
    @Test fun approvalOneShotAndUnknownOnlyAffectExactRenderedTicket() {
        var visible: ApprovalState? = null
        val actions = StreamExecutionActions<String, Any> { visible = it }
        val owner = actions.begin("scope", Any(), "a", 1)
        val first = ApprovalState("ticket1", "tool", "fixture", 1000.0)
        actions.observeApproval(owner, first)
        val command = actions.claimApproval(owner, first, "allow", 100L, true)!!
        assertTrue(visible!!.submitting)
        assertNull(actions.claimApproval(owner, first, "allow", 100L, true))
        actions.completeApproval(command, false)
        assertEquals("unknown", visible!!.decision)
        val second = ApprovalState("ticket2", "tool", "fixture", 1000.0)
        actions.observeApproval(owner, second)
        actions.completeApproval(command, true)
        assertSame(second, visible)
        assertNull(actions.claimApproval(owner, first, "allow", 100L, true))
        assertNull(actions.claimApproval(owner, second, "allow", 100L, false))
        assertSame(second, visible)
        val rejected = actions.claimApproval(owner, second, "reject", 100L, true)!!
        actions.completeApproval(rejected, true)
        assertEquals("reject", visible!!.decision)
    }
    @Test fun expiredOrStoppedApprovalCannotDispatchAndOldOwnerCannotReappear() {
        var visible: ApprovalState? = null
        val actions = StreamExecutionActions<String, Long> { visible = it }
        val owner = actions.begin("scope", 1L, "a", 1)
        val first = ApprovalState("ticket1", "tool", "fixture", 1.0)
        actions.observeApproval(owner, first)
        assertNull(actions.claimApproval(owner, first, "allow", 1000L, true))
        assertEquals("timeout", visible!!.decision)
        val second = ApprovalState("ticket2", "tool", "fixture", 1000.0)
        actions.observeApproval(owner, second)
        assertTrue(actions.claimStop(owner))
        assertNull(actions.claimApproval(owner, second, "allow", 100L, true))
        actions.end(owner)
        val next = actions.begin("scope", 2L, "b", 2)
        actions.observeApproval(owner, first)
        assertNull(visible)
        actions.clearApproval(owner)
        actions.end(owner)
        assertSame(next, actions.active)
    }
}
