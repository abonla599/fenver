package xyz.fenever.assistant.nativeapp

import org.junit.Test
import org.junit.Assert.*
import kotlin.coroutines.*
import kotlinx.serialization.json.*

class ScopedModelFeedbackApiTest {
    private fun <T> immediate(block: suspend () -> T): T {
        var result: Result<T>? = null
        block.startCoroutine(object: Continuation<T> {
            override val context = EmptyCoroutineContext
            override fun resumeWith(value: Result<T>) { result = value }
        })
        return result!!.getOrThrow()
    }
    @Test fun exactReceiptAndOneScopedCall() {
        var calls = 0
        val api = ScopedModelFeedbackApi { path, body ->
            calls++
            assertEquals("/v1/feedback/scoped",path)
            assertEquals(buildJsonObject { put("session_id","s"); put("message_ref","r");put("message_id","m");put("rating",1) },
                Json.parseToJsonElement(body))
            """{"status":"success","session_id":"s","message_ref":"r","message_id":"m","rating":1,"replayed":true}"""
        }
        assertEquals(ModelFeedbackReceipt("s","r","m",1,true),immediate { api.submit("s","r","m",1) })
        assertEquals(1,calls)
    }
    @Test fun noFallbackOrFabricatedReceipt() {
        for (reply in listOf("""{"status":"success"}""",
            """{"status":"success","session_id":"s","message_ref":"r","message_id":"m","rating":"1","replayed":false}""",
            """{"status":"success","session_id":"other","message_ref":"r","message_id":"m","rating":1,"replayed":false}""",
            """{"status":"success","session_id":"s","message_ref":"r","message_id":"m","rating":1,"replayed":"true"}""")) {
            var calls=0
            val api=ScopedModelFeedbackApi { path,_ -> assertEquals("/v1/feedback/scoped",path); calls++;reply }
            assertTrue(runCatching { immediate { api.submit("s","r","m",1) } }.isFailure)
            assertEquals(1,calls)
        }
        var calls=0
        val unavailable=ScopedModelFeedbackApi { _,_ -> calls++; error("404") }
        assertTrue(runCatching { immediate { unavailable.submit("s","r","m",1) } }.isFailure)
        assertEquals(1,calls)
    }
}
