"""Compose wiring. HistoryConflictRecoveryTest drives the click handler on the JVM."""
from pathlib import Path

UI = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"
CHAT = (UI / "ChatUi.kt").read_text()


def test_idle_conflict_has_persistent_explicit_read_above_input():
    assert "delay(6000)" in CHAT
    conflict = CHAT.split("is MetadataReconciliation.Conflict -> {", 1)[1].split("return false", 1)[0]
    assert "if (idleRead) historyConflict = navigation.capture()" in conflict
    composer = CHAT.split("fun composerRenderCurrent()", 1)[1].split("InputCard(", 1)[0]
    assert "刷新会话" in composer
    action = composer.split("val conflict = historyConflict", 1)[1].split("// An uncertain edit", 1)[0]
    assert "status.is" not in action
    assert action.index("TextButton(onClick") < action.index("recoverHistoryConflict(")
    for guard in ("composerRenderCurrent()", "drawerCurrent()", "foreground", "metadataRefreshBlocked",
                  "editingLocalId == null", "editingDraft == null", "!sessionLoading", "!awaitingReplySync",
                  "!busy", "!preparingSend", "!streamVisible", "taskCard == null", "streamApproval == null",
                  "!micSlot.occupied", "!pickerSlot.occupied", "!cameraSlot.occupied", "!systemVoiceSlot.occupied",
                  "outgoingPreflight.activeTicket == null", "!outgoingPreflight.historyLocked", "currentReply() == null"):
        assert guard in action
    assert "Api.getSession(" in action and "readingAboveIdleTail" in action
    for unsafe in ("composer.drop", "composer.select", "input =", "openSession(", "resolveHistory(",
                   "sendNow(", "persist(", "maybeRelay(", "LaunchedEffect("):
        assert unsafe not in action
