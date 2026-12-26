package xyz.fenever.assistant.nativeapp.ui

import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.snapshots.Snapshot
import org.junit.Assert.*
import org.junit.Test

/** Same Compose snapshot state and equality policy as ComposerViewModel, with
 * a synthetic owner and no Android lifecycle, platform input or device. */
class ComposerActivationPublicationTest {
    private class Host(initial: String = "a") {
        var identity = true
        val selected = mutableStateOf<DraftEditorActivation<String, String>?>(null)
        private fun create(): ConversationDraftBucket<String, String> {
            var input = ""
            var rows = emptyList<DraftAttachmentRow<String>>()
            return ConversationDraftBucket({ input }, { input = it }, { rows }, { rows = it },
                { "" }, { it }, { it }, { it }, { false }, { identity })
        }
        val book = ConversationDraftBook(initial, ::create,
            { selected.value?.bucket }, { selected.value = DraftEditorActivation(it) }, { identity })
        var draft by book.draft
    }

    @Test fun coalescedFocusABAPublishesUnequalActivationEvenWithSameRetainedBucket() {
        val h = Host()
        h.draft = "ordinary"
        val original = h.selected.value!!
        val capture = h.book.capture()
        Snapshot.sendApplyNotifications()
        val applied = mutableListOf<Set<Any>>()
        val observer = Snapshot.registerApplyObserver { changed, _ -> applied.add(changed) }
        try {
            Snapshot.withMutableSnapshot {
                assertTrue(h.book.selectReply("a", "ref"))
                h.book.closeReply()
            }
            val restored = h.selected.value!!
            assertSame(original.bucket, restored.bucket)
            assertNotEquals("structural state must distinguish an ABA activation", original, restored)
            assertNotSame(original.lease, restored.lease)
            assertSame(h.book.active.state.editorLease, restored.lease)
            assertTrue(applied.any { h.selected in it })
            assertFalse(h.book.ownsActiveEditor(original.lease))
            assertTrue(h.book.ownsActiveEditor(restored.lease))
            assertEquals("ordinary", h.draft)
            assertTrue(h.book.current(capture))
        } finally {
            observer.dispose()
        }
    }

    @Test fun adoptionRetainsRecordAndDisabledOwnerCannotPublishANewOne() {
        val h = Host("")
        h.draft = "to adopt"
        val expected = h.selected.value!!
        val capture = h.book.capture()
        h.book.adoptLocal("adopted")
        assertSame(expected, h.selected.value)
        assertSame(expected.bucket, h.book.active)
        assertTrue(h.book.current(capture))
        assertTrue(h.book.ownsActiveEditor(expected.lease))

        h.identity = false
        Snapshot.withMutableSnapshot {
            assertFalse(h.book.selectReply("adopted", "ref"))
            h.book.select("other")
            h.book.freshLocal()
        }
        assertSame(expected, h.selected.value)
        assertFalse(h.book.ownsActiveEditor(expected.lease))
        assertFalse(h.book.owns(capture))
        h.book.dispose()
        h.identity = true
        assertFalse(h.book.ownsActiveEditor(expected.lease))
    }
}
