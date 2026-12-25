package xyz.fenever.assistant.nativeapp.ui

import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.AvatarRevisionImage
import xyz.fenever.assistant.nativeapp.RenewalIdentity

class AvatarPresentationTest {
    private val identity = RenewalIdentity("owner", "https://one.invalid", 1L)

    @Test fun previewIsImmediateButNotConfirmedAndFailureRestoresLastConfirmation() {
        val state = AvatarPresentation("previous-confirmed")
        val save = AvatarRequestTicket(identity)
        assertTrue(state.begin(save, "local-preview"))
        assertEquals("local-preview", state.display)
        // A stale read must not overwrite the preview, and the previous
        // confirmed state must survive an uncertain save.
        assertFalse(state.publishRead("stale-read"))
        assertFalse(state.rollback(AvatarRequestTicket(identity)))
        assertEquals("local-preview", state.display)
        assertTrue(state.rollback(save))
        assertEquals("previous-confirmed", state.display)
    }

    @Test fun confirmedCanonicalNotLocalPixelsWinsAndOnlyLatestOperationSettles() {
        val state = AvatarPresentation("old")
        val first = AvatarRequestTicket(identity)
        val second = AvatarRequestTicket(identity)
        assertTrue(state.begin(first, "photo-preview"))
        assertFalse(state.begin(second, "other-photo"))
        assertFalse(state.confirm(second, "not-our-response"))
        assertTrue(state.confirm(first, "server-canonical"))
        assertEquals("server-canonical", state.display)
        assertTrue(state.begin(second, "preset-preview"))
        assertFalse(state.confirm(first, "late-first"))
        assertFalse(state.rollback(first))
        assertEquals("preset-preview", state.display)
        assertTrue(state.confirm(second, "confirmed-preset"))
        assertEquals("confirmed-preset", state.display)
    }

    @Test fun disposalDropsAllGraphicsAndOldOperationCannotRepublish() {
        val state = AvatarPresentation<String?>("old-photo")
        val old = AvatarRequestTicket(identity)
        assertTrue(state.begin(old, "pending-photo"))
        state.clear(null)
        assertNull(state.display)
        assertFalse(state.confirm(old, "late-photo"))
        assertFalse(state.rollback(old))
        assertNull(state.display)
    }

    @Test fun revisionCheckedImageOnlyReusesForFreshMatchingIdentityAndCustomDescriptor() {
        val revision = "r-" + "a".repeat(32)
        val image = Any()
        val cache = AvatarRevisionImage(identity, revision, image)
        assertSame(image, cache.reuse(identity, revision, true))
        assertNull(cache.reuse(identity, revision, false))
        assertNull(cache.reuse(identity, "r-" + "b".repeat(32), true))
        assertNull(cache.reuse(identity.copy(owner = "other"), revision, true))
        assertNull(cache.reuse(identity.copy(server = "https://two.invalid"), revision, true))
        assertNull(cache.reuse(identity.copy(generation = 2), revision, true))
    }

    @Test fun closeVisualEditorDoesNotReleaseWriteAndFailedSaveAllowsNewRead() {
        val gate = AvatarAuthority(identity)
        val ticket = gate.openEditor(identity, true)!!
        val operation = gate.beginSave(ticket, identity, true)!!
        assertFalse(gate.closeEditor(ticket))
        assertNull(gate.beginRead(identity))
        assertNull(gate.openEditor(identity, true))
        assertFalse(gate.selectionCurrent(ticket, identity))
        assertTrue(gate.finishSave(operation, false))
        assertTrue(gate.closeEditor(ticket))
        assertNull(gate.openEditor(identity, editable = false))
        assertNotNull(gate.beginRead(identity))
    }
}
