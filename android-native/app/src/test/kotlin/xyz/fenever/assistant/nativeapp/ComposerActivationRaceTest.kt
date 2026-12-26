package xyz.fenever.assistant.nativeapp.ui

import kotlin.random.Random
import org.junit.Assert.*
import org.junit.Test

/** Real draft reducers on their intended serialized Main lane. ActivityResult,
 * upload and TextField callbacks are delivered in independently chosen orders. */
class ComposerActivationRaceTest {
    data class Draft(val text: String, val selection: Int = text.length)
    data class Attach(val id: String)

    private class Host(initial: String = "a") {
        var identity = true
        private var selected: ConversationDraftBucket<Draft, Attach>? = null
        fun create(): ConversationDraftBucket<Draft, Attach> {
            var text = Draft("")
            var rows = emptyList<DraftAttachmentRow<Attach>>()
            return ConversationDraftBucket({ text }, { text = it }, { rows }, { rows = it },
                { Draft("") }, Draft::text, Attach::id, Attach::id, { false }, { identity })
        }
        val book = ConversationDraftBook(initial, ::create, { selected }, { selected = it }, { identity })
        var draft by book.draft
        var files by book.attachments
        // The actual ChatUi renderer also checks the captured navigation and
        // owner. Neither changes on normal/reply focus switches in one session.
        fun acceptsEditor(bucket: ConversationDraftBucket<Draft, Attach>, lease: Any) =
            book.isActive(bucket) && bucket.state.ownsEditor(lease)
    }

    @Test fun oldOrdinaryEditorCannotOverwriteNewDraftAfterReplyFocusABA() {
        val h = Host()
        h.draft = Draft("ordinary")
        val ordinary = h.book.active
        val old = ordinary.state.editorLease
        assertTrue(h.book.selectReply("a", "ref"))
        h.draft = Draft("reply")
        h.book.closeReply()
        assertSame(ordinary, h.book.active)
        assertEquals(Draft("ordinary"), h.draft)
        h.draft = Draft("new ordinary")
        if (h.acceptsEditor(ordinary, old)) h.draft = Draft("ordinary")
        assertEquals("old editor republished a retired activation", Draft("new ordinary"), h.draft)
        assertTrue(h.acceptsEditor(ordinary, ordinary.state.editorLease))
    }

    @Test fun oldReplyEditorCannotOverwriteReopenedSameReferenceDraft() {
        val h = Host()
        h.draft = Draft("ordinary")
        assertTrue(h.book.selectReply("a", "ref"))
        h.draft = Draft("reply")
        val reply = h.book.active
        val old = reply.state.editorLease
        h.book.closeReply()
        assertTrue(h.book.selectReply("a", "ref"))
        assertSame(reply, h.book.active)
        assertEquals(Draft("reply"), h.draft)
        h.draft = Draft("new reply")
        if (h.acceptsEditor(reply, old)) h.draft = Draft("reply")
        assertEquals("old reply editor republished a retired activation", Draft("new reply"), h.draft)
        assertTrue(h.acceptsEditor(reply, reply.state.editorLease))
        h.book.closeReply()
        assertEquals(Draft("ordinary"), h.draft)
    }

    private data class Focus(val session: String, val ref: String? = null)
    private data class Callback(val bucket: ConversationDraftBucket<Draft, Attach>,
                                val lease: Any, val activation: Int, val value: Draft)

    @Test fun seededFocusTransitionsAndLateEditorEventsKeepIndependentDrafts() {
        val focuses = listOf(Focus("a"), Focus("a", "one"), Focus("a", "two"),
            Focus("b"), Focus("b", "one"), Focus("c"))
        repeat(32) { seed ->
            val r = Random(seed)
            val h = Host()
            val oracle = focuses.associateWith { Draft("") }.toMutableMap()
            var focus = focuses.first()
            var activation = 0
            val late = mutableListOf<Callback>()
            repeat(256) { step ->
                when (r.nextInt(5)) {
                    0 -> {
                        late += Callback(h.book.active, h.book.active.state.editorLease, activation, h.draft)
                        val value = Draft("typed-$seed-$step")
                        h.draft = value
                        oracle[focus] = value
                    }
                    1 -> {
                        val target = focuses.filterNot { it == focus }.random(r)
                        h.book.select(target.session)
                        target.ref?.let { assertTrue(h.book.selectReply(target.session, it)) }
                        activation++
                        focus = target
                        assertEquals("seed=$seed step=$step focus=$focus", oracle[focus], h.draft)
                    }
                    2 -> if (late.isNotEmpty()) {
                        val callback = late.random(r)
                        val valid = h.acceptsEditor(callback.bucket, callback.lease)
                        assertEquals("seed=$seed step=$step activation", callback.activation == activation, valid)
                        if (valid) {
                            h.draft = callback.value
                            oracle[focus] = callback.value
                        }
                    }
                    3 -> {
                        val capture = h.book.capture()
                        val oldEditor = h.book.active.state.editorLease
                        val sent = capture.value.text
                        // The typing revision, not simply text equality, proves
                        // whether the captured text remains the outgoing intent.
                        if (r.nextBoolean()) {
                            val newer = Draft("newer-$seed-$step")
                            h.draft = newer
                            oracle[focus] = newer
                            h.book.accepted(capture, sent, emptyList())
                            assertSame(oldEditor, h.book.active.state.editorLease)
                        } else {
                            h.book.accepted(capture, sent, emptyList())
                            oracle[focus] = Draft("")
                            activation++
                            assertFalse(h.book.ownsActiveEditor(oldEditor))
                        }
                    }
                    else -> {
                        // A genuine cursor change must not invalidate the mounted
                        // editor; it should be retained when switching drafts.
                        val d = Draft(h.draft.text, r.nextInt(h.draft.text.length + 1))
                        h.draft = d
                        oracle[focus] = d
                    }
                }
                assertEquals("seed=$seed step=$step focus=$focus", oracle[focus], h.draft)
                assertTrue(h.book.ownsActiveEditor(h.book.active.state.editorLease))
            }
            val previous = h.book.active
            val previousLease = previous.state.editorLease
            h.identity = false
            assertFalse(h.book.ownsActiveEditor(previousLease))
            assertFalse(h.acceptsEditor(previous, previousLease))
            assertEquals(Draft(""), h.draft)
            h.book.dispose()
            h.identity = true
            assertFalse(h.book.ownsActiveEditor(previousLease))
            val replacement = Host("a")
            assertFalse(replacement.book.ownsActiveEditor(previousLease))
        }
    }

    private data class Reservation(
        val session: String, val bucket: ConversationDraftBucket<Draft, Attach>,
        val token: DraftAttachmentToken, val label: String,
        var ready: Attach? = null, var failed: Boolean = false, var removed: Boolean = false,
    )

    @Test fun seededDelayedUploadCompletionAndDeletionOnlyChangeOriginalRows() {
        val sessions = listOf("a", "b", "c", "d", "e")
        repeat(24) { seed ->
            val r = Random(1000 + seed)
            val h = Host()
            val all = mutableListOf<Reservation>()
            var session = "a"
            repeat(256) { step ->
                fun activeRows(s: String) = all.filter { it.session == s && !it.removed }
                when (r.nextInt(6)) {
                    0 -> {
                        session = sessions.random(r)
                        h.book.select(session)
                    }
                    1 -> {
                        val label = "picked-$seed-$step"
                        val pending = all.count { !it.removed && !it.failed && it.ready == null }
                        val tokens = h.book.reserve(h.book.active, listOf(label to false))
                        if (activeRows(session).size >= MAX_DRAFT_ATTACHMENTS || pending >= MAX_HOST_STAGED_ATTACHMENTS)
                            assertNull(tokens)
                        else {
                            assertNotNull(tokens)
                            all += Reservation(session, h.book.active, tokens!!.single(), label)
                        }
                    }
                    2 -> if (all.isNotEmpty()) {
                        val row = all.random(r)
                        val value = Attach("file-${row.label}")
                        row.bucket.complete(row.token, value)
                        if (!row.removed && !row.failed && row.ready == null) row.ready = value
                    }
                    3 -> if (all.isNotEmpty()) {
                        val row = all.random(r)
                        row.bucket.fail(row.token)
                        if (!row.removed && row.ready == null) row.failed = true
                    }
                    4 -> activeRows(session).takeIf { it.isNotEmpty() }?.random(r)?.let { row ->
                        h.book.active.remove(row.token)
                        row.removed = true
                    }
                    else -> {
                        val drop = sessions.random(r)
                        h.book.drop(drop)
                        activeRows(drop).forEach { it.removed = true }
                    }
                }
                for (row in all) {
                    val pending = !row.removed && !row.failed && row.ready == null
                    assertEquals("seed=$seed step=$step label=${row.label}", pending, row.token.alive())
                    assertEquals(pending, row.bucket.owns(row.token))
                }
                val expected = activeRows(session)
                assertEquals("seed=$seed step=$step visible order", expected.map { it.token }, h.book.rows.map { it.token })
                assertEquals(expected.mapNotNull { it.ready }, h.files)
                assertEquals(expected.any { it.ready == null }, h.book.hasUnready)
            }
            h.identity = false
            h.book.dispose()
            assertTrue(all.none { it.token.alive() })
        }
    }

    @Test fun adoptingUnnamedDraftKeepsCaptureAndActivationButDifferentBucketDoesNot() {
        val h = Host("")
        h.draft = Draft("new unsent conversation")
        val local = h.book.active
        val capture = h.book.capture()
        val editor = local.state.editorLease
        h.book.adoptLocal("new")
        assertSame(local, h.book.active)
        assertTrue(h.book.current(capture))
        assertTrue(h.book.ownsActiveEditor(editor))
        h.book.select("other")
        assertFalse(h.book.ownsActiveEditor(editor))
        h.book.select("new")
        assertSame(local, h.book.active)
        assertEquals(Draft("new unsent conversation"), h.draft)
        assertFalse(h.book.ownsActiveEditor(editor))
        // The source capture is still bucket-owned. This is deliberately
        // distinct from the platform/editor activation lease.
        assertTrue(h.book.current(capture))
    }
}
