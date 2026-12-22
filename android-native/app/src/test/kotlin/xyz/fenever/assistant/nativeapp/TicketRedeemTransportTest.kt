package xyz.fenever.assistant.nativeapp.export

import okhttp3.OkHttpClient
import java.io.BufferedInputStream
import java.io.ByteArrayInputStream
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

/** A canceled TCP connection sends no HTTP request. Any partial line remains an error. */
private fun line(input: BufferedInputStream, allowCleanEof: Boolean = false): String? {
    val bytes = ByteArrayOutputStream()
    while (true) {
        val b = input.read()
        if (b == -1) {
            if (allowCleanEof && bytes.size() == 0) return null
            throw IllegalStateException("truncated request")
        }
        if (b == 10) return bytes.toString("ISO-8859-1").trimEnd('\r')
        bytes.write(b)
        require(bytes.size() < 16384)
    }
}

/** Real OkHttp behavior over disposable loopback sockets, no Android runtime or live server. */
class TicketRedeemTransportTest {
    private val transport = TicketRedeemTransport(OkHttpClient.Builder()
        .connectTimeout(2, TimeUnit.SECONDS).readTimeout(2, TimeUnit.SECONDS).build())

    private data class Received(val line: String, val headers: Map<String, String>, val body: String)

    private class Loopback(private val reply: (Received) -> String) : Closeable {
        private val listener = ServerSocket(0, 8, InetAddress.getByName("127.0.0.1"))
        val origin = "http://127.0.0.1:${listener.localPort}"
        val received = CopyOnWriteArrayList<Received>()
        private val failure = AtomicReference<Throwable?>()
        private val worker = thread(isDaemon = true, name = "export-ticket-test-server") {
            try {
                while (!listener.isClosed) {
                    listener.accept().use { socket ->
                        socket.soTimeout = 2000
                        val input = BufferedInputStream(socket.getInputStream())
                        val line = line(input, allowCleanEof = true) ?: return@use
                        val headers = linkedMapOf<String, String>()
                        while (true) {
                            val header = checkNotNull(line(input))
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

    private val ticketPath = "/v1/exports/" + "a".repeat(22)

    @Test fun privateFallbackUsesCapturedOriginAndNoAuthorization() {
        Loopback({ response("200 OK", body = "fake-export") }).use { server ->
            transport.fetch(server.origin, ticketPath) { true }.use { reply ->
                assertEquals(200, reply.code)
                assertEquals("fake-export", reply.body?.string())
            }
            val request = server.received.single()
            assertEquals("GET $ticketPath HTTP/1.1", request.line)
            assertNull(request.headers["authorization"])
            assertEquals("", request.body)
        }
    }

    @Test fun redirectNeverForwardsTicketToAnotherOrigin() {
        Loopback({ response("200 OK") }).use { other ->
            Loopback({ response("307 Temporary Redirect", "Location: ${other.origin}$ticketPath\r\n") }).use { server ->
                transport.fetch(server.origin, ticketPath) { true }.use { assertEquals(307, it.code) }
                assertEquals(1, server.received.size)
                assertTrue(other.received.isEmpty())
            }
        }
    }

    @Test fun serverRetryHintCannotRedeemTicketTwice() {
        Loopback({ response("503 Service Unavailable", "Retry-After: 0\r\n") }).use { server ->
            // OkHttp may return the response or refuse the follow-up via the
            // one-attempt interceptor. In either case exactly one wire GET.
            try { transport.fetch(server.origin, ticketPath) { true }.use { assertEquals(503, it.code) } }
            catch (_: java.io.IOException) {}
            assertEquals(1, server.received.size)
        }
    }

    @Test fun parserOnlyAllowsEofBeforeAnyStartLineBytes() {
        fun input(text: String) = BufferedInputStream(ByteArrayInputStream(text.toByteArray()))
        assertNull(line(input(""), allowCleanEof = true))
        assertThrows(IllegalStateException::class.java) {
            line(input("GET /partial"), allowCleanEof = true)
        }
        assertThrows(IllegalStateException::class.java) { line(input("")) }
        assertThrows(IllegalStateException::class.java) { line(input("Host: local")) }
        assertEquals("GET / HTTP/1.1", line(input("GET / HTTP/1.1\r\n"), allowCleanEof = true))
        assertEquals("", line(input("\r\n")))
    }

    @Test fun staleAndMalformedPathRejectBeforeNetwork() {
        Loopback({ response("200 OK") }).use { server ->
            assertThrows(IllegalStateException::class.java) {
                transport.fetch(server.origin, ticketPath) { false }.close()
            }
            assertThrows(IllegalStateException::class.java) {
                transport.fetch(server.origin, "https://other.invalid/ticket") { true }.close()
            }
            assertTrue(server.received.isEmpty())
        }
    }
}
