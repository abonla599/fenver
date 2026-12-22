package xyz.fenever.assistant.nativeapp

import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.ui.RelayQueueBuckets

class RelayQueueBucketsTest {
    data class Item(val id: String, val text: String)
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
}
