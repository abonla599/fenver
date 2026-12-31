package xyz.fenever.assistant.nativeapp

import kotlinx.serialization.json.Json
import org.junit.Assert.*
import org.junit.Test

class PersonalUsageTest {
    private val json = Json { ignoreUnknownKeys = true }
    private fun payload(tokens: Long=8, unknown: Long=1, floor: Boolean=true,
                        total: Long=tokens, day: String="2026-12-31") =
        """{"day":"$day","days":["2026-12-30"],"rows":[{"provider":{"id":"p","name":"fixture"},
          "paid_by":"operator","calls":1,"total_tokens":$tokens,"unknown_usage":$unknown,"tokens_are_floor":$floor}],
          "totals":{"calls":1,"total_tokens":$total,"unknown_usage":$unknown,"tokens_are_floor":$floor}}"""

    @Test fun authenticCounterShapePreservesLowerBound() {
        val result = parsePersonalUsage(json, payload(), null)
        assertEquals("2026-12-31", result.day)
        assertEquals(8L, result.totals.total_tokens)
        assertEquals(1L, result.totals.unknown_usage)
        assertTrue(result.totals.tokens_are_floor)
    }
    @Test fun malformedOrHistoryMismatchIsRejectedNotZero() {
        val bad = listOf(payload(tokens=-1), payload(total=7), payload(floor=false),
            payload(day="tomorrow"), payload().replace("\"paid_by\":\"operator\"", "\"paid_by\":\"unknown\""),
            payload().replace("\"tokens_are_floor\":true", "\"bad\":true"))
        for (value in bad) assertTrue(runCatching { parsePersonalUsage(json,value,null) }.isFailure)
        assertTrue(runCatching { parsePersonalUsage(json,payload(),"2026-12-30") }.isFailure)
    }
    @Test fun realEmptyDayHasZeroKnownCounts() {
        val empty="""{"day":"2026-12-30","days":[],"rows":[],
          "totals":{"calls":0,"total_tokens":0,"unknown_usage":0,"tokens_are_floor":false}}"""
        val result=parsePersonalUsage(json,empty,"2026-12-30")
        assertEquals(0L,result.totals.calls)
        assertFalse(result.totals.tokens_are_floor)
        assertTrue(result.rows.isEmpty())
    }
    @Test fun unknownUsageEvenWhenZeroIsNotFree() {
        val result=parsePersonalUsage(json,payload(tokens=0),null)
        assertEquals(0L,result.totals.total_tokens)
        assertTrue(result.totals.tokens_are_floor)
    }
    @Test fun optionalBreakdownIsVerifiedWithoutInventingLegacyCounts() {
        val base = parsePersonalUsage(json, payload(), null)
        assertEquals("未返回明细", base.outcomeBreakdown().notice)
        assertEquals("未返回明细", base.tokenBreakdown().notice)
        val full = base.copy(rows = listOf(base.rows.single().copy(
            calls = 2, ok = 1, failed = 1, prompt_tokens = 6, completion_tokens = 2)),
            totals = base.totals.copy(calls = 2, ok = 1, failed = 1,
                prompt_tokens = 6, completion_tokens = 2))
        assertEquals(PersonalUsageDetails(1, 1), full.outcomeBreakdown())
        assertEquals(PersonalUsageDetails(6, 2), full.tokenBreakdown())
        val inconsistent = full.copy(totals = full.totals.copy(failed = 0, prompt_tokens = 99))
        assertEquals("未能核对", inconsistent.outcomeBreakdown().notice)
        assertEquals("未能核对", inconsistent.tokenBreakdown().notice)
        assertEquals("未能核对", full.copy(rows = listOf(full.rows.single().copy(ok = null)))
            .outcomeBreakdown().notice)
    }
    @Test fun optionalSevenDayHistoryIsConsistentAndKeepsOldServersWorking() {
        val base = parsePersonalUsage(json, payload(), null)
        assertNull(base.verifiedHistory())
        val history = (25..31).map { d -> PersonalUsageDay("2026-12-$d",
            if (d == 31) 1L else 0L, if (d == 31) 8L else 0L, if (d == 31) 1L else 0L) }
        val full = base.copy(daily_history=history)
        assertEquals(history, full.verifiedHistory())
        assertNull(full.copy(daily_history=history.drop(1)).verifiedHistory())
        assertNull(full.copy(daily_history=history.dropLast(1)+history.last().copy(total_tokens=9)).verifiedHistory())
        assertNull(full.copy(daily_history=history.toMutableList().apply { this[1]=this[0] }).verifiedHistory())
        assertNull(full.copy(daily_history=history.toMutableList().apply { this[2]=this[2].copy(unknown_usage=1) }).verifiedHistory())
    }
    @Test fun receiptMustMatchOwnerAndPrivateCache() {
        assertTrue(personalUsageReceiptMatches("a","a","no-store, private"))
        for (cache in listOf(null,"public, no-store","max-age=5, no-store","no-cache"))
            assertFalse(personalUsageReceiptMatches("a","a",cache))
        assertFalse(personalUsageReceiptMatches("a","b","no-store"))
        assertFalse(personalUsageReceiptMatches("a",null,"no-store"))
    }
}
