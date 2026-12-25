"""Locks the user-visible 0.44 interaction changes without weakening scope.

These are source-contract tests to complement the pure BlankTapPolicy JVM
tests. They cannot certify real Compose pixels, pointer routing or timing.
"""
from pathlib import Path

UI = Path(__file__).resolve().parents[2] / (
    "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"
)
CHAT = (UI / "ChatUi.kt").read_text()
ICONS = (UI / "Icons.kt").read_text()
PRESENTATION = (UI / "ConversationPresentation.kt").read_text()


def test_independent_chip_surfaces_not_shared_rectangular_background_or_visible_label():
    chips = CHAT.split("internal fun FollowUpSuggestions(", 1)[1].split(
        "/* ---------------- 待发送附件行", 1
    )[0]
    container, individual = chips.split("prompts.take(3).forEach", 1)
    assert ".background(" not in container and "FenverSurface(" not in container
    assert ".horizontalScroll(rememberScrollState(), enabled = enabled)" in container
    assert 'Text(if (fromModel)' not in chips
    assert "stateDescription = if (fromModel)" in container
    assert ".heightIn(min = 48.dp)" in individual
    assert individual.index(".clip(RoundedCornerShape(16.dp))") < individual.index(".background(scheme.surface)")
    assert individual.index(".background(scheme.surface)") < individual.index("Modifier.clickable(")
    assert 'onClickLabel = "填入输入框"' in individual
    assert "onSuggestion(text)" in individual


def test_normal_generation_status_does_not_inflate_composer_and_stop_icon_is_symmetric():
    card = CHAT.split("private fun InputCard(", 1)[1].split("internal class PopupTextToolbar", 1)[0]
    assert 'if (status.isNotEmpty() && (statusErr || status != "生成中…"))' in card
    assert "Text(status," in card and "if (statusErr) scheme.error" in card
    stop = ICONS.split("private fun DrawScope.drawStop(", 1)[1].split("/** 图片", 1)[0]
    assert "bevelFrame" not in stop
    assert "drawRoundRect(" in stop
    assert "Offset(6f * k, 6f * k)" in stop and "Size(12f * k, 12f * k)" in stop
    assert "CornerRadius(1.8f * k, 1.8f * k)" in stop


def test_blank_tap_observes_final_pass_without_consuming_or_route_leakage():
    observer = CHAT.split("private fun Modifier.dismissOnBlankTap(", 1)[1].split(
        "internal fun FollowUpSuggestions(", 1
    )[0]
    assert "pointerInput(ticket, target)" in observer
    assert "awaitFirstDown(requireUnconsumed = false, pass = PointerEventPass.Final)" in observer
    assert "if (down.isConsumed) return@awaitEachGesture" in observer
    assert "awaitPointerEvent(PointerEventPass.Final)" in observer
    assert "event.changes.singleOrNull() ?: break" in observer
    assert "samePointer = change.id == down.id" in observer
    assert "consumed = change.isConsumed" in observer
    assert "BlankTapStep.Cancel -> break" in observer
    assert "dismissRef.value(ticket, target)" in observer
    assert ".consume(" not in observer
    placement = CHAT.split("val dismissTicket = navigation.capture()", 1)[1].split(
        "// ---------- .messages", 1
    )[0]
    assert ".blockRecordingHistoryTouches(voice.listening)" in placement
    assert "target = if (live && !voice.listening) dismissTarget else null" in placement
    assert "drawerCurrent() && navigation.current(ticket, ::identityCurrent)" in placement
    assert "!modelMenuOpen && settingsRoute == null && fileMetadataRoute == null" in placement
    # The live layer holder must be read at render AND pointer-up; a callback
    # captured before an IME transition must not compare stale booleans.
    assert "val currentBlankDismissTarget by rememberUpdatedState(" in CHAT
    assert "blankDismissTarget(attachOpen, keyboardUp || fieldPending || hardwareTyping)" in CHAT
    assert "val dismissTarget = currentBlankDismissTarget" in placement
    assert "target == currentBlankDismissTarget" in placement
    assert "BlankDismissTarget.Attachments -> attachOpen = false" in placement
    assert "BlankDismissTarget.Keyboard -> stashIme()" in placement
    # The callback dismisses only the requested layer; no edit, send or OS grant.
    assert "sendNow(" not in placement and "input =" not in placement and "pending =" not in placement


def test_return_control_overlay_only_and_only_settled_thinking_steps_compact():
    rail = CHAT.split("val bottomTicket = navigation.capture()", 1)[1].split("// ---------- .composer", 1)[0]
    assert ".align(Alignment.BottomEnd)" in rail and "Modifier.fillMaxWidth()" not in rail
    assert "visible = live && !renderHome && !atBottom" in rail
    assert ".offset" not in rail and "composerPx" not in CHAT
    assert 'label = "回到底部"' in rail
    assert "navigation.current(bottomTicket, ::identityCurrent)" in rail
    assert "scrollToItem(t - 1, MAX_SCROLL_OFFSET)" in rail

    panel = PRESENTATION.split("private fun TracePanel(", 1)[1].split("private fun TraceLiveBar(", 1)[0]
    compact, full = panel.split("val running =", 1)
    assert '!expanded && liveLabel == null && items.isNotEmpty()' in compact
    assert 'items.all { it.kind == "thinking" && !it.pending }' in compact
    assert "FenverSurface(" not in compact and "fillMaxWidth()" not in compact
    assert 'onClickLabel = "查看步骤"' in compact and "onClick = onToggle" in compact
    assert "FenverSurface(" in full
    assert "if (expanded) items.forEach { TraceStepRow" in full
    assert "if (liveLabel != null)" in full and "TraceLiveBar(status, startedAt)" in full

def test_pending_attachment_label_uses_theme_surface_contrast():
    row = CHAT.split("private fun AttRow(", 1)[1].split("private fun fmtSize(", 1)[0]
    assert "Text(a.label, color = MaterialTheme.colorScheme.onSurface," in row
