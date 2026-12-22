"""Native chat control hierarchy and unchanged input/voice callback entrypoints."""
from pathlib import Path

UI = (Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui/ChatUi.kt").read_text()


def test_composer_controls_share_visible_size_and_independent_touch_target():
    ghost = UI.split("private fun GhostCircleButton(", 1)[1].split("private fun ActionPill(", 1)[0]
    assert "size: Dp = 36.dp" in ghost
    assert "Box(Modifier.size(48.dp).clip(CircleShape)" in ghost
    assert ghost.index(".clickable(") < ghost.index("Box(Modifier.size(size)")
    assert "rotationZ = rotation" in ghost
    assert ".border(" not in ghost
    assert "contentDescription = label" in ghost
    card = UI.split("private fun InputCard(", 1)[1].split("private class PopupTextToolbar", 1)[0]
    assert "GhostCircleButton(onClick = onSend, size = 40.dp," in card
    assert 'fill = scheme.primary, label = "发送消息"' in card
    assert card.count("GhostCircleButton(onClick = onToggleVoice,") == 2
    assert card.count("GhostCircleButton(onClick = onToggleAttach,") == 2
    assert '.clickable(onClickLabel = "停止生成", onClick = onStop)' in card


def test_composer_surface_has_one_weak_outline_and_keeps_input_anchor_contract():
    card = UI.split("private fun InputCard(", 1)[1].split("private class PopupTextToolbar", 1)[0]
    assert "color = scheme.surfaceVariant," in card
    assert "border = BorderStroke(1.dp, scheme.outline.copy(alpha = 0.55f))" in card
    assert "Box(Modifier.weight(1f).heightIn(min = 42.dp).then(voiceMod)" in card
    assert ".then(pasteGuardMod)" in card
    assert "val gateOn = voiceMode || voiceArmed || voiceLive" in card
    assert ".focusRequester(focusRequester)" in card
    assert "value = input, onValueChange = onInput" in card
    assert "KeyboardActions(onSend = { onSendKey() })" in card


def test_quick_suggestions_and_attachment_tiles_use_subordinate_surfaces():
    suggestions = UI.split("internal fun FollowUpSuggestions(", 1)[1].split("/* ---------------- 待发送附件行", 1)[0]
    assert ".background(scheme.surface, RoundedCornerShape(12.dp))" in suggestions
    assert ".border(" not in suggestions
    assert 'if (enabled) Modifier.clickable(onClickLabel = "填入输入框")' in suggestions
    assert ".heightIn(min = 48.dp)" in suggestions
    assert ".horizontalScroll(rememberScrollState(), enabled = enabled)" in suggestions
    attachments = UI.split("private fun AttachTile(", 1)[1].split("/* ---------------- 消息行", 1)[0]
    assert ".heightIn(min = 48.dp)" in attachments
    assert ".border(" not in attachments
    assert ".clickable(onClick = onClick)" in attachments


def test_top_model_entry_preserves_shared_chip_and_real_callback():
    header = UI.split("FenverTopBar(", 1)[1].split("// ---------- v0.36.1", 1)[0]
    assert "FenverChip(" in header
    assert 'contentDescription = "切换模型：$modelName"' in header
    assert "onClick = { modelMenuOpen = true; attachOpen = false; modelMenuGeneration++ }" in header
