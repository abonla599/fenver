package xyz.fenever.assistant.nativeapp

import java.util.concurrent.CopyOnWriteArrayList
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import okhttp3.Headers
import okhttp3.OkHttpClient
import org.junit.Assert.*
import org.junit.Test

/** Actual OkHttp loopback integration for CI when Android SDK is available. */
class AnswerReplacementWireTest {
    private val sid = "28c6412f-7e5c-4ad1-9ebd-0fa42c3da076"
    private val user = "8b03053d-5517-4634-8e61-c8a7b1979f7f"
    private val assistant = "b21d7ae4-2150-43e2-8789-f8ece9058b12"
    private val op = "9d146ad8-d870-4191-8514-0298be35e868"
    private val run = "6b306514-a960-43ec-89bb-784447422062"
    private val mid = "deadbeef-1234-4abc-8aaa-0123456789ab"
    private val rev = "a".repeat(64)
    private val version = ANSWER_REPLACEMENT_VERSION
    private val route = "/v1/sessions/$sid/regeneration/$version"
    private val client = OkHttpClient()
    private fun intent() = AnswerReplacementIntent(sid, user, assistant, rev, op)
    private val trueBody = """{"version":"$version","eligible":true,"base_revision":"$rev","user_message_ref":"$user","assistant_message_ref":"$assistant"}"""
    private val falseBody = """{"version":"$version","eligible":false,"base_revision":"$rev"}"""
    private val eligibilityHeaders = Headers.Builder().add("Content-Type", "application/json")
        .add("Cache-Control", "no-store").build()
    private val sse = Headers.Builder().add("Content-Type", "text/event-stream")
        .add("Cache-Control", "no-store").build()
    private val start = """id: $run:1
data: {"type":"start","run_id":"$run","seq":1,"user_message_ref":"$user","message_id":"$mid","model":"fixture"}

"""
    private val content = """id: $run:2
data: {"type":"content","run_id":"$run","seq":2,"text":"new"}

"""
    private val done = """id: $run:3
data: {"type":"done","run_id":"$run","seq":3,"message_id":"$mid","full_text":"new","model":"fixture","status":"completed","resumable":false}

"""

    @Test fun trueFalseMalformedEligibilityNeverPosts() {
        for ((raw, expected) in listOf(trueBody to true, falseBody to false,
            trueBody.replace("\"eligible\":true", "\"eligible\":\"true\"") to null,
            trueBody.replace("\"eligible\":true", "\"eligible\":true,\"eligible\":true") to null,
            trueBody.replace(assistant, user) to null,
            trueBody.replace(rev, "b".repeat(64)) to null,
            trueBody.replace("\"eligible\":true", "\"eligible\":true,\"provider\":\"foreign\"") to null,
            trueBody.replace("\"eligible\":true", "\"eligible\":false") to null)) {
            val seen = CopyOnWriteArrayList<LoopbackHttp.Request>()
            LoopbackHttp {
                seen += it
                LoopbackHttp.Reply(200, raw, eligibilityHeaders)
            }.use { server ->
                val result = AnswerReplacementEligibilityTransport(client).read(sid, rev, server.origin,
                    "owner", "fixture") { true }
                assertEquals(expected, result?.eligible)
                assertEquals(1, seen.size)
                val req = seen.single()
                assertEquals("GET", req.method)
                assertEquals("$route/eligibility?base_revision=$rev", req.path)
                assertEquals("", req.body)
                assertEquals("owner", req.headers["X-Fenver-Expected-Owner"])
                assertEquals("Bearer fixture", req.headers["Authorization"])
            }
        }
    }

    @Test fun capabilityHeadersFromAuthorizedCanonicalGetOnlyAndNeverJson() {
        val hdr = Headers.Builder().add("X-Fenver-History-Revision", rev)
            .add("X-Fenver-Answer-Replacement-Stream", version)
            .add("X-Fenver-Regeneration-Stream", "plain-text-v1")
        for (duplicate in listOf(false, true)) {
            val headers = hdr.build().newBuilder().apply {
                if (duplicate) add("X-Fenver-Answer-Replacement-Stream", version)
            }.build()
            LoopbackHttp { LoopbackHttp.Reply(200, """{"session_id":"$sid","messages":[],"replacementSession":"$sid"}""", headers) }.use { server ->
                val read = ScopedMetadataRead(client).read("/v1/sessions/$sid", server.origin, "fixture") { true }
                val detail = Json { ignoreUnknownKeys = true }.decodeFromString<SessionDetail>(read.text)
                assertNull(detail.replacementSession)
                assertEquals(if (duplicate) null else sid, read.headers.replacementSession)
                assertEquals(sid, read.headers.retrySession)
            }
        }
    }

    @Test fun completedUsesExactBodyAndNoFallbackOrImplicitRetry() {
        val seen = CopyOnWriteArrayList<LoopbackHttp.Request>()
        LoopbackHttp {
            seen += it
            if (it.path.endsWith("/cancel"))
                LoopbackHttp.Reply(200, """{"status":"warning","run_id":"$run"}""", eligibilityHeaders)
            else LoopbackHttp.Reply(200, start + content + done, sse)
        }.use { server ->
            val intent = intent()
            val call = AnswerReplacementCall(RegenerationTransport(client), intent, server.origin, "owner", "fixture") { true }
            val terminal = runBlocking { call.readTerminal { call.cancel() } } as AnswerReplacementIntent.Terminal.Completed
            assertEquals(mid, terminal.messageId)
            assertEquals("new", terminal.text)
            assertEquals(listOf("$route/stream", "$route/stream/cancel"), seen.map { it.path })
            assertTrue(seen.all { it.method == "POST" && it.body == intent.body &&
                it.headers["Authorization"] == "Bearer fixture" && it.headers["X-Fenver-Expected-Owner"] == "owner" })
            assertTrue(runCatching { call.open() }.isFailure)
        }
    }

    @Test fun badContentAndLostOrExpiredResponseNeverRunOrdinarySend() {
        for (case in listOf("malformed", "lost", "expired")) {
            val seen = CopyOnWriteArrayList<String>()
            LoopbackHttp {
                seen += it.path
                when (case) {
                    "expired" -> LoopbackHttp.Reply(410, "{}")
                    "lost" -> null
                    else -> LoopbackHttp.Reply(200, start + content.replace("\"text\":\"new\"", "\"text\":17") + done, sse)
                }
            }.use { server ->
                val call = AnswerReplacementCall(RegenerationTransport(client), intent(), server.origin,
                    "owner", "fixture") { true }
                assertTrue(runCatching { runBlocking { call.readTerminal {} } }.isFailure)
                assertTrue(runCatching { call.open() }.isFailure)
                assertTrue(runCatching { call.resume() }.isFailure)
                assertEquals(listOf("$route/stream"), seen)
            }
        }
    }
    @Test fun editEligibilityAndStreamAreIndependentAndNoFallback() {
        val editRoute = "/v1/sessions/$sid/regeneration/$USER_EDIT_VERSION"
        val seen = CopyOnWriteArrayList<LoopbackHttp.Request>()
        LoopbackHttp { request ->
            seen += request
            when {
                request.method == "GET" -> LoopbackHttp.Reply(200, trueBody.replace(version, USER_EDIT_VERSION), eligibilityHeaders)
                request.path.endsWith("/cancel") -> LoopbackHttp.Reply(200, """{"status":"warning","run_id":"$run"}""", eligibilityHeaders)
                else -> LoopbackHttp.Reply(200, start + content + done, sse)
            }
        }.use { server ->
            val proof = AnswerReplacementEligibilityTransport(client).read(sid, rev, server.origin,
                "owner", "fixture", edit = true) { true }
            assertEquals(USER_EDIT_VERSION, proof?.version)
            val edit = AnswerReplacementIntent(sid, user, assistant, rev, op, editedContent = "new question")
            val call = AnswerReplacementCall(RegenerationTransport(client), edit, server.origin, "owner", "fixture") { true }
            assertTrue(runBlocking { call.readTerminal { call.cancel() } } is AnswerReplacementIntent.Terminal.Completed)
            assertEquals(listOf("$editRoute/eligibility?base_revision=$rev", "$editRoute/stream",
                "$editRoute/stream/cancel"), seen.map { it.path })
            assertTrue(seen.drop(1).all { it.method == "POST" && it.body == edit.body &&
                it.headers["X-Fenver-Expected-Owner"] == "owner" })
            assertTrue(runCatching { call.open() }.isFailure)
        }
    }
    @Test fun freshEligibilityAndCancellationNeverMixExactPolicy() {
        val currentRoute = "/v1/sessions/$sid/regeneration/$CURRENT_CHAT_EDIT_VERSION"
        val seen = CopyOnWriteArrayList<LoopbackHttp.Request>()
        val response = trueBody.replace(version, CURRENT_CHAT_EDIT_VERSION).dropLast(1) +
            ",\"context_policy\":\"$CURRENT_CHAT_POLICY\"}"
        LoopbackHttp { request ->
            seen += request
            when {
                request.method == "GET" -> LoopbackHttp.Reply(200, response, eligibilityHeaders)
                request.path.endsWith("/cancel") -> LoopbackHttp.Reply(200, """{"status":"warning","run_id":"$run"}""", eligibilityHeaders)
                else -> LoopbackHttp.Reply(200, start + content + done, sse)
            }
        }.use { server ->
            val proof = AnswerReplacementEligibilityTransport(client).read(sid, rev, server.origin,
                "owner", "fixture", edit = true, fresh = true) { true }
            assertEquals(CURRENT_CHAT_EDIT_VERSION, proof?.version)
            val intent = AnswerReplacementIntent(sid, user, assistant, rev, op,
                editedContent = "new question", contextPolicy = CURRENT_CHAT_POLICY)
            val call = AnswerReplacementCall(RegenerationTransport(client), intent, server.origin, "owner", "fixture") { true }
            assertTrue(runBlocking { call.readTerminal { call.cancel() } } is AnswerReplacementIntent.Terminal.Completed)
            assertEquals(listOf("$currentRoute/eligibility?base_revision=$rev", "$currentRoute/stream",
                "$currentRoute/stream/cancel"), seen.map { it.path })
            assertTrue(seen.drop(1).all { it.method == "POST" && it.body == intent.body &&
                it.headers["X-Fenver-Expected-Owner"] == "owner" })
        }
    }
    @Test fun currentChatHeaderCannotBeSynthesizedFromJsonOrRepeatedHeader() {
        for (values in listOf(emptyList(), listOf("wrong"), listOf(CURRENT_CHAT_VERSION, CURRENT_CHAT_VERSION),
            listOf(CURRENT_CHAT_VERSION))) {
            val headers = Headers.Builder().add("X-Fenver-History-Revision", rev).apply {
                values.forEach { add("X-Fenver-Current-Chat-Text-Stream", it) }
            }.build()
            LoopbackHttp { LoopbackHttp.Reply(200, """{"session_id":"$sid","messages":[],"currentChatSession":"$sid"}""",
                headers) }.use { server ->
                val detailRead = ScopedMetadataRead(client).read("/v1/sessions/$sid", server.origin, "fixture") { true }
                val decoded = Json { ignoreUnknownKeys = true }.decodeFromString<SessionDetail>(detailRead.text)
                assertNull(decoded.currentChatSession)
                assertEquals(if (values == listOf(CURRENT_CHAT_VERSION)) sid else null, detailRead.headers.currentChatSession)
            }
        }
    }
}
