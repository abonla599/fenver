package xyz.fenever.assistant.nativeapp.ui

import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.RenewalIdentity
import xyz.fenever.assistant.nativeapp.retrieval.SingleFileRoundtripGate

/**
 * Cross-controller JVM scenarios, using the same production state holders as ChatUi.
 * The in-memory host stands in for Compose storage; no Activity, IME, recognizer,
 * OS grant or user data is involved.
 */
class InteractionLifecycleRegressionTest {
    private data class Draft(val text: String = "", val cursor: Int = 0)
    private data class File(val id: String, val image: Boolean = false)
    private class Host(val origin: RenewalIdentity) {
        var identity = origin
        var snapshot = SessionNavigationSnapshot<String>("A")
        val navigation = SessionNavigation(origin.owner, origin.server, { snapshot }, { snapshot = it })
        private var selected: ConversationDraftBucket<Draft, File>? = null
        private fun current() = identity == origin
        private fun bucket(): ConversationDraftBucket<Draft, File> {
            var draft = Draft()
            var rows = emptyList<DraftAttachmentRow<File>>()
            return ConversationDraftBucket(
                { draft }, { draft = it }, { rows }, { rows = it }, ::Draft,
                Draft::text, File::id, File::id, File::image, ::current,
            )
        }
        val book = ConversationDraftBook("A", ::bucket, { selected }, { selected = it }, ::current)
        var input by book.draft
        fun select(id: String) {
            book.select(id)
            navigation.beginRead(id)
        }
        fun current(ticket: SessionReadTicket): Boolean = navigation.current(ticket, ::current)
        fun current(ticket: VoiceOrigin): Boolean = ticket.current(identity, ::current)
        fun reserve(vararg names: String) =
            book.reserve(book.active, names.map { it to false })!!
        fun dispose() {
            navigation.dispose()
            book.dispose()
        }
    }
    private val original = RenewalIdentity("owner-one", "https://origin.invalid", 1)

    @Test fun deferredVoiceReturnsToEditedOriginalDraftWithoutConsumingFilesOrAcceptingTwice() {
        val host = Host(original)
        val bucket = host.book.active
        val attachment = host.reserve("document").single()
        val origin = VoiceOrigin(host.navigation.capture(), original)
        val slot = ExternalInputSlot<VoiceOrigin>()
        val gate = VoiceAttemptGate()
        assertTrue(slot.begin(origin))
        val press = gate.begin()!!
        assertSame(press, gate.beginFinalWait(100, 1_200))
        host.input = Draft("typed while waiting", 5)
        assertFalse(gate.finalWaitExpired(press, 1_299))
        assertTrue(gate.terminal(press))
        assertFalse(gate.accepts(press))
        val currentOrigin = slot.consume()?.takeIf(host::current)
        assertSame(origin, currentOrigin)
        val existing = host.input
        val retained = retainVoiceTranscript(existing.text, "voice")
        host.input = Draft(retained, retained.length)
        assertNull(slot.consume())
        assertTrue(gate.close())
        assertEquals(Draft("typed while waiting\nvoice", 25), host.input)
        assertSame(bucket, host.book.active)
        assertTrue(bucket.owns(attachment))
        bucket.complete(attachment, File("one"))
        assertEquals(listOf(File("one")), bucket.ready)
        assertEquals("typed while waiting\nvoice", host.input.text)
    }

    @Test fun permissionCallbackFromPreviousVisitCannotBecomeNewPressInSameNamedChat() {
        val host = Host(original)
        host.input = Draft("A draft", 3)
        val a = host.book.active
        val permission = ExternalInputSlot<VoiceOrigin>()
        val initial = VoiceOrigin(host.navigation.capture(), original)
        assertTrue(permission.begin(initial))
        host.select("B")
        host.input = Draft("B draft", 2)
        host.select("A")
        assertSame(a, host.book.active)
        assertEquals(Draft("A draft", 3), host.input)
        val revisit = VoiceOrigin(host.navigation.capture(), original)
        assertFalse(permission.begin(revisit))
        assertNull(permission.consume()?.takeIf(host::current))
        val nextVisit = ExternalInputSlot<VoiceOrigin>()
        assertTrue(nextVisit.begin(revisit))
        assertSame(revisit, nextVisit.consume()?.takeIf(host::current))
        assertFalse(host.current(initial))
        host.select("B")
        assertEquals(Draft("B draft", 2), host.input)
    }

    @Test fun failedMetadataPermissionDoesNotRetireOrdinaryAttachmentOrUnlockSend() {
        val host = Host(original)
        host.input = Draft("keep this", 4)
        val bucket = host.book.active
        val attachment = host.reserve("plain file").single()
        val origin = host.navigation.capture()
        var retired = 0
        val gate = SingleFileRoundtripGate({ host.current(origin) }, { retired++ }, initiallyResumed = true)
        val receipt = gate.begin(explicit = true)!!
        assertTrue(gate.markLaunched(receipt))
        gate.paused()
        gate.stopped()
        assertFalse(gate.acceptReceipt(receipt, valid = false))
        gate.resumed()
        assertFalse(gate.canApproveMetadata(receipt))
        assertFalse(gate.workerScope())
        assertFalse(gate.canPublish(receipt))
        gate.close()
        assertEquals(1, retired)
        assertTrue(bucket.owns(attachment))
        assertTrue(host.book.hasUnready)
        assertEquals(ComposerSendLane.BLOCKED, composerSendLane(
            draftReady = !host.book.hasUnready, current = host.current(origin),
            historyReady = true, preparing = false, awaitingReplySync = false,
            busy = false, streamVisible = false, quoted = false,
            namedSession = true, sameActiveScope = true,
        ))
        bucket.fail(attachment, DraftAttachmentFailure.PERMISSION)
        assertEquals(DraftAttachmentFailure.PERMISSION, host.book.rows.single().failure)
        assertTrue(host.book.hasUnready)
        bucket.remove(attachment)
        bucket.complete(attachment, File("late"))
        assertTrue(host.book.rows.isEmpty())
        assertEquals(Draft("keep this", 4), host.input)
        assertEquals(ComposerSendLane.DIRECT, composerSendLane(
            draftReady = !host.book.hasUnready, current = host.current(origin),
            historyReady = true, preparing = false, awaitingReplySync = false,
            busy = false, streamVisible = false, quoted = false,
            namedSession = true, sameActiveScope = true,
        ))
    }

    @Test fun sameOwnerReloginCannotReuseSettingsAvatarOrDraftAuthority() {
        val old = Host(original)
        old.input = Draft("owner private", 5)
        val pending = old.reserve("private item").single()
        val oldBucket = old.book.active
        val row = LocalAccountRef(original.owner, "original")
        val account = AccountPageAuthority(original)
        val route = SettingsRoute("account-details")
        val avatar = AvatarAuthority(original)
        val presentation = AvatarPresentation("cloud")
        val editor = avatar.openEditor(original, accountAvatarRouteAllowsEditing(route.page))!!
        val write = avatar.beginSave(editor, original, true)!!
        assertTrue(presentation.begin(write, "custom-preview"))

        val oldScope = ProviderScopeKey(original.owner, original.server, original.generation, false)
        val catalog = ScopedProviderCatalog<String, String>()
        val reads = ProviderReadCycle(oldScope)
        catalog.adopt(oldScope)
        val read = reads.begin(oldScope)!!
        assertTrue(catalog.begin(read, oldScope))
        assertTrue(account.claimLogout(original, row))
        assertTrue(accountPageHostVisible(route, account.current(original)))

        val replacement = original.copy(generation = 2)
        old.identity = replacement
        assertFalse(account.current(replacement))
        assertFalse(accountPageHostVisible(route, account.current(replacement)))
        assertFalse(avatar.saveCurrent(write, replacement))
        assertTrue(old.book.rows.isEmpty())
        assertEquals(Draft(), old.input)
        old.dispose()
        account.dispose()
        avatar.dispose()
        presentation.clear("empty")
        reads.dispose()
        val replacementScope = oldScope.copy(generation = 2)
        catalog.adopt(replacementScope)
        assertFalse(catalog.publish(read, ProviderCatalogSnapshot(mine = listOf("old")), replacementScope))
        assertFalse(presentation.confirm(write, "old-custom"))
        oldBucket.complete(pending, File("late"))
        assertFalse(pending.alive())
        val fresh = Host(replacement)
        assertEquals(Draft(), fresh.input)
        assertTrue(fresh.book.rows.isEmpty())
        assertEquals("empty", presentation.display)
        assertFalse(catalog.snapshot(replacementScope).loaded)
        assertFalse(account.matches(replacement, row, listOf(row), true))
    }

    @Test fun blankTapAndImeClosePreserveDraftAndDoNotReopenOldVisualInsets() {
        val host = Host(original)
        host.input = Draft("draft", 2)
        val bucket = host.book.active
        val file = host.reserve("selected").single()
        bucket.complete(file, File("ready"))
        val ime = ImeVisualProgress()
        assertEquals(1f, ime.resolve(300, 300, 300, 300, true, false), 0f)
        assertEquals(BlankTapStep.Cancel, blankTapStep(true, true, 0f, 8f, 30, 500, false))
        assertEquals(BlankTapStep.Cancel, blankTapStep(true, false, 9f, 8f, 30, 500, false))
        assertEquals(BlankTapStep.Dismiss, blankTapStep(true, false, 1f, 8f, 30, 500, false))
        assertEquals(BlankDismissTarget.Attachments, blankDismissTarget(true, true))
        assertEquals(BlankDismissTarget.Keyboard, blankDismissTarget(false, true))
        assertNull(blankDismissTarget(false, false))
        assertEquals(.5f, ime.resolve(150, 300, 0, 300, true, false), 0f)
        // The platform frame may still claim a keyboard for one frame. Real zero
        // inset settles the visual progress; the draft retains the composer only.
        assertEquals(0f, ime.resolve(0, 0, 0, 300, true, false), 0f)
        assertEquals(1f, composerVisualProgress(host.input.text.isNotEmpty(), 0f), 0f)
        assertEquals(Draft("draft", 2), host.input)
        assertEquals(listOf(File("ready")), bucket.ready)
        host.select("B")
        assertEquals(0f, composerVisualProgress(host.input.text.isNotEmpty(), 0f), 0f)
        host.select("A")
        assertEquals(Draft("draft", 2), host.input)
        assertEquals(listOf(File("ready")), host.book.active.ready)
    }

    @Test fun legacyWarmSettingsProofCannotExposeAnotherOriginOrRoleAfterUpgrade() {
        val current = ProviderScopeKey(original.owner, original.server, 9, false)
        assertFalse(canWarmProviderSnapshot(original.owner, "", false, current))
        assertFalse(canWarmProviderSnapshot(original.owner, original.server, null, current))
        assertFalse(canWarmProviderSnapshot(original.owner, original.server, true, current))
        assertFalse(canWarmProviderSnapshot(original.owner, "https://other.invalid", false, current))
        assertTrue(canWarmProviderSnapshot(original.owner, original.server, false, current))
        // A valid disk proof intentionally has no persisted process generation;
        // the current in-memory mount retags a freshly admitted display catalog.
        val catalog = ScopedProviderCatalog<String, String>()
        val cycle = ProviderReadCycle(current)
        catalog.adopt(current)
        val ticket = cycle.begin(current)!!
        assertTrue(catalog.begin(ticket, current))
        val mutableInput = mutableListOf("display-safe")
        assertTrue(catalog.publish(ticket, ProviderCatalogSnapshot(mine = mutableInput), current))
        mutableInput.clear()
        assertEquals(listOf("display-safe"), catalog.snapshot(current).mine)
        val admin = current.copy(admin = true)
        catalog.adopt(admin)
        assertFalse(catalog.snapshot(admin).loaded)
        assertFalse(catalog.publish(ticket, ProviderCatalogSnapshot(mine = listOf("late")), admin))
        assertFalse(cycle.current(ticket, admin))
        assertEquals(emptyList<String>(), catalog.snapshot(current).mine)
    }
}
