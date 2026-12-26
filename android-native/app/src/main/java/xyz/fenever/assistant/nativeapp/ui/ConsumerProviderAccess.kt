package xyz.fenever.assistant.nativeapp.ui

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull

/** Consumer capability writes depend on ownership, never an elevated account role. */
internal data class ConsumerProviderRef(val id: String, val shared: Boolean?)

internal fun consumerProviderRef(record: JsonObject): ConsumerProviderRef = ConsumerProviderRef(
    (record["id"] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull.orEmpty(),
    (record["shared"] as? JsonPrimitive)?.takeUnless { it.isString }?.booleanOrNull,
)

internal fun consumerCanEditModel(shared: Boolean, canEdit: Boolean): Boolean =
    !shared && canEdit

/** Only an unambiguous explicit personal record from the personal group can write. */
internal fun consumerOwnedProviderIds(
    mine: List<ConsumerProviderRef>,
    shared: List<ConsumerProviderRef>,
): Set<String> {
    val sharedIds = shared.map { it.id }.toSet()
    return mine.groupBy { it.id }.filter { (id, rows) ->
        id.isNotBlank() && id !in sharedIds && rows.size == 1 && rows.single().shared == false
    }.keys
}

/** Directory permission and full-record proof must agree before a personal write. */
internal fun consumerMatchesOwnModelRecord(
    listedId: String,
    listedShared: Boolean,
    canEdit: Boolean,
    record: ConsumerProviderRef,
): Boolean = listedId.isNotBlank() && consumerCanEditModel(listedShared, canEdit) &&
    record.id == listedId && record.shared == false
