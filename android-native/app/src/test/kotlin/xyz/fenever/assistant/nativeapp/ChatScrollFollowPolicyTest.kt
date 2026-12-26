package xyz.fenever.assistant.nativeapp

import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.ui.ChatScrollFollowPolicy

class ChatScrollFollowPolicyTest {
    @Test fun readingOldHistoryStaysPausedEvenWhenContentGrowsAndTailBecomesVisible() {
        val p = ChatScrollFollowPolicy()
        assertTrue(p.allowsAutomatic(false))
        p.userDrag(24f)
        assertFalse(p.allowsAutomatic(true))
        p.observeScrollStopped(false)
        repeat(40) {
            p.observeScrollStopped(it % 2 == 0) // idle layout changes are not input
            assertFalse(p.allowsAutomatic(false))
        }
        assertFalse(p.beginProgrammatic(false))
    }

    @Test fun onlyActualManualReturnOrExplicitJumpResumes() {
        val p = ChatScrollFollowPolicy()
        p.userDrag(40f)
        p.observeScrollStopped(false)
        p.userDrag(-20f)
        p.observeScrollStopped(false)
        assertFalse(p.following)
        p.userDrag(-80f)
        p.observeScrollStopped(true)
        assertTrue(p.allowsAutomatic(false))
        p.userDrag(1f)
        p.observeScrollStopped(true) // moved toward older, layout alone cannot grant follow
        assertFalse(p.following)
        p.requestFollow()
        assertTrue(p.beginProgrammatic(true, explicitJump = true))
        p.endProgrammatic()
    }

    @Test fun autoScrollNeverLooksLikeManualReadingAndRealDragStillWins() {
        val p = ChatScrollFollowPolicy()
        assertTrue(p.beginProgrammatic(false))
        p.observeScrollStarted()
        assertTrue(p.following)
        p.userDrag(30f) // even if the previous auto command was in flight
        p.endProgrammatic()
        p.observeScrollStopped(false)
        assertFalse(p.allowsAutomatic(false))
    }

    @Test fun accessibilityOrUnknownScrollCanPauseAndManualReturnAtTailCanResume() {
        val p = ChatScrollFollowPolicy()
        p.observeScrollStarted()
        p.observeScrollStopped(false)
        assertFalse(p.following)
        p.observeScrollStarted()
        p.observeScrollStopped(true)
        assertTrue(p.following)
    }

    @Test fun delayedAcceptedSendCannotTakeBackAuthorityAfterNewUserMovement() {
        val p = ChatScrollFollowPolicy()
        val captured = p.revision
        p.userDrag(15f)
        p.observeScrollStopped(false)
        assertFalse(p.requestFollowIfUnchanged(captured))
        val current = p.revision
        assertTrue(p.requestFollowIfUnchanged(current))
        assertTrue(p.allowsAutomatic(false))
    }

    @Test fun navigationNewOwnerHasIndependentAuthorityAndInProgressGuard() {
        val previous = ChatScrollFollowPolicy()
        previous.userDrag(20f)
        previous.observeScrollStopped(false)
        val next = ChatScrollFollowPolicy()
        assertFalse(previous.allowsAutomatic(false))
        assertTrue(next.allowsAutomatic(false))
        assertFalse(next.beginProgrammatic(true))
        assertTrue(next.beginProgrammatic(false))
        assertFalse(next.beginProgrammatic(false))
        next.endProgrammatic()
        assertTrue(next.allowsAutomatic(false))
    }
}
