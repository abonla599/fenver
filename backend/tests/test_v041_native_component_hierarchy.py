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


def test_component_surfaces_use_original_theme_directly_and_keep_readable_text():
    # Component redesign may change spacing, shape and interaction, never derive a second
    # palette. These source mappings are the actual colors passed to Compose primitives.
    assert "neutralComponentSurface" not in COMPONENTS
    assert not re.search(r"Color\(0x[0-9a-fA-F]+\)", COMPONENTS)
    for token in ("Surface", "Surface2"):
        base = rgb(token)
        assert contrast(base, rgb("Text")) >= 4.5
        assert contrast(base, rgb("Text2")) >= 4.5
    assert contrast(rgb("Accent"), rgb("BrandInk")) >= 4.5
    surface = part("fun FenverSurface(", "fun FenverRow(")
    assert "color: Color = MaterialTheme.colorScheme.surface" in surface
    assert "border: BorderStroke? = null" in surface and "border = border" in surface
    assert "color = color," in surface
    topbar = part("fun FenverTopBar(", "fun FenverTopBarAction(")
    assert "background(MaterialTheme.colorScheme.surface)" in topbar
    assert re.search(r"if \(eyebrow != null\) Text\(eyebrow,[\s\S]*?color = MaterialTheme.colorScheme.primary", topbar)
    sheet = part("fun FenverSheet(", "fun FenverChip(")
    assert "color: Color = MaterialTheme.colorScheme.surface" in sheet
    card = part("fun FenverCard(", "fun BrandText(")
    assert "color: Color = MaterialTheme.colorScheme.surface" in card
    assert "border = null" in card


def test_buttons_and_fields_keep_parameters_real_input_and_focus_error_feedback():
    button = part("fun FenverButton(", "fun FenverTextField(")
    assert re.search(r"val background = if \(!enabled\) scheme.surfaceVariant else when \(kind\) \{\s*"
                     r"FenverButtonKind.Primary -> scheme.primary\s*"
                     r"FenverButtonKind.Secondary -> scheme.surfaceVariant\s*"
                     r"FenverButtonKind.Ghost -> Color.Transparent", button)
    assert re.search(r"val ink = if \(!enabled\) scheme.onSurfaceVariant else when \(kind\) \{\s*"
                     r"FenverButtonKind.Primary -> scheme.onPrimary\s*"
                     r"FenverButtonKind.Secondary -> scheme.onSurface\s*"
                     r"FenverButtonKind.Ghost -> scheme.primary", button)
    assert "ink.copy(alpha = if (enabled) 1f else 0.5f)" in button
    assert "onClick = onClick" in button and "enabled = enabled" in button
    assert "heightIn(min = 48.dp)" in button and "role = Role.Button" in button
    # Keep the button-only contrast improvement: only enabled secondary
    # controls receive the existing shared outline token; primary/ghost and
    # disabled controls remain borderless. Do not derive another palette.
    assert re.search(r"border = if \(?enabled && kind == FenverButtonKind.Secondary\)\s*"
                     r"BorderStroke\(1.dp, FenverTokens.ControlOutline\) else null", button)
    assert button.count("border =") == 1
    assert "val ControlOutline = Text3" in THEME
    assert contrast(rgb("Text3"), rgb("Surface2")) >= 3.0
    field = part("fun FenverTextField(", "fun FenverTopBar(")
    assert "isError -> scheme.error" in field and "enabled && focused -> scheme.primary" in field
    assert "else -> Color.Transparent" in field
    assert ".background(scheme.surfaceVariant, shape)" in field
    assert "textStyle = MaterialTheme.typography.bodyLarge.copy(color = scheme.onSurface)" in field
    assert "placeholderColor: Color = MaterialTheme.colorScheme.onSurfaceVariant" in field
    assert "color = placeholderColor" in field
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
    assert "if (selected) scheme.primaryContainer else scheme.surfaceVariant" in chip
    assert "color = if (selected) scheme.primary else scheme.onSurface" in chip
    assert ".border(" not in chip
    sheet = part("fun FenverSheet(", "fun FenverChip(")
    assert "if (inline)" in sheet and "FenverSheetShell(modifier, color, content)" in sheet
    assert "RoundedCornerShape(topStart = 24.dp, topEnd = 24.dp)" in sheet
    assert "pointerInput" not in sheet
