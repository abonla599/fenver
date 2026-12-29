package xyz.fenever.assistant.nativeapp

import kotlinx.serialization.json.Json
import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.ui.canonicalReadonlyDisplaySource

class CalculatorHistoryTest {
    private val json = Json { ignoreUnknownKeys = true }
    private val card = """{"version":1,"type":"Text","text":"计算器结果：408"}"""
    private fun read(session: String = "s", id: String = "id", extra: String = "") =
        json.decodeMessageMetadata("""{"session_id":"s","messages":[
            {"role":"assistant","content":"完整原文","message_id":"id","message_ref":"ref"$extra}],
            "readonly_displays":{"ref":{"message_id":"$id","readonly_display":$card}}}""", session)

    @Test fun canonicalProjectionDoesNotChangeRawWire() {
        val detail = read()
        assertEquals(IdleFields.PLAIN, detail.idleFields)
        assertEquals("完整原文", detail.messages.single().content)
        assertEquals(card, canonicalReadonlyDisplaySource(detail.messages.single()))
        assertFalse(requireNotNull(detail.legacyWire).toString().contains("readonly_display"))
        assertEquals(IdleFields.EVENTS_ONLY, read(extra = ",\"unexpected\":true").idleFields)
    }

    @Test fun wrongIdentityOrEventCannotAcquireDisplay() {
        for (detail in listOf(read(session = "other"), read(id = "other"),
                read(extra = ",\"task_result_id\":\"event\""))) {
            assertNull(canonicalReadonlyDisplaySource(detail.messages.single()))
        }
    }
}
