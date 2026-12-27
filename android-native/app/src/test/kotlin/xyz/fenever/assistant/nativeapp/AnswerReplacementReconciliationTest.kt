package xyz.fenever.assistant.nativeapp

import org.junit.Assert.*
import org.junit.Test

class AnswerReplacementReconciliationTest {
    private val user = "8b03053d-5517-4634-8e61-c8a7b1979f7f"
    private val assistant = "b21d7ae4-2150-43e2-8789-f8ece9058b12"
    private val oldMessage = "9d146ad8-d870-4191-8514-0298be35e868"
    private val newMessage = "deadbeef-1234-4abc-8aaa-0123456789ab"
    private val newRef = "821e7e75-50a0-4826-bc0c-01bb7688438f"
    private val eventRef = "e7171ddb-1ed7-5c02-8ad1-86f8e0da842c"
    private val otherEventRef = "b1cfc9a3-1eb5-56ed-b5cf-eb2c153c4210"
    private val revision = "a".repeat(64)
    private val later = "b".repeat(64)
    private data class Row(
        val role: String, val text: String, val ref: String?, val mid: String? = null,
        val event: Boolean = false, val plain: Boolean = false, val metadata: String = "",
    )
    private val question = Row("user", "question", user)
    private val old = Row("assistant", "old", assistant, oldMessage, plain = true)
    private val new = Row("assistant", "new", newRef, newMessage, plain = true)
    private val event = Row("assistant", "task result", eventRef, eventRef, event = true)
    private val added = Row("assistant", "new task", otherEventRef, otherEventRef, event = true)
    private val completed = AnswerReplacementIntent.Terminal.Completed(newMessage, "new")
    private fun confirm(before: List<Row>, after: List<Row>,
                        result: AnswerReplacementIntent.Terminal = completed,
                        returned: String? = later): Boolean =
        AnswerReplacementReconciliation.confirmed(before, after, user, assistant, revision, returned, result) {
            AnswerReplacementReconciliation.Identity(it.role, it.text, it.ref, it.mid, it.event, it.plain)
        }

    @Test fun completedRequiresExactNewIdRefContentAndRevision() {
        val before = listOf(question, old)
        assertTrue(confirm(before, listOf(question, new)))
        assertFalse(confirm(before, listOf(question, new), returned = revision))
        assertFalse(confirm(before, listOf(question, new), returned = null))
        for (wrong in listOf(new.copy(ref = assistant), new.copy(mid = oldMessage),
            new.copy(ref = oldMessage), new.copy(ref = newMessage), new.copy(ref = null),
            new.copy(text = "forged"), new.copy(event = true), new.copy(plain = false)))
            assertFalse(confirm(before, listOf(question, wrong)))
        assertFalse(confirm(before, listOf(question, old, new)))
        assertFalse(confirm(before, listOf(question, new, new)))
    }

    @Test fun verifiedEventAdditionsDoNotDeleteOrOverwriteExistingRows() {
        val before = listOf(question, event, old)
        assertTrue(confirm(before, listOf(added, question, event, new)))
        assertTrue(confirm(before, listOf(question, event, new, added)))
        assertFalse(confirm(before, listOf(question, new)))
        assertFalse(confirm(before, listOf(question, new, event)))
        assertFalse(confirm(before, listOf(question, event.copy(text = "changed"), new)))
        assertFalse(confirm(before, listOf(question.copy(metadata = "changed"), event, new)))
        assertFalse(confirm(before, listOf(question, event, new, added.copy(event = false))))
        assertFalse(confirm(before, listOf(question, event, new, added.copy(ref = assistant))))
    }

    @Test fun cancelKeepsExactOldAnswerAndUnknownNeverConfirms() {
        val before = listOf(question, old, event)
        val cancelled = AnswerReplacementIntent.Terminal.Cancelled
        assertTrue(confirm(before, before, cancelled, revision))
        assertTrue(confirm(before, before + added, cancelled))
        assertFalse(confirm(before, listOf(question, new, event), cancelled))
        assertFalse(confirm(before, listOf(question, old.copy(text = "partial"), event), cancelled))
        assertFalse(confirm(before, listOf(question, old.copy(metadata = "changed"), event), cancelled))
        assertFalse(confirm(before, before, AnswerReplacementIntent.Terminal.Unknown))
    }

    @Test fun wrongTargetLegacyAndInterveningOrdinaryTurnCannotConfirm() {
        assertFalse(confirm(listOf(question, old.copy(plain = false)), listOf(question, new)))
        assertFalse(confirm(listOf(question, old, added.copy(event = false)), listOf(question, new, added.copy(event = false))))
        assertFalse(confirm(listOf(question.copy(ref = null), old), listOf(question, new)))
        assertFalse(confirm(listOf(question, old), listOf(question.copy(text = "edited"), new)))
    }

    @Test fun afterProofOnlyUnchangedRefsKeepLocalIdentityAndNewAnswerGetsFreshRow() {
        val prior = listOf(question, old.copy(metadata = "local feedback"), event)
        val projected = listOf(question.copy(), new, event.copy(), added)
        val rows = checkNotNull(AnswerReplacementReconciliation.retainVerifiedRows(prior, projected) { it.ref })
        assertSame(prior[0], rows[0])
        assertSame(new, rows[1])
        assertSame(prior[2], rows[2])
        assertSame(added, rows[3])
        assertTrue(rows.none { it.ref == assistant })
        assertNull(AnswerReplacementReconciliation.retainVerifiedRows(prior + old, projected) { it.ref })
        assertNull(AnswerReplacementReconciliation.retainVerifiedRows(prior, projected + new) { it.ref })
        assertNull(AnswerReplacementReconciliation.retainVerifiedRows(prior, projected + new.copy(ref = null)) { it.ref })
    }
}
