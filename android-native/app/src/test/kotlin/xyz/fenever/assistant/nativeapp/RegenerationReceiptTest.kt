package xyz.fenever.assistant.nativeapp

import java.util.concurrent.CopyOnWriteArrayList
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonPrimitive
import okhttp3.Headers
import okhttp3.OkHttpClient
import org.junit.Assert.*
import org.junit.Test

class RegenerationReceiptTest {
    private val sid = "28c6412f-7e5c-4ad1-9ebd-0fa42c3da076"
    private val ref = "8b03053d-5517-4634-8e61-c8a7b1979f7f"
    private val run = "6b306514-a960-43ec-89bb-784447422062"
    private val message = "9d146ad8-d870-4191-8514-0298be35e868"
    private val rev = "b".repeat(64)
    private val user = StoredMessage("user", "hello", message_ref = ref,
        source_provider_id = JsonPrimitive("fixture-provider"))
    private val path = "/v1/sessions/$sid"
    private val capability = "X-Fenver-Regeneration-Stream"
    private val version = "plain-text-v1"
    private val client = OkHttpClient()

    @Test fun capabilityAndRevisionOnlyFromSameAuthorizedGet() {
        for ((versions, revision) in listOf(emptyList<String>() to rev, listOf("other") to rev,
            listOf(version, version) to rev, listOf(version) to null, listOf(version) to "bad",
            listOf(version) to rev)) {
            val requests = CopyOnWriteArrayList<String>()
            LoopbackHttp { request ->
                requests += request.method + " " + request.path + " " + request.headers["Authorization"]
                val headers = Headers.Builder()
                versions.forEach { headers.add(capability, it) }
                revision?.let { headers.add("X-Fenver-History-Revision", it) }
                LoopbackHttp.Reply(200,
                    """{"session_id":"$sid","retrySession":"$sid","historyRevision":"$rev","messages":[{"role":"user","content":"hello","message_ref":"$ref","source_provider_id":"fixture-provider"}]}""",
                    headers.build())
            }.use { server ->
                val result = ScopedMetadataRead(client).read(path, server.origin, "fixture") { true }
                val detail = Json { ignoreUnknownKeys = true }.decodeFromString<SessionDetail>(result.text)
                assertNull(detail.retryRef())
                detail.historyRevision = result.revision
                detail.retrySession = result.headers.retrySession
                assertEquals(if (versions == listOf(version) && revision == rev) ref else null, detail.retryRef())
                assertEquals(listOf("GET $path Bearer fixture"), requests)
            }
        }
    }

    @Test fun onlyLatestUnansweredPlainTextAndMatchingSession() {
        fun offer(vararg rows: StoredMessage, session: String = sid) =
            SessionDetail(session_id = session, messages = rows.toList()).apply {
                historyRevision = rev
                retrySession = sid
            }.retryRef()
        assertEquals(ref, offer(user))
        assertNull(offer(user, session = run))
        assertNull(offer(user, user))
        assertNull(offer(user, StoredMessage("assistant", "answer")))
        assertNull(offer(user, user.copy(message_ref = null)))
        assertNull(offer(user.copy(reply_to = ReplyTarget())))
        assertNull(offer(user.copy(attachments = listOf(AttachmentDto()))))
        assertNull(offer(user.copy(attachments = emptyList())))
        assertNull(offer(user.copy(upload_ids = JsonPrimitive("foreign"))))
        assertNull(offer(user.copy(source_provider_id = null)))
        assertNull(offer(user.copy(source_provider_id = JsonPrimitive(17))))
        assertNull(offer(user.copy(source_provider_id = JsonPrimitive(" "))))
        assertNull(offer(user.copy(content = "[附件]")))
        assertNull(offer(user.copy(content = " ")))
        assertEquals(message, offer(user, user.copy(message_ref = message)))
    }

    @Test fun offerExpiresOnReadOrUseAndCannotMove() {
        val gate = HistoryRevision<StoredMessage>()
        val identity = RenewalIdentity("owner", "fixture", 1)
        val rows = listOf(user)
        fun publish() = checkNotNull(gate.reconcile(gate.beginRead(), identity, sid, 3, rows, rev, ref))
        val old = publish()
        val fresh = publish()
        assertNull(gate.consumeRetry(old, identity, sid, 3, rows, ref))
        assertNull(gate.consumeRetry(fresh, identity.copy(owner = "other"), sid, 3, rows, ref))
        assertNull(gate.consumeRetry(fresh, identity, run, 3, rows, ref))
        assertNull(gate.consumeRetry(fresh, identity, sid, 4, rows, ref))
        assertNull(gate.consumeRetry(fresh, identity, sid, 3, rows, message))
        assertNull(gate.consumeRetry(fresh, identity, sid, 3, emptyList(), ref))
        assertNotNull(gate.consumeRetry(fresh, identity, sid, 3, rows, ref))
        assertNull(gate.consumeRetry(fresh, identity, sid, 3, rows, ref))
        assertNull(gate.consume(identity, sid, 3, rows))
        val active = publish()
        gate.beginRead()
        assertNull(gate.consumeRetry(active, identity, sid, 3, rows, ref))
    }

    private val start = """id: $run:1
data: {"type":"start","run_id":"$run","seq":1,"user_message_ref":"$ref","message_id":"$message"}

"""
    private fun done(status: String) = """id: $run:2
data: {"type":"done","run_id":"$run","seq":2,"message_id":"$message","status":"$status"}

"""
    private val sse = Headers.Builder().add("Content-Type", "text/event-stream").build()

    @Test fun realStreamAndExplicitCancelUseOneOperation() {
        for (status in listOf("completed", "cancelled")) {
            val seen = CopyOnWriteArrayList<LoopbackHttp.Request>()
            LoopbackHttp {
                seen += it
                if (it.path.endsWith("/cancel"))
                    LoopbackHttp.Reply(200, """{"status":"cancelled","run_id":"$run"}""")
                else LoopbackHttp.Reply(200, start + done(status), sse)
            }.use { server ->
                val intent = RegenerationIntent(sid, ref, rev)
                val call = RegenerationCall(RegenerationTransport(client), intent, server.origin, "owner", "fixture") { true }
                assertEquals(status, runBlocking { call.readTerminal { if (status == "cancelled") call.cancel() } })
                assertEquals(if (status == "completed") listOf(intent.path)
                    else listOf(intent.path, intent.path + "/cancel"), seen.map { it.path })
                assertTrue(seen.all { it.body == intent.body && it.method == "POST" })
            }
        }
    }

    @Test fun scopeChangeAndLostTerminalNeverReplay() {
        for (code in listOf(200, 404, 409, 410)) {
            val seen = CopyOnWriteArrayList<String>()
            LoopbackHttp {
                seen += it.method + " " + it.path
                LoopbackHttp.Reply(code, start, sse)
            }.use { server ->
                var selected = true
                val intent = RegenerationIntent(sid, ref, rev)
                val call = RegenerationCall(RegenerationTransport(client), intent, server.origin, "owner", "fixture") { selected }
                val failure = runCatching { runBlocking { call.readTerminal {} } }.exceptionOrNull()
                if (code == 200) assertTrue(failure is StreamNeedHistoryException)
                else assertEquals(code, (failure as ApiException).status)
                selected = false
                assertTrue(runCatching { call.cancel() }.isFailure)
                val stale = RegenerationCall(RegenerationTransport(client), RegenerationIntent(sid, ref, rev),
                    server.origin, "owner", "fixture") { selected }
                assertTrue(runCatching { stale.open() }.isFailure)
                assertEquals(listOf("POST " + intent.path), seen)
            }
        }
    }
}
