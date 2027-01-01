package xyz.fenever.assistant.nativeapp

import okhttp3.OkHttpClient
import java.io.BufferedInputStream
import java.io.ByteArrayOutputStream
import java.io.Closeable
import java.net.InetAddress
import java.net.ServerSocket
import java.net.SocketException
import java.util.concurrent.CopyOnWriteArrayList
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicReference
import kotlin.concurrent.thread
import org.junit.Assert.*
import org.junit.Test

/** Real OkHttp behavior over disposable loopback sockets, no Android runtime or live server. */
class TaskWriteTransportTest {
    private val transport = TaskWriteTransport(OkHttpClient.Builder()
        .connectTimeout(2, TimeUnit.SECONDS).readTimeout(2, TimeUnit.SECONDS).build())

    private data class Received(val line: String, val headers: Map<String, String>, val body: String)

    private class Loopback(private val reply: (Received) -> String) : Closeable {
        private val listener = ServerSocket(0, 8, InetAddress.getByName("127.0.0.1"))
        val origin = "http://127.0.0.1:${listener.localPort}"
        val received = CopyOnWriteArrayList<Received>()
        private val failure = AtomicReference<Throwable?>()
        private val worker = thread(isDaemon = true, name = "task-write-test-server") {
            try {
                while (!listener.isClosed) {
                    listener.accept().use { socket ->
                        socket.soTimeout = 2000
                        val input = BufferedInputStream(socket.getInputStream())
                        val line = line(input)
                        val headers = linkedMapOf<String, String>()
                        while (true) {
                            val header = line(input)
                            if (header.isEmpty()) break
                            val colon = header.indexOf(':')
                            require(colon > 0)
                            headers[header.substring(0, colon).lowercase()] =
                                header.substring(colon + 1).trim()
                        }
                        val payload = input.readNBytes(headers["content-length"]?.toInt() ?: 0)
                        val request = Received(line, headers, payload.toString(Charsets.UTF_8))
                        received.add(request)
                        socket.getOutputStream().apply {
                            write(reply(request).toByteArray(Charsets.UTF_8))
                            flush()
                        }
                    }
                }
            } catch (e: SocketException) {
                if (!listener.isClosed) failure.set(e)
            } catch (e: Throwable) {
                failure.set(e)
            }
        }

        private fun line(input: BufferedInputStream): String {
            val bytes = ByteArrayOutputStream()
            while (true) {
                val b = input.read()
                if (b == -1) throw IllegalStateException("truncated request")
                if (b == 10) return bytes.toString("ISO-8859-1").trimEnd('\r')
                bytes.write(b)
                require(bytes.size() < 16384)
            }
        }

        override fun close() {
            listener.close()
            worker.join(3000)
            check(!worker.isAlive) { "loopback test server did not stop" }
            failure.get()?.let { throw AssertionError("loopback test server failed", it) }
        }
    }

    private fun response(status: String, headers: String = "", body: String = "{}"): String =
        "HTTP/1.1 $status\r\nConnection: close\r\nContent-Length: ${body.toByteArray(Charsets.UTF_8).size}\r\n" +
                headers + "\r\n" + body

    @Test fun archiveCatalogueAndMutationUsePrivateOwnerBoundWire() {
        val json = kotlinx.serialization.json.Json
        val path = SessionArchiveWire.path
        val payload = SessionArchiveWire.body("s-a", true)
        Loopback({ req ->
            response("200 OK", "Cache-Control: private, no-store\r\n",
                if (req.line.startsWith("GET ")) """{"archived_session_ids":["s-a"]}"""
                else """{"session_id":"s-a","archived":true}""")
        }).use { server ->
            val catalogue = transport.exchangeExpectedOwner(path, null, server.origin, "fixture-a",
                "GET", "owner-a", maxResponseBytes = 1024) { true }
            assertEquals(setOf("s-a"), SessionArchiveWire.ids(json, catalogue))
            val ack = transport.exchangeExpectedOwner(path, payload, server.origin, "fixture-a",
                "PUT", "owner-a", maxResponseBytes = 1024) { true }
            SessionArchiveWire.confirm(json, ack, "s-a", true)
            assertEquals(listOf("GET $path HTTP/1.1", "PUT $path HTTP/1.1"), server.received.map { it.line })
            assertEquals(listOf("", payload), server.received.map { it.body })
            for (request in server.received) {
                assertEquals("owner-a", request.headers["x-fenver-expected-owner"])
                assertEquals("Bearer fixture-a", request.headers["authorization"])
                assertEquals("no-store", request.headers["cache-control"])
            }
        }
    }

    @Test fun archiveUnknownOrMalformedIsNeverAnEmptyCatalogue() {
        val json = kotlinx.serialization.json.Json
        val good = TaskWriteTransport.Result(200, """{"archived_session_ids":[]}""", "private, no-store")
        assertTrue(SessionArchiveWire.ids(json, good).isEmpty())
        for (bad in listOf(good.copy(code=404), good.copy(cacheControl=null),
            good.copy(cacheControl="public, private, no-store"),
            good.copy(cacheControl="private, no-store, max-age=10"),
            good.copy(text="""{"archived_session_ids":[],"archived_session_ids":["x"]}"""),
            good.copy(text="""{"archived_session_ids":[1]}"""),
            good.copy(text="""{"archived_session_ids":["x","x"]}"""),
            good.copy(text="""{"archived_session_ids":[null]}"""),
            good.copy(text="""{"archived_session_ids":[" "]}"""))) {
            assertTrue(runCatching { SessionArchiveWire.ids(json, bad) }.isFailure)
        }
        val ack = good.copy(text="""{"session_id":"s-a","archived":false}""")
        SessionArchiveWire.confirm(json, ack, "s-a", false)
        assertTrue(runCatching { SessionArchiveWire.confirm(json, ack, "s-b", false) }.isFailure)
        assertTrue(runCatching { SessionArchiveWire.confirm(json, ack, "s-a", true) }.isFailure)
        assertTrue(runCatching { SessionArchiveWire.confirm(json,
            ack.copy(text="""{"session_id":"s-a","archived":"false"}"""), "s-a", false) }.isFailure)
    }

    @Test fun archiveLostMutationReceiptDoesNotReplay() {
        Loopback({ "" }).use { server ->
            assertThrows(java.io.IOException::class.java) {
                transport.exchangeExpectedOwner(SessionArchiveWire.path, SessionArchiveWire.body("s-a", true),
                    server.origin, "fixture-a", "PUT", "owner-a", maxResponseBytes = 1024) { true }
            }
            assertEquals(1, server.received.size)
        }
    }

    @Test fun acceptedMutationUsesCapturedTargetCredentialAndPayload() {
        Loopback({ response("200 OK", body = "{\"accepted\":true}") }).use { server ->
            val path = "/v1/tasks/task-a/resume"
            val payload = "{\"approval_decision\":\"allow\"}"
            val result = transport.exchange(path, payload, server.origin, "fixture-a") { true }
            assertEquals(200, result.code)
            assertEquals("{\"accepted\":true}", result.text)
            assertEquals(1, server.received.size)
            val request = server.received.single()
            assertEquals("POST $path HTTP/1.1", request.line)
            assertEquals("Bearer fixture-a", request.headers["authorization"])
            assertEquals(payload, request.body)
        }
    }

    @Test fun redirectAndServerRetryHintDoNotReplayMutation() {
        for ((status, headers) in listOf(
            "307 Temporary Redirect" to "Location: /different-target\r\n",
            "503 Service Unavailable" to "Retry-After: 0\r\n"
        )) {
            Loopback({ response(status, headers) }).use { server ->
                val result = transport.exchange("/original", "{}", server.origin, "fixture-a") { true }
                assertEquals(status.substringBefore(' ').toInt(), result.code)
                assertEquals(1, server.received.size)
                assertEquals("POST /original HTTP/1.1", server.received.single().line)
            }
        }
    }

    @Test fun unauthorizedIsReturnedWithoutAutomaticReauthOrRetry() {
        Loopback({ response("401 Unauthorized") }).use { server ->
            val result = transport.exchange("/v1/tasks", "{}", server.origin, "fixture-a") { true }
            assertEquals(401, result.code)
            assertEquals(1, server.received.size)
        }
    }

    @Test fun lostResponseIsNotRetriedAfterServerReceivedWrite() {
        Loopback({ "" }).use { server ->
            assertThrows(java.io.IOException::class.java) {
                transport.exchange("/v1/tasks/task-a/cancel", null, server.origin, "fixture-a") { true }
            }
            assertEquals(1, server.received.size)
            assertEquals("POST /v1/tasks/task-a/cancel HTTP/1.1", server.received.single().line)
            assertEquals("", server.received.single().body)
        }
    }

    @Test fun identityChangeBeforeSendFailsClosed() {
        Loopback({ response("200 OK") }).use { server ->
            assertThrows(TaskWriteScopeChanged::class.java) {
                transport.exchange("/v1/tasks", "{}", server.origin, "fixture-a") { false }
            }
            assertTrue(server.received.isEmpty())
            var checks = 0
            assertThrows(TaskWriteScopeChanged::class.java) {
                transport.exchange("/v1/tasks", "{}", server.origin, "fixture-a") { ++checks == 1 }
            }
            assertTrue(server.received.isEmpty())
        }
    }

    @Test fun identityChangeWhileWaitingDiscardsResponseWithoutRepeatingWrite() {
        val stillCurrent = AtomicBoolean(true)
        Loopback({
            stillCurrent.set(false)
            response("200 OK", body = "{\"accepted\":true}")
        }).use { server ->
            assertThrows(TaskWriteScopeChanged::class.java) {
                transport.exchange("/v1/tasks", "{}", server.origin, "fixture-a") { stillCurrent.get() }
            }
            assertEquals(1, server.received.size)
            assertEquals("Bearer fixture-a", server.received.single().headers["authorization"])
        }
    }
    @Test fun reactionPutUsesExplicitNullWithoutRetryOrRedirect() {
        val path = "/v1/sessions/s-a/messages/m-a/reaction"
        for ((status, headers) in listOf(
            "200 OK" to "",
            "307 Temporary Redirect" to "Location: /other\r\n",
            "503 Service Unavailable" to "Retry-After: 0\r\n",
            "401 Unauthorized" to ""
        )) {
            Loopback({ response(status, headers) }).use { server ->
                val result = transport.exchangeMethod(path, "{\"emoji\":null}", server.origin,
                    "fixture-a", "PUT") { true }
                assertEquals(status.substringBefore(' ').toInt(), result.code)
                val request = server.received.single()
                assertEquals("PUT $path HTTP/1.1", request.line)
                assertEquals("Bearer fixture-a", request.headers["authorization"])
                assertEquals("{\"emoji\":null}", request.body)
            }
        }
    }

    @Test fun messageMetadataGetHasNoBodyAndRejectsStaleScope() {
        val current = AtomicBoolean(true)
        Loopback({
            current.set(false)
            response("200 OK")
        }).use { server ->
            assertThrows(TaskWriteScopeChanged::class.java) {
                transport.exchangeMethod("/v1/sessions/s-a", null, server.origin,
                    "fixture-a", "GET") { current.get() }
            }
            val request = server.received.single()
            assertEquals("GET /v1/sessions/s-a HTTP/1.1", request.line)
            assertEquals("", request.body)
        }
    }

    @Test fun deviceContextUploadAndRevokePinExpectedOwnerWithoutReplay() {
        for ((method, path, body) in listOf(
            Triple("POST", "/v1/device/context", "{\"share_intent\":true}"),
            Triple("DELETE", "/v1/device/context", null)
        )) {
            for ((status, headers) in listOf(
                "200 OK" to "", "307 Temporary Redirect" to "Location: /elsewhere\r\n",
                "503 Service Unavailable" to "Retry-After: 0\r\n", "401 Unauthorized" to "",
                "409 Conflict" to "")) {
                Loopback({ response(status, headers) }).use { server ->
                    val result = transport.exchangeExpectedOwner(path, body, server.origin,
                        "fixture-a", method, "captured-owner", if (method == "DELETE") "fixture-device-id-01" else null) { true }
                    assertEquals(status.substringBefore(' ').toInt(), result.code)
                    val sent = server.received.single()
                    assertEquals("$method $path HTTP/1.1", sent.line)
                    assertEquals("captured-owner", sent.headers["x-fenver-expected-owner"])
                    assertEquals(if (method == "DELETE") "fixture-device-id-01" else null, sent.headers["x-fenver-device-id"])
                    assertEquals("Bearer fixture-a", sent.headers["authorization"])
                    assertEquals(body.orEmpty(), sent.body)
                }
            }
        }
    }

    @Test fun privateSyncTransportPreservesNoStoreAndCapsResponseWithoutReplaying() {
        val privateBody = "{\"reply\":\"private answer\"}"
        Loopback({ response("200 OK", "Cache-Control: no-store\r\n", privateBody) }).use { server ->
            val result = transport.exchangeExpectedOwner("/v1/chat", "{}", server.origin,
                "fixture-a", "POST", "captured-owner", maxResponseBytes = 1024L) { true }
            assertEquals("no-store", result.cacheControl)
            assertEquals(privateBody, result.text)
            assertFalse(result.toString().contains("private answer"))
            val req = server.received.single()
            assertEquals("POST /v1/chat HTTP/1.1", req.line)
            assertEquals("captured-owner", req.headers["x-fenver-expected-owner"])
            assertNull(req.headers["x-fenver-device-id"])
        }
        Loopback({ response("200 OK", "Cache-Control: no-store\r\n", privateBody) }).use { server ->
            assertThrows(IllegalStateException::class.java) {
                transport.exchangeExpectedOwner("/v1/chat", "{}", server.origin,
                    "fixture-a", "POST", "captured-owner", maxResponseBytes = 8L) { true }
            }
            assertEquals(1, server.received.size)
        }
    }

    @Test fun privateCachePolicyCannotChangeOrdinaryWireOrHideDuplicateHeaders() {
        val headers = "Cache-Control: no-store\r\nCache-Control: public\r\n"
        Loopback({ response("200 OK", headers, "{}") }).use { server ->
            val result = transport.exchangeMethod("/v1/tasks", "{}", server.origin, "fixture-a", "POST") { true }
            val sent = server.received.single()
            assertEquals("Bearer fixture-a", sent.headers["authorization"])
            assertEquals("{}", sent.body)
            assertNull(sent.headers["x-fenver-expected-owner"])
            assertNull(sent.headers["x-fenver-device-id"])
            assertNull(result.cacheControl)
        }
        Loopback({ response("200 OK", headers, "{}") }).use { server ->
            val result = transport.exchangeExpectedOwner("/v1/device/context", null, server.origin,
                "fixture-a", "GET", "captured-owner", maxResponseBytes = 4096L) { true }
            val sent = server.received.single()
            assertEquals("GET /v1/device/context HTTP/1.1", sent.line)
            assertEquals("captured-owner", sent.headers["x-fenver-expected-owner"])
            assertEquals("", sent.body)
            assertEquals("no-store, public", result.cacheControl)
            assertFalse(PrivateDeviceResponse(result.text, result.cacheControl).hasNoStore())
        }
    }

    @Test fun personalUsagePinsOwnerCacheAndSingleResponseReceipt() {
        val path = "/v1/me/usage?day=2026-12-31"
        Loopback({ response("200 OK", "Cache-Control: no-store\r\nX-Fenver-Usage-Owner: fixture-owner\r\n") }).use { server ->
            val result = transport.exchangeExpectedOwner(path, null, server.origin,
                "fixture-token", "GET", "fixture-owner", maxResponseBytes = 4096L) { true }
            assertEquals("fixture-owner", result.usageOwner)
            assertEquals("no-store", result.cacheControl)
            val sent = server.received.single()
            assertEquals("GET $path HTTP/1.1", sent.line)
            assertEquals("fixture-owner", sent.headers["x-fenver-expected-owner"])
            assertEquals("no-store", sent.headers["cache-control"])
            assertEquals("", sent.body)
        }
        for (headers in listOf("", "X-Fenver-Usage-Owner: fixture-owner\r\nX-Fenver-Usage-Owner: fixture-owner\r\n")) {
            Loopback({ response("200 OK", headers) }).use { server ->
                val result = transport.exchangeExpectedOwner(path, null, server.origin,
                    "fixture-token", "GET", "fixture-owner") { true }
                assertNull(result.usageOwner)
                assertEquals(1, server.received.size)
            }
        }
    }
}
