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
import java.util.concurrent.atomic.AtomicReference
import kotlin.concurrent.thread
import org.junit.Assert.*
import org.junit.Test

/** Actual OkHttp traffic against isolated loopback sockets only. */
class AvatarTransportTest {
    private val transport = AvatarTransport(OkHttpClient.Builder().connectTimeout(2, TimeUnit.SECONDS)
        .readTimeout(2, TimeUnit.SECONDS).build())
    private val revision = "r-" + "a".repeat(32)
    private val json = """{"preset_id":"moon"}""".toByteArray()
    private val image = byteArrayOf(0x89.toByte(), 80, 78, 71)
    private class Request(val line: String, val headers: Map<String, String>, val body: ByteArray)

    private class Loopback(private val reply: (Request) -> ByteArray) : Closeable {
        private val server = ServerSocket(0, 8, InetAddress.getByName("127.0.0.1"))
        val origin = "http://127.0.0.1:${server.localPort}"
        val received = CopyOnWriteArrayList<Request>()
        private val failure = AtomicReference<Throwable?>()
        private val worker = thread(isDaemon = true) {
            try {
                while (!server.isClosed) server.accept().use { socket ->
                    socket.soTimeout = 2000
                    val input = BufferedInputStream(socket.getInputStream())
                    val start = line(input)
                    val headers = linkedMapOf<String, String>()
                    while (true) {
                        val header = line(input)
                        if (header.isEmpty()) break
                        val colon = header.indexOf(':')
                        require(colon > 0)
                        headers[header.substring(0, colon).lowercase()] = header.substring(colon + 1).trim()
                    }
                    val payload = input.readNBytes(headers["content-length"]?.toInt() ?: 0)
                    val request = Request(start, headers, payload)
                    received.add(request)
                    socket.getOutputStream().apply { write(reply(request)); flush() }
                }
            } catch (e: SocketException) {
                if (!server.isClosed) failure.set(e)
            } catch (t: Throwable) { failure.set(t) }
        }
        private fun line(input: BufferedInputStream): String {
            val bytes = ByteArrayOutputStream()
            while (true) {
                val b = input.read()
                require(b >= 0 && bytes.size() < 16384)
                if (b == 10) return bytes.toString("ISO-8859-1").trimEnd('\r')
                bytes.write(b)
            }
        }
        override fun close() {
            server.close()
            worker.join(3000)
            check(!worker.isAlive)
            failure.get()?.let { throw AssertionError("test server failed", it) }
        }
    }

    private fun reply(status: String, headers: String = "", bytes: ByteArray = "{}".toByteArray()) =
        ("HTTP/1.1 $status\r\nConnection: close\r\nContent-Length: ${bytes.size}\r\n" +
            headers + "\r\n").toByteArray() + bytes

    @Test fun exactOwnedWirePathsPresetAndPngWritesAndRevisionRead() {
        Loopback({ request ->
            if (request.line.startsWith("GET /v1/auth/avatar/image?")) reply("200 OK",
                "Content-Type: image/png\r\nX-Fenver-Avatar-Revision: $revision\r\n", image)
            else reply("200 OK", "Content-Type: application/json\r\n")
        }).use { server ->
            assertEquals(200, transport.exchange(AVATAR_PATH, null, null, server.origin, "a") { true }.status)
            transport.exchange(AVATAR_PATH, json, "application/json", server.origin, "a") { true }
            transport.exchange(AVATAR_IMAGE_PATH, image, "image/png", server.origin, "a") { true }
            val response = transport.exchange("$AVATAR_IMAGE_PATH?revision=$revision", null, null,
                server.origin, "a") { true }
            assertEquals(revision, response.revision)
            assertEquals("image/png", response.mime)
            assertArrayEquals(image, response.bytes)
            assertEquals(listOf("GET $AVATAR_PATH HTTP/1.1", "PUT $AVATAR_PATH HTTP/1.1",
                "PUT $AVATAR_IMAGE_PATH HTTP/1.1", "GET $AVATAR_IMAGE_PATH?revision=$revision HTTP/1.1"),
                server.received.map { it.line })
            assertArrayEquals(json, server.received[1].body)
            assertArrayEquals(image, server.received[2].body)
            assertEquals("image/png", server.received[2].headers["content-type"])
            assertTrue(server.received.all { it.headers["authorization"] == "Bearer a" })
        }
    }

    @Test fun redirect503And401NeverReplayOrForwardPhoto() {
        Loopback({ reply("200 OK") }).use { other ->
            for ((status, header) in listOf(
                "307 Temporary Redirect" to "Location: ${other.origin}/outside\r\n",
                "503 Service Unavailable" to "Retry-After: 0\r\n", "401 Unauthorized" to "")) {
                Loopback({ reply(status, header) }).use { server ->
                    val response = transport.exchange(AVATAR_IMAGE_PATH, image, "image/png",
                        server.origin, "a") { true }
                    assertEquals(status.substringBefore(' ').toInt(), response.status)
                    assertEquals(1, server.received.size)
                    assertTrue(other.received.isEmpty())
                }
            }
        }
    }

    @Test fun lostPutResponseIsNotAutomaticallyRetried() {
        Loopback({ ByteArray(0) }).use { server ->
            assertThrows(java.io.IOException::class.java) {
                transport.exchange(AVATAR_IMAGE_PATH, image, "image/png", server.origin, "a") { true }
            }
            assertEquals(1, server.received.size)
        }
    }

    @Test fun staleBeforeAndAfterDispatchCannotPublish() {
        Loopback({ reply("200 OK") }).use { server ->
            assertThrows(AvatarRequestFailed::class.java) {
                transport.exchange(AVATAR_PATH, json, "application/json", server.origin, "a") { false }
            }
            assertTrue(server.received.isEmpty())
            var checks = 0
            assertThrows(AvatarRequestFailed::class.java) {
                transport.exchange(AVATAR_PATH, json, "application/json", server.origin, "a") { ++checks < 3 }
            }
            assertEquals(1, server.received.size)
        }
    }

    @Test fun responseCapsRejectDeclaredAndChunkedMetadata() {
        for (body in listOf(
            "HTTP/1.1 200 OK\r\nConnection: close\r\nContent-Length: 9999999\r\n\r\n".toByteArray(),
            ("HTTP/1.1 200 OK\r\nConnection: close\r\nTransfer-Encoding: chunked\r\n\r\n1001\r\n" +
                "x".repeat(4097) + "\r\n0\r\n\r\n").toByteArray())) {
            Loopback({ body }).use { server ->
                assertThrows(AvatarRequestFailed::class.java) {
                    transport.exchange(AVATAR_PATH, null, null, server.origin, "a") { true }
                }
                assertEquals(1, server.received.size)
            }
        }
    }

    @Test fun invalidPathRawJpegOrOversizedPhotoNeverLeavesClient() {
        Loopback({ reply("200 OK") }).use { server ->
            assertThrows(IllegalArgumentException::class.java) {
                transport.exchange("/v1/uploads", image, "image/png", server.origin, "a") { true }
            }
            assertThrows(IllegalArgumentException::class.java) {
                transport.exchange(AVATAR_IMAGE_PATH, image, "image/jpeg", server.origin, "a") { true }
            }
            assertThrows(IllegalArgumentException::class.java) {
                transport.exchange(AVATAR_IMAGE_PATH, ByteArray(AVATAR_UPLOAD_LIMIT + 1), "image/png", server.origin, "a") { true }
            }
            assertThrows(IllegalArgumentException::class.java) {
                transport.exchange(AVATAR_IMAGE_PATH, null, null, server.origin, "a") { true }
            }
            assertTrue(server.received.isEmpty())
        }
    }
}
