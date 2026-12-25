package xyz.fenever.assistant.nativeapp.ui

import org.junit.Assert.*
import org.junit.Test

class ComposerSendLanePolicyTest {
    private fun lane(
        ready: Boolean = true, current: Boolean = true, history: Boolean = true,
        preparing: Boolean = false, awaiting: Boolean = false, busy: Boolean = false,
        visible: Boolean = false, quoted: Boolean = false, named: Boolean = true,
        same: Boolean = true,
    ) = composerSendLane(ready, current, history, preparing, awaiting, busy, visible, quoted, named, same)

    @Test fun ordinaryDraftAndAttachmentReadyCanSendWithoutOwningBackgroundTask() {
        assertEquals(ComposerSendLane.DIRECT, lane())
        assertEquals(ComposerSendLane.DIRECT, lane(named = false))
        assertEquals(ComposerSendLane.BLOCKED, lane(ready = false))
    }

    @Test fun explicitManualMessageCanQueueButNeverDuringUnconfirmedHistoryOrReplySync() {
        assertEquals(ComposerSendLane.ENQUEUE, lane(busy = true, visible = true))
        assertEquals(ComposerSendLane.ENQUEUE, lane(busy = true, visible = false))
        assertEquals(ComposerSendLane.BLOCKED, lane(busy = true, quoted = true))
        assertEquals(ComposerSendLane.BLOCKED, lane(busy = true, preparing = true))
        assertEquals(ComposerSendLane.BLOCKED, lane(busy = true, awaiting = true))
        assertEquals(ComposerSendLane.BLOCKED, lane(busy = true, history = false))
        assertEquals(ComposerSendLane.BLOCKED, lane(busy = true, current = false))
        assertEquals(ComposerSendLane.BLOCKED, lane(busy = false, visible = true))
    }

    @Test fun otherNamedConversationQueuesPausedButAnUnnamedDraftStaysEditable() {
        assertEquals(ComposerSendLane.ENQUEUE_PAUSED, lane(busy = true, same = false))
        assertEquals(ComposerSendLane.BLOCKED, lane(busy = true, same = false, named = false))
        assertEquals(ComposerSendLane.BLOCKED, lane(busy = true, same = true, named = false))
    }

    @Test fun stopBelongsOnlyToExactLiveOwnerAndReconciliationNeverExposesStop() {
        val identity = newTurnIdentity("owner", "server")
        val selected = TurnScope(identity, "a", 1)
        val turn = TurnTicket(selected, 1)
        assertTrue(composerOwnsStop(turn, TurnPhase.OPENING_OR_STREAMING, selected))
        assertFalse(composerOwnsStop(turn, TurnPhase.RECONCILING, selected))
        assertFalse(composerOwnsStop(turn, TurnPhase.PREPARING, selected))
        assertFalse(composerOwnsStop(null, TurnPhase.OPENING_OR_STREAMING, selected))
        assertFalse(composerOwnsStop(turn, TurnPhase.OPENING_OR_STREAMING, selected.copy(sessionId = "b")))
        assertFalse(composerOwnsStop(turn, TurnPhase.OPENING_OR_STREAMING, selected.copy(epoch = 2)))
        assertFalse(composerOwnsStop(turn, TurnPhase.OPENING_OR_STREAMING,
            selected.copy(identity = newTurnIdentity("owner", "server"))))
    }

    @Test fun queuedCrossSessionIsNotDispatchedByPreviousTurnTerminal() {
        data class Item(val id: String, val payload: String)
        val queue = RelayQueueBuckets(mutableMapOf(), mutableMapOf(), Item::id) { it.payload.length }
        val identity = newTurnIdentity("owner", "server")
        val lifecycle = StreamTurnLifecycle(identity)
        val a = TurnScope(identity, "a", 1)
        val b = TurnScope(identity, "b", 2)
        val ticket = checkNotNull(lifecycle.reserve(a, true, true))
        assertTrue(lifecycle.beginOpening(ticket, a))
        val intent = Item("next", "new request")
        assertEquals(ComposerSendLane.ENQUEUE_PAUSED, lane(busy = true, same = false))
        assertTrue(queue.enqueue(b.sessionId, intent))
        queue.pause(b.sessionId)
        assertNull(lifecycle.reserve(b, true, true)) // Existing foreground turn remains the authority.
        assertEquals(ticket, lifecycle.activeTicket)
        assertEquals(listOf(intent), queue.items(b.sessionId))
        assertTrue(queue.items(a.sessionId).isEmpty())
        assertTrue(queue.isPaused(b.sessionId))
        assertFalse(composerOwnsStop(ticket, lifecycle.phase, b))
        queue.clear() // Existing ViewModel clears all queue buckets on identity retirement.
        assertTrue(queue.items(b.sessionId).isEmpty())
    }
}
