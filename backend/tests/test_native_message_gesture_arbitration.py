"""Native pointer entrypoints share slop and retain AX long click; no UI screenshot claim."""
from pathlib import Path

UI = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"
PRESS = (UI / "MessagePressGesture.kt").read_text()
POLICY = (UI / "MessagePressPolicy.kt").read_text()
TIME = (UI / "MessageTimeRevealUi.kt").read_text()
TIME_POLICY = (UI / "MessageTimePolicy.kt").read_text()
PRESENTATION = (UI / "ConversationPresentation.kt").read_text()
PENDING = (UI / "PendingChatMessageUi.kt").read_text()


def test_same_slop_retires_menu_before_passive_left_reveal():
    assert "MessagePressPolicy(slop)" in PRESS
    assert "viewConfiguration.touchSlop" in PRESS and "viewConfiguration.touchSlop" in TIME
    assert "totalX * totalX + totalY * totalY >= touchSlop * touchSlop" in POLICY
    assert "horizontal >= touchSlop && horizontal > vertical * 1.5f" in TIME_POLICY
    assert "elapsedMs >= longPressTimeoutMs" in TIME_POLICY
    assert "viewConfiguration.longPressTimeoutMillis" in PRESS and "viewConfiguration.longPressTimeoutMillis" in TIME
    assert "maxOf(change.uptimeMillis, android.os.SystemClock.uptimeMillis()) - down.uptimeMillis" in TIME
    assert "if (press.timeout()) onLongPress()" in PRESS
    assert "press.cancel()" in PRESS and "timer.cancel()" in PRESS
    assert "gesture.cancel()" in TIME
    assert "movementConsumed = moved && change.isConsumed" in PRESS and "movementConsumed = moved && change.isConsumed" in TIME


def test_scroll_owns_movement_and_real_long_press_owns_only_after_hold():
    assert "awaitFirstDown(requireUnconsumed = true, pass = PointerEventPass.Main)" in PRESS
    assert "down.consume()" in PRESS  # preserve content/blank tap separation
    assert "awaitPointerEvent(PointerEventPass.Final)" in PRESS
    assert PRESS.count(".consume()") == 2
    assert "if (phase == MessagePressState.CANCELLED) break" in PRESS
    assert "if (phase == MessagePressState.MENU_OPENED) change.consume()" in PRESS
    assert ".consume(" not in TIME
    assert ".messageLongPress(m.localId) { menuOpen = true }" in PRESENTATION
    assert 'onLongClick(label = "消息操作") { menuOpen = true; true }' in PRESENTATION
    assert "Modifier.messageLongPress(item.id to item.text)" in PENDING
    assert 'onLongClick(label = "待发送消息操作") { menuOpen = true; true }' in PENDING
