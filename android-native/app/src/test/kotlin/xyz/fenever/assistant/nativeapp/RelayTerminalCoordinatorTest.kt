package xyz.fenever.assistant.nativeapp.ui

import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.RenewalIdentity

class RelayTerminalCoordinatorTest {
    private class Fixture {
        var state = SessionNavigationSnapshot<UiMsg>("session-a", epoch = 3)
        val owner = RenewalIdentity("owner", "server", 1)
        var activeOwner = owner
        var mounted = true
        var historyBlocked = false
        val nav = SessionNavigation("owner", "server", { state }, { state = it })
        val turnScope = TurnScope(newTurnIdentity("owner", "server"), state.sessionId, state.epoch)
        val turn = TurnTicket(turnScope, 1)
        val origin = QueueOrigin(owner, nav.capture(), "session-a")
        val queue = RelayQueueBuckets(mutableMapOf<String, List<QueuedMsg>>(),
            mutableMapOf<String, Boolean>(), QueuedMsg::id, { it.text.length })
        val slot = RelayDispatchSlot<QueuedMsg, QueueOrigin>()
        val pending = QueuedMsg("explicit", "next", listOf(AttItem("image", "x.jpg", "image", 7)), 1)
        val tail = QueuedMsg("tail", "tail", emptyList(), 1)

        fun reserve(): RelayInterrupt<QueuedMsg, QueueOrigin> {
            queue.enqueue(origin.key, pending)
            queue.enqueue(origin.key, tail)
            val command = slot.reserveInterrupt(pending, origin, turn)!!
            assertTrue(queue.take(origin.key, pending))
            queue.pause(origin.key)
            return command
        }

        fun resolve(sid: String = turn.scope.sessionId, epoch: Int = turn.scope.epoch,
                    verified: Boolean = true, operation: TurnTicket = turn): RelayTerminalAction =
            resolveRelayTerminal(sid, epoch, verified, operation, slot, queue,
                identityAndHostCurrent = { it.identity == activeOwner && mounted },
                navigationCurrent = { nav.current(it.ticket) { activeOwner == owner && mounted } },
                selectionMatches = { it.ticket.sessionId == state.sessionId && it.ticket.epoch == state.epoch },
                historyWritesBlocked = { historyBlocked })
    }

    @Test fun interruptMustMatchVisibleSessionEpochAndOwnedRunBeforeQueueOrStop() {
        val f = Fixture()
        assertTrue(f.queue.enqueue(f.origin.key, f.pending))
        val other = QueuedMsg("other", "B queued", emptyList(), 1)
        assertTrue(f.queue.enqueue("session-b", other))
        val control = StreamControlSlot<String, Any>()
        val owned = control.begin("scope", Any(), f.turnScope.sessionId, f.turnScope.epoch)
        var stops = 0
        fun tryInterrupt(current: TurnScope, runSid: String = owned.sessionId,
                         runEpoch: Int = owned.epoch, identityCurrent: Boolean = true) {
            if (canReserveRelayInterrupt(f.turn, current, runSid, runEpoch, identityCurrent)) {
                val key = current.sessionId
                val item = if (key == "session-b") other else f.pending
                val origin = f.origin.copy(key = key, ticket = f.origin.ticket.copy(
                    sessionId = key, epoch = current.epoch))
                assertNotNull(f.slot.reserveInterrupt(item, origin, f.turn))
                assertTrue(f.queue.take(key, item))
                assertTrue(control.claimStop(owned))
                stops++
            }
        }
        tryInterrupt(f.turnScope.copy(sessionId = "session-b"))
        tryInterrupt(f.turnScope.copy(epoch = f.turnScope.epoch + 2)) // A -> B -> A
        tryInterrupt(f.turnScope.copy(identity = newTurnIdentity("owner", "server")))
        tryInterrupt(f.turnScope.copy(identity = newTurnIdentity("another", "server")))
        tryInterrupt(f.turnScope.copy(identity = newTurnIdentity("owner", "different-server")))
        tryInterrupt(f.turnScope, identityCurrent = false) // old credential generation
        tryInterrupt(f.turnScope, runSid = "another-run-session")
        tryInterrupt(f.turnScope, runEpoch = owned.epoch + 1)
        assertEquals(0, stops)
        assertFalse(owned.stopClaimed)
        assertNull(f.slot.interrupt)
        assertEquals(listOf(f.pending), f.queue.items(f.origin.key))
        assertEquals(listOf(other), f.queue.items("session-b"))
        // Existing same-session interruption still reserves and stops exactly once.
        tryInterrupt(f.turnScope)
        assertEquals(1, stops)
        assertTrue(owned.stopClaimed)
        assertNotNull(f.slot.interrupt)
        assertTrue(f.queue.items(f.origin.key).isEmpty())
        assertEquals(listOf(other), f.queue.items("session-b"))
    }

    @Test fun verifiedExactTurnPromotesOnceWithoutReplacingComposerOrQueue() {
        val f = Fixture()
        val command = f.reserve()
        val result = f.resolve() as RelayTerminalAction.Send
        assertSame(command.dispatch, result.claim)
        assertSame(f.slot.active, result.claim)
        assertEquals(f.origin, result.claim.origin)
        assertEquals(f.pending, result.claim.item)
        assertEquals(listOf(f.tail), f.queue.items(f.origin.key))
        assertTrue(f.queue.isPaused(f.origin.key))
        assertSame(RelayTerminalAction.Automatic, f.resolve())
        assertTrue(f.slot.accept(result.claim))
        assertFalse(f.slot.restoreUnaccepted(result.claim))
    }

    @Test fun differentFinishedTurnDoesNotConsumeTheReservedCommand() {
        val f = Fixture()
        val command = f.reserve()
        assertSame(RelayTerminalAction.Automatic, f.resolve(operation = TurnTicket(f.turnScope, 2)))
        assertSame(command, f.slot.interrupt)
        assertSame(command.dispatch, (f.resolve() as RelayTerminalAction.Send).claim)
    }

    @Test fun missingTerminalOrBlockedHistoryRetainsExactlyOneOriginalQueueHead() {
        val unknown = Fixture()
        unknown.reserve()
        unknown.historyBlocked = true
        assertSame(RelayTerminalAction.HistoryBlocked, unknown.resolve(verified = false))
        val notVerified = Fixture()
        notVerified.reserve()
        assertSame(RelayTerminalAction.RetainedAfterSwitch, notVerified.resolve(verified = false))
        val locked = Fixture()
        locked.reserve()
        locked.historyBlocked = true
        assertSame(RelayTerminalAction.HistoryBlocked, locked.resolve())
        for (f in listOf(unknown, notVerified, locked)) {
            assertEquals(listOf(f.pending, f.tail), f.queue.items(f.origin.key))
            assertTrue(f.queue.isPaused(f.origin.key))
            assertNull(f.slot.active)
            assertSame(RelayTerminalAction.Automatic, f.resolve())
            assertEquals(listOf(f.pending, f.tail), f.queue.items(f.origin.key))
        }
    }

    @Test fun navigationOrCapturedTerminalMismatchRetainsOriginalBucketOnly() {
        val session = Fixture().apply { reserve(); nav.beginRead("session-b") }
        val epoch = Fixture().apply { reserve(); nav.beginRead("session-a") }
        val terminal = Fixture().apply { reserve() }
        assertSame(RelayTerminalAction.RetainedAfterSwitch, session.resolve())
        assertSame(RelayTerminalAction.RetainedAfterSwitch, epoch.resolve())
        assertSame(RelayTerminalAction.RetainedAfterSwitch, terminal.resolve(sid = "session-b"))
        for (f in listOf(session, epoch, terminal)) {
            assertEquals(listOf(f.pending, f.tail), f.queue.items(f.origin.key))
            assertTrue(f.queue.items("session-b").isEmpty())
            assertNull(f.slot.active)
        }
    }

    @Test fun accountOrServerOrMountChangeNeverPublishesQueueOrNoticeIntoNewHost() {
        val changed = Fixture().apply { reserve(); activeOwner = RenewalIdentity("other", "server", 2) }
        val server = Fixture().apply { reserve(); activeOwner = RenewalIdentity("owner", "other", 2) }
        val generation = Fixture().apply { reserve(); activeOwner = RenewalIdentity("owner", "server", 2) }
        val mount = Fixture().apply { reserve(); mounted = false; nav.dispose() }
        for (f in listOf(changed, server, generation, mount)) {
            assertSame(RelayTerminalAction.NoAction, f.resolve())
            assertEquals(listOf(f.tail), f.queue.items(f.origin.key))
            assertNull(f.slot.active)
            assertNull(f.slot.interrupt)
        }
    }

    @Test fun occupiedDispatchCannotBeReplacedAndReservedItemIsReturnedPaused() {
        val f = Fixture()
        f.reserve()
        val previous = f.slot.claim(f.tail, f.origin)!!
        assertSame(RelayTerminalAction.NoAction, f.resolve())
        assertSame(previous, f.slot.active)
        assertEquals(listOf(f.pending, f.tail), f.queue.items(f.origin.key))
        assertTrue(f.queue.isPaused(f.origin.key))
    }
}
