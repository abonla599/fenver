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

/** Real OkHttp behavior over disposable loopback sockets, no Android runtime or live server. */
class ScopedStreamTransportTest {
    private val transport = ScopedStreamTransport(OkHttpClient.Builder()
        .connectTimeout(2, TimeUnit.SECONDS).readTimeout(2, TimeUnit.SECONDS).build())

    private data class Received(val line: String, val headers: Map<String, String>, val body: String)

    private class Loopback(private val reply: (Received) -> String) : Closeable {
        private val listener = ServerSocket(0, 8, InetAddress.getByName("127.0.0.1"))
        val origin = "http://127.0.0.1:${listener.localPort}"
        val received = CopyOnWriteArrayList<Received>()
        private val failure = AtomicReference<Throwable?>()
        private val worker = thread(isDaemon = true, name = "stream-open-test-server") {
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

    @Test fun initialAndCursorRequestsUseSameCapturedBodyOriginAndCredential() {
        Loopback({ response("200 OK", "Content-Type: text/event-stream\r\n", "data: {}\n\n") }).use { server ->
            val payload = "{\"messages\":[{\"role\":\"user\",\"content\":\"fixture\"}]}"
            transport.open(payload, null, server.origin, "fixture-a") { true }.use {
                assertEquals(200, it.code)
                assertNotNull(it.body?.string())
            }
            transport.open(payload, "fixture-run:3", server.origin, "fixture-a") { true }.use {
                assertEquals(200, it.code)
            }
            assertEquals(2, server.received.size)
            server.received.forEach {
                assertEquals("POST /v1/chat/stream HTTP/1.1", it.line)
                assertEquals("Bearer fixture-a", it.headers["authorization"])
                assertEquals(payload, it.body)
            }
            assertNull(server.received[0].headers["last-event-id"])
            assertEquals("fixture-run:3", server.received[1].headers["last-event-id"])
        }
    }

    @Test fun redirectRetryHintAnd401DoNotAutomaticallyReplay() {
        for ((status, headers) in listOf(
            "307 Temporary Redirect" to "Location: /other\r\n",
            "503 Service Unavailable" to "Retry-After: 0\r\n",
            "401 Unauthorized" to ""
        )) {
            Loopback({ response(status, headers) }).use { server ->
                transport.open("{}", null, server.origin, "fixture-a") { true }.use {
                    assertEquals(status.substringBefore(' ').toInt(), it.code)
                }
                assertEquals(1, server.received.size)
            }
        }
    }

    @Test fun crossOriginRedirectNeverForwardsPayloadOrCredential() {
        Loopback({ response("200 OK") }).use { other ->
            Loopback({ response("307 Temporary Redirect", "Location: ${other.origin}/untrusted\r\n") }).use { original ->
                transport.open("fixture-private-payload", null, original.origin, "fixture-a") { true }.use {
                    assertEquals(307, it.code)
                }
                assertEquals(1, original.received.size)
                assertTrue(other.received.isEmpty())
            }
        }
    }

    @Test fun lostInitialResponseIsNotRetriedByTransport() {
        Loopback({ "" }).use { server ->
            assertThrows(java.io.IOException::class.java) {
                transport.open("{}", null, server.origin, "fixture-a") { true }.close()
            }
            assertEquals(1, server.received.size)
        }
    }

    @Test fun staleBeforeDispatchIsRejectedWithoutNetwork() {
        Loopback({ response("200 OK") }).use { server ->
            assertThrows(TaskWriteScopeChanged::class.java) {
                transport.open("{}", null, server.origin, "fixture-a") { false }.close()
            }
            var checks = 0
            assertThrows(TaskWriteScopeChanged::class.java) {
                transport.open("{}", "fixture-run:3", server.origin, "fixture-a") { ++checks == 1 }.close()
            }
            assertTrue(server.received.isEmpty())
        }
    }
}
