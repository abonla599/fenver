package xyz.fenever.assistant.nativeapp.ui

import org.junit.Assert.*
import org.junit.Test

class ComposerDraftStateTest {
    data class Draft(val text: String, val selection: Int = 0, val composition: Int? = null)
    data class Attach(val id: String)
    private class Host {
        var input = Draft("")
        var files = emptyList<Attach>()
        val state = ComposerDraftState({ input }, { input = it }, { files }, { files = it },
            { Draft("") }, Draft::text, Attach::id)
        var draft by state.draft
        var attachments by state.attachments
    }
    @Test fun unchangedAcceptedDraftClearsAndOnlyCapturedFilesRemoved() {
        val h = Host()
        h.draft = Draft("fixture", 4)
        h.attachments = listOf(Attach("a"))
        val click = h.state.capture()
        h.attachments += Attach("b")
        h.state.accepted(click, "fixture", listOf(Attach("a")))
        assertEquals(Draft(""), h.draft)
        assertEquals(listOf(Attach("b")), h.attachments)
    }
    @Test fun selectionCompositionAndIdenticalCallbacksCannotRetainAlreadySentText() {
        val h = Host()
        h.draft = Draft("qapausehold", 11, 5)
        val click = h.state.capture()
        h.draft = click.value
        h.draft = Draft("qapausehold", 0, null)
        assertFalse(h.state.current(click)) // voice/recovery remain exact.
        h.state.accepted(click, "qapausehold", emptyList())
        assertEquals(Draft(""), h.draft)
    }
    @Test fun staleEditorCannotRepublishAcceptedDraftAndNewEditorCanType() {
        val h = Host()
        h.draft = Draft("qapausehold")
        val click = h.state.capture()
        val oldEditor = h.state.editorLease
        assertTrue(h.state.ownsEditor(oldEditor))
        h.state.accepted(click, "qapausehold", emptyList())
        // The live callback uses ownsEditor before assigning input.
        if (h.state.ownsEditor(oldEditor)) h.draft = click.value
        assertEquals(Draft(""), h.draft)
        val newEditor = h.state.editorLease
        assertTrue(h.state.ownsEditor(newEditor))
        if (h.state.ownsEditor(newEditor)) h.draft = Draft("qapausenext")
        assertEquals(Draft("qapausenext"), h.draft)
        h.state.accepted(click, "qapausehold", emptyList())
        assertEquals(Draft("qapausenext"), h.draft)
    }
    @Test fun newTextDuringPreparationAndMismatchedSendRetainEditorAndDraft() {
        val h = Host()
        h.draft = Draft("qapausehold")
        val click = h.state.capture()
        val editor = h.state.editorLease
        h.draft = Draft("qapausenext")
        h.state.accepted(click, "qapausehold", emptyList())
        assertEquals(Draft("qapausenext"), h.draft)
        assertTrue(h.state.ownsEditor(editor))
        h.state.accepted(h.state.capture(), "different outgoing text", emptyList())
        assertEquals(Draft("qapausenext"), h.draft)
        assertTrue(h.state.ownsEditor(editor))
    }
    @Test fun editedThenIdenticalDraftIsNotTheSameIntent() {
        val h = Host()
        h.draft = Draft("fixture", 4)
        val click = h.state.capture()
        h.draft = Draft("new")
        h.draft = click.value
        h.state.accepted(click, "fixture", emptyList())
        assertEquals(click.value, h.draft)
        assertFalse(h.state.current(click))
    }
    @Test fun foreignCaptureAndDisposedOwnerCannotChangeDraft() {
        val a = Host()
        val b = Host()
        a.draft = Draft("a")
        b.draft = Draft("b")
        b.attachments = listOf(Attach("b"))
        b.state.accepted(a.state.capture(), "a", listOf(Attach("b")))
        assertEquals(Draft("b"), b.draft)
        assertEquals(listOf(Attach("b")), b.attachments)
        b.state.dispose()
        b.draft = Draft("stale")
        assertEquals(Draft(""), b.draft)
    }
}
