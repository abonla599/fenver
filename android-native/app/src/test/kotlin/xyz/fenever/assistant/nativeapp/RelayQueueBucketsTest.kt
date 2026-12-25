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
}
