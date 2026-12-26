package xyz.fenever.assistant.nativeapp

import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.ui.*

class AcceptedTurnReconciliationTest {
    private val userRef = "00000000-0000-4000-8000-000000000001"
    private val answerRef = "00000000-0000-4000-8000-000000000002"
    private val pastRef = "00000000-0000-4000-8000-000000000003"
    private val otherRef = "00000000-0000-4000-8000-000000000004"
    private val task = "00000000-0000-4000-8000-000000000005"
    private val automation = "00000000-0000-5000-8000-000000000006"
    private val event = "00000000-0000-5000-8000-000000000007"
    private val scopes = TaskResultScope("owner", "sid")
    private val stamp = "2026-12-25T15:03:04+00:00"

    private fun pending(content: String = "question", attachments: List<AttItem> = emptyList()) =
        UiMsg("user", content, attachments = attachments,
            localSend = LocalSendPresentation("queue", canonicalRefRequired = true).observeStart(userRef))
    private fun answer(content: String = "answer") =
        UiMsg("assistant", content, "same-turn", traceExpanded = true)
    private fun canonicalUser(content: String = "question") =
        StoredMessage("user", content, message_ref = userRef, created_at = stamp)
    private fun canonicalAnswer(content: String = "answer") =
        StoredMessage("assistant", content, "same-turn", message_ref = answerRef, created_at = stamp)
    private fun proof(row: UiMsg, text: String = "answer", cancel: Boolean = false) =
        AcceptedTurnProof(row.localId, userRef, "same-turn", text, cancel)

    @Test fun exactReceiptMergesRealConcurrentRowsAndKeepsExistingRenderIds() {
        val old = UiMsg("assistant", "old", "earlier", messageRef = pastRef, feedback = 1)
        val u = pending()
        val a = answer()
        val original = listOf(old, u, a)
        val tr = scopes.expectedRef(task)!!
        val ar = scopes.expectedAutomationRef(automation, event)!!
        val server = listOf(
            StoredMessage("assistant", "old", "earlier", message_ref = pastRef),
            canonicalUser(),
            StoredMessage("assistant", "task", tr, message_ref = tr, task_result_id = task),
            StoredMessage("user", "other device", message_ref = otherRef),
            StoredMessage("assistant", "notice", ar, message_ref = ar, automation_id = automation, automation_event_id = event),
            canonicalAnswer(),
        )
        val result = reconcileCanonicalAcceptedTurn(original, original, server, scopes, proof(u))!!
        assertEquals(server.map { it.content }, result.map { it.content })
        assertEquals(old.localId, result[0].localId)
        assertEquals(1, result[0].feedback)
        assertEquals(u.localId, result[1].localId)
        assertEquals("queue", result[1].localSend?.queueIntentId)
        assertEquals(LocalSendPhase.CANONICAL, result[1].localSend?.phase)
        assertEquals(userRef, result[1].messageRef)
        assertEquals(task, result[2].taskResultId)
        assertEquals(event, result[4].automationEventId)
        assertEquals(a.localId, result.last().localId)
        assertEquals(answerRef, result.last().messageRef)
        assertEquals(parseCanonicalMessageTime(stamp), result.last().createdAtMillis)
        assertTrue(result.last().traceExpanded)
        assertEquals(result.size, result.map { it.localId }.toSet().size)
    }

    @Test fun attachmentOnlyIntentIsLastUserAndReceiptPreservesLocalChips() {
        val attachments = listOf(AttItem("a", "a.txt", "file", 5), AttItem("b", "b.jpg", "image", 7))
        val u = pending("", attachments)
        val preceding = listOf(ChatMessageDto("assistant", "previous"))
        assertEquals(preceding + ChatMessageDto("user", ""), appendAttachmentOnlyAcceptedUser(preceding, u))
        assertEquals(listOf(ChatMessageDto("user", "")), appendAttachmentOnlyAcceptedUser(emptyList(), u))
        val already = listOf(ChatMessageDto("user", ""))
        assertEquals(already, appendAttachmentOnlyAcceptedUser(already, u))
        assertEquals(preceding, appendAttachmentOnlyAcceptedUser(preceding, null))
        assertEquals(preceding, appendAttachmentOnlyAcceptedUser(preceding, u.copy(attachments = emptyList())))
        assertEquals(preceding, appendAttachmentOnlyAcceptedUser(preceding, u.copy(localSend = null)))
        val a = answer()
        val original = listOf(u, a)
        val result = reconcileCanonicalAcceptedTurn(original, original,
            listOf(canonicalUser("[附件] a.txt、b.jpg"), canonicalAnswer()), scopes, proof(u))!!
        assertEquals("[附件] a.txt、b.jpg", result[0].content)
        assertEquals(attachments, result[0].attachments)
        assertEquals(u.localId, result[0].localId)
        assertEquals(userRef, result[0].messageRef)
    }

    @Test fun stoppedPartialAndEmptyUseOnlyCanonicalRowsNeverTheUiSuffix() {
        val u = pending()
        val a = answer("partial\n\n（已停止生成）")
        val original = listOf(u, a)
        val partial = reconcileCanonicalAcceptedTurn(original, original,
            listOf(canonicalUser(), canonicalAnswer("partial")), scopes, proof(u, "partial", true))!!
        assertEquals("partial", partial[1].content)
        assertEquals(a.localId, partial[1].localId)
        val empty = reconcileCanonicalAcceptedTurn(original, original, listOf(canonicalUser()), scopes,
            proof(u, "", true))!!
        assertEquals(1, empty.size)
        assertEquals(LocalSendPhase.CANONICAL, empty[0].localSend?.phase)
        assertNull(reconcileCanonicalAcceptedTurn(original, original, listOf(canonicalUser()), scopes,
            proof(u, "partial", true)))
        assertNull(reconcileCanonicalAcceptedTurn(original, original, listOf(canonicalUser()), scopes,
            proof(u, "", false)))
    }

    @Test fun conflictingOrAmbiguousEvidenceNeverAuthorizesCanonicalReplacement() {
        val u = pending()
        val a = answer()
        val original = listOf(u, a)
        val canonical = listOf(canonicalUser(), canonicalAnswer())
        fun rejected(server: List<StoredMessage>, actual: List<UiMsg> = original,
                     evidence: AcceptedTurnProof = proof(u), ownerScope: TaskResultScope = scopes) =
            assertNull(reconcileCanonicalAcceptedTurn(original, actual, server, ownerScope, evidence))
        rejected(canonical, original + UiMsg("user", "changed during read"))
        rejected(listOf(canonicalUser("unrelated"), canonicalAnswer()))
        rejected(listOf(canonicalUser().copy(message_ref = otherRef), canonicalAnswer()))
        rejected(listOf(canonicalUser(), canonicalAnswer().copy(message_id = "other-id")))
        rejected(listOf(canonicalUser(), canonicalAnswer("different")))
        rejected(listOf(canonicalAnswer(), canonicalUser()))
        rejected(listOf(canonicalUser(), canonicalAnswer(), canonicalAnswer().copy(message_ref = otherRef)))
        rejected(listOf(canonicalUser(), canonicalAnswer().copy(message_ref = userRef)))
        rejected(canonical, evidence = proof(u).copy(localUserId = a.localId))
        rejected(canonical, evidence = proof(u).copy(userRef = "legacy-opaque"))
        val tr = scopes.expectedRef(task)!!
        val serverEvent = StoredMessage("assistant", "task", tr, message_ref = tr, task_result_id = task)
        rejected(canonical + serverEvent, ownerScope = TaskResultScope("other", "sid"))
        rejected(listOf(canonicalUser(), serverEvent), evidence = proof(u, "task").copy(answerId = tr))
    }

    @Test fun startDonePairTracksLegacyAndRejectsConflictingModernReceipt() {
        val t = AcceptedTurnReceiptTracker()
        t.observe("same-turn", null)
        assertFalse(t.sawUserReceipt)
        assertFalse(t.conflicted)
        assertNull(t.proof(1, "same-turn", TurnOutcome.COMPLETED, "answer"))
        t.observe("same-turn", userRef)
        assertTrue(t.conflicted)
        assertNull(t.proof(1, "same-turn", TurnOutcome.COMPLETED, "answer"))

        val exact = AcceptedTurnReceiptTracker()
        exact.observe("same-turn", userRef)
        exact.observe("same-turn", userRef)
        assertNotNull(exact.proof(1, "same-turn", TurnOutcome.COMPLETED, "answer"))
        assertNotNull(exact.proof(1, "same-turn", TurnOutcome.SERVER_CANCELLED, ""))
        assertNull(exact.proof(1, "wrong", TurnOutcome.COMPLETED, "answer"))
        assertNull(exact.proof(1, "same-turn", TurnOutcome.HISTORY_REQUIRED, "answer"))
        exact.observe("same-turn", otherRef)
        assertTrue(exact.conflicted)
        assertNull(exact.proof(1, "same-turn", TurnOutcome.COMPLETED, "answer"))

        val malformed = AcceptedTurnReceiptTracker()
        malformed.observe("same-turn", "bogus")
        assertTrue(malformed.sawUserReceipt)
        assertTrue(malformed.conflicted)
    }
}
