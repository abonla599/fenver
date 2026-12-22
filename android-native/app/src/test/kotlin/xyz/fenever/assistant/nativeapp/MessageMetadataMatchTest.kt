package xyz.fenever.assistant.nativeapp

import org.junit.Assert.*
import org.junit.Test

class MessageMetadataMatchTest {
    private fun row(text: String = "好的", ref: String? = null, id: String? = null,
                    role: String = "user") = MessageMetadataIdentity(role, text, id, ref)

    @Test fun uniqueRowsAndConfirmedRefsMatch() {
        assertEquals(listOf(true, true), matchMessageMetadata(
            listOf(row("a"), row("b", "b-ref")),
            listOf(row("a", "a-ref"), row("b", "b-ref"))))
    }

    @Test fun twoIdenticalUnknownRowsNeverAcquirePositionalRefs() {
        assertEquals(listOf(false, false, true), matchMessageMetadata(
            listOf(row(), row(), row("other")),
            listOf(row(ref = "a"), row(ref = "b"), row("other", "c"))))
    }

    @Test fun confirmedTwinDisambiguatesOneUnknownTwin() {
        assertEquals(listOf(true, true), matchMessageMetadata(
            listOf(row(ref = "a"), row()),
            listOf(row(ref = "a"), row(ref = "b"))))
    }

    @Test fun reorderedConfirmedIdenticalRowsCannotRebind() {
        assertNull(matchMessageMetadata(
            listOf(row(ref = "a"), row(ref = "b")),
            listOf(row(ref = "b"), row(ref = "a"))))
        assertNull(matchMessageMetadata(
            listOf(row(ref = "a"), row()),
            listOf(row(ref = "b"), row(ref = "a"))))
    }

    @Test fun distinctLegacyIdsDisambiguateIdenticalContent() {
        assertEquals(listOf(true, true), matchMessageMetadata(
            listOf(row(id = "id1"), row(id = "id2")),
            listOf(row(ref = "a", id = "id1"), row(ref = "b", id = "id2"))))
    }

    @Test fun duplicateOrMissingConfirmedServerRefsFailClosed() {
        assertNull(matchMessageMetadata(
            listOf(row("a"), row("b")),
            listOf(row("a", "ref"), row("b", "ref"))))
        assertNull(matchMessageMetadata(listOf(row(ref = "a")), listOf(row())))
        assertNull(matchMessageMetadata(listOf(row(ref = "a")), listOf(row(ref = "b"))))
    }

    @Test fun olderServerWithoutRefsIsCompatible() {
        assertEquals(listOf(false, false), matchMessageMetadata(
            listOf(row(), row()), listOf(row(), row(ref = ""))))
    }

    @Test fun roleContentLegacyIdOrSizeDisagreementRejectsSnapshot() {
        assertNull(matchMessageMetadata(listOf(row()), listOf(row("changed"))))
        assertNull(matchMessageMetadata(listOf(row()), listOf(row(role = "assistant"))))
        assertNull(matchMessageMetadata(listOf(row(id = "one")), listOf(row(id = "two"))))
        assertNull(matchMessageMetadata(listOf(row()), emptyList()))
    }
}
