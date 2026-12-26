package xyz.fenever.assistant.nativeapp.ui

import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import org.junit.Assert.*
import org.junit.Test

class ConsumerProviderAccessTest {
    @Test fun elevatedAndOrdinaryCatalogProofsUseTheSameConsumerBoundary() {
        // A shared directory may grant can_edit to an elevated account. That
        // is not a grant to the consumer. Personal capabilities remain editable.
        for (directoryCanEdit in listOf(false, true)) {
            assertFalse(consumerCanEditModel(shared = true, canEdit = directoryCanEdit))
            assertFalse(consumerMatchesOwnModelRecord("common", true, directoryCanEdit,
                ConsumerProviderRef("common", false)))
        }
        assertTrue(consumerCanEditModel(shared = false, canEdit = true))
        assertFalse(consumerCanEditModel(shared = false, canEdit = false))
        assertTrue(consumerMatchesOwnModelRecord("mine", false, true, ConsumerProviderRef("mine", false)))
        assertFalse(consumerMatchesOwnModelRecord("mine", false, true, ConsumerProviderRef("other", false)))
        assertFalse(consumerMatchesOwnModelRecord("mine", false, true, ConsumerProviderRef("mine", true)))
        assertFalse(consumerMatchesOwnModelRecord("mine", false, true, ConsumerProviderRef("mine", null)))
    }

    @Test fun malformedOrAmbiguousOwnershipCannotCreatePersonalWriteIntent() {
        val mine = listOf(ConsumerProviderRef("good", false), ConsumerProviderRef("common", false),
            ConsumerProviderRef("duplicate", false), ConsumerProviderRef("duplicate", false),
            ConsumerProviderRef("shared-flag", true), ConsumerProviderRef("unknown", null),
            ConsumerProviderRef("", false))
        val shared = listOf(ConsumerProviderRef("common", true))
        assertEquals(setOf("good"), consumerOwnedProviderIds(mine, shared))
        val valid = buildJsonObject { put("id", "good"); put("shared", false) }
        val stringFlag = buildJsonObject { put("id", "good"); put("shared", "false") }
        val missingFlag = buildJsonObject { put("id", "good") }
        val wrongId = buildJsonObject { put("id", 1); put("shared", false) }
        assertEquals(ConsumerProviderRef("good", false), consumerProviderRef(valid))
        assertNull(consumerProviderRef(stringFlag).shared)
        assertNull(consumerProviderRef(missingFlag).shared)
        assertEquals("", consumerProviderRef(wrongId).id)
    }
}
