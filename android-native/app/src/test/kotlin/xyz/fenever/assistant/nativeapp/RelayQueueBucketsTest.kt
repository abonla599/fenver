package xyz.fenever.assistant.nativeapp

import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.ui.RelayQueueBuckets

class RelayQueueBucketsTest {
    data class Item(val id: String, val text: String, val attachment: String? = null, val k: Int = 1)
    private fun queue() = RelayQueueBuckets(mutableMapOf(), mutableMapOf(), Item::id) { it.text.length }
    @Test fun independentBucketsAndLimits() {
        val q = queue()
        repeat(20) { assertTrue(q.enqueue("a", Item("$it", "x"))) }
        assertFalse(q.enqueue("a", Item("overflow", "x")))
        assertTrue(q.enqueue("__draft__", Item("long", "x".repeat(20000))))
        assertFalse(q.enqueue("__draft__", Item("extra", "x")))
        assertEquals(20, q.items("a").size)
        q.pause("a")
        assertFalse(q.isPaused("__draft__"))
        q.clear()
        assertTrue(q.items("a").isEmpty())
        assertFalse(q.isPaused("a"))
    }
    @Test fun sameIntentCannotBeEnqueuedTwiceOrRenamedToAnotherIntent() {
        val q = queue()
        val first = Item("same", "original", "file")
        val second = Item("next", "waiting")
        assertTrue(q.enqueue("one", first))
        assertFalse(q.enqueue("one", first))
        assertFalse(q.enqueue("one", first.copy(text = "new duplicate payload")))
        assertTrue(q.enqueue("one", second))
        assertTrue(q.enqueue("two", first))
        assertFalse(q.edit("one", first.id) { it.copy(id = second.id) })
        assertFalse(q.edit("one", first.id) { it.copy(id = "new") })
        assertEquals(listOf(first, second), q.items("one"))
        assertTrue(q.takeHead("one", first))
        assertTrue(q.takeHead("one", second))
        assertTrue(q.items("one").isEmpty())
        assertEquals(listOf(first), q.items("two"))
    }

    @Test fun exactSnapshotClaimRejectsEditAndDeletedItem() {
        val q = queue()
        val a = Item("a", "old")
        q.enqueue("k", a)
        q.edit("k", "a") { it.copy(text = "new") }
        assertFalse(q.takeHead("k", a))
        assertFalse(q.take("k", a))
        val newer = q.items("k").first()
        assertTrue(q.takeHead("k", newer))
        assertFalse(q.take("k", newer))
    }
    @Test fun retainOnceAtOriginalHeadDoesNotOverwriteOtherBucket() {
        val q = queue()
        val a = Item("a", "first")
        val b = Item("b", "second")
        q.enqueue("old", a)
        q.enqueue("old", b)
        q.enqueue("new", b)
        assertTrue(q.takeHead("old", a))
        q.retain("old", a)
        q.retain("old", a)
        assertEquals(listOf(a, b), q.items("old"))
        assertTrue(q.isPaused("old"))
        assertEquals(listOf(b), q.items("new"))
        q.resume("old")
        assertFalse(q.isPaused("old"))
    }
    @Test fun editingCannotBypassBucketCharacterBudgetOrOverwriteAnotherSession() {
        val q = queue()
        val first = Item("same", "x".repeat(10_000), "fixture-image-id")
        val second = Item("second", "y".repeat(10_000))
        val other = Item("same", "other")
        assertTrue(q.enqueue("a", first))
        assertTrue(q.enqueue("a", second))
        assertTrue(q.enqueue("b", other))
        assertFalse(q.edit("a", first.id) { it.copy(text = "x".repeat(10_001)) })
        assertEquals(listOf(first, second), q.items("a"))
        assertEquals(listOf(other), q.items("b"))
        assertTrue(q.edit("a", first.id) { it.copy(text = "short") })
        val updated = q.items("a").first()
        assertEquals("fixture-image-id", updated.attachment)
        assertFalse(q.takeHead("a", first))
        assertTrue(q.takeHead("a", updated))
        assertFalse(q.edit("a", first.id) { it.copy(text = "stale") })
        assertEquals(listOf(second), q.items("a"))
    }
    @Test fun acceptedEditUpdatesTextAndEstimatedSizeTogetherButRejectedEditKeepsBoth() {
        val q = queue()
        val first = Item("first", "x".repeat(10_000), "image", k = 6)
        val second = Item("second", "y".repeat(10_000), k = 7)
        assertTrue(q.enqueue("a", first))
        assertTrue(q.enqueue("a", second))
        assertFalse(q.edit("a", first.id) { it.copy(text = "x".repeat(10_001), k = 8) })
        assertEquals(listOf(first, second), q.items("a"))
        assertTrue(q.edit("a", first.id) { it.copy(text = "short", k = 1) })
        assertEquals(listOf(first.copy(text = "short", k = 1), second), q.items("a"))
        assertEquals(8, q.items("a").sumOf { it.k })
    }
    @Test fun retainedOverflowIsNeverDroppedAndOnlyNonIncreasingEditsAreAllowed() {
        val q = queue()
        val restored = Item("restore", "x".repeat(10_000))
        val tail = Item("tail", "y".repeat(20_000))
        q.enqueue("a", restored)
        assertTrue(q.takeHead("a", restored))
        assertTrue(q.enqueue("a", tail))
        q.retain("a", restored)
        assertEquals(listOf(restored, tail), q.items("a"))
        assertTrue(q.isPaused("a"))
        assertFalse(q.edit("a", restored.id) { it.copy(text = "x".repeat(10_001)) })
        assertEquals(restored, q.items("a").first())
        assertTrue(q.edit("a", restored.id) { it.copy(text = "x".repeat(5000)) })
        assertTrue(q.edit("a", tail.id) { it.copy(text = "y".repeat(14_000)) })
        assertTrue(q.enqueue("a", Item("new", "z".repeat(1_000))))
        assertFalse(q.enqueue("a", Item("overflow", "z")))
    }

    private val a = Item("a", "first", "file-a")
    private val b = Item("b", "second")
    private val c = Item("c", "third", "file-c")

    @Test fun reorderedPendingItemsBecomeActualDispatchOrderAndKeepPayloads() {
        val q = queue()
        listOf(a, b, c).forEach { assertTrue(q.enqueue("one", it)) }
        assertTrue(q.enqueue("two", b))
        q.pause("one")
        val snapshot = q.items("one")
        assertTrue(q.move("one", snapshot, "c", 0))
        assertEquals(listOf(c, a, b), q.items("one"))
        assertTrue(q.isPaused("one"))
        assertEquals(listOf(b), q.items("two"))
        assertFalse(q.takeHead("one", a))
        assertTrue(q.takeHead("one", c))
        assertTrue(q.takeHead("one", a))
        assertTrue(q.takeHead("one", b))
        assertTrue(q.items("one").isEmpty())
    }

    @Test fun concurrentDispatchOrEditsInvalidateDragSnapshot() {
        val q = queue()
        listOf(a, b, c).forEach { q.enqueue("one", it) }
        val before = q.items("one")
        assertTrue(q.takeHead("one", a))
        assertFalse(q.move("one", before, "c", 0))
        assertEquals(listOf(b, c), q.items("one"))
        val beforeEdit = q.items("one")
        assertTrue(q.edit("one", "b") { it.copy(text = "changed") })
        assertFalse(q.move("one", beforeEdit, "c", 0))
        assertEquals(listOf(b.copy(text = "changed"), c), q.items("one"))
    }

    @Test fun idleLifecyclePauseCannotPoisonFreshConversationSend() {
        val q = queue()
        // ChatUi stops while no message is waiting; the next foreground turn
        // is a fresh user command, not an uncertain or retained old intent.
        q.pause("active")
        assertFalse(q.isPaused("active"))
        assertTrue(q.enqueue("active", a))
        assertFalse(q.isPaused("active"))
        assertTrue(q.takeHead("active", a))
    }

    @Test fun realPendingPauseSurvivesNewMessagesButNeverLeaksAfterDrain() {
        val q = queue()
        assertTrue(q.enqueue("active", a))
        q.pause("active")
        assertTrue(q.enqueue("active", b))
        assertTrue(q.isPaused("active"))
        assertTrue(q.enqueue("other", c))
        assertFalse(q.isPaused("other"))
        assertTrue(q.takeHead("active", a))
        assertTrue(q.isPaused("active"))
        assertTrue(q.take("active", b))
        assertFalse(q.isPaused("active"))
        assertTrue(q.enqueue("active", c))
        assertFalse(q.isPaused("active"))
        q.pause("active")
        q.delete("active", c.id)
        assertFalse(q.isPaused("active"))
        assertTrue(q.enqueue("active", a))
        assertFalse(q.isPaused("active"))
        assertTrue(q.takeHead("active", a))
        // An exact failed dispatch restored from preflight must still pause.
        q.retain("active", a)
        assertTrue(q.isPaused("active"))
        assertEquals(listOf(a), q.items("active"))
        assertEquals(listOf(c), q.items("other"))
    }

    @Test fun badIndexMissingItemAndStaleBucketDoNotMutateQueue() {
        val q = queue()
        listOf(a, b, c).forEach { q.enqueue("one", it) }
        val before = q.items("one")
        assertFalse(q.move("one", before, "a", -1))
        assertFalse(q.move("one", before, "a", 3))
        assertFalse(q.move("one", before, "missing", 1))
        assertFalse(q.move("other", before, "a", 1))
        assertEquals(before, q.items("one"))
        q.clear()
        assertFalse(q.move("one", before, "a", 1))
        assertTrue(q.items("one").isEmpty())
    }
}
