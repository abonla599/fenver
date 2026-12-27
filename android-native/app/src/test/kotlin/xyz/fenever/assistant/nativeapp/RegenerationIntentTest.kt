package xyz.fenever.assistant.nativeapp

import org.junit.Assert.*
import org.junit.Test

class RegenerationIntentTest {
    private val session = "28c6412f-7e5c-4ad1-9ebd-0fa42c3da076"
    private val ref = "8b03053d-5517-4634-8e61-c8a7b1979f7f"
    private val operation = "9d146ad8-d870-4191-8514-0298be35e868"
    private val run = "6b306514-a960-43ec-89bb-784447422062"
    private val other = "821e7e75-50a0-4826-bc0c-01bb7688438f"
    private val message = "deadbeef-1234-4abc-8aaa-0123456789ab"
    private val revision = "a".repeat(64)
    private fun intent() = RegenerationIntent(session, ref, revision, operation)
    private fun fail(block: () -> Any?) = assertTrue(runCatching(block).isFailure)
    private fun start(i: RegenerationIntent, w: RegenerationIntent.Request) =
        i.accept(w, "$run:1", "start", run, 1, ref, message)

    @Test fun exactImmutableBodyAndVersionedPaths() {
        val i = intent()
        val initial = i.start()
        assertEquals("/v1/sessions/$session/regeneration/plain-text-v1/stream", initial.path)
        assertEquals("""{"operation_id":"$operation","user_message_ref":"$ref","base_revision":"$revision"}""", initial.body)
        assertNull(initial.lastEventId)
        assertTrue(start(i, initial))
        val cancel = i.cancel()
        assertEquals(initial.path + "/cancel", cancel.path)
        assertEquals(initial.body, cancel.body)
        assertNull(cancel.lastEventId)
        assertTrue(i.acceptCancelAck("cancelled", run))
        fail { i.cancel() }
        i.release(initial)
        val resume = i.resume()
        assertEquals(initial.path, resume.path)
        assertEquals(initial.body, resume.body)
        assertEquals("$run:1", resume.lastEventId)
    }

    @Test fun lostInitialResponseHasNoSecondStartNorCursorlessResume() {
        val i = intent()
        val req = i.start()
        i.release(req)
        fail { i.start() }
        fail { i.resume() }
    }

    @Test fun nonHttpSuccessSealsEvenWhenCursorKnown() {
        for (status in listOf(404, 409, 410)) {
            val i = intent()
            val req = i.start()
            assertTrue(start(i, req))
            // RegenerationCall seals every non-2xx response before returning the
            // status, including failures while explicitly resuming.
            i.release(req)
            val resume = i.resume()
            assertFalse(i.acceptHttpStatus(status))
            i.release(resume)
            fail { i.start() }
            fail { i.resume() }
            fail { i.cancel() }
        }
    }

    @Test fun rejectsInvalidUuidAndRevisionBeforeAnyWireIntent() {
        fail { RegenerationIntent("../chat/stream", ref, revision, operation) }
        fail { RegenerationIntent(session, "bad", revision, operation) }
        fail { RegenerationIntent(session, ref, "A".repeat(64), operation) }
        fail { RegenerationIntent(session, ref, revision, operation.uppercase()) }
        fail { RegenerationIntent(session, ref, revision, "00000000-0000-0000-0000-000000000000") }
    }

    @Test fun firstFrameMustProveExistingUserAndRunSequence() {
        for (bad in listOf("wrong-user", "wrong-run", "wrong-sequence", "non-start")) {
            val i = intent()
            val req = i.start()
            fail {
                when (bad) {
                    "wrong-user" -> i.accept(req, "$run:1", "start", run, 1, other, message)
                    "wrong-run" -> i.accept(req, "$other:1", "start", run, 1, ref, message)
                    "wrong-sequence" -> i.accept(req, "$run:2", "start", run, 2, ref, message)
                    else -> i.accept(req, "$run:1", "content", run, 1, null)
                }
            }
            i.release(req)
            fail { i.resume() }
            fail { i.start() }
        }
    }

    @Test fun monotonicExplicitResumeRejectsOverlappingRequestsAndDuplicates() {
        val i = intent()
        val first = i.start()
        assertTrue(start(i, first))
        assertTrue(i.accept(first, "$run:5", "content", run, 5, null)) // coalesced content
        assertFalse(i.accept(first, "$run:5", "content", run, 5, null))
        fail { i.resume() }
        i.release(first)
        val second = i.resume()
        assertEquals("$run:5", second.lastEventId)
        assertFalse(i.accept(second, "$run:4", "content", run, 4, null))
        assertTrue(i.accept(second, "$run:6", "content", run, 6, null))
        i.release(second)
        assertEquals("$run:6", i.resume().lastEventId)
    }

    @Test fun staleReaderOrCrossRunCannotPoisonNextCursor() {
        val i = intent()
        val first = i.start()
        assertTrue(start(i, first))
        i.release(first)
        val second = i.resume()
        fail { i.accept(first, "$run:2", "content", run, 2, null) }
        i.release(second)
        fail { i.resume() }

        val j = intent()
        val req = j.start()
        assertTrue(start(j, req))
        fail { j.accept(req, "$other:2", "content", other, 2, null) }
        j.release(req)
        fail { j.resume() }
    }

    @Test fun terminalAndCannotResumeForbidFurtherPosts() {
        for (type in listOf("done", "error", "cannot_resume")) {
            val i = intent()
            val first = i.start()
            assertTrue(start(i, first))
            if (type == "cannot_resume") fail { i.accept(first, null, type, run, null, null) }
            else assertTrue(i.accept(first, "$run:2", type, run, 2, null, message, "completed"))
            i.release(first)
            fail { i.resume() }
            fail { i.cancel() }
            fail { i.start() }
        }
    }

    @Test fun cancelAckCannotChangeBoundRunOrInventTerminalAnswer() {
        val i = intent()
        val first = i.start()
        assertTrue(start(i, first))
        i.cancel()
        assertFalse(i.acceptCancelAck("cancelled", other))
        assertFalse(i.acceptCancelAck("completed", run))
        assertTrue(i.acceptCancelAck("warning", run))
        assertTrue(i.accept(first, "$run:2", "cancelled", run, 2, null, message))
        assertTrue(i.accept(first, "$run:3", "done", run, 3, null, message, "cancelled"))
        i.release(first)
        fail { i.resume() }
    }

    @Test fun assistantReceiptMustStayBoundAndDoneCannotInventUnknownCompletion() {
        for (bad in listOf("foreign-message", "unknown-status", "missing-message")) {
            val i = intent()
            val first = i.start()
            assertTrue(start(i, first))
            fail {
                when (bad) {
                    "foreign-message" -> i.accept(first, "$run:2", "done", run, 2, null, other, "completed")
                    "unknown-status" -> i.accept(first, "$run:2", "done", run, 2, null, message, "unknown")
                    else -> i.accept(first, "$run:2", "done", run, 2, null, null, "completed")
                }
            }
            i.release(first)
            fail { i.resume() }
        }
    }

    @Test fun earlyCancelAckMustAgreeWithSubsequentStart() {
        val i = intent()
        val first = i.start()
        i.cancel()
        assertTrue(i.acceptCancelAck("cancelled", other))
        fail { start(i, first) }
        i.release(first)
        fail { i.resume() }
    }
}
