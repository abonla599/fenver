"""Pending text is not billed context and no longer invalidates/display the ring."""
from pathlib import Path

UI = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"
CHAT = (UI / "ChatUi.kt").read_text()
WINDOW = (UI / "ContextWindow.kt").read_text()


def test_context_panel_shows_real_usage_and_budget_without_pending_extra_token_label():
    assert "queuedK" not in CHAT and "ringQueue" not in CHAT and "待发 +" not in CHAT
    ring = CHAT.split("val ringInfo = remember(", 1)[1].split("ModalNavigationDrawer(", 1)[0]
    assert "ringDrop) { contextRingInfo(ringCtx, ringInputTokens) }" in ring
    assert "relayQueue" not in ring
    panel = CHAT.split("private fun ContextPanel(", 1)[1].split("private fun", 1)[0]
    assert '${info.usedK}K / ${info.budgetK}K（${info.pct}%）' in panel
    assert '模型上限 ${info.capK}K' in panel
    assert "info.personaTokens" in panel and "info.historyTokens" in panel and "info.inputTokens" in panel
    assert "Prefs.setContextBudget(providerId, k)" in panel
    assert 'ActionPill("轻量整理", onClick = onTidy)' in panel and 'ActionPill("恢复", filled = false, onClick = onReset)' in panel
    projection = WINDOW.split("internal fun projectContextRing(", 1)[1]
    assert "relayQueue" not in projection and "queuedK" not in projection
