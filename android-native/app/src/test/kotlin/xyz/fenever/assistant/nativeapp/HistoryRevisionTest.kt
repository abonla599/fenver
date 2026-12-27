package xyz.fenever.assistant.nativeapp

import com.sun.net.httpserver.HttpServer
import java.net.InetSocketAddress
import java.util.concurrent.CopyOnWriteArrayList
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonObject
import okhttp3.OkHttpClient
import org.junit.Assert.*
import org.junit.Test

class HistoryRevisionTest {
    private val rev = "abc123ef".repeat(8)
    private val who = RenewalIdentity("owner", "https://fixture.invalid", 3)
    private val rows = listOf("first", "second")

    @Test fun onlyPublishedExactSnapshotCanBeSpentOnce() {
        val gate = HistoryRevision<String>()
        val stale = gate.beginRead()
        val active = gate.beginRead()
        gate.reconcile(stale, who, "s", 1, rows, rev)
        assertNull(gate.consume(who, "s", 1, rows))
        gate.reconcile(active, who, "s", 1, rows, rev)
        for (other in listOf(who.copy(owner = "b"), who.copy(server = "b"), who.copy(generation = 4)))
            assertNull(gate.consume(other, "s", 1, rows))
        assertNull(gate.consume(who, "other", 1, rows))
        assertNull(gate.consume(who, "s", 2, rows))
        assertNull(gate.consume(who, "s", 1, rows.reversed()))
        val poll = gate.beginRead()
        val permit = checkNotNull(gate.consume(who, "s", 1, rows))
        val scoped = MessageScope(who.owner, who.server, RenewalScope(who, "fixture"), permit)
        assertTrue(runCatching { scoped.consumeHistoryRevision("other") }.isFailure)
        assertEquals(rev, scoped.consumeHistoryRevision("s"))
        gate.reconcile(poll, who, "s", 1, rows, rev)
        assertNull(gate.consume(who, "s", 1, rows))
    }

    @Test fun missingMalformedOrDuplicateHeaderCannotAuthorize() {
        for (headers in listOf(emptyList(), listOf(rev.uppercase()), listOf(rev.drop(1)),
            listOf(rev + "0"), listOf("g".repeat(64)), listOf(rev, rev))) {
            exchange(headers, 200, false)
        }
    }

    @Test fun updatedCountRequired() = exchange(listOf(rev), 200, true)
    @Test fun wrongCountFailsClosed() = exchange(listOf(rev), 200, false, 2)
    @Test fun conflictDoesNotRefreshOrReplay() = exchange(listOf(rev), 409, false)
    @Test fun lostAckDoesNotRefreshOrReplay() = exchange(listOf(rev), 0, false)

    private fun exchange(headers: List<String>, code: Int, success: Boolean, count: Int = 0) {
        val server = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
        val requests = CopyOnWriteArrayList<String>()
        val bodies = CopyOnWriteArrayList<String>()
        server.createContext("/v1/sessions/s") { http ->
            http.use {
                requests.add(it.requestMethod + " " + it.requestURI.path)
                bodies.add(it.requestBody.bufferedReader().readText())
                val read = it.requestMethod == "GET"
                if (!read && code == 0) return@use
                if (read) headers.forEach { value -> it.responseHeaders.add("X-Fenver-History-Revision", value) }
                val text = if (read) """{"session_id":"s","messages":[],"historyRevision":"$rev"}"""
                    else """{"status":"updated","count":$count}"""
                it.sendResponseHeaders(if (read) 200 else code, text.length.toLong())
                it.responseBody.write(text.toByteArray())
            }
        }
        server.start()
        try {
            val identity = who.copy(server = "http://127.0.0.1:" + server.address.port)
            val client = OkHttpClient()
            val response = ScopedMetadataRead(client).read("/v1/sessions/s", identity.server, "fixture") { true }
            val json = Json { ignoreUnknownKeys = true }
            val detail = json.decodeFromString<SessionDetail>(response.text)
            assertNull(detail.historyRevision)
            val gate = HistoryRevision<StoredMessage>()
            gate.reconcile(gate.beginRead(), identity, detail.session_id, 1, detail.messages, response.revision)
            val permit = gate.consume(identity, "s", 1, detail.messages)
            val scope = MessageScope(identity.owner, identity.server, RenewalScope(identity, "fixture"), permit)
            val api = SessionApi(json, { _, _, _ -> error("unexpected retry") }) { path, body, method, captured ->
                val ack = TaskWriteTransport(client).exchangeMethod(path, body, captured.server, captured.token, method) { true }
                if (ack.code != 200) throw ApiException(ack.code, "fixture")
                ack.text
            }
            runBlocking {
                val result = runCatching { api.replaceMessages(detail.session_id, emptyList(), scope) }
                assertEquals(success, result.isSuccess)
                if (code == 409) assertEquals(409, (result.exceptionOrNull() as ApiException).status)
                assertTrue(runCatching { api.replaceMessages("s", emptyList(), scope) }.isFailure)
            }
            val expected = mutableListOf("GET /v1/sessions/s")
            if (headers == listOf(rev)) {
                expected.add("PUT /v1/sessions/s/messages")
                assertEquals(JsonPrimitive(rev), json.parseToJsonElement(bodies.last()).jsonObject["base_revision"])
            }
            assertEquals(expected, requests)
        } finally {
            server.stop(0)
        }
    }
}
