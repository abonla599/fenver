package xyz.fenever.assistant.nativeapp.export

import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.RenewalIdentity

class ExportIntentTest {
    private val a = RenewalIdentity("a", "https://a.invalid", 1)
    private val intent = ExportIntent(a, "same-session")

    @Test fun delayedWatcherCannotResignThroughAnotherIdentityOrOrigin() {
        val budget = ExportRetryBudget()
        assertFalse(budget.claim(intent, a.copy(owner = "b")))
        assertFalse(budget.claim(intent, a.copy(server = "https://other.invalid")))
        assertFalse(budget.claim(intent, a.copy(generation = 2)))
        assertTrue(budget.claim(intent, a))
        assertFalse(budget.claim(intent, a))
    }

    @Test fun retryBudgetIsScopedEvenIfServersHaveTheSameSessionId() {
        val budget = ExportRetryBudget()
        assertTrue(budget.claim(intent, a))
        val b = a.copy(server = "https://other.invalid", generation = 2)
        val newIntent = ExportIntent(b, intent.sessionId)
        assertTrue(budget.claim(newIntent, b))
        assertFalse(budget.claim(newIntent, b))
        assertFalse(budget.claim(intent, b))
    }

    @Test fun emptyOwnerServerOrSessionCannotBeAccepted() {
        assertFalse(ExportIntent(a.copy(owner = ""), intent.sessionId).current(a.copy(owner = "")))
        assertFalse(ExportIntent(a.copy(server = ""), intent.sessionId).current(a.copy(server = "")))
        assertFalse(ExportIntent(a, "").current(a))
    }
}
