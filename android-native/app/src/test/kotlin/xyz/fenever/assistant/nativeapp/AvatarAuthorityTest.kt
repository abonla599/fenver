package xyz.fenever.assistant.nativeapp.ui

import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.RenewalIdentity

class AvatarAuthorityTest {
    private val a = RenewalIdentity("u_00000000", "https://one.invalid", 1)

    @Test fun oldServerFallbackAgreesWithServerDigestAndNeverRerolls() {
        for ((owner, expected) in listOf("u_00000000" to "cloud", "u_deadbeef" to "star",
            "u_abcdef01" to "star", "default_user" to "moon")) {
            repeat(50) { assertEquals(expected, stableAvatarFallback(owner)?.id) }
        }
        assertNull(stableAvatarFallback(""))
    }

    @Test fun readOnlyOrUnconfirmedServerCannotOpenEditor() {
        val gate = AvatarAuthority(a)
        assertNull(gate.openEditor(a, editable = false))
        val read = gate.beginRead(a)!!
        assertNull(gate.beginRead(a))
        assertNull(gate.openEditor(a, editable = true))
        assertTrue(gate.readCurrent(read, a))
        gate.finishRead(read)
        assertFalse(gate.readCurrent(read, a))
        assertNotNull(gate.openEditor(a, editable = true))
    }

    @Test fun pickerResultCannotAttachToReopenedEditorOrAnotherAccount() {
        val gate = AvatarAuthority(a)
        val first = gate.openEditor(a, true)!!
        val slot = ExternalInputSlot<AvatarEditorTicket>()
        assertTrue(slot.begin(first))
        assertFalse(slot.begin(first))
        assertTrue(gate.closeEditor(first))
        val second = gate.openEditor(a, true)!!
        assertSame(first, slot.consume())
        assertFalse(gate.selectionCurrent(first, a))
        assertTrue(gate.selectionCurrent(second, a))
        for (other in listOf(a.copy(owner = "b"), a.copy(server = "elsewhere"), a.copy(generation = 3))) {
            assertFalse(gate.selectionCurrent(second, other))
            assertNull(gate.beginSave(second, other, true))
        }
        gate.dispose()
        assertFalse(gate.selectionCurrent(second, a))
        assertNull(gate.beginSave(second, a, true))
    }

    @Test fun saveIsExplicitSingleFlightAndStaleCompletionCannotPublish() {
        val gate = AvatarAuthority(a)
        val editor = gate.openEditor(a, true)!!
        assertNull(gate.beginSave(editor, a, false))
        val save = gate.beginSave(editor, a, true)!!
        assertNull(gate.beginSave(editor, a, true))
        assertNull(gate.beginRead(a))
        assertFalse(gate.selectionCurrent(editor, a))
        assertFalse(gate.closeEditor(editor))
        assertTrue(gate.saveCurrent(save, a))
        assertFalse(gate.saveCurrent(save, a.copy(generation = 2)))
        assertTrue(gate.finishSave(save, success = false))
        // Uncertain result is not automatically replayed; caller disables editing
        // until a fresh authoritative read, and can explicitly close the editor.
        assertNull(gate.beginSave(editor, a, editable = false))
        assertTrue(gate.closeEditor(editor))
        val next = gate.beginRead(a)!!
        assertFalse(gate.finishSave(save, success = true))
        assertTrue(gate.readCurrent(next, a))
    }

    @Test fun successClosesExactEditorAndDisposalKillsAllOldReads() {
        val gate = AvatarAuthority(a)
        val editor = gate.openEditor(a, true)!!
        val save = gate.beginSave(editor, a, true)!!
        assertTrue(gate.finishSave(save, success = true))
        assertFalse(gate.editorCurrent(editor, a))
        val read = gate.beginRead(a)!!
        gate.dispose()
        assertFalse(gate.readCurrent(read, a))
        assertNull(gate.beginRead(a))
        val next = AvatarAuthority(a)
        val fresh = next.beginRead(a)!!
        assertFalse(next.readCurrent(read, a))
        assertTrue(next.readCurrent(fresh, a))
    }
}
