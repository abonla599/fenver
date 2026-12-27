package xyz.fenever.assistant.nativeapp

import org.junit.Assert.*
import org.junit.Test

class AnswerReplacementGrantTest {
    private val sid = "28c6412f-7e5c-4ad1-9ebd-0fa42c3da076"
    private val user = "8b03053d-5517-4634-8e61-c8a7b1979f7f"
    private val assistant = "b21d7ae4-2150-43e2-8789-f8ece9058b12"
    private val rev = "a".repeat(64)
    private val who = RenewalIdentity("owner", "https://fixture.invalid", 3)
    private val rows = listOf("question", "answer")
    private fun receipt(revision: String = rev, allowed: Boolean = true) = checkNotNull(
        AnswerReplacementEligibility.checked(sid, revision, ANSWER_REPLACEMENT_VERSION,
            allowed, revision, user.takeIf { allowed }, assistant.takeIf { allowed }))

    @Test fun onlyCurrentExactOwnerSessionEpochAndRowsBindAndSpend() {
        val history = HistoryRevision<String>()
        val old = history.beginRead()
        val read = history.beginRead()
        history.reconcile(read, who, sid, 4, rows, rev)
        assertNull(history.bindReplacement(old, who, sid, 4, rows, receipt()))
        assertNull(history.bindReplacement(read, who, sid, 5, rows, receipt()))
        assertNull(history.bindReplacement(read, who.copy(owner = "other"), sid, 4, rows, receipt()))
        assertNull(history.bindReplacement(read, who.copy(server = "other"), sid, 4, rows, receipt()))
        assertNull(history.bindReplacement(read, who.copy(generation = 5), sid, 4, rows, receipt()))
        assertNull(history.bindReplacement(read, who, user, 4, rows, receipt()))
        assertNull(history.bindReplacement(read, who, sid, 4, rows.reversed(), receipt()))
        assertNull(history.bindReplacement(read, who, sid, 4, rows, receipt("b".repeat(64))))
        assertNull(history.bindReplacement(read, who, sid, 4, rows, receipt(allowed = false)))
        val valid = checkNotNull(history.bindReplacement(read, who, sid, 4, rows, receipt()))
        assertNull(history.consumeReplacement(valid, who, sid, 4, rows, user))
        assertNull(history.consumeReplacement(valid, who.copy(generation = 5), sid, 4, rows, assistant))
        assertNull(history.consumeReplacement(valid, who, sid, 5, rows, assistant))
        assertNull(history.consumeReplacement(valid, who, sid, 4, rows.reversed(), assistant))
        val grant = checkNotNull(history.consumeReplacement(valid, who, sid, 4, rows, assistant))
        assertEquals(user, grant.userRef); assertEquals(assistant, grant.assistantRef)
        val scope = MessageScope(who.owner, who.server, RenewalScope(who, "fixture"))
        assertEquals(rev, grant.permit.take(scope, sid))
        assertTrue(runCatching { grant.permit.take(scope, sid) }.isFailure)
        assertNull(history.consumeReplacement(valid, who, sid, 4, rows, assistant))
        assertNull(history.consume(who, sid, 4, rows))
    }

    @Test fun newReadOrdinaryMutationOrV1SpendInvalidatesV2() {
        val history = HistoryRevision<String>()
        fun setup(): Pair<HistoryRevision.Retry, HistoryRevision.Replacement> {
            val read = history.beginRead()
            val v1 = checkNotNull(history.reconcile(read, who, sid, 4, rows, rev, user))
            val v2 = checkNotNull(history.bindReplacement(read, who, sid, 4, rows, receipt()))
            return v1 to v2
        }
        var pair = setup()
        history.beginRead()
        assertNull(history.consumeReplacement(pair.second, who, sid, 4, rows, assistant))
        pair = setup()
        assertNotNull(history.consume(who, sid, 4, rows))
        assertNull(history.consumeReplacement(pair.second, who, sid, 4, rows, assistant))
        pair = setup()
        assertNotNull(history.consumeRetry(pair.first, who, sid, 4, rows, user))
        assertNull(history.consumeReplacement(pair.second, who, sid, 4, rows, assistant))
        pair = setup()
        assertNotNull(history.consumeReplacement(pair.second, who, sid, 4, rows, assistant))
        assertNull(history.consumeRetry(pair.first, who, sid, 4, rows, user))
    }
    @Test fun editReceiptCannotSpendV2OrV1AndOnlyExactUserCanSpendEdit() {
        val history = HistoryRevision<String>()
        val read = history.beginRead()
        val v1 = checkNotNull(history.reconcile(read, who, sid, 4, rows, rev, user))
        val editReceipt = checkNotNull(AnswerReplacementEligibility.checked(sid, rev,
            USER_EDIT_VERSION, true, rev, user, assistant, USER_EDIT_VERSION))
        val edit = checkNotNull(history.bindReplacement(read, who, sid, 4, rows, editReceipt))
        assertNull(history.consumeReplacement(edit, who, sid, 4, rows, assistant))
        assertNull(history.consumeEdit(edit, who, sid, 4, rows, assistant))
        assertNull(history.consumeEdit(edit, who.copy(generation = 8), sid, 4, rows, user))
        assertNull(history.consumeEdit(edit, who, sid, 5, rows, user))
        assertNull(history.consumeEdit(edit, who, sid, 4, rows.reversed(), user))
        val grant = checkNotNull(history.consumeEdit(edit, who, sid, 4, rows, user))
        assertEquals(USER_EDIT_VERSION, grant.version)
        assertNull(history.consumeRetry(v1, who, sid, 4, rows, user))
        assertNull(history.consumeEdit(edit, who, sid, 4, rows, user))
        val nextRead = history.beginRead()
        history.reconcile(nextRead, who, sid, 4, rows, rev)
        val v2 = checkNotNull(history.bindReplacement(nextRead, who, sid, 4, rows, receipt()))
        assertNull(history.consumeEdit(v2, who, sid, 4, rows, user))
    }
    @Test fun freshGrantCannotBeConsumedWithoutExplicitPolicyOrForWrongOperation() {
        for (edit in listOf(false, true)) {
            val history = HistoryRevision<String>()
            val read = history.beginRead()
            history.reconcile(read, who, sid, 4, rows, rev)
            val version = if (edit) CURRENT_CHAT_EDIT_VERSION else CURRENT_CHAT_VERSION
            val receipt = checkNotNull(AnswerReplacementEligibility.checked(sid, rev, version,
                true, rev, user, assistant, version, CURRENT_CHAT_POLICY))
            val offer = checkNotNull(history.bindReplacement(read, who, sid, 4, rows, receipt))
            assertNull(history.consumeReplacement(offer, who, sid, 4, rows, assistant))
            assertNull(history.consumeEdit(offer, who, sid, 4, rows, user))
            if (edit) {
                assertNull(history.consumeReplacement(offer, who, sid, 4, rows, assistant, CURRENT_CHAT_POLICY))
                assertNull(history.consumeEdit(offer, who, sid, 4, rows, user, "exact"))
            } else {
                assertNull(history.consumeEdit(offer, who, sid, 4, rows, user, CURRENT_CHAT_POLICY))
                assertNull(history.consumeReplacement(offer, who, sid, 4, rows, assistant, "exact"))
            }
            val permit = checkNotNull(if (edit) history.consumeEdit(offer, who, sid, 4, rows, user, CURRENT_CHAT_POLICY)
                else history.consumeReplacement(offer, who, sid, 4, rows, assistant, CURRENT_CHAT_POLICY))
            assertEquals(version, permit.version)
            assertEquals(CURRENT_CHAT_POLICY, permit.contextPolicy)
            assertNull(history.consume(who, sid, 4, rows))
        }
    }
}
