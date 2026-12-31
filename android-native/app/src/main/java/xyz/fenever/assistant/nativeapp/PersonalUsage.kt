package xyz.fenever.assistant.nativeapp

import kotlinx.serialization.Serializable
import kotlinx.serialization.decodeFromString
import kotlinx.serialization.json.Json

/** Same read-only counters as GET /v1/me/usage. No price, subscription or credential fields. */
@Serializable internal data class PersonalUsageProvider(val id: String, val name: String)
@Serializable internal data class PersonalUsageTotals(
    val calls: Long, val total_tokens: Long, val unknown_usage: Long, val tokens_are_floor: Boolean,
    val ok: Long? = null, val failed: Long? = null,
    val prompt_tokens: Long? = null, val completion_tokens: Long? = null,
)
@Serializable internal data class PersonalUsageRow(
    val provider: PersonalUsageProvider, val paid_by: String, val calls: Long,
    val total_tokens: Long, val unknown_usage: Long, val tokens_are_floor: Boolean,
    val ok: Long? = null, val failed: Long? = null,
    val prompt_tokens: Long? = null, val completion_tokens: Long? = null,
)
@Serializable internal data class PersonalUsageDay(
    val day: String, val calls: Long, val total_tokens: Long, val unknown_usage: Long,
)
@Serializable internal data class PersonalUsageSnapshot(
    val day: String, val days: List<String>, val rows: List<PersonalUsageRow>,
    val totals: PersonalUsageTotals,
    val daily_history: List<PersonalUsageDay>? = null,
)

internal data class PersonalUsageDetails(val first: Long? = null, val second: Long? = null,
                                         val notice: String? = null)

private data class UsagePair(val first: Long?, val second: Long?, val calls: Long)

/** Verify optional additive counters independently from the mandatory basic
 * snapshot. Legacy absence and contradictory values are not reported as 0. */
private fun verifiedUsagePair(total: UsagePair, rows: List<UsagePair>,
                              outcomes: Boolean = false): PersonalUsageDetails {
    val all = listOf(total) + rows
    if (all.all { it.first == null && it.second == null })
        return PersonalUsageDetails(notice = "未返回明细")
    val unknown = PersonalUsageDetails(notice = "未能核对")
    val max = 9_007_199_254_740_991L
    if (all.any { row ->
        val first = row.first
        val second = row.second
        first == null || second == null || first !in 0L..max || second !in 0L..max ||
            (outcomes && (first > max - second || first + second != row.calls))
    }) return unknown
    var first = 0L
    var second = 0L
    for (row in rows) {
        val a = row.first ?: return unknown
        val b = row.second ?: return unknown
        if (first > max - a || second > max - b) return unknown
        first += a
        second += b
    }
    return if (first == total.first && second == total.second) PersonalUsageDetails(first, second)
        else unknown
}

internal fun PersonalUsageSnapshot.outcomeBreakdown(): PersonalUsageDetails =
    verifiedUsagePair(UsagePair(totals.ok, totals.failed, totals.calls),
        rows.map { UsagePair(it.ok, it.failed, it.calls) }, outcomes = true)

internal fun PersonalUsageSnapshot.tokenBreakdown(): PersonalUsageDetails =
    verifiedUsagePair(UsagePair(totals.prompt_tokens, totals.completion_tokens, totals.calls),
        rows.map { UsagePair(it.prompt_tokens, it.completion_tokens, it.calls) })

private val usageDay = Regex("^\\d{4}-\\d{2}-\\d{2}$")

/** Optional server-authored seven-day history; reject inconsistent dates or totals. */
internal fun PersonalUsageSnapshot.verifiedHistory(): List<PersonalUsageDay>? {
    val history = daily_history ?: return null
    if (history.size != 7) return null
    val parser = java.text.SimpleDateFormat("yyyy-MM-dd", java.util.Locale.ROOT).apply {
        isLenient = false
        timeZone = java.util.TimeZone.getTimeZone("UTC")
    }
    var previous: Long? = null
    for (row in history) {
        if (!usageDay.matches(row.day) || row.calls !in 0L..9_007_199_254_740_991L ||
            row.total_tokens !in 0L..9_007_199_254_740_991L || row.unknown_usage !in 0L..row.calls) return null
        val date = runCatching { parser.parse(row.day) }.getOrNull() ?: return null
        if (parser.format(date) != row.day || previous?.let { date.time - it != 86_400_000L } == true) return null
        previous = date.time
    }
    val last = history.last()
    return history.takeIf { last.day == day && last.calls == totals.calls &&
        last.total_tokens == totals.total_tokens && last.unknown_usage == totals.unknown_usage }
}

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
