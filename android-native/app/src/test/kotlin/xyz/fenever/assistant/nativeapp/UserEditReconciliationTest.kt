package xyz.fenever.assistant.nativeapp

import org.junit.Assert.*
import org.junit.Test

class UserEditReconciliationTest {
    private val user = "8b03053d-5517-4634-8e61-c8a7b1979f7f"
    private val answer = "b21d7ae4-2150-43e2-8789-f8ece9058b12"
    private val oldId = "9d146ad8-d870-4191-8514-0298be35e868"
    private val newId = "deadbeef-1234-4abc-8aaa-0123456789ab"
    private val newUser = "6b306514-a960-43ec-89bb-784447422062"
    private val newAnswer = "821e7e75-50a0-4826-bc0c-01bb7688438f"
    private val event = "e7171ddb-1ed7-5c02-8ad1-86f8e0da842c"
    private val rev = "a".repeat(64)
    private val later = "b".repeat(64)
    private data class Row(val id: AnswerReplacementReconciliation.Identity, val metadata: String = "")
    private val question = Row(AnswerReplacementReconciliation.Identity("user", "old question", user, null,
        plainUser = true, provider = "provider-a"))
    private val old = Row(AnswerReplacementReconciliation.Identity("assistant", "old answer", answer, oldId, plainReplacement = true))
    private val changed = question.copy(id = question.id.copy(content = "edited question", ref = newUser))
    private val fresh = old.copy(id = old.id.copy(content = "new answer", ref = newAnswer, messageId = newId))
    private val task = Row(AnswerReplacementReconciliation.Identity("assistant", "verified event", event, event, serverEvent = true))
    private val terminal = AnswerReplacementIntent.Terminal.Completed(newId, "new answer")

    private fun confirm(before: List<Row>, after: List<Row>, outcome: AnswerReplacementIntent.Terminal = terminal,
                        revision: String? = later, edit: String = "edited question"): Boolean =
        AnswerReplacementReconciliation.confirmed(before, after, user, answer, rev, revision, outcome, edit) { it.id }

    @Test fun onlyAtomicFreshPairWithExactTextProviderAndNewReferencesCanPublish() {
        val before = listOf(question, task, old)
        assertTrue(confirm(before, listOf(changed, task, fresh)))
        for (wrong in listOf(changed.copy(id = changed.id.copy(ref = user)),
            changed.copy(id = changed.id.copy(ref = newAnswer)), changed.copy(id = changed.id.copy(ref = oldId)),
            changed.copy(id = changed.id.copy(messageId = newId)), changed.copy(id = changed.id.copy(provider = "wrong")),
            changed.copy(id = changed.id.copy(content = "wrong")), changed.copy(id = changed.id.copy(plainUser = false))))
            assertFalse(confirm(before, listOf(wrong, task, fresh)))
        assertFalse(confirm(before, listOf(question, task, fresh)))
        assertFalse(confirm(before, listOf(changed, task, old)))
        assertFalse(confirm(before, listOf(changed, task, fresh), revision = rev))
        assertFalse(confirm(before, listOf(changed, task.copy(metadata = "altered"), fresh)))
        assertFalse(confirm(before, listOf(changed, fresh)))
        assertFalse(confirm(before, listOf(changed, task, fresh), edit = "old question"))
    }

    @Test fun cancelUnknownAndForeignRowsCannotReplaceAnything() {
        val before = listOf(question, task, old)
        assertTrue(confirm(before, before, AnswerReplacementIntent.Terminal.Cancelled, rev))
        assertFalse(confirm(before, listOf(changed, task, fresh), AnswerReplacementIntent.Terminal.Cancelled))
        assertFalse(confirm(before, before, AnswerReplacementIntent.Terminal.Unknown, rev))
        assertFalse(confirm(before, listOf(changed, task, fresh.copy(id = fresh.id.copy(messageId = oldId)))))
    }
}
