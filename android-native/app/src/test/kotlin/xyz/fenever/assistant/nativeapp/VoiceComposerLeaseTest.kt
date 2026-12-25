package xyz.fenever.assistant.nativeapp.ui

import org.junit.Assert.*
import org.junit.Test

class VoiceComposerLeaseTest {
    private data class Draft(val text: String)
    private data class File(val id: String)
    private data class Launch(val epoch: Int)

    private class Host {
        var current = true
        private var active: ConversationDraftBucket<Draft, File>? = null
        private fun bucket(): ConversationDraftBucket<Draft, File> {
            var input = Draft("")
            var rows = emptyList<DraftAttachmentRow<File>>()
            return ConversationDraftBucket({ input }, { input = it }, { rows }, { rows = it },
                { Draft("") }, Draft::text, File::id, File::id, { false }, { current })
        }

        val book = ConversationDraftBook("A", ::bucket, { active }, { active = it }, { current })
        var input by book.draft
        var pending by book.attachments
        var quote: Any? = null
        val slot = ExternalInputSlot<VoiceComposerLease<Launch, Draft, File>>()
        val origin = Launch(1)

        fun launch() = slot.begin(VoiceComposerLease(origin, book.capture(), book.rows, quote))

        // Like the real callback, consume exactly once and check origin before
        // evaluating the original composer snapshot.
        fun result(currentOrigin: Launch = origin): Boolean =
            slot.consume()?.let { it.origin == currentOrigin && current && it.unchanged(book, quote) } == true
    }

    @Test fun unchangedIntentPermitsAutomaticSendOnce() {
        val h = Host()
        h.pending = listOf(File("explicitly-selected"))
        h.quote = Any()
        assertTrue(h.launch())
        assertTrue(h.result())
        assertFalse(h.result())
    }

    @Test fun asynchronousUploadCompletionCannotBecomeVoicePayload() {
        val h = Host()
        val token = h.book.reserve(h.book.active, listOf("selected but loading" to false))!!.single()
        assertTrue(h.launch())
        h.book.active.complete(token, File("completed while system voice waited"))
        assertFalse(h.result())
        assertEquals(listOf(File("completed while system voice waited")), h.pending)
    }

    @Test fun removeAndReselectSameFileCannotInheritVoiceLease() {
        val h = Host()
        h.pending = listOf(File("A"))
        assertTrue(h.launch())
        h.book.active.remove(h.book.active.rows.single().token)
        h.pending = listOf(File("A"))
        assertEquals(listOf(File("A")), h.pending)
        assertFalse(h.result())
    }

    @Test fun quoteReplacementEvenForSameMessageRetiresVoiceLease() {
        val h = Host()
        h.quote = Any()
        assertTrue(h.launch())
        h.quote = Any()
        assertFalse(h.result())
    }

    @Test fun editedDraftAndIdenticalTextRestorationIsNotSameIntent() {
        val h = Host()
        h.input = Draft("original")
        assertTrue(h.launch())
        h.input = Draft("new text")
        h.input = Draft("original")
        assertFalse(h.result())
        assertEquals(Draft("original"), h.input)
    }

    @Test fun changedOriginOrDisposedAccountCannotSend() {
        val h = Host()
        assertTrue(h.launch())
        h.book.select("B")
        assertFalse(h.result(Launch(2)))
        h.book.select("A")
        assertTrue(h.launch())
        h.current = false
        assertFalse(h.result())
    }
}
