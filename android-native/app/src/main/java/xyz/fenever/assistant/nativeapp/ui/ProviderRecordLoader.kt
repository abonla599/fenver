package xyz.fenever.assistant.nativeapp.ui

import kotlinx.coroutines.CancellationException
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonPrimitive
import xyz.fenever.assistant.nativeapp.Api
import xyz.fenever.assistant.nativeapp.RenewalIdentity

/**
 * Load the complete records used by the model capability editor. The mounted
 * host owns its visible map and supplies its current scope. Only the existing
 * ModelRecordAuthority may prove publication; the catalog (/v1/models) cannot
 * stand in for full records. No preference, model-selection or edit state lives
 * here, and this boundary never writes a provider.
 *
 * A changed role may reload records on the same mount; account/server/generation
 * changes may not. A failed same-scope refresh preserves the previous proven
 * records, while a role change invalidates obsolete records before performing IO.
 */
internal suspend fun loadFullProviderRecords(
    bootProviderScope: ProviderScopeKey?,
    modelRecords: ModelRecordAuthority,
    hostCurrent: () -> Boolean,
    currentProviderScope: () -> ProviderScopeKey?,
    recordsPresent: () -> Boolean,
    invalidateProviderRecords: () -> Unit,
    onPublished: (Map<String, JsonObject>) -> Unit,
    fetch: suspend (RenewalIdentity) -> JsonObject = { identity -> Api.myProviders(identity) },
) {
    if (!hostCurrent()) return
    val active = currentProviderScope()?.takeIf { it.sameMountAs(bootProviderScope) } ?: return
    if (!modelRecords.provenFor(active) && recordsPresent()) invalidateProviderRecords()
    val ticket = modelRecords.begin(active) ?: return
    val identity = RenewalIdentity(active.owner, active.server, active.generation)
    runCatching { fetch(identity) }.onSuccess { data ->
        if (!hostCurrent() || !modelRecords.current(ticket, currentProviderScope())) return
        val out = mutableMapOf<String, JsonObject>()
        for (section in listOf("shared", "mine")) {
            ((data[section] as? JsonArray) ?: JsonArray(emptyList())).forEach { el ->
                val o = el as? JsonObject ?: return@forEach
                val rid = o["id"]?.jsonPrimitive?.contentOrNull ?: ""
                if (rid.isNotEmpty()) out[rid] = o
            }
        }
        if (hostCurrent() && modelRecords.publish(ticket, currentProviderScope())) onPublished(out)
    }.onFailure { if (it is CancellationException) throw it }
}
