"""Contracts for quieter Android component primitives without changing the shared palette."""
import re
from pathlib import Path

NATIVE = Path(__file__).resolve().parents[2] / (
    "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp"
)
COMPONENTS = (NATIVE / "ui/FenverComponents.kt").read_text(encoding="utf-8")
THEME = (NATIVE / "theme/Theme.kt").read_text(encoding="utf-8")


def part(start, end):
    return COMPONENTS.split(start, 1)[1].split(end, 1)[0]


def rgb(token):
    value = re.search(rf"val {token} = Color\(0xFF([0-9A-Fa-f]{{6}})\)", THEME).group(1)
    return tuple(int(value[i:i+2], 16) / 255 for i in (0, 2, 4))


def luminance(color):
    linear = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in color]
    return sum(v * weight for v, weight in zip(linear, (.2126, .7152, .0722)))


def contrast(first, second):
    low, high = sorted((luminance(first), luminance(second)))
    return (high + .05) / (low + .05)


def test_neutral_surfaces_derive_from_shared_theme_and_keep_readable_text():
    helper = part("internal fun neutralComponentSurface(", "fun FenverSurface(")
    assert "val gray = (color.red + color.green + color.blue) / 3f" in helper
    weights = re.search(r"channel \* (\.\d+)f \+ gray \* (\.\d+)f", helper)
    assert weights and "alpha = color.alpha" in helper
    source, neutral = map(float, weights.groups())
    assert source + neutral == 1 and neutral > .5
    for token in ("Surface", "Surface2"):
        base = rgb(token)
        gray = sum(base) / 3
        muted = tuple(v * source + gray * neutral for v in base)
        assert max(muted) - min(muted) < max(base) - min(base)
        assert contrast(muted, rgb("Text")) >= 4.5
        assert contrast(muted, rgb("Text2")) >= 4.5
    assert contrast(rgb("Accent"), rgb("BrandInk")) >= 4.5
    surface = part("fun FenverSurface(", "fun FenverRow(")
    assert "color: Color = neutralComponentSurface(MaterialTheme.colorScheme.surface)" in surface
    assert "border: BorderStroke? = null" in surface and "border = border" in surface
    assert "contentColor = ink" in surface and "scheme.onSurface else contentColorFor(color)" in surface


def test_buttons_and_fields_keep_parameters_real_input_and_focus_error_feedback():
    button = part("fun FenverButton(", "fun FenverTextField(")
    assert "kind == FenverButtonKind.Ghost -> Color.Transparent" in button
    assert "kind == FenverButtonKind.Primary -> scheme.primary" in button
    assert "else -> neutralComponentSurface(scheme.surfaceVariant)" in button
    assert "onClick = onClick" in button and "enabled = enabled" in button
    assert "heightIn(min = 48.dp)" in button and "role = Role.Button" in button
    assert "border =" not in button
    field = part("fun FenverTextField(", "fun FenverTopBar(")
    assert "isError -> scheme.error" in field and "enabled && focused -> scheme.primary" in field
    assert "else -> Color.Transparent" in field
    assert "defaultMinSize(minHeight = minHeight.coerceAtLeast(48.dp))" in field
    assert "BasicTextField(" in field and "onValueChange = onValueChange" in field
    assert "visualTransformation = visualTransformation" in field
    assert "KeyboardOptions(keyboardType = keyboardType, imeAction = imeAction)" in field


def test_action_slots_rows_and_sheets_keep_interaction_contracts():
    row = part("fun FenverRow(", "enum class FenverButtonKind")
    assert "defaultMinSize(minHeight = minHeight.coerceAtLeast(48.dp))" in row
    assert "if (divider)" in row and "outline.copy(alpha = .4f)" in row
    assert "trailing?.invoke()" in row
    action = part("fun FenverTopBarAction(", "fun FenverSheet(")
    assert "Modifier.size(48.dp)" in action and "clickable(role = Role.Button, onClick = onClick)" in action
    chip = part("fun FenverChip(", "fun FenverCard(")
    assert "minimumInteractiveComponentSize()" in chip and "this.selected = true" in chip
    assert "if (selected) scheme.primaryContainer else neutralComponentSurface" in chip
    assert ".border(" not in chip
    sheet = part("fun FenverSheet(", "fun FenverChip(")
    assert "if (inline)" in sheet and "FenverSheetShell(modifier, color, content)" in sheet
    assert "RoundedCornerShape(topStart = 24.dp, topEnd = 24.dp)" in sheet
    assert "pointerInput" not in sheet
