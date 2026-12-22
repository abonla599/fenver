package xyz.fenever.assistant.nativeapp

import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Protocol
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import okhttp3.ResponseBody.Companion.toResponseBody
import okio.Buffer
import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.ui.ExternalInputSlot

class AttachmentScopeTest {
    @Test fun pickerSlotDoesNotReplaceOutstandingLaunchAndDisposesLateResults() {
        val slot = ExternalInputSlot<Any>()
        val old = Any()
        val next = Any()
        assertTrue(slot.begin(old))
        assertFalse(slot.begin(next))
        slot.cancel(next)
        assertSame(old, slot.consume())
        assertNull(slot.consume())
        assertTrue(slot.begin(next))
        slot.dispose()
        assertNull(slot.consume())
        assertFalse(slot.begin(old))
    }
    @Test fun multipartUsesCapturedOriginTokenAndOneShotBodyWithoutNetwork() {
        var exchanges = 0
        val client = OkHttpClient.Builder().addInterceptor { chain ->
            exchanges++
            val req = chain.request()
            assertEquals("https://fixture.invalid/v1/uploads", req.url.toString())
            assertEquals("Bearer fixture-token", req.header("Authorization"))
            assertEquals("POST", req.method)
            assertTrue(req.body!!.isOneShot())
            val sink = Buffer()
            req.body!!.writeTo(sink)
            assertTrue(sink.readUtf8().contains("fixture.txt"))
            Response.Builder().request(req).protocol(Protocol.HTTP_1_1).code(307)
                .message("fixture redirect").header("Location", "https://other.invalid/never")
                .body("fixture".toResponseBody()).build()
        }.build()
        val body = MultipartBody.Builder().setType(MultipartBody.FORM).addFormDataPart(
            "file", "fixture.txt", "fixture".toRequestBody("text/plain".toMediaType())).build()
        val response = AttachmentTransport(client).exchange("/v1/uploads", body,
            "https://fixture.invalid", "fixture-token") { true }
        assertEquals(307, response.code)
        assertEquals(1, exchanges)
    }
    @Test fun staleScopeBeforeDispatchOrAfterResponseIsDiscarded() {
        var exchanges = 0
        var current = false
        val client = OkHttpClient.Builder().addInterceptor { chain ->
            exchanges++
            current = false
            Response.Builder().request(chain.request()).protocol(Protocol.HTTP_1_1)
                .code(200).message("fixture").body("fixture".toResponseBody()).build()
        }.build()
        val transport = AttachmentTransport(client)
        fun read() = transport.exchange("/v1/uploads/id/file", null, "https://fixture.invalid", "fixture-token") { current }
        assertThrows(AttachmentScopeChanged::class.java) { read() }
        assertEquals(0, exchanges)
        current = true
        assertThrows(AttachmentScopeChanged::class.java) { read() }
        assertEquals(1, exchanges)
    }
}
