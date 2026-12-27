package xyz.fenever.assistant.nativeapp

import org.junit.Assert.*
import org.junit.Test

class UserEditIntentTest {
    private val sid = "28c6412f-7e5c-4ad1-9ebd-0fa42c3da076"
    private val user = "8b03053d-5517-4634-8e61-c8a7b1979f7f"
    private val answer = "b21d7ae4-2150-43e2-8789-f8ece9058b12"
    private val operation = "9d146ad8-d870-4191-8514-0298be35e868"
    private val run = "6b306514-a960-43ec-89bb-784447422062"
    private val answerId = "deadbeef-1234-4abc-8aaa-0123456789ab"
    private val revision = "a".repeat(64)

    @Test fun dedicatedVersionAndExactImmutableEscapedFiveFieldBody() {
        val edit = "新\"问题\\🙂\n第二行"
        val i = AnswerReplacementIntent(sid, user, answer, revision, operation, edit)
        val first = i.start()
        assertEquals("/v1/sessions/$sid/regeneration/plain-text-edit-sse-v1/stream", first.path)
        assertEquals("{\"operation_id\":\"$operation\",\"user_message_ref\":\"$user\",\"assistant_message_ref\":\"$answer\",\"base_revision\":\"$revision\",\"content\":\"新\\\"问题\\\\🙂\\u000a第二行\"}", first.body)
        assertTrue(i.accept(first, AnswerReplacementIntent.Frame("start", run, 1, "$run:1", user, answerId)))
        i.release(first)
        val replay = i.resume()
        assertEquals(first.body, replay.body)
        assertEquals(first.path, replay.path)
        assertEquals("$run:1", replay.lastEventId)
        val cancel = i.cancel()
        assertEquals(first.body, cancel.body)
        assertEquals(first.path + "/cancel", cancel.path)
        assertTrue(runCatching { i.start() }.isFailure)
        assertTrue(runCatching { i.cancel() }.isFailure)
    }

    @Test fun onlyExactVersionAndRevisionCanAuthorizeEdit() {
        fun receipt(version: String, expected: String = USER_EDIT_VERSION, ref: String = revision) =
            AnswerReplacementEligibility.checked(sid, revision, version, true, ref, user, answer, expected)
        assertEquals(USER_EDIT_VERSION, receipt(USER_EDIT_VERSION)?.version)
        assertNull(receipt(ANSWER_REPLACEMENT_VERSION))
        assertNull(receipt(USER_EDIT_VERSION, ANSWER_REPLACEMENT_VERSION))
        assertNull(receipt(USER_EDIT_VERSION, ref = "b".repeat(64)))
        assertNull(receipt("unknown", "unknown"))
    }

    @Test fun invalidUnicodeOversizedAndNonPlainEditsCannotReachWire() {
        val invalid = listOf("", "  ", " x", "x ", "x[附件]y", "\uD800", "\uDC00", "🙂".repeat(32001))
        invalid.forEach {
            assertFalse(isSafeEditedText(it))
            assertTrue(runCatching { AnswerReplacementIntent(sid, user, answer, revision, operation, it) }.isFailure)
        }
        assertTrue(isSafeEditedText("🙂".repeat(32000)))
        assertTrue(isSafeEditedText("hello\nworld"))
    }
}
