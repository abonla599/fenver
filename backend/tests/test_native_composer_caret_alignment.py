"""The editable empty hint and caret share one text style and content origin.

This is a source-wiring regression, not a substitute for measuring glyph/caret
positions on a device with Chinese fonts and different font scales.
"""
from pathlib import Path
import pytest

UI = (Path(__file__).resolve().parents[2] /
      "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui/ChatUi.kt").read_text()


def assert_alignment_wiring(source: str) -> None:
    card = source.split("private fun InputCard(", 1)[1].split("internal class PopupTextToolbar", 1)[0]
    style = card.split("val composerTextStyle = TextStyle(", 1)[1].split("val pasteGuardMod", 1)[0]
    assert "fontSize = 15.sp" in style and "lineHeight = 24.sp" in style
    assert "textAlign = TextAlign.Start" in style
    assert "PlatformTextStyle(includeFontPadding = false)" in style
    field = card.split("BasicTextField(", 1)[1].split("Row(verticalAlignment", 1)[0]
    before, hint = field.split("decorationBox = { inner ->", 1)
    assert "textStyle = composerTextStyle," in before
    assert before.count(".padding(horizontal = 6.dp, vertical = 7.dp)") == 1
    assert ".focusRequester(focusRequester)" in before
    focus_callback = before.split(".onFocusChanged {", 1)[1].split("}", 1)[0]
    assert "predictionFocused = it.isFocused" in focus_callback
    assert "onComposerFocus(it.isFocused)" in focus_callback
    assert ".onGloballyPositioned { fieldRect[0] = it.boundsInRoot() }" in before
    assert "keyboardActions = KeyboardActions(onSend = { onSendKey() })" in before
    assert "Box(contentAlignment = Alignment.TopStart," in hint
    assert "propagateMinConstraints = true" in hint
    assert "if (input.text.isEmpty())" in hint
    assert "Text(inputPlaceholder," in hint
    assert "style = composerTextStyle, color = text3Color()" in hint
    assert hint.count("inner()") == 1
    assert ".padding(" not in hint, "a second origin offset misaligns hint and caret"
    assert "fontSize =" not in hint and "lineHeight =" not in hint
    assert "contentAlignment = if (gateOn) Alignment.Center else Alignment.TopStart" in card
    assert "Text(if (voiceLive) \"正在听你说…\" else inputPlaceholder," in card


def test_composer_hint_and_editable_text_share_line_metrics_and_unpadded_origin():
    assert_alignment_wiring(UI)


@pytest.mark.parametrize("original, broken", [
    ("textStyle = composerTextStyle,", "textStyle = TextStyle(fontSize = 15.sp),"),
    ("style = composerTextStyle, color = text3Color()", "fontSize = 15.sp, color = text3Color()"),
    ("style = composerTextStyle, color = text3Color()",
     "style = composerTextStyle, color = text3Color(), modifier = Modifier.padding(horizontal = 6.dp, vertical = 7.dp)"),
    ("Box(contentAlignment = Alignment.TopStart,\n                                        propagateMinConstraints = true)",
     "Box(contentAlignment = Alignment.Center,\n                                        propagateMinConstraints = false)"),
])
def test_alignment_regression_mutations_are_rejected(original, broken):
    assert original in UI
    with pytest.raises(AssertionError):
        assert_alignment_wiring(UI.replace(original, broken, 1))
