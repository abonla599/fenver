package xyz.fenever.assistant.nativeapp

import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.ui.*

/** Use the actual shared history selection and API token math, without Prefs
 * or a network/Compose host. */
class ContextWindowTest {
    @Test fun dropBeforeFilterMatchesDisplayAndOutboundAndPreservesHistory() {
        val history = listOf(UiMsg("user", "discard"),
            UiMsg("assistant", "", messageId = "empty"),
            UiMsg("assistant", "not a model message", transient = true),
            UiMsg("user", "中文"), UiMsg("assistant", "abcde"))
        val snapshot = history.toList()
        val ctx = clientContext(history, 1, "角色")
        assertEquals(listOf(ChatMessageDto("user", "中文"),
            ChatMessageDto("assistant", "abcde")), ctx.msgs)
        assertEquals(6, ctx.personaTokens)
        assertEquals(12, ctx.historyTokens)
        assertEquals(listOf(ChatMessageDto("system", "角色")) + ctx.msgs,
            outboundContext(history, 1, "角色", 32, 64))
        assertEquals(snapshot, history)
        // Filtering first would drop the first real message when a transient
        // notification is the leading row. The offset is a raw history index.
        val leadingTransient = listOf(UiMsg("assistant", "warning", transient = true)) + history
        assertEquals(ChatMessageDto("user", "discard"), clientContext(leadingTransient, 1, "").msgs.first())
        assertEquals(clientContext(leadingTransient, 1, "").msgs,
            outboundContext(leadingTransient, 1, "", 32, 64))
        assertEquals(0, clientContext(history, 99, "").historyTokens)
        assertTrue(outboundContext(history, 99, "", 32, 64).isEmpty())
    }

    @Test fun outboundStillClampsToModelCapAndKeepsLatestEvenOverBudget() {
        val history = listOf(UiMsg("user", "旧".repeat(900)),
            UiMsg("assistant", "近".repeat(1100)))
        val ctx = clientContext(history, 0, "")
        assertEquals(2, ctx.msgs.size)
        assertEquals(1, planContextTidy(ctx, 1))
        assertEquals(listOf(ctx.msgs.last()), outboundContext(history, 0, "", 64, 1))
        assertEquals(0, planContextTidy(clientContext(history, 2, ""), 1))
        assertEquals(2, history.size)
    }

    @Test fun calibratedLedgerUsesRawTokensAndClampsBudgetWithoutAddingInputToKnown() {
        val ctx = clientContext(listOf(UiMsg("user", "中".repeat(1496))), 0, "中".repeat(496))
        val model = ModelInfo(id = "m", name = "Model")
        val ring = projectContextRing(ctx, 100, model, "m", 4, 2, Usage(prompt_tokens = 300), 100, 1)
        assertTrue(ring.available)
        assertEquals("m", ring.providerId)
        assertEquals("Model", ring.modelName)
        assertEquals(500, ring.personaTokens)
        assertEquals(1500, ring.historyTokens)
        assertEquals(100, ring.inputTokens)
        assertEquals(2000, ring.knownTokens)
        assertEquals(6000, ring.usedTokens)
        assertEquals(6, ring.usedK)
        assertEquals(3900, ring.residualTokens)
        assertEquals(2, ring.budgetK)
        assertEquals(2, ring.capK)
        assertEquals(100, ring.pct)
        assertTrue(ring.hasUsage)
        assertEquals(300, ring.lastPromptTokens)
        assertEquals(100, ring.lastClientTokens)
        assertEquals(1, ring.dropped)
    }

    @Test fun noProviderOrUsageDoesNotInventMeterOrAnchor() {
        val ctx = clientContext(listOf(UiMsg("user", "abcd")), 0, "")
        val ring = projectContextRing(ctx, 0, null, "fallback", 64, 64, null, 0, 0)
        assertFalse(ring.available)
        assertEquals("fallback", ring.providerId)
        assertEquals("", ring.modelName)
        assertEquals(5, ring.usedTokens)
        assertEquals(0, ring.budgetK)
        assertEquals(0, ring.pct)
        assertFalse(ring.hasUsage)
        assertEquals(0, ring.lastPromptTokens)
    }
}
