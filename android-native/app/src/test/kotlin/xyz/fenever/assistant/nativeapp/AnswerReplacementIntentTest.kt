package xyz.fenever.assistant.nativeapp

import org.junit.Assert.*
import org.junit.Test

class AnswerReplacementIntentTest {
    private val sid = "28c6412f-7e5c-4ad1-9ebd-0fa42c3da076"
    private val user = "8b03053d-5517-4634-8e61-c8a7b1979f7f"
    private val assistant = "b21d7ae4-2150-43e2-8789-f8ece9058b12"
    private val op = "9d146ad8-d870-4191-8514-0298be35e868"
    private val run = "6b306514-a960-43ec-89bb-784447422062"
    private val other = "821e7e75-50a0-4826-bc0c-01bb7688438f"
    private val mid = "deadbeef-1234-4abc-8aaa-0123456789ab"
    private val revision = "a".repeat(64)
    private fun intent() = AnswerReplacementIntent(sid, user, assistant, revision, op)
    private fun fail(block: () -> Any?) = assertTrue(runCatching(block).isFailure)
    private fun start(i: AnswerReplacementIntent, w: RegenerationIntent.Request) =
        i.accept(w, AnswerReplacementIntent.Frame("start", run, 1, "$run:1", user, mid))
    private fun chunk(text: String?, seq: Long = 2L, rid: String = run) =
        AnswerReplacementIntent.Frame("content", rid, seq, "$rid:$seq", text = text)
    private fun done(text: String, status: String = "completed", seq: Long = 3L,
                     message: String = mid, resumable: Boolean = false) =
        AnswerReplacementIntent.Frame("done", run, seq, "$run:$seq", messageId = message,
            status = status, fullText = text, resumable = resumable)

    @Test fun exactFourFieldWireAndNoV1Fallback() {
        val i = intent()
        val w = i.start()
        assertEquals("/v1/sessions/$sid/regeneration/plain-text-sse-v2/stream", w.path)
        assertEquals("""{"operation_id":"$op","user_message_ref":"$user","assistant_message_ref":"$assistant","base_revision":"$revision"}""", w.body)
        assertNull(w.lastEventId)
        fail { i.cancel() } // not before trusted start
        assertTrue(start(i, w))
        val cancel = i.cancel()
        assertEquals(w.path + "/cancel", cancel.path)
        assertEquals(w.body, cancel.body)
        assertNull(cancel.lastEventId)
        fail { i.cancel() }
        assertTrue(i.acceptCancelAck("warning", run))
        assertNull(i.outcome()) // ACK does not grant a transcript result
        assertTrue(i.accept(w, chunk("new")))
        assertTrue(i.accept(w, done("new")))
        val result = i.outcome() as AnswerReplacementIntent.Terminal.Completed
        assertEquals(mid, result.messageId)
        assertEquals("new", result.text)
        i.release(w)
        fail { i.start() }; fail { i.resume() }; fail { i.cancel() }
    }

    @Test fun missingInitialResponseAndHttpStatusesNeverAuthorizeReplay() {
        val i = intent()
        i.release(i.start())
        fail { i.start() }; fail { i.resume() }; fail { i.cancel() }
        for (status in listOf(201, 302, 404, 409, 410, 503)) {
            val j = intent()
            val req = j.start()
            assertFalse(j.acceptHttpStatus(status))
            assertSame(AnswerReplacementIntent.Terminal.Unknown, j.outcome())
            j.release(req)
            fail { j.start() }; fail { j.resume() }
        }
    }

    @Test fun strictIdsRevisionAndTrustedEligibility() {
        fail { AnswerReplacementIntent(sid, user, user, revision, op) }
        fail { AnswerReplacementIntent(sid, user, "old", revision, op) }
        fail { AnswerReplacementIntent(sid, user, assistant, revision.uppercase(), op) }
        fail { AnswerReplacementIntent(sid, user, assistant, revision, op.uppercase()) }
        fun proof(version: String? = ANSWER_REPLACEMENT_VERSION, eligible: Boolean? = true,
                  rev: String = revision, u: String? = user, a: String? = assistant) =
            AnswerReplacementEligibility.checked(sid, revision, version, eligible, rev, u, a)
        val yes = checkNotNull(proof())
        assertTrue(yes.eligible)
        assertEquals(user, yes.userRef); assertEquals(assistant, yes.assistantRef)
        assertFalse(checkNotNull(proof(eligible = false, u = null, a = null)).eligible)
        assertNull(proof(version = "plain-text-v1"))
        assertNull(proof(eligible = null)); assertNull(proof(eligible = false))
        assertNull(proof(rev = "b".repeat(64))); assertNull(proof(u = null))
        assertNull(proof(a = user)); assertNull(proof(a = "legacy"))
    }

    @Test fun explicitResumePreservesOperationCursorAndCoalescedText() {
        val i = intent()
        val w = i.start()
        assertTrue(start(i, w))
        assertTrue(i.accept(w, chunk("ab", 5)))
        assertFalse(i.accept(w, chunk("ab", 5)))
        fail { i.resume() }
        i.release(w)
        val resumed = i.resume()
        assertEquals(w.body, resumed.body)
        assertEquals(w.path, resumed.path)
        assertEquals("$run:5", resumed.lastEventId)
        assertTrue(i.accept(resumed, chunk("c", 6)))
        assertTrue(i.accept(resumed, done("abc", seq = 7)))
        assertEquals("abc", (i.outcome() as AnswerReplacementIntent.Terminal.Completed).text)
    }

    @Test fun malformedAndUntrustedFramesAreTerminalUnknown() {
        for (bad in listOf(
            chunk(null),
            chunk("foreign", rid = other),
            AnswerReplacementIntent.Frame("thinking", run, 2, "$run:2", text = "thinking"),
            AnswerReplacementIntent.Frame("cannot_resume", run, null, null),
            AnswerReplacementIntent.Frame("content", run, 2, "$run:9", text = "wrong cursor"),
            AnswerReplacementIntent.Frame("content", run, 2, "$run:2", userRef = other, text = "wrong user"),
            AnswerReplacementIntent.Frame("content", run, 2, "$run:2", messageId = other, text = "wrong answer"),
            AnswerReplacementIntent.Frame("content", run, 2, "$run:2", text = "x".repeat(64_001)),
            AnswerReplacementIntent.Frame("content", run, 2, "$run:2", text = "x", status = "completed"),
            AnswerReplacementIntent.Frame("error", run, 2, "$run:2", retryable = true)
        )) {
            val i = intent(); val req = i.start(); assertTrue(start(i, req))
            fail { i.accept(req, bad) }
            assertSame(AnswerReplacementIntent.Terminal.Unknown, i.outcome())
            i.release(req); fail { i.resume() }; fail { i.start() }
        }
    }

    @Test fun completedMustMatchWholeTextFreshIdentityAndTerminalStatus() {
        for (bad in listOf(done("forged"), done("new", message = assistant),
                           done("new", status = "unknown"), done("new", resumable = true),
                           done("new", status = "cancelled"))) {
            val i = intent(); val req = i.start(); assertTrue(start(i, req))
            assertTrue(i.accept(req, chunk("new")))
            fail { i.accept(req, bad) }
            assertSame(AnswerReplacementIntent.Terminal.Unknown, i.outcome())
        }
    }

    @Test fun cancellationDiscardsPartialAndWaitsForBoundTerminal() {
        val i = intent(); val req = i.start(); assertTrue(start(i, req))
        assertTrue(i.accept(req, chunk("partial")))
        i.cancel()
        assertTrue(i.acceptCancelAck("cancelled", run))
        assertNull(i.outcome())
        val marker = AnswerReplacementIntent.Frame("cancelled", run, 3, "$run:3",
            messageId = mid, fullText = "partial")
        assertTrue(i.accept(req, marker))
        assertNull(i.outcome())
        assertTrue(i.accept(req, done("partial", status = "cancelled", seq = 4)))
        assertSame(AnswerReplacementIntent.Terminal.Cancelled, i.outcome())
    }

    @Test fun wrongCancelAckAndUnconfirmedErrorPreserveUnknown() {
        val i = intent(); val req = i.start(); start(i, req); i.cancel()
        assertFalse(i.acceptCancelAck("cancelled", other))
        assertSame(AnswerReplacementIntent.Terminal.Unknown, i.outcome())
        val j = intent(); val w = j.start(); start(j, w)
        assertTrue(j.accept(w, AnswerReplacementIntent.Frame("error", run, 2, "$run:2",
            status = "unknown", retryable = false, resumable = false)))
        assertSame(AnswerReplacementIntent.Terminal.Unknown, j.outcome())
        j.release(w); fail { j.resume() }
    }
    @Test fun currentChatRequiresExactDifferentPolicyAndPreservesWireOnCancel() {
        for (edit in listOf(false, true)) {
            val version = if (edit) CURRENT_CHAT_EDIT_VERSION else CURRENT_CHAT_VERSION
            val question = if (edit) "fresh question" else null
            assertNull(AnswerReplacementEligibility.checked(sid, revision, version, true, revision,
                user, assistant, version))
            assertNull(AnswerReplacementEligibility.checked(sid, revision, version, true, revision,
                user, assistant, version, "exact"))
            assertNull(AnswerReplacementEligibility.checked(sid, revision, ANSWER_REPLACEMENT_VERSION,
                true, revision, user, assistant, ANSWER_REPLACEMENT_VERSION, CURRENT_CHAT_POLICY))
            assertNotNull(AnswerReplacementEligibility.checked(sid, revision, version, true, revision,
                user, assistant, version, CURRENT_CHAT_POLICY))
            val fresh = AnswerReplacementIntent(sid, user, assistant, revision, op,
                editedContent = question, contextPolicy = CURRENT_CHAT_POLICY)
            val wire = fresh.start()
            assertEquals("/v1/sessions/$sid/regeneration/$version/stream", wire.path)
            assertTrue(wire.body.contains("\"context_policy\":\"$CURRENT_CHAT_POLICY\""))
            assertEquals(edit, wire.body.contains("\"content\":"))
            assertTrue(start(fresh, wire))
            val cancel = fresh.cancel()
            assertEquals(wire.body, cancel.body)
            assertEquals(wire.path + "/cancel", cancel.path)
            fail { AnswerReplacementIntent(sid, user, assistant, revision, op, contextPolicy = "exact") }
        }
    }
}
