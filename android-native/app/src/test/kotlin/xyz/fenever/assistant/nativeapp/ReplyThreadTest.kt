package xyz.fenever.assistant.nativeapp.ui

import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.ReplyTarget

class ReplyThreadTest {
    data class Draft(val text: String, val selection: Int = 0)
    data class File(val id: String)
    private class Host {
        var current = true
        var active: ConversationDraftBucket<Draft, File>? = null
        fun create(): ConversationDraftBucket<Draft, File> {
            var draft = Draft("")
            var rows = emptyList<DraftAttachmentRow<File>>()
            return ConversationDraftBucket({ draft }, { draft = it }, { rows }, { rows = it },
                { Draft("") }, Draft::text, File::id, File::id, { false }, { current })
        }
        val book = ConversationDraftBook("s", ::create, { active }, { active = it }, { current })
        var draft by book.draft
        var files by book.attachments
    }

    @Test fun repeatReplySendKeepsRefAndOrdinaryDraftAndAttachmentsSeparate() {
        val h = Host()
        h.draft = Draft("ordinary text", 5)
        h.files = listOf(File("ordinary"))
        val ordinary = h.book.active
        assertTrue(h.book.selectReply("s", "ref"))
        val reply = h.book.active
        assertNotSame(ordinary, reply)
        assertEquals(Draft(""), h.draft)
        assertTrue(h.files.isEmpty())
        h.draft = Draft("first", 5)
        h.files = listOf(File("reply-file"))
        h.book.accepted(h.book.capture(), "first", h.files)
        assertTrue(h.book.isReplyActive("s", "ref"))
        assertSame(reply, h.book.active)
        assertEquals(Draft(""), h.draft)
        assertTrue(h.files.isEmpty())
        h.draft = Draft("second", 6)
        h.book.accepted(h.book.capture(), "second", emptyList())
        assertTrue(h.book.isReplyActive("s", "ref"))
        h.book.closeReply()
        assertSame(ordinary, h.book.active)
        assertEquals(Draft("ordinary text", 5), h.draft)
        assertEquals(listOf(File("ordinary")), h.files)
    }

    @Test fun unfinishedReplyDraftAndLateAttachmentStayAtItsExactRef() {
        val h = Host()
        h.draft = Draft("ordinary")
        assertTrue(h.book.selectReply("s", "A"))
        h.draft = Draft("reply A")
        val a = h.book.active
        val token = h.book.reserve(a, listOf("video" to false))!!.single()
        val oldCapture = h.book.capture()
        h.book.closeReply()
        assertEquals("ordinary", h.draft.text)
        assertTrue(h.book.selectReply("s", "B"))
        assertEquals("", h.draft.text)
        assertFalse(h.book.owns(oldCapture))
        a.complete(token, File("attachment-A"))
        assertTrue(h.files.isEmpty())
        h.book.closeReply()
        h.book.select("other")
        assertFalse(h.book.selectReply("s", "A"))
        assertEquals("", h.draft.text)
        h.book.select("s")
        assertEquals("ordinary", h.draft.text)
        assertTrue(h.book.selectReply("s", "A"))
        assertSame(a, h.book.active)
        assertEquals("reply A", h.draft.text)
        assertEquals(listOf(File("attachment-A")), h.files)
        h.book.drop("s")
        assertFalse(a.current())
        assertFalse(h.book.isReplyActive("s", "A"))
    }

    @Test fun replyBucketsShareHostAttachmentCapAndIdentityRevocation() {
        val h = Host()
        val max = (1..MAX_DRAFT_ATTACHMENTS).map { "x$it" to false }
        for (r in listOf("a","b","c","d")) {
            assertTrue(h.book.selectReply("s", r))
            assertNotNull(h.book.reserve(h.book.active, max))
        }
        assertTrue(h.book.selectReply("s", "e"))
        assertNull(h.book.reserve(h.book.active, listOf("over" to false)))
        h.current = false
        assertFalse(h.book.selectReply("s", "a"))
        assertFalse(h.book.isReplyActive("s", "e"))
        assertEquals("", h.draft.text)
        h.book.dispose()
    }

    @Test fun threadUsesOnlyActualReplyRefsAndNotAdjacency() {
        val target = UiMsg("assistant", "target", messageRef = "r")
        val quote = ReplyTarget("r", "assistant", "target")
        val old = UiMsg("user", "same", messageRef = "old", replyTo = quote)
        val unrelated = UiMsg("assistant", "not linked", messageRef = "other")
        val receipt = "00000000-0000-4000-8000-000000000011"
        val pending = UiMsg("user", "same", replyTo = quote,
            localSend = LocalSendPresentation().observeStart(receipt))
        val wrong = UiMsg("user", "else", replyTo = ReplyTarget("else", "assistant", ""))
        val rows = listOf(target, old, unrelated, pending, wrong)
        assertEquals(listOf(old, pending), relatedReplyRows(rows, target))
        assertTrue(relatedReplyRows(rows + target.copy(), target).isEmpty())
        val confirmed = pending.copy(messageRef = receipt, localSend = null)
        assertFalse(hasCanonicalReplyReceipt(rows, listOf(target, old, unrelated, confirmed), "r"))
        assertTrue(hasCanonicalReplyReceipt(rows, listOf(target, old, unrelated, confirmed), "r", receipt))
        assertFalse(hasCanonicalReplyReceipt(rows, listOf(target, old, unrelated, confirmed), "r", "old"))
        val linkedAssistant = UiMsg("assistant", "verified answer", messageRef = "answer", replyTo = quote,
            replyUserRef = receipt)
        val noUserReceipt = linkedAssistant.copy(content = "no receipt", messageRef = "unproven", replyUserRef = null)
        val wrongUserReceipt = linkedAssistant.copy(content = "wrong", messageRef = "wrong-ref", replyUserRef = "other")
        assertEquals(listOf(old, confirmed, linkedAssistant), relatedReplyRows(
            listOf(target, old, unrelated, confirmed, linkedAssistant, noUserReceipt, wrongUserReceipt), target))
        assertFalse(relatedReplyRows(listOf(target, old, unrelated, linkedAssistant), target).contains(linkedAssistant))
        assertFalse(hasCanonicalReplyReceipt(rows, listOf(target, old, unrelated, confirmed.copy(replyTo = null)), "r", receipt))
        assertFalse(hasCanonicalReplyReceipt(rows, listOf(target, old, unrelated), "r", receipt))
        assertTrue(hasCanonicalReplyReceipt(rows, listOf(target, old, confirmed, UiMsg("user", "same", messageRef = "new2", replyTo = quote)), "r", receipt))
        assertFalse(hasCanonicalReplyReceipt(rows, listOf(target, old, confirmed, confirmed), "r", receipt))
        assertFalse(hasCanonicalReplyReceipt(rows, listOf(old, confirmed), "r", receipt))
    }
}
