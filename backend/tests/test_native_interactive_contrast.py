"""Check real theme colors and only enabled control outline usage, not screenshots."""
import re
from pathlib import Path

NATIVE = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp"
THEME = (NATIVE / "theme/Theme.kt").read_text()
CHAT = (NATIVE / "ui/ChatUi.kt").read_text()
PRESENTATION = (NATIVE / "ui/ConversationPresentation.kt").read_text()
COMPONENTS = (NATIVE / "ui/FenverComponents.kt").read_text()


def color(name):
    matches = re.findall(rf"val {name} = Color\(0xFF([0-9A-Fa-f]{{6}})\)", THEME)
    assert len(matches) == 1
    return tuple(int(matches[0][i:i + 2], 16) / 255 for i in (0, 2, 4))


def luminance(rgb):
    linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in rgb]
    return sum(x * y for x, y in zip(linear, (0.2126, 0.7152, 0.0722)))


def contrast(fg, bg):
    a, b = sorted((luminance(color(fg)), luminance(color(bg))))
    return (b + 0.05) / (a + 0.05)


def test_interactive_outline_reuses_palette_and_is_distinct_on_pressed_background():
    assert "val ControlOutline = Text3" in THEME
    assert "outline = FenverTokens.Line," in THEME  # no increase in decorative borders
    for background in ("Bg", "Surface", "Surface2", "Surface3", "AccentSoft"):
        assert contrast("Text3", background) >= 3.0
    for background in ("Bg", "Surface", "Surface2"):
        assert contrast("Text2", background) >= 4.5
    assert contrast("Accent", "AccentSoft") >= 4.5
    assert contrast("Line", "Surface2") < contrast("Text3", "Surface2")


def test_enabled_controls_only_gain_outline_not_hit_target_or_global_palette_changes():
    ghost = CHAT.split("private fun GhostCircleButton(", 1)[1].split("private fun ActionPill(", 1)[0]
    assert "Box(Modifier.size(48.dp).clip(CircleShape)" in ghost
    assert "if (fill == scheme.primary) scheme.primary else FenverTokens.ControlOutline" in ghost
    suggestions = CHAT.split("internal fun FollowUpSuggestions(", 1)[1].split("/* ---------------- 待发送附件行", 1)[0]
    assert "if (enabled) Modifier.border(1.dp, FenverTokens.ControlOutline" in suggestions
    assert suggestions.index("prompts.take(3).forEach") < suggestions.index("Modifier.border(")
    assert "if (!filled) Modifier.border(1.dp, FenverTokens.ControlOutline" in CHAT
    assert "border = if (enabled && kind == FenverButtonKind.Secondary)" in COMPONENTS
    assert "BorderStroke(1.dp, FenverTokens.ControlOutline) else null" in COMPONENTS
    tool = PRESENTATION.split("internal fun ToolBtn(", 1)[1].split("internal fun StreamingBubble(", 1)[0]
    assert "else -> scheme.onSurfaceVariant" in tool
    assert "!enabled -> scheme.onSurfaceVariant.copy(alpha = 0.35f)" in tool
