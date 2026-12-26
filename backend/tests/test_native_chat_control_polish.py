"""Native chat control hierarchy and unchanged input/voice callback entrypoints."""
from pathlib import Path

UI = (Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui/ChatUi.kt").read_text()


def assert_composer_controls(source):
    ghost = source.split("private fun GhostCircleButton(", 1)[1].split("private fun ActionPill(", 1)[0]
    assert "size: Dp, rotation: Float = 0f" in ghost
    assert "Box(Modifier.size(48.dp).clip(CircleShape)" in ghost
    assert ghost.index(".clickable(") < ghost.index("Box(Modifier.size(size)")
    assert "rotationZ = rotation" in ghost
    # The 48dp hit target is independent of the painted inner circle. Only
    # the smaller visual circle receives a theme-aware 1dp contrast outline.
    outer, visual = ghost.split("Box(Modifier.size(size)", 1)
    border = ".border(1.dp, if (fill == scheme.primary) scheme.primary else FenverTokens.ControlOutline, CircleShape)"
    assert ".border(" not in outer and ".background(" not in outer
    assert visual.count(".border(") == 1 and border in visual
    assert visual.index(".background(") < visual.index(border)
    assert ghost.count(".border(") == 1
    assert "contentDescription = label" in ghost and "role = Role.Button" in ghost
    assert "fill ?: if (pressed) scheme.secondaryContainer else scheme.surface" in ghost
    card = source.split("private fun InputCard(", 1)[1].split("internal class PopupTextToolbar", 1)[0]
    assert "composerControlsMetrics(LocalConfiguration.current.screenWidthDp - 24)" in card
    assert "val controlSize = controlMetrics.visualDiameterDp.dp" in card
    assert "val controlIconSize = controlMetrics.iconDp.dp" in card
    assert "val controlGap = controlMetrics.gapDp.dp" in card
    assert "BoxWithConstraints(" not in card
    assert "GhostCircleButton(onClick = onSend, size = controlSize," in card
    assert 'fill = scheme.primary, label = "发送消息"' in card
    assert 'label = "发送消息"' in card
    assert card.count("GhostCircleButton(onClick = onToggleVoice, size = controlSize,") == 1
    assert card.count("GhostCircleButton(onClick = onToggleAttach, size = controlSize,") == 1
    assert card.count("FenverIcon(FenverIcon.Keyboard, scheme.primary, Modifier.size(controlIconSize))") == 1
    assert card.count("else FenverIcon(FenverIcon.Mic, scheme.onSurface, Modifier.size(controlIconSize))") == 1
    assert "FenverIcon.VoiceWave" not in card
    assert "Modifier.size(19.dp)" not in card
    assert "FenverIcon(FenverIcon.ArrowUp, scheme.onPrimary, Modifier.size(controlIconSize))" in card
    assert 'GhostCircleButton(onClick = onStop, size = controlSize,' in card
    assert 'label = "停止生成"' in card
    assert 'Text("停止"' not in card
    assert 'if (showStop)' in card
    assert 'if (canSend && expanded && sendLane != ComposerSendLane.BLOCKED)' in card
    assert "FenverIcon(FenverIcon.Stop, scheme.onSurface, Modifier.size(controlIconSize))" in card


def test_composer_controls_share_visible_size_and_independent_touch_target():
    assert_composer_controls(UI)
    import pytest
    for old, new in (
        ("Box(Modifier.size(48.dp).clip(CircleShape)", "Box(Modifier.size(36.dp).clip(CircleShape)"),
        ("Box(Modifier.size(48.dp).clip(CircleShape)", "Box(Modifier.size(48.dp).clip(CircleShape).border(1.dp, scheme.outline, CircleShape)"),
        (".border(1.dp, if (fill == scheme.primary) scheme.primary else FenverTokens.ControlOutline, CircleShape)", ""),
        (".border(1.dp, if (fill == scheme.primary) scheme.primary else FenverTokens.ControlOutline, CircleShape)",
         ".border(2.dp, if (fill == scheme.primary) scheme.primary else FenverTokens.ControlOutline, CircleShape)"),
        ("GhostCircleButton(onClick = onSend, size = controlSize,", "GhostCircleButton(onClick = onSend, size = 28.dp,"),
        ("else FenverIcon(FenverIcon.Mic, scheme.onSurface, Modifier.size(controlIconSize))",
         "else FenverIcon(FenverIcon.VoiceWave, scheme.onSurface, Modifier.size(controlIconSize))"),
        ("composerControlsMetrics(LocalConfiguration.current.screenWidthDp - 24)",
         "composerControlsMetrics(LocalConfiguration.current.screenHeightDp - 24)"),
    ):
        assert old in UI
        with pytest.raises(AssertionError):
            assert_composer_controls(UI.replace(old, new, 1))


def test_responsive_sizing_policy_is_bounded_and_uses_canonical_high_contrast_roles():
    src = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"
    policy = (src / "ComposerControlsPolicy.kt").read_text()
    assert "if (availableWidthDp < 336)" in policy
    assert "ComposerControlsMetrics(38, 22, 6, 7, 4)" in policy
    assert "ComposerControlsMetrics(40, 24, 8, 8, 6)" in policy
    icons = (src / "Icons.kt").read_text()
    mic = icons.split("private fun DrawScope.drawMic(", 1)[1].split("/** 键盘", 1)[0]
    assert "drawRoundRect(" in mic and "drawArc(" in mic and "seg(" in mic


def test_composer_surface_has_one_weak_outline_and_keeps_input_anchor_contract():
    card = UI.split("private fun InputCard(", 1)[1].split("internal class PopupTextToolbar", 1)[0]
    assert "color = scheme.surfaceVariant," in card
    assert "border = BorderStroke(1.dp, scheme.outline.copy(alpha = 0.55f))" in card
    assert "Box(Modifier.fillMaxWidth().heightIn(min = 42.dp).then(voiceMod)" in card
    assert ".then(pasteGuardMod)" in card
    assert "val gateOn = voiceMode || voiceArmed || voiceLive" in card
    assert ".focusRequester(focusRequester)" in card
    assert "value = input, onValueChange = onInput" in card
    assert "KeyboardActions(onSend = { onSendKey() })" in card


def test_quick_suggestions_and_attachment_tiles_use_subordinate_surfaces():
    suggestions = UI.split("internal fun FollowUpSuggestions(", 1)[1].split("/* ---------------- 待发送附件行", 1)[0]
    # Only the individual chip is painted/clipped; the scrolling row has no
    # label or rectangular surface. Touch and visible pill share its bounds.
    assert '.clip(RoundedCornerShape(16.dp))' in suggestions
    assert suggestions.count(".background(scheme.surface)") == 1
    assert suggestions.index("prompts.take(3).forEach") < suggestions.index(".background(scheme.surface)")
    assert "Modifier.border(1.dp, FenverTokens.ControlOutline, RoundedCornerShape(16.dp))" in suggestions
    assert suggestions.index("prompts.take(3).forEach") < suggestions.index("Modifier.border(")
    assert 'if (enabled) Modifier.clickable(onClickLabel = "填入输入框")' in suggestions
    assert ".heightIn(min = 48.dp)" in suggestions
    assert ".horizontalScroll(rememberScrollState(), enabled = enabled)" in suggestions
    attachments = UI.split("private fun AttachTile(", 1)[1].split("/* ---------------- 消息行", 1)[0]
    assert ".heightIn(min = 48.dp)" in attachments
    assert ".border(" not in attachments
    assert ".clickable(onClick = onClick)" in attachments


def test_inline_top_model_entry_preserves_real_callback():
    top_call = UI.split("                ChatTopNavigation(", 1)[1]
    transition = "\n                AnimatedContent("
    assert transition in top_call
    header = top_call.split(transition, 1)[0]
    top = UI.split("private fun ChatTopNavigation(", 1)[1].split("/* ---------------- 输入卡", 1)[0]
    assert 'modelName = if (providers.any { it.usable }) currentProvider()?.name ?: "选择模型" else null' in header
    assert 'onChooseModel = { modelMenuOpen = true; attachOpen = false; modelMenuGeneration++ }' in header
    assert 'contentDescription = "Fenver，切换模型：$modelName"' in top
    assert "Modifier.clickable(role = Role.Button, onClick = onChooseModel)" in top
    assert "FenverIcon(FenverIcon.ChevronDown" in top
    assert "Text(modelName," in top and "TextOverflow.Ellipsis" in top
