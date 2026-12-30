package xyz.fenever.assistant.nativeapp

import kotlinx.serialization.Serializable
import kotlinx.serialization.decodeFromString
import kotlinx.serialization.json.Json

/** Same read-only counters as GET /v1/me/usage. No price, subscription or credential fields. */
@Serializable internal data class PersonalUsageProvider(val id: String, val name: String)
@Serializable internal data class PersonalUsageTotals(
    val calls: Long, val total_tokens: Long, val unknown_usage: Long, val tokens_are_floor: Boolean,
)
@Serializable internal data class PersonalUsageRow(
    val provider: PersonalUsageProvider, val paid_by: String, val calls: Long,
    val total_tokens: Long, val unknown_usage: Long, val tokens_are_floor: Boolean,
)
@Serializable internal data class PersonalUsageSnapshot(
    val day: String, val days: List<String>, val rows: List<PersonalUsageRow>,
    val totals: PersonalUsageTotals,
)

private val usageDay = Regex("^\\d{4}-\\d{2}-\\d{2}$")

internal fun parsePersonalUsage(json: Json, text: String, day: String?): PersonalUsageSnapshot {
    val value = json.decodeFromString<PersonalUsageSnapshot>(text)
    require(usageDay.matches(value.day) && (day == null || day == value.day))
    require(value.days.all(usageDay::matches))
    fun valid(calls: Long, tokens: Long, unknown: Long, floor: Boolean) =
        calls in 0L..9_007_199_254_740_991L && tokens in 0L..9_007_199_254_740_991L &&
            unknown in 0L..9_007_199_254_740_991L && floor == (unknown > 0)
    require(valid(value.totals.calls, value.totals.total_tokens,
        value.totals.unknown_usage, value.totals.tokens_are_floor))
    var calls = 0L
    var tokens = 0L
    var unknown = 0L
    for (row in value.rows) {
        require(valid(row.calls, row.total_tokens,row.unknown_usage,row.tokens_are_floor))
        require(row.paid_by == "operator" || row.paid_by == "user")
        calls = Math.addExact(calls,row.calls)
        tokens = Math.addExact(tokens,row.total_tokens)
        unknown = Math.addExact(unknown,row.unknown_usage)
    }
    require(calls == value.totals.calls && tokens == value.totals.total_tokens &&
        unknown == value.totals.unknown_usage)
    return value
}

internal fun personalUsageReceiptMatches(owner: String, receivedOwner: String?, cache: String?): Boolean {
    val directives = cache?.split(",")?.map { it.trim().lowercase(java.util.Locale.ROOT) } ?: return false
    return owner.isNotBlank() && receivedOwner == owner && "no-store" in directives &&
        directives.all { it in setOf("no-store", "private", "no-cache", "must-revalidate") }
}
