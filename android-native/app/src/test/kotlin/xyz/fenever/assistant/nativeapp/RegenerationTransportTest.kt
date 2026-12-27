package xyz.fenever.assistant.nativeapp

import com.sun.net.httpserver.HttpServer
import java.net.InetSocketAddress
import java.util.concurrent.ConcurrentLinkedQueue
import okhttp3.OkHttpClient
import org.junit.Assert.*
import org.junit.Test

/** Loopback only. Actual OkHttp wire contract; no Android preferences/server. */
class RegenerationTransportTest {
    private val session = "28c6412f-7e5c-4ad1-9ebd-0fa42c3da076"
    private val ref = "8b03053d-5517-4634-8e61-c8a7b1979f7f"
    private val operation = "9d146ad8-d870-4191-8514-0298be35e868"
    private val run = "6b306514-a960-43ec-89bb-784447422062"

    private data class Seen(val method: String, val path: String, val body: String,
                            val auth: String?, val owner: String?, val cursor: String?)

    @Test fun dedicatedSequenceAndNoAutomaticRetryOrRedirect() {
        val calls = ConcurrentLinkedQueue<Seen>()
        val statuses = ConcurrentLinkedQueue(listOf(200, 200, 200, 404, 409, 410, 307, 503))
        val server = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
        server.createContext("/") { ex ->
            calls += Seen(ex.requestMethod, ex.requestURI.path,
                ex.requestBody.bufferedReader(Charsets.UTF_8).use { it.readText() },
                ex.requestHeaders.getFirst("Authorization"),
                ex.requestHeaders.getFirst("X-Fenver-Expected-Owner"),
                ex.requestHeaders.getFirst("Last-Event-ID"))
            val status = statuses.poll() ?: 500
            if (status == 307) ex.responseHeaders.add("Location", "/v1/chat/stream")
            if (status == 503) ex.responseHeaders.add("Retry-After", "0")
            val payload = if (status == 200) "data: {}\n\n" else "{}"
            ex.responseHeaders.add("Content-Type", "text/event-stream")
            val bytes = payload.toByteArray()
            ex.sendResponseHeaders(status, bytes.size.toLong())
            ex.responseBody.use { it.write(bytes) }
        }
        server.start()
        try {
            val transport = RegenerationTransport(OkHttpClient())
            val origin = "http://127.0.0.1:${server.address.port}"
            fun send(req: RegenerationIntent.Request, expected: Int) {
                transport.exchange(req, origin, "owner", "captured", { true }).use {
                    assertEquals(expected, it.code)
                    it.body?.string()
                }
            }

            val i = RegenerationIntent(session, ref, "b".repeat(64), operation)
            val first = i.start()
            send(first, 200)
            assertTrue(i.accept(first, "$run:1", "start", run, 1, ref, "deadbeef-1234-4abc-8aaa-0123456789ab"))
            i.release(first)
            val resume = i.resume()
            send(resume, 200)
            i.release(resume)
            send(i.cancel(), 200)
            for (status in listOf(404, 409, 410, 307, 503)) {
                val candidate = RegenerationIntent(session, ref, "b".repeat(64))
                send(candidate.start(), status)
            }
            assertEquals(8, calls.size)
            val observed = calls.toList()
            assertTrue(observed.all { it.method == "POST" &&
                it.auth == "Bearer captured" && it.owner == "owner" })
            assertEquals(listOf(first.path, first.path, first.path + "/cancel") +
                List(5) { first.path }, observed.map { it.path })
            assertEquals(listOf(null, "$run:1", null) + List(5) { null }, observed.map { it.cursor })
            assertTrue(observed.take(3).all { it.body == first.body })
            assertTrue(statuses.isEmpty())
            val stale = RegenerationIntent(session, ref, "c".repeat(64))
            assertTrue(runCatching { transport.exchange(stale.start(), origin, "owner", "captured", { false }) }.isFailure)
            assertEquals(8, calls.size)
        } finally { server.stop(0) }
    }
}
