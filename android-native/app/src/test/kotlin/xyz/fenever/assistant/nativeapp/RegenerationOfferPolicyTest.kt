package xyz.fenever.assistant.nativeapp

import org.junit.Assert.*
import org.junit.Test
import java.util.UUID

class RegenerationOfferPolicyTest {
    private val sid = "28c6412f-7e5c-4ad1-9ebd-0fa42c3da076"
    private val ref = "8b03053d-5517-4634-8e61-c8a7b1979f7f"
    private val eventRef = "e7171ddb-1ed7-5c02-8ad1-86f8e0da842c"
    private val rev = "a".repeat(64)
    private val user = RegenerationOfferRow("user", "hello", ref, sourceProviderId = "provider")
    private val answer = RegenerationOfferRow("assistant", "answer", UUID.randomUUID().toString())
    private val task = RegenerationOfferRow("assistant", "result", eventRef,
        messageId = eventRef, taskResultId = "task-fixture")
    private fun offer(vararg rows: RegenerationOfferRow,
                      session: String = sid, capability: String? = sid,
                      revision: String? = rev) =
        RegenerationOfferPolicy.retryRef(session, capability, revision, rows.toList())

    @Test fun capabilityRevisionAndExactSessionAreAllRequired() {
        assertEquals(ref, offer(user))
        assertNull(offer(user, capability = null))
        assertNull(offer(user, capability = ref))
        assertNull(offer(user, session = ref))
        assertNull(offer(user, revision = null))
        assertNull(offer(user, revision = "bad"))
        assertNull(offer(user, revision = rev.uppercase()))
        assertNull(offer(user, session = "not-a-session", capability = "not-a-session"))
    }

    @Test fun legacyAndMalformedProviderCannotInviteRetry() {
        for (provider in listOf(null, "", " ", "x".repeat(257)))
            assertNull(offer(user.copy(sourceProviderId = provider)))
        assertEquals(ref, offer(user.copy(sourceProviderId = "x".repeat(256))))
        assertEquals(ref, offer(user.copy(sourceProviderId = "🌱".repeat(256))))
        assertNull(offer(user.copy(sourceProviderId = "🌱".repeat(257))))
        assertNull(offer(user.copy(messageRef = null)))
        assertNull(offer(user.copy(messageRef = eventRef))) // UUIDv5, not v4
    }

    @Test fun exactLatestOrdinaryUserAndNoDuplicateRefs() {
        assertEquals(ref, offer(answer, user))
        assertNull(offer(user, answer))
        assertNull(offer(user, user))
        assertNull(offer(answer.copy(messageRef = ref), user))
        assertNull(offer(user.copy(role = "system")))
        assertNull(offer(answer.copy(role = "tool"), user))
        assertNull(offer(user.copy(content = " ")))
    }

    @Test fun attachmentOrQuoteMetadataAnywhereFailsClosed() {
        assertNull(offer(user.copy(hasUnsupportedMetadata = true)))
        assertNull(offer(answer.copy(hasUnsupportedMetadata = true), user))
        assertNull(offer(user.copy(content = "[附件]")))
        assertNull(offer(answer.copy(content = "contains [附件]"), user))
        assertNull(offer(user, task.copy(hasUnsupportedMetadata = true)))
    }

    @Test fun unicodeCodePointAndContextRowLimitsMatchIngress() {
        assertEquals(ref, offer(user.copy(content = "🌱".repeat(32_000))))
        assertNull(offer(user.copy(content = "🌱".repeat(32_001))))
        assertNull(offer(answer.copy(content = "x".repeat(32_001)), user))
        val prior = (1..49).map { answer.copy(messageRef = UUID.randomUUID().toString()) }
        assertEquals(ref, offer(*(prior + user).toTypedArray()))
        assertNull(offer(*(prior + answer.copy(messageRef = UUID.randomUUID().toString()) + user).toTypedArray()))
        assertEquals(ref, offer(*(prior + user + task).toTypedArray()))
    }

    @Test fun onlyStructurallySoundEventsAreSkippedNotOrdinaryAnswers() {
        val automation = task.copy(taskResultId = null, automationId = "a", automationEventId = "e")
        assertEquals(ref, offer(user, task))
        assertEquals(ref, offer(user, automation))
        assertNull(offer(user, task, automation))
        assertNull(offer(user, task.copy(taskResultId = "")))
        assertNull(offer(user, task.copy(automationId = "a")))
        assertNull(offer(user, automation.copy(automationEventId = null)))
        assertNull(offer(user, automation.copy(automationId = "")))
        assertNull(offer(user, task.copy(messageId = ref)))
        assertNull(offer(user, task.copy(role = "user")))
        assertNull(offer(user, task.copy(content = " ")))
        assertNull(offer(user, answer, task))
    }
}
