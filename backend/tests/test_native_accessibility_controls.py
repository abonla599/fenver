"""Static Compose wiring checks, not an on-device accessibility-tree/gesture test.

Canvas-only action glyphs intentionally have no built-in semantics. The
clickable owner must expose a distinct name/role; a label on the click
action is not an accessible node name. Existing 48dp visible-control
contract remains independent of the painted circle/icon.
"""
from pathlib import Path

UI = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"
CHAT = (UI / "ChatUi.kt").read_text()
PRESENTATION = (UI / "ConversationPresentation.kt").read_text()


def test_attachment_remove_owns_a_named_full_touch_target():
    row = CHAT.split("private fun AttRow(", 1)[1].split("private fun fmtSize(", 1)[0]
    action = row.split("Box(Modifier.size(48.dp)", 1)[1]
    assert 'clickable(role = Role.Button, onClickLabel = "移除附件")' in action
    assert 'contentDescription = "移除附件：${a.label}"' in action
    assert "onRemove(a)" in action
    assert 'FenverIcon(FenverIcon.Close, text3Color(), Modifier.size(14.dp))' in action
    assert "Text(\"移除附件" not in row


def test_model_picker_and_context_panel_close_icons_are_named_buttons():
    panel = CHAT.split("private fun ContextPanel(", 1)[1].split("private fun ModelPickerScreen(", 1)[0]
    assert 'Modifier.size(48.dp).clip(CircleShape)\n                        .clickable(role = Role.Button, onClick = onClose)' in panel
    assert 'contentDescription = "关闭上下文账本"' in panel
    picker = CHAT.split("private fun ModelPickerScreen(", 1)[1]
    header = picker.split("// 清单 + 展开的卡", 1)[0]
    assert 'Modifier.align(Alignment.CenterEnd).size(48.dp)' in header
    assert 'clickable(role = Role.Button, onClick = onClose)' in header
    assert 'contentDescription = "关闭模型选择"' in header


def test_tool_button_announces_button_and_selected_feedback_and_reactions_only():
    btn = PRESENTATION.split("internal fun ToolBtn(", 1)[1].split("internal fun StreamingBubble(", 1)[0]
    assert 'clickable(enabled = enabled, role = Role.Button, onClick = onClick)' in btn
    assert 'label in MESSAGE_REACTIONS' in btn
    assert 'FenverIcon.ThumbUp' in btn and 'FenverIcon.ThumbDown' in btn
    assert 'if (toggle) Modifier.semantics { selected = on } else Modifier' in btn
    assert 'if (reaction) Modifier.semantics { contentDescription = "表情回应 $label" }' in btn
    assert 'else Text(label' in btn
