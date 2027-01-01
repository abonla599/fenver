package xyz.fenever.assistant.nativeapp

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.*
import org.junit.Test

class SessionApiTest {
    private val identity = RenewalIdentity("u-1", "https://fixture.invalid", 7)
    private val scope = MessageScope(identity.owner, identity.server, RenewalScope(identity, "token"))
    private val json = Json { ignoreUnknownKeys = true }

    private data class Request(val path: String, val method: String, val body: String?)

    @Test fun contentSearchUsesPrivateBodyFixedScopeAndExplicitCompleteness() = runBlocking {
        var response = """{"sessions":[{"session_id":"s","title":"匹配"}],"complete":false}"""
        var calls = 0
        val api = SessionApi(json, call = { _, _, _ -> error("search used renewable catalogue") },
            messageRequest = { path, body, method, captured ->
                assertSame(scope, captured)
                assertEquals("/v1/session-search", path)
                assertEquals("POST", method)
                assertEquals(JsonPrimitive("图书馆"), json.parseToJsonElement(body!!).jsonObject["query"])
                calls++
                response
            })
        val found = api.searchSessionContent(" 图书馆 ", scope)
        assertEquals("s", found.sessions.single().session_id)
        assertFalse(found.complete)
        for (bad in listOf("", " ", "x".repeat(129))) {
            assertTrue(runCatching { api.searchSessionContent(bad, scope) }.isFailure)
        }
        assertEquals(1, calls)
        for (bad in listOf("""{"sessions":[]}""",
            """{"sessions":[{"session_id":"s"},{"session_id":"s"}],"complete":true}""",
            """{"sessions":[{}],"complete":true}""")) {
            response = bad
            assertTrue(runCatching { api.searchSessionContent("图书馆", scope) }.isFailure)
        }
        assertEquals(4, calls)
    }

    @Test fun catalogueAndTicketUseOnlyRenewableIdentityBoundCalls() = runBlocking {
        val calls = mutableListOf<Triple<String, String, RenewalIdentity?>>()
        val api = SessionApi(json, call = { path, method, captured ->
            calls += Triple(path, method, captured)
            when {
                path.endsWith("/export-ticket") -> """{"path":"/v1/exports/test"}"""
                path == "/v1/sessions" && method == "GET" ->
                    """{"sessions":[{"session_id":"s","future":"ignored"}]}"""
                else -> """{"session_id":"s","messages":[]}"""
            }
        }, messageRequest = { _, _, _, _ -> error("catalogue used fixed message transport") })

        assertEquals("s", api.listSessions(null).single().session_id)
        assertEquals("s", api.listSessions(identity).single().session_id)
        assertEquals("s", api.createSession(null, identity).session_id)
        assertEquals("s", api.createSession("", identity).session_id)
        api.createSession("a/b +中文", identity)
        api.getSession("s/?", identity)
        api.getSessionForExport("s/?", identity)
        assertEquals("/v1/exports/test", api.exportTicket("s/?", identity).path)
        assertEquals(listOf(
            Triple("/v1/sessions", "GET", null),
            Triple("/v1/sessions", "GET", identity),
            Triple("/v1/sessions", "POST", identity),
            Triple("/v1/sessions", "POST", identity),
            Triple("/v1/sessions?model=a%2Fb+%2B%E4%B8%AD%E6%96%87", "POST", identity),
            Triple("/v1/sessions/s%2F%3F", "GET", identity),
            Triple("/v1/sessions/s%2F%3F", "GET", identity),
            Triple("/v1/sessions/s%2F%3F/export-ticket", "POST", identity),
        ), calls)
        assertTrue(calls.drop(1).all { it.third === identity })
    }

    @Test fun messageOperationsUseExactlyTheOriginalFixedScopeAndWireShape() = runBlocking {
        val calls = mutableListOf<Request>()
        val api = SessionApi(json, call = { _, _, _ -> error("message operation renewed credentials") },
            messageRequest = { path, body, method, captured ->
                assertSame(scope, captured)
                calls += Request(path, method, body)
                when {
                    method == "GET" -> """{"session_id":"s","messages":[]}"""
                    path.endsWith("/reaction") -> """{"message_ref":"r","reaction":null}"""
                    path.endsWith("/suggestions") -> """{"suggestions":["answer"],"source":"model"}"""
                    else -> ""
                }
            })
        api.getMessageMetadata("s/?", scope)
        api.reactToMessage("s/?", "r +", "👍", scope)
        assertNull(api.reactToMessage("s/?", "r +", null, scope).reaction)
        assertEquals("model", api.followUpSuggestions("s/?", "r +", -7, scope).source)
        api.followUpSuggestions("s/?", "r +", 60, scope)
        api.deleteSession("s/?", scope)
        val base = "/v1/sessions/s%2F%3F"
        val reaction = "$base/messages/r+%2B/reaction"
        assertEquals(listOf(
            Request(base, "GET", null),
            Request(reaction, "PUT", """{"emoji":"👍"}"""),
            Request(reaction, "PUT", """{"emoji":null}"""),
            Request("/v1/chat/suggestions", "POST",
                """{"session_id":"s/?","message_ref":"r +","local_hour":0}"""),
            Request("/v1/chat/suggestions", "POST",
                """{"session_id":"s/?","message_ref":"r +","local_hour":23}"""),
            Request(base, "DELETE", null),
        ), calls)
        val count = calls.size
        assertTrue(runCatching { api.reactToMessage("s", "", null, scope) }.exceptionOrNull()
            is IllegalArgumentException)
        assertTrue(runCatching { api.reactToMessage("s", "r", "<x>", scope) }.exceptionOrNull()
            is IllegalArgumentException)
        assertTrue(runCatching { api.followUpSuggestions(" ", "r", 4, scope) }.exceptionOrNull()
            is IllegalArgumentException)
        assertEquals(count, calls.size)
    }

    @Test fun historyCarriesOnlyTheExistingAllowedFieldsAndNonEmptyTrace() = runBlocking {
        val scope = MessageScope(identity.owner, identity.server, this@SessionApiTest.scope.renewal, HistoryPermit(identity, "a/b", "f".repeat(64)))
        var payload: JsonObject? = null
        val api = SessionApi(json, call = { _, _, _ -> error("history used renewable transport") },
            messageRequest = { path, body, method, captured ->
                assertEquals("/v1/sessions/a%2Fb/messages", path)
                assertEquals("PUT", method)
                assertSame(scope, captured)
                payload = json.parseToJsonElement(body!!).jsonObject
                """{"status":"updated","count":3}"""
            })
        val trace = buildJsonObject { put("kind", JsonPrimitive("thinking")) }
        api.replaceMessages("a/b", listOf(
            StoredMessage("user", "first", message_id = "m1", model = "model",
                attachments = listOf(AttachmentDto(id = "attachment")),
                trace = listOf(trace), message_ref = "ref", reaction = "👍",
                reply_to = ReplyTarget(message_ref = "previous")),
            StoredMessage("assistant", "second", trace = emptyList()),
            StoredMessage("user", "third"),
        ), scope)
        assertEquals(JsonPrimitive("f".repeat(64)), payload!!["base_revision"])
        val entries = payload!!["messages"]!!.jsonArray.map { it.jsonObject }
        assertEquals(setOf("role", "content", "message_id", "model", "trace", "message_ref"),
            entries[0].keys)
        assertEquals(trace, entries[0]["trace"]!!.jsonArray.single())
        assertEquals(setOf("role", "content"), entries[1].keys)
        assertEquals(setOf("role", "content"), entries[2].keys)
    }

    @Test fun messageFailureAndCancellationPropagateWithoutRetryOrFallback() = runBlocking {
        val failure = ApiException(401, "expired")
        val cancellation = CancellationException("cancelled")
        var next: Throwable = failure
        var attempts = 0
        val api = SessionApi(json, call = { _, _, _ -> error("fixed scope used renewable fallback") },
            messageRequest = { _, _, _, captured ->
                assertSame(scope, captured)
                attempts += 1
                throw next
            })
        assertSame(failure, runCatching { api.deleteSession("s", scope) }.exceptionOrNull())
        assertEquals(1, attempts)
        next = cancellation
        assertSame(cancellation,
            runCatching { api.followUpSuggestions("s", "r", 9, scope) }.exceptionOrNull())
        assertEquals(2, attempts)
    }
}
