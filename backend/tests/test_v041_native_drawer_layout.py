"""Source contracts for a bottom-anchored, border-free session drawer."""
import re
import pytest
from pathlib import Path

UI = Path(__file__).resolve().parents[2] / (
    "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"
)
DRAWER = (UI / "SessionListUi.kt").read_text(encoding="utf-8")
CHAT = (UI / "ChatUi.kt").read_text(encoding="utf-8")


def block_end(start):
    depth = 0
    for i in range(start, len(DRAWER)):
        if DRAWER[i] == "{":
            depth += 1
        elif DRAWER[i] == "}":
            depth -= 1
            if depth == 0:
                return i
    raise AssertionError("drawer layout block did not close")


def test_drawer_has_soft_outer_shape_and_no_full_or_horizontal_rule():
    assert "RoundedCornerShape(topEnd = 24.dp, bottomEnd = 24.dp)" in DRAWER
    assert "Modifier.width(drawerW).fillMaxHeight().shadow(8.dp, drawerShape, clip = false)" in DRAWER
    shell = DRAWER.split("val drawerShape =", 1)[1].split("Column(Modifier.fillMaxSize()", 1)[0]
    assert "border = null" in shell and "shape = drawerShape" in shell
    assert "color = scheme.surface" in shell
    assert "neutralComponentSurface" not in DRAWER
    # Inactive and active rows may not restore the old hard rectangular boundary or marker.
    assert "BorderStroke" not in DRAWER and ".border(" not in DRAWER
    assert ".height(1.dp)" not in DRAWER


def test_footer_is_outside_weighted_scroll_and_uses_system_insets():
    assert "Column(Modifier.fillMaxSize().safeDrawingPadding())" in DRAWER
    lazy = DRAWER.index("LazyColumn(Modifier.fillMaxWidth().weight(1f, fill = true)")
    end = block_end(DRAWER.index("{", lazy))
    assert DRAWER.index('item(key = "drawer-navigation")') < end
    assert DRAWER.index('item(key = "drawer-search")') < end
    assert DRAWER.index("items(list, key = { it.session_id })") < end
    footer = DRAWER.index("Prefs.username.ifBlank")
    assert footer > end, "account must not scroll away with the session list"
    assert '.clickable(role = Role.Button, onClickLabel = "打开账户设置",' in DRAWER[end:footer]
    assert 'onClick = { onSettings(); onClose() })' in DRAWER[end:footer]
    assert ".heightIn(min = 56.dp)" in DRAWER[end:footer]
    assert "Spacer(Modifier.height" not in DRAWER[end:footer]


def test_drawer_search_open_delete_and_modal_gesture_wiring_preserved():
    assert 'var search by remember { mutableStateOf("") }' in DRAWER
    assert "onValueChange = { search = it }" in DRAWER
    assert "val groupedListAll = remember(sessions)" in DRAWER
    assert "onOpen = { onOpen(s.session_id); onClose() }" in DRAWER
    assert "onPrepareDelete(s.session_id)" in DRAWER
    assert "onDeleteConfirmed(target)" in DRAWER and "Api.deleteSession(" not in DRAWER
    assert "Api.deleteSession(ticket.sessionId, requestScope)" in CHAT
    assert "sessionCatalog.completeDelete(ticket, sessions, Prefs.requestIdentity())" in CHAT
    assert "combinedClickable(role = Role.Button, onClick = onOpen, onLongClick = onDelete)" in DRAWER
    assert ".semantics { selected = active }" in DRAWER
    assert "onRefreshSessions()" in DRAWER and "Api.listSessions(" not in DRAWER
    assert "gesturesEnabled = !voice.listening" in CHAT
    assert 'onSettings = { settingsPage = ""; closeDrawer() }' in CHAT



def test_drawer_uses_original_color_roles_not_desaturated_new_palette():
    assert not re.search(r"Color\(0x[0-9a-fA-F]+\)", DRAWER)
    assert "placeholderColor = xyz.fenever.assistant.nativeapp.theme.text3Color()" in DRAWER
    assert re.search(r'Text\("会话",[\s\S]*?color = scheme.onSurface,', DRAWER)
    assert re.search(r'Text\(label,[\s\S]*?color = xyz.fenever.assistant.nativeapp.theme.text3Color\(\)', DRAWER)
    footer = DRAWER.split("// 独立底部账号入口", 1)[1].split("pendingDelete?.let", 1)[0]
    # Only the circular avatar and right-hand pill have colored backgrounds;
    # the account row itself remains transparent and border-free.
    assert footer.count(".background(") == 2
    assert ".background(scheme.primary, CircleShape)" in footer
    assert "FenverIcon(FenverIcon.Profile, scheme.onPrimary, Modifier.size(26.dp))" in footer
    assert ".background(scheme.secondaryContainer, RoundedCornerShape(16.dp))" in footer
    assert "FenverIcon(FenverIcon.Settings, scheme.onSecondaryContainer, Modifier.size(22.dp))" in footer
    assert "color = scheme.onSurface," in footer and "color = scheme.onSecondaryContainer," in footer
    assert "Prefs.username.take(1)" not in footer
    assert 'Text("设置", style = MaterialTheme.typography.labelLarge' in footer
    assert footer.count(".clickable(") == 1 and footer.count(".heightIn(min = 48.dp)") == 1
    row = DRAWER.split("private fun SessionDrawerRow(", 1)[1]
    assert ".then(if (active) Modifier.background(scheme.primaryContainer) else Modifier)" in row


def test_drawer_footer_icon_contrast_uses_canonical_theme_colors():
    theme = (UI.parent / "theme/Theme.kt").read_text()
    tokens = dict(re.findall(r"val (\w+) = Color\(0xFF([0-9A-Fa-f]{6})\)", theme))

    def luminance(hex_color):
        rgb = [int(hex_color[i:i + 2], 16) / 255 for i in range(0, 6, 2)]
        linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
        return sum(c * w for c, w in zip(linear, (0.2126, 0.7152, 0.0722)))

    def contrast(a, b):
        x, y = sorted((luminance(tokens[a]), luminance(tokens[b])))
        return (y + 0.05) / (x + 0.05)

    # The footer uses existing semantic color roles, not a new palette.
    for role in ("primary = FenverTokens.Accent", "onPrimary = FenverTokens.BtnPrimaryInk",
                 "val BtnPrimaryInk = BrandInk", "secondaryContainer = FenverTokens.Surface3",
                 "onSecondaryContainer = FenverTokens.Text"):
        assert role in theme
    assert contrast("Accent", "BrandInk") >= 4.5  # profile over circular avatar
    assert contrast("Surface3", "Text") >= 4.5    # gear and visible Settings label
    assert contrast("Accent", "Surface") >= 3.0  # avatar contrasts with drawer itself

    icons = (UI / "Icons.kt").read_text()
    gear = icons.split("private fun DrawScope.drawSettings(", 1)[1].split("/** 账户图标", 1)[0]
    assert "repeat(6)" in gear and "gear.close()" in gear and "drawCircle(" in gear
    profile = icons.split("private fun DrawScope.drawProfile(", 1)[1].split("/** 模型服务", 1)[0]
    assert "drawCircle(" in profile and "shoulders" in profile and "cubicTo(" in profile


def assert_edge_to_edge(activity, chat, drawer, auth, voice, manifest):
    # Enable system-managed transparent bars, not a fake strip above the drawer.
    assert "enableEdgeToEdge(" in activity
    assert activity.index("enableEdgeToEdge(") < activity.index("setContent {")
    assert "SystemBarStyle.dark(Color.TRANSPARENT)" in activity
    assert "navigationBarStyle = SystemBarStyle.auto(" in activity
    assert "darkScrim = Color.TRANSPARENT" in activity and "detectDarkMode = { true }" in activity
    assert "isNavigationBarContrastEnforced = false" not in activity
    assert 'android:windowSoftInputMode="adjustResize"' in manifest
    # Modal surface is full-window, safe area belongs only to the inner content.
    modal = chat.split("ModalNavigationDrawer(", 1)[1].split("// ---------- 顶栏", 1)[0]
    drawer_part, main = modal.split("    ) {", 1)
    assert "safeDrawingPadding()" not in drawer_part
    assert "gesturesEnabled = !voice.listening" in drawer_part
    safe_box = "Box(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background).safeDrawingPadding())"
    assert safe_box in main and safe_box in auth
    assert main.count("safeDrawingPadding()") == 1 and chat.count("safeDrawingPadding()") == 1
    outer = drawer.split("val drawerShape =", 1)[1].split("Column(Modifier.fillMaxSize()", 1)[0]
    assert "fillMaxHeight()" in outer and "shape = drawerShape" in outer
    assert "safeDrawingPadding()" not in outer and "navigationBarsPadding()" not in outer
    assert "Column(Modifier.fillMaxSize().safeDrawingPadding())" in drawer
    assert drawer.count("safeDrawingPadding()") == 1
    assert "val imeInsets = WindowInsets.ime" in chat
    assert "derivedStateOf(structuralEqualityPolicy()) { imeInsets.getBottom(density) > 0 }" in chat
    assert "val keyboardUp = imeKeyboardUp || frameKeyboardUp" in chat
    assert ".imePadding()" not in chat  # IME already consumed once by the root safe drawing viewport
    assert "?.getInsetsIgnoringVisibility(WindowInsetsCompat.Type.systemBars())?.bottom ?: 0" in voice
    assert "(loc[1] + root.height) - frame.bottom - systemBottom > root.height / 5" in voice


def test_edge_to_edge_keeps_activity_bars_visible_and_content_safe():
    activity = (UI.parent / "MainActivity.kt").read_text()
    auth = (UI / "AuthUi.kt").read_text()
    voice = (UI / "VoiceUi.kt").read_text()
    manifest = (Path(__file__).resolve().parents[2] / "android-native/app/src/main/AndroidManifest.xml").read_text()
    args = (activity, CHAT, DRAWER, auth, voice, manifest)
    assert_edge_to_edge(*args)
    for index, before, after in (
        (0, "enableEdgeToEdge(", "notEdgeToEdge("),
        (0, "SystemBarStyle.auto(", "SystemBarStyle.dark("),
        (0, "darkScrim = Color.TRANSPARENT", "darkScrim = Color.BLACK"),
        (1, "background(MaterialTheme.colorScheme.background).safeDrawingPadding()", "safeDrawingPadding().background(MaterialTheme.colorScheme.background)"),
        (1, "ModalNavigationDrawer(", "ModalNavigationDrawer(modifier = Modifier.safeDrawingPadding(),"),
        (1, "imeKeyboardUp || frameKeyboardUp", "imeKeyboardUp"),
        (1, "derivedStateOf(structuralEqualityPolicy()) { imeInsets.getBottom(density) > 0 }", "mutableStateOf(true)"),
        (1, "LazyColumn(Modifier.fillMaxWidth()", "LazyColumn(Modifier.fillMaxWidth().imePadding()"),
        (2, "fillMaxHeight().shadow", "fillMaxHeight().safeDrawingPadding().shadow"),
        (2, "Column(Modifier.fillMaxSize().safeDrawingPadding())", "Column(Modifier.fillMaxSize())"),
        (3, "background(MaterialTheme.colorScheme.background).safeDrawingPadding()", "background(MaterialTheme.colorScheme.background)"),
        (4, "frame.bottom - systemBottom >", "frame.bottom >"),
        (5, 'android:windowSoftInputMode="adjustResize"', 'android:windowSoftInputMode="adjustPan"'),
    ):
        broken = list(args)
        assert before in broken[index]
        broken[index] = broken[index].replace(before, after, 1)
        with pytest.raises(AssertionError):
            assert_edge_to_edge(*broken)
