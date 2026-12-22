package xyz.fenever.assistant.nativeapp.ui

import org.junit.Assert.*
import org.junit.Test

class ComposerReplyStateTest {
    data class Origin(val generation: Int, val session: String, val epoch: Int)
    private class Host {
        var visible: ReplyPresentation<String, Origin>? = null
        val state = ComposerReplyState<String, Any, Origin> { visible = it }
    }
    private val a = Origin(1, "A", 1)
    @Test fun pairIsAtomicAndSameReferenceSelectionGetsNewLease() {
        val h = Host()
        val scope = Any()
        h.state.select("ref", scope, a)
        val first = h.state.current(a)!!
        val rendered = h.visible!!
        assertSame(scope, first.scope)
        assertTrue(h.state.matches(rendered, a))
        h.state.select("ref", Any(), a)
        h.state.clear(first)
        h.state.clearRendered(rendered, a)
        assertNotNull(h.state.current(a))
        assertFalse(h.state.matches(rendered, a))
        assertFalse(h.state.matches(null, a))
        h.state.clearCurrent(a)
        assertNull(h.visible)
        assertTrue(h.state.matches(null, a))
    }
    @Test fun generationsAndSessionEpochsCannotReuseQuoteAndDisposeClears() {
        val h = Host()
        h.state.select("ref", Any(), a)
        val rendered = h.visible!!
        val b = a.copy(generation = 3)
        assertNull(h.state.current(b))
        assertFalse(h.state.matches(rendered, b))
        h.state.clearOutside(b)
        assertNull(h.visible)
        assertNull(h.state.current(a))
        h.state.select("new", Any(), b)
        h.state.dispose()
        assertNull(h.visible)
        h.state.select("stale", Any(), b)
        assertNull(h.state.current(b))
    }
}
