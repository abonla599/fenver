package xyz.fenever.assistant.nativeapp.ui

import java.io.ByteArrayInputStream
import java.util.concurrent.CancellationException
import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.AccountDraftHandoff
import xyz.fenever.assistant.nativeapp.DraftAccountKey
import xyz.fenever.assistant.nativeapp.PlainAccountDraft

class ConversationDraftBookTest {
    data class Draft(val text: String, val selection: Int = 0, val composition: IntRange? = null)
    data class File(val id: String, val name: String = id, val image: Boolean = false)
    private class Host(init: String = "a") {
        var identity = true
        private var selected: ConversationDraftBucket<Draft, File>? = null
        fun create(): ConversationDraftBucket<Draft, File> {
            var input = Draft("")
            var rows = emptyList<DraftAttachmentRow<File>>()
            return ConversationDraftBucket({ input }, { input = it }, { rows }, { rows = it },
                { Draft("") }, Draft::text, File::id, File::name, File::image, { identity })
        }
        val book = ConversationDraftBook(init, ::create, { selected }, { selected = it }, { identity })
        var input by book.draft
        var ready by book.attachments
        fun reserve(vararg names: String) = book.reserve(book.active, names.map { it to false })!!
    }

    @Test fun blankTapPeelsOneLayerThenRestoresBothDrafts() {
        val h = Host()
        val ordinary = Draft("ordinary", 2)
        val quoted = Draft("输入abc", 3, 2..4)
        h.input = ordinary
        val reply = ComposerReplyState<String, String, String> { if (it == null) h.book.closeReply() }
        fun select() {
            assertTrue(h.book.selectReply("a", "ref"))
            reply.select("ref", "scope", "a")
        }
        select()
        h.input = quoted
        val file = h.reserve("pending").single()
        var attachments = true
        var keyboard = true
        fun layer() = blankDismissTarget(attachments, keyboard)
        fun down() = ReplyBlankTap(reply.current("a")!!.lease, layer())
        fun up(tap: ReplyBlankTap, editing: Boolean = false) {
            tap.dismiss(reply.current("a")?.lease, layer(), editing, {
                when (it) {
                    BlankDismissTarget.Attachments -> attachments = false
                    BlankDismissTarget.Keyboard -> keyboard = false
                }
            }, { reply.clearCurrent("a") })
        }
        up(down())
        assertFalse(attachments)
        assertTrue(keyboard)
        assertEquals(quoted, h.input)
        up(down())
        assertFalse(keyboard)
        assertEquals(quoted, h.input)
        val stale = down()
        select()
        up(stale)
        up(down(), editing = true)
        val interrupted = down()
        keyboard = true
        up(interrupted)
        assertTrue(keyboard)
        assertTrue(h.book.isReplyActive("a", "ref"))
        assertEquals(quoted, h.input)
        keyboard = false
        up(down())
        assertEquals(ordinary, h.input)
        assertTrue(h.book.rows.isEmpty())
        select()
        assertEquals(quoted, h.input)
        assertSame(file, h.book.rows.single().token)
        assertTrue(file.alive())
    }

    @Test fun perSessionTextSelectionAndReadyRowsRestoreWithoutLeaking() {
        val h = Host()
        h.input = Draft("alpha", 3, 1..2)
        val a = h.book.active
        val token = h.reserve("photo").single()
        assertEquals("photo", h.book.rows.single().label)
        assertTrue(h.book.hasUnready)
        h.book.select("b")
        assertEquals(Draft(""), h.input)
        assertTrue(h.book.rows.isEmpty())
        h.input = Draft("beta", 2)
        val b = h.book.active
        // Late accepted upload never targets selected B.
        a.complete(token, File("x", "alpha.png", true))
        assertTrue(h.ready.isEmpty())
        h.book.select("a")
        assertSame(a, h.book.active)
        assertEquals(Draft("alpha", 3, 1..2), h.input)
        assertEquals(listOf(File("x", "alpha.png", true)), h.ready)
        h.book.select("b")
        assertSame(b, h.book.active)
        assertEquals(Draft("beta", 2), h.input)
        assertTrue(h.ready.isEmpty())
    }

    @Test fun handoffRestoresOrdinaryTextWithoutReplyOrAttachmentAuthority() {
        val old = Host("a")
        old.input = Draft("alpha", 3)
        old.reserve("photo")
        old.book.selectReply("a", "ref")
        old.input = Draft("quoted text")
        val snapshot = old.book.ordinaryDraftValues()
        assertEquals(Draft("alpha", 3), snapshot["a"])
        assertFalse(snapshot.values.any { it.text == "quoted text" })
        old.book.dispose()
        val fresh = Host("a")
        fresh.book.restoreOrdinaryDraftValues(snapshot)
        assertEquals(Draft("alpha", 3), fresh.input)
        assertTrue(fresh.book.rows.isEmpty())
        assertFalse(fresh.book.isReplyActive("a", "ref"))
        fresh.input = Draft("new live text")
        fresh.book.restoreOrdinaryDraftValues(snapshot)
        assertEquals("new live text", fresh.input.text)
    }

    @Test fun emptySelectionAndAttachmentOnlySessionsCannotCrowdOutTextOnAccountReturn() {
        val old = Host("files")
        old.ready = listOf(File("photo"))
        repeat(32) { index ->
            old.book.select("s$index")
            old.input = Draft("draft $index", 2)
        }
        old.book.select("empty")
        val key = DraftAccountKey("a", "https://example.invalid", "1")
        val archive = AccountDraftHandoff()
        archive.register(key) {
            old.book.ordinaryDraftValues().mapValues { (_, d) ->
                PlainAccountDraft(d.text, d.selection, d.selection)
            }
        }
        archive.capture(key)
        old.book.dispose()
        val fresh = Host("empty")
        fresh.book.restoreOrdinaryDraftValues(archive.take(key).mapValues { (_, d) -> Draft(d.text, d.start) })
        assertEquals(Draft(""), fresh.input)
        fresh.book.select("files")
        assertTrue(fresh.book.rows.isEmpty())
        for (index in 31 downTo 0) {
            fresh.book.select("s$index")
            assertEquals(Draft("draft $index", 2), fresh.input)
        }
    }

    @Test fun newLocalAndAdoptionPreserveTheSameDraftCapture() {
        val h = Host()
        h.input = Draft("old")
        h.book.freshLocal()
        assertEquals(Draft(""), h.input)
        h.input = Draft("new local", 3)
        val local = h.book.active
        val before = h.book.capture()
        val token = h.reserve("picked").single()
        assertFalse(h.book.canAdoptLocal("a"))
        assertTrue(h.book.canAdoptLocal("new"))
        h.book.adoptLocal("new")
        assertSame(local, h.book.active)
        assertTrue(h.book.current(before))
        local.complete(token, File("p"))
        h.book.accepted(before, "new local", listOf(File("p")))
        assertEquals(Draft(""), h.input)
        assertTrue(h.book.rows.isEmpty())
        h.book.select("a")
        assertEquals("old", h.input.text)
    }

    @Test fun clearingFreshUnnamedDraftRetiresOldPendingWork() {
        val h = Host("")
        h.input = Draft("abandoned")
        val old = h.book.active
        val token = h.reserve("p").single()
        h.book.freshLocal()
        assertFalse(token.alive())
        assertFalse(old.owns(token))
        old.complete(token, File("late"))
        assertEquals(Draft(""), h.input)
        assertTrue(h.book.rows.isEmpty())
    }

    @Test fun identicalSelectionsExposePositionAndWaitingStateImmediately() {
        val h = Host()
        h.reserve("图片", "图片", "图片")
        assertEquals(listOf("1/3 排队中", "2/3 排队中", "3/3 排队中"),
            h.book.rows.mapIndexed { index, row -> row.feedback(index, h.book.rows.size) })
    }

    @Test fun progressAndRemovalStayWithTheirOwnReservation() {
        val h = Host()
        h.input = Draft("保留草稿")
        val bucket = h.book.active
        val (one, two, three) = h.reserve("附件", "附件", "附件")
        fun feedback() = bucket.rows.mapIndexed { i, row -> row.feedback(i, bucket.rows.size) }
        bucket.beginRead(one)
        assertEquals(listOf("1/3 读取中", "2/3 排队中", "3/3 排队中"), feedback())
        bucket.remove(two)
        bucket.beginRead(two)
        bucket.identify(two, "late", false)
        bucket.complete(two, File("late"))
        bucket.fail(one, DraftAttachmentFailure.PERMISSION)
        bucket.beginRead(three)
        bucket.identify(three, "ok.jpg", true)
        assertEquals(listOf("1/2 读取授权已失效", "2/2 上传中"), feedback())
        assertTrue(h.ready.isEmpty())
        bucket.complete(three, File("3", "ok.jpg", true))
        assertTrue(bucket.hasUnready)
        bucket.remove(one)
        assertEquals(listOf("已就绪"), feedback())
        assertEquals(listOf("3"), h.ready.map { it.id })
        assertEquals(Draft("保留草稿"), h.input)
    }

    @Test fun orderedReservationsFailureRemovalAndReadyOnlyAcceptedSend() {
        val h = Host()
        h.input = Draft("send")
        val a = h.book.active
        val (one, two, three) = h.reserve("one", "two", "three")
        a.complete(three, File("3"))
        a.fail(two)
        assertEquals(listOf("one", "two", "3"), h.book.rows.map { it.label })
        assertEquals(listOf(File("3")), h.ready)
        assertTrue(h.book.hasUnready)
        assertFalse(two.alive())
        a.remove(two)
        a.complete(one, File("1"))
        assertFalse(h.book.hasUnready)
        assertEquals(listOf(File("1"), File("3")), h.ready)
        val click = h.book.capture()
        val next = h.reserve("next").single()
        h.book.accepted(click, "send", listOf(File("1"), File("3")))
        assertEquals(Draft(""), h.input)
        assertEquals(listOf(next), h.book.rows.map { it.token })
        assertTrue(h.book.hasUnready)
    }

    @Test fun duplicateAndRemovedResultsCannotBecomeSendable() {
        val h = Host()
        val (one, two, three) = h.reserve("one", "two", "three")
        val a = h.book.active
        a.complete(one, File("same"))
        a.complete(two, File("same"))
        a.remove(three)
        a.complete(three, File("late"))
        assertEquals(listOf(File("same")), h.ready)
        assertFalse(three.alive())
        assertFalse(h.book.hasUnready)
    }

    @Test fun capsAreAtomicAcrossNamedSessions() {
        val h = Host()
        val max = (1..MAX_DRAFT_ATTACHMENTS).map { "a$it" to false }
        assertNotNull(h.book.reserve(h.book.active, max))
        assertNull(h.book.reserve(h.book.active, listOf("overflow" to false)))
        assertEquals(MAX_DRAFT_ATTACHMENTS, h.book.rows.size)
        for (sid in listOf("b", "c", "d")) {
            h.book.select(sid)
            assertNotNull(h.book.reserve(h.book.active, max))
        }
        h.book.select("e")
        assertNull(h.book.reserve(h.book.active, listOf("overflow host" to false)))
        assertTrue(h.book.rows.isEmpty())
        h.book.drop("a")
        assertNotNull(h.book.reserve(h.book.active, listOf("now" to false)))
    }

    @Test fun dropAndIdentityChangeFailClosedIncludingLateCallbacks() {
        val h = Host()
        h.input = Draft("private")
        val a = h.book.active
        val token = h.reserve("private attachment").single()
        val capture = h.book.capture()
        h.book.select("b")
        h.book.accepted(capture, "private", emptyList())
        h.book.drop("a")
        a.complete(token, File("late"))
        assertFalse(token.alive())
        h.book.select("a")
        assertEquals(Draft(""), h.input)
        assertTrue(h.book.rows.isEmpty())
        h.input = Draft("secret")
        val now = h.book.active
        val tok = h.reserve("secret p").single()
        h.identity = false
        assertEquals(Draft(""), h.input)
        assertTrue(h.book.rows.isEmpty())
        now.complete(tok, File("late2"))
        h.book.dispose()
        assertFalse(tok.alive())
        assertFalse(now.owns(tok))
    }

    @Test fun sameAccountProcessRestartCannotReuseOldEditorOrUnsentAttachment() {
        val key = DraftAccountKey("owner", "https://fixture.invalid", "incarnation")
        val before = Host("a")
        before.input = Draft("private old draft", 4)
        val oldBucket = before.book.active
        val oldEditor = oldBucket.state.editorLease
        val capture = before.book.capture()
        val token = before.reserve("pending file").single()
        val oldProcess = AccountDraftHandoff()
        val lease = oldProcess.register(key) {
            before.book.ordinaryDraftValues().mapValues { (_, d) ->
                PlainAccountDraft(d.text, d.selection, d.selection)
            }
        }
        // An ordinary same-process background/foreground retains drafts, but
        // destroying the process is not an explicit local account switch.
        before.book.select("b")
        before.input = Draft("other conversation")
        before.book.select("a")
        assertEquals(Draft("private old draft", 4), before.input)
        oldProcess.retire(lease)
        before.book.dispose()
        assertFalse(token.alive())

        val after = Host("a")
        val newProcess = AccountDraftHandoff()
        after.book.restoreOrdinaryDraftValues(newProcess.take(key).mapValues { (_, d) ->
            Draft(d.text, d.start)
        })
        assertEquals(Draft(""), after.input)
        assertTrue(after.book.rows.isEmpty())
        assertFalse(after.book.ownsActiveEditor(oldEditor))
        assertFalse(after.book.owns(capture))
        after.input = Draft("new session input", 2)
        oldBucket.complete(token, File("late old file"))
        after.book.accepted(capture, "private old draft", listOf(File("late old file")))
        assertEquals(Draft("new session input", 2), after.input)
        assertTrue(after.book.rows.isEmpty())
    }

    @Test fun boundedReadRejectsOversizeAndStopsOnRetirement() {
        val bytes = byteArrayOf(1, 2, 3, 4)
        assertArrayEquals(bytes, readBoundedAttachment(ByteArrayInputStream(bytes), 4) { true })
        try {
            readBoundedAttachment(ByteArrayInputStream(bytes), 3) { true }
            fail("oversize accepted")
        } catch (_: IllegalArgumentException) {}
        val token = DraftAttachmentToken()
        val source = object : ByteArrayInputStream(bytes) {
            override fun read(b: ByteArray, off: Int, len: Int): Int {
                val n = super.read(b, off, len)
                token.retire()
                return n
            }
        }
        try {
            readBoundedAttachment(source, 4, token::alive)
            fail("retired source accepted")
        } catch (_: CancellationException) {}
    }
}
