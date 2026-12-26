package xyz.fenever.assistant.nativeapp

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.ui.*

class AttachmentIntakeTest {
    private class Fixture {
        var state = SessionNavigationSnapshot<UiMsg>("session-a")
        val navigation = SessionNavigation("owner", "server", { state }, { state = it })
        // No live Prefs or Android context: these injected predicates stand in
        // for production request-identity and captured-token lease checks.
        var identityCurrent = true
        var tokenCurrent = true
        val scope = MessageScope("owner", "server", null)
        val accepted = mutableListOf<AttItem>()
        val errors = mutableListOf<Exception>()
        var reads = 0
        var uploads = 0
        val ticket = AttachmentLaunch(navigation.capture(), scope, editorLease = Any())
        fun current(t: AttachmentLaunch) = navigation.current(t.navigation) { identityCurrent } &&
            t.scope === scope && tokenCurrent

        suspend fun complete(
            payload: AttachmentPayload = AttachmentPayload(byteArrayOf(1, 2), "camera.jpg", "image/jpeg"),
            duringRead: () -> Unit = {},
            duringUpload: () -> Unit = {},
            credentialCurrent: (MessageScope) -> Boolean = { it === scope && tokenCurrent },
        ) = completeAttachmentUpload(ticket, ::current, read = {
            reads++
            duringRead()
            payload
        }, onAccepted = { accepted += it }, onFailure = { errors += it },
            scopeCurrent = credentialCurrent, transport = { sent, requestScope ->
                uploads++
                assertSame(scope, requestScope)
                assertSame(payload, sent)
                duringUpload()
                UploadInfo(id = "stored", name = sent.name,
                    kind = if (sent.mime.startsWith("image/")) "image" else "file",
                    mime = sent.mime, size = sent.bytes.size.toLong())
            }, ioDispatcher = Dispatchers.Unconfined)
    }

    @Test fun acceptedImageAndFileForwardOriginalBytesMimeAndScopeExactlyOnce() = runBlocking {
        for ((mime, name, kind) in listOf(
            Triple("image/jpeg", "camera.jpg", "image"),
            Triple("audio/wav", "recording.wav", "file"),
            Triple("application/pdf", "notes.pdf", "file"))) {
            val f = Fixture()
            f.complete(AttachmentPayload(byteArrayOf(1, 2, 3), name, mime))
            assertEquals(1, f.reads)
            assertEquals(1, f.uploads)
            assertEquals(listOf(AttItem("stored", name, kind, 3)), f.accepted)
            assertTrue(f.errors.isEmpty())
        }
    }

    @Test fun staleOwnerOrSessionBeforeReadDoesNotReadOrUpload() = runBlocking {
        val owner = Fixture().apply { identityCurrent = false }
        owner.complete()
        val session = Fixture().apply { navigation.beginRead("session-b") }
        session.complete()
        val remounted = Fixture().apply { navigation.dispose() }
        remounted.complete()
        for (f in listOf(owner, session, remounted)) {
            assertEquals(0, f.reads)
            assertEquals(0, f.uploads)
            assertTrue(f.accepted.isEmpty())
            assertTrue(f.errors.isEmpty())
        }
    }

    @Test fun credentialRevocationAtIoBoundaryIsCancellationNotFailure() = runBlocking {
        val f = Fixture()
        try {
            f.complete(credentialCurrent = { false })
            fail("expected scope cancellation")
        } catch (_: CancellationException) {
            assertEquals(0, f.reads)
            assertEquals(0, f.uploads)
            assertTrue(f.accepted.isEmpty())
            assertTrue(f.errors.isEmpty())
        }
    }

    @Test fun navigationOrCredentialChangeAfterReadSuppressesUpload() = runBlocking {
        val navigation = Fixture()
        navigation.complete(duringRead = { navigation.navigation.beginRead("session-a") })
        val credential = Fixture()
        credential.complete(duringRead = { credential.tokenCurrent = false })
        for (f in listOf(navigation, credential)) {
            assertEquals(1, f.reads)
            assertEquals(0, f.uploads)
            assertTrue(f.accepted.isEmpty())
            assertTrue(f.errors.isEmpty())
        }
    }

    @Test fun resultFromPreviousGenerationCannotAppendOrDisplayError() = runBlocking {
        val late = Fixture()
        late.complete(duringUpload = { late.navigation.beginRead("session-b") })
        val failure = Fixture()
        failure.complete(duringUpload = {
            failure.tokenCurrent = false
            throw IllegalStateException("old token")
        })
        for (f in listOf(late, failure)) {
            assertEquals(1, f.reads)
            assertEquals(1, f.uploads)
            assertTrue(f.accepted.isEmpty())
            assertTrue(f.errors.isEmpty())
        }
    }

    @Test fun readOrTransportFailureReportsOnceAndDoesNotRetry() = runBlocking {
        val read = Fixture()
        read.complete(duringRead = { throw IllegalStateException("file missing") })
        assertEquals(1, read.reads)
        assertEquals(0, read.uploads)
        assertEquals("file missing", read.errors.single().message)
        val upload = Fixture()
        upload.complete(duringUpload = { throw IllegalStateException("response lost") })
        assertEquals(1, upload.reads)
        assertEquals(1, upload.uploads)
        assertEquals("response lost", upload.errors.single().message)
        assertTrue(upload.accepted.isEmpty())
    }

    @Test fun coroutineCancellationPropagatesAndNeverPublishesError() = runBlocking {
        val f = Fixture()
        try {
            f.complete(duringUpload = { throw CancellationException("cancel") })
            fail("cancellation must propagate")
        } catch (_: CancellationException) {
            assertEquals(1, f.uploads)
            assertTrue(f.accepted.isEmpty())
            assertTrue(f.errors.isEmpty())
        }
    }

    @Test fun acceptedBatchPublishesToOriginalBucketAfterNavigationAndDiscardsRetiredResult() = runBlocking {
        val f = Fixture()
        var input = ""
        var rows = emptyList<DraftAttachmentRow<AttItem>>()
        val original = ConversationDraftBucket({ input }, { input = it }, { rows }, { rows = it },
            { "" }, { it }, AttItem::id, AttItem::name, { it.kind == "image" }, { f.identityCurrent })
        val (one, two) = original.reserve(listOf("x" to false, "y" to false))!!
        // First explicit picker result has already passed navigation scope;
        // only that accepted origin bucket may receive the asynchronous result.
        f.navigation.beginRead("session-b")
        val next = SessionNavigationSnapshot<UiMsg>("session-b")
        suspend fun complete(t: DraftAttachmentToken, removeDuringRead: Boolean) {
            completeAttachmentUpload(f.ticket, { it === f.ticket && original.owns(t) && f.tokenCurrent },
                read = {
                    f.reads++
                    if (removeDuringRead) original.remove(t)
                    AttachmentPayload(byteArrayOf(7), "x.txt", "text/plain")
                },
                onAccepted = { original.complete(t, it) },
                onFailure = { original.fail(t) },
                scopeCurrent = { it === f.scope && t.alive() && f.tokenCurrent },
                transport = { payload, _ ->
                    f.uploads++
                    UploadInfo(id = "id", name = payload.name, kind = "file", mime = payload.mime, size = 1)
                }, ioDispatcher = Dispatchers.Unconfined)
        }
        complete(one, false)
        complete(two, true)
        assertEquals(2, f.reads)
        assertEquals(1, f.uploads)
        assertEquals(listOf(AttItem("id", "x.txt", "file", 1)), original.ready)
        assertFalse(two.alive())
        assertTrue(next.messages.isEmpty())
    }

    @Test fun launcherSlotKeepsOriginalTicketAndFailureOnlyClearsItsOwnSlot() {
        val f = Fixture()
        val slot = ExternalInputSlot<AttachmentLaunch>()
        var launches = 0
        val newer = AttachmentLaunch(f.navigation.capture(), f.scope, editorLease = Any())
        launchAttachmentPicker(slot, f.ticket, f::current, { launches++ }, { f.errors += it })
        launchAttachmentPicker(slot, newer, f::current, { launches++ }, { f.errors += it })
        assertEquals(1, launches)
        assertSame(f.ticket, slot.consume())
        launchAttachmentPicker(slot, newer, f::current,
            { throw IllegalStateException("no camera") }, { f.errors += it })
        assertNull(slot.consume())
        assertEquals("no camera", f.errors.single().message)
        launchAttachmentPicker(slot, newer, f::current, { launches++ }, { f.errors += it })
        assertEquals(2, launches)
        slot.dispose()
        assertNull(slot.consume())
        f.navigation.beginRead("session-b")
        launchAttachmentPicker(slot, newer, f::current, { launches++ }, { f.errors += it })
        assertEquals(2, launches)
    }

    private class FocusFixture {
        var identity = true
        private var selected: ConversationDraftBucket<String, AttItem>? = null
        private fun create(): ConversationDraftBucket<String, AttItem> {
            var input = ""
            var rows = emptyList<DraftAttachmentRow<AttItem>>()
            return ConversationDraftBucket({ input }, { input = it }, { rows }, { rows = it },
                { "" }, { it }, AttItem::id, AttItem::name, { it.kind == "image" }, { identity })
        }
        val book = ConversationDraftBook("session-a", ::create, { selected }, { selected = it }, { identity })
        var draft by book.draft
        private var navState = SessionNavigationSnapshot<UiMsg>("session-a")
        val navigation = SessionNavigation("owner", "server", { navState }, { navState = it })
        val scope = MessageScope("owner", "server", null)
        val slot = ExternalInputSlot<AttachmentLaunch>()
        var launches = 0

        // Exact production picker gate: nav + credential + current visible
        // editor activation. No real credentials, platform URI or device.
        fun current(t: AttachmentLaunch) = navigation.current(t.navigation) { identity } &&
            book.ownsActiveEditor(t.editorLease) && t.scope === scope
        fun launch(): AttachmentLaunch {
            val t = AttachmentLaunch(navigation.capture(), scope, editorLease = book.active.state.editorLease)
            launchAttachmentPicker(slot, t, ::current, { launches++ }, { throw it })
            return t
        }
        fun consume(): DraftAttachmentToken? {
            val t = slot.consume() ?: return null
            if (!current(t)) return null
            return book.reserve(book.active, listOf("picked" to false))?.single()
        }
    }

    @Test fun pickerResultAfterSameSessionReplyFocusChangeIsDiscardedBeforeAnyReservation() {
        val f = FocusFixture()
        f.draft = "ordinary"
        val ordinary = f.book.active
        val ticket = f.launch()
        assertTrue(f.current(ticket))
        assertTrue(f.book.selectReply("session-a", "message-ref"))
        f.draft = "quoted"
        // The navigation coordinate really is still current; focus is the
        // independent boundary which must reject this ordinary picker result.
        assertTrue(f.navigation.current(ticket.navigation) { f.identity })
        assertFalse(f.current(ticket))
        assertNull(f.consume())
        assertTrue(f.book.rows.isEmpty())
        f.book.closeReply()
        assertSame(ordinary, f.book.active)
        assertEquals("ordinary", f.draft)
        assertTrue(f.book.rows.isEmpty())

        val aba = f.launch()
        assertTrue(f.book.selectReply("session-a", "message-ref"))
        f.book.closeReply()
        assertSame(ordinary, f.book.active)
        assertFalse(f.current(aba))
        assertNull(f.consume())
        assertTrue(f.book.rows.isEmpty())
    }

    @Test fun pickerAcceptedInReplyKeepsOriginalRowAcrossFocusChangeButReopenedEditorRejectsOldLaunch() = runBlocking {
        val f = FocusFixture()
        assertTrue(f.book.selectReply("session-a", "message-ref"))
        val reply = f.book.active
        f.draft = "reply"
        val old = f.launch()
        f.book.closeReply()
        assertTrue(f.book.selectReply("session-a", "message-ref"))
        assertSame(reply, f.book.active)
        assertFalse(f.current(old))
        assertNull(f.consume())

        val fresh = f.launch()
        // An ordinary edit inside the same activation does not retire picker.
        f.draft = "edited reply"
        assertTrue(f.current(fresh))
        val token = f.consume()!!
        assertNull(f.consume()) // platform result consumed once
        f.book.closeReply()
        assertFalse(f.current(fresh))
        assertTrue(reply.owns(token))
        var reads = 0
        var uploads = 0
        completeAttachmentUpload(fresh, { it === fresh && reply.owns(token) && f.identity },
            read = { reads++; AttachmentPayload(byteArrayOf(1), "file.txt", "text/plain") },
            onAccepted = { reply.complete(token, it) }, onFailure = { throw it },
            scopeCurrent = { it === f.scope && token.alive() && f.identity },
            transport = { payload, scope ->
                uploads++
                assertSame(f.scope, scope)
                UploadInfo(id = "owner-file", name = payload.name, kind = "file", mime = payload.mime, size = 1)
            }, ioDispatcher = Dispatchers.Unconfined)
        assertEquals(1, reads)
        assertEquals(1, uploads)
        assertTrue(f.book.rows.isEmpty())
        assertTrue(f.book.selectReply("session-a", "message-ref"))
        assertEquals("edited reply", f.draft)
        assertEquals(listOf(AttItem("owner-file", "file.txt", "file", 1)), f.book.active.ready)
    }
}
