"""Source contracts for the interval after a drawer tap but before *any* SSE frame."""
from pathlib import Path

import pytest

UI = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"
CHAT = (UI / "ChatUi.kt").read_text()
VM = (UI / "StreamUiViewModel.kt").read_text()


@pytest.mark.parametrize("entry,commit", [
    ("fun openSession(id: String)", "navigation.beginRead(id)"),
    ("onNewChat = {", 'sessionId = ""'),
    ("if (intent.shouldResetSelection(", "sessionEpoch++"),
    ("e is ApiException && e.status == 404 ->", "sessionEpoch++"),
    ("if (!sessionCatalog.recordCreated(", "sessionId = created.session_id"),
])
def test_switch_retires_partial_bubble_before_selection(entry, commit):
    # A has already published a partial answer. B's live card can compose
    # immediately, even if A is waiting indefinitely for approval/reconnect.
    assert "if (live && streamVisible) item {" in CHAT
    assert "val streamVisible by streamUi.visibleState" in CHAT
    prefix = CHAT.split(entry, 1)[1].split(commit, 1)[0]
    assert "retireStreamPresentation()" in prefix, f"{entry} leaves A visible until the next frame"
    retire = CHAT.split("fun retireStreamPresentation() {", 1)[1].split("\n    }", 1)[0]
    assert "streamUi.hideOrphan()" in retire and "actions.clearApproval" in retire
    assert all(op not in retire for op in ("launch", "cancel", "detach", "finish(", "actions.end", "claimStop"))
    hide = VM.split("fun hideOrphan()", 1)[1].split("fun finish()", 1)[0]
    assert "text.value = null" in hide and "trace.value = emptyList()" in hide
    assert "active.value =" not in hide


def test_switch_during_follow_delay_does_not_scroll_new_card():
    # Clearing a nonempty snapshot changes its length. It must not count as
    # new content on the next tick, even if the new list is near the bottom.
    tick = CHAT.split("delay(STREAM_FOLLOW_MS)", 1)[1].split("val info = listState.layoutInfo", 1)[0]
    assert "val text = streamText ?: break" in tick
