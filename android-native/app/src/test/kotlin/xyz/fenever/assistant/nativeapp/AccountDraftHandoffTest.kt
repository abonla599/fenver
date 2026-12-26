package xyz.fenever.assistant.nativeapp

import org.junit.Assert.*
import org.junit.Test

class AccountDraftHandoffTest {
    private val alpha = DraftAccountKey("alpha", "https://example.invalid", "1")
    private val beta = DraftAccountKey("beta", alpha.server, "2")
    private val draft = PlainAccountDraft("private draft", 2, 4)

    @Test fun explicitSwitchArchivesOnlyCurrentOwnerAndRestoresOnce() {
        val archive = AccountDraftHandoff()
        val lease = archive.register(alpha) { mapOf("" to draft, "sid" to draft) }
        archive.capture(beta)
        assertTrue(archive.take(beta).isEmpty())
        archive.capture(alpha)
        val other = archive.register(beta) { mapOf("" to PlainAccountDraft("other", 5, 5)) }
        archive.retire(lease)
        assertTrue(archive.take(beta).isEmpty())
        assertTrue(archive.take(alpha.copy(server = "https://other.invalid")).isEmpty())
        assertTrue(archive.take(alpha.copy(addedAt = "3")).isEmpty())
        assertEquals(mapOf("" to draft, "sid" to draft), archive.take(alpha))
        assertTrue(archive.take(alpha).isEmpty())
        archive.capture(beta)
        archive.retire(other)
        assertEquals("other", archive.take(beta).getValue("").text)
    }
    @Test fun removalAndServerResetRetireOldCallbacksAndData() {
        val archive = AccountDraftHandoff()
        archive.register(alpha) { mapOf("" to draft) }
        archive.capture(alpha)
        archive.forgetOwner(alpha.owner)
        archive.capture(alpha)
        assertTrue(archive.take(alpha).isEmpty())
        archive.register(beta) { mapOf("" to draft) }
        archive.capture(beta)
        archive.clear()
        archive.capture(beta)
        assertTrue(archive.take(beta).isEmpty())
    }
    @Test fun archiveIsBoundedAndCursorCannotExceedText() {
        val archive = AccountDraftHandoff()
        archive.register(alpha) { (0..40).associate { "sid$it" to PlainAccountDraft("x", -4, 200) } }
        archive.capture(alpha)
        val saved = archive.take(alpha)
        assertEquals(32, saved.size)
        assertTrue(saved.values.all { it.start == 0 && it.end == 1 })
        archive.register(alpha) { mapOf("" to draft) }
        archive.capture(alpha)
        archive.register(alpha) { emptyMap() }
        archive.capture(alpha)
        assertTrue(archive.take(alpha).isEmpty())
    }
}
