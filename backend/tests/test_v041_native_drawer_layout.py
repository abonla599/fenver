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
    footer = DRAWER.index("// 独立底部操作")
    assert footer > end, "settings and new chat must not scroll away with the session list"
    actions = DRAWER[footer:DRAWER.index("pendingDelete?.let", footer)]
    assert actions.count("FenverSurface(") == 2
    assert actions.count(".heightIn(min = 48.dp)") == 2
    assert "onClick = onSettings" in actions and "onSettings(); onClose()" not in actions
    assert "onClick = onNewChat," in actions
    assert ".heightIn(min = 56.dp)" in actions
    assert "Spacer(Modifier.height" not in actions
    assert DRAWER.count("onClick = onNewChat,") == 1
    assert DRAWER.count('Text("新对话",') == 1
    assert actions.index('Text("设置",') < actions.index('Text("新对话",')
    assert "Prefs.username" not in DRAWER



def test_drawer_search_open_delete_and_modal_gesture_wiring_preserved():
    assert 'var search by remember { mutableStateOf("") }' in DRAWER
    assert "onValueChange = { search = it }" in DRAWER
    assert "val groupedListAll = remember(sessions)" in DRAWER
    assert "onOpen = { onOpen(s.session_id); onClose() }" in DRAWER
    assert "onPrepareDelete(s.session_id)" in DRAWER
    assert "onDeleteConfirmed(target)" in DRAWER and "Api.deleteSession(" not in DRAWER
    assert "Api.deleteSession(ticket.sessionId, requestScope)" in CHAT
    assert "sessionCatalog.completeDelete(ticket, sessions, Prefs.requestIdentity())" in CHAT
    assert "combinedClickable(role = Role.Button, onClick = onOpen, onLongClick = onActions)" in DRAWER
    assert ".semantics { selected = active }" in DRAWER
    assert ".clickable(role = Role.Button, onClick = onDelete)" in DRAWER
    assert "pendingDelete = onPrepareDelete(id)" in DRAWER
    assert "if (confirmedArchive == null) pendingDelete = onPrepareDelete(s.session_id)" in DRAWER
    assert "onRefreshSessions()" in DRAWER and "Api.listSessions(" not in DRAWER
    assert "gesturesEnabled = !voice.listening" in CHAT
    assert 'onSettings = { openSettingsCenter(fromDrawer = true) }' in CHAT



def test_drawer_uses_original_color_roles_not_desaturated_new_palette():
    assert not re.search(r"Color\(0x[0-9a-fA-F]+\)", DRAWER)
    assert "placeholderColor = xyz.fenever.assistant.nativeapp.theme.text3Color()" in DRAWER
    assert re.search(r'Text\("会话",[\s\S]*?color = scheme.onSurface,', DRAWER)
    assert re.search(r'Text\(label,[\s\S]*?color = xyz.fenever.assistant.nativeapp.theme.text3Color\(\)', DRAWER)
    footer = DRAWER.split("// 独立底部操作", 1)[1].split("pendingDelete?.let", 1)[0]
    # Two independent shared buttons, no full row tint, divider or nested click action.
    assert footer.count("FenverSurface(") == 2 and ".background(" not in footer
    assert "color = scheme.secondaryContainer, border = null, shape = RoundedCornerShape(24.dp)" in footer
    assert "color = scheme.primary, border = null, shape = RoundedCornerShape(24.dp)" in footer
    assert "FenverIcon(FenverIcon.Settings, scheme.onSecondaryContainer, Modifier.size(22.dp))" in footer
    assert "FenverIcon(FenverIcon.Edit, scheme.onPrimary, Modifier.size(22.dp))" in footer
    assert "color = scheme.onSecondaryContainer," in footer and "color = scheme.onPrimary," in footer
    assert "FenverIcon.Profile" not in footer
    assert 'Text("设置", style = MaterialTheme.typography.labelLarge' in footer
    assert 'Text("新对话", style = MaterialTheme.typography.labelLarge' in footer
    assert ".clickable(" not in footer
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
    assert contrast("Accent", "Surface") >= 3.0  # accent action and profile contrast with their surfaces

    icons = (UI / "Icons.kt").read_text()
    gear = icons.split("private fun DrawScope.drawSettings(", 1)[1].split("/** 账户图标", 1)[0]
    assert "repeat(6)" in gear and "gear.close()" in gear and "drawCircle(" in gear
    profile = icons.split("private fun DrawScope.drawProfile(", 1)[1].split("/** 模型服务", 1)[0]
    assert "drawCircle(" in profile and "shoulders" in profile and "cubicTo(" in profile


def test_compact_chat_navigation_keeps_account_and_model_accessible():
    top = CHAT.split("private fun ChatTopNavigation(", 1)[1].split("/* ---------------- 输入卡", 1)[0]
    top_call = CHAT.split("                ChatTopNavigation(", 1)[1]
    transition = "\n                AnimatedContent("
    assert transition in top_call
    wire = top_call.split(transition, 1)[0]
    assert "sessionTitle = topTitle" in wire
    assert 'accountName = Prefs.username.ifBlank { "未登录" }' in wire
    assert 'onChooseModel = { modelMenuOpen = true; attachOpen = false; modelMenuGeneration++ }' in wire
    assert 'settingsPage = "accounts"' not in wire
    assert "onOpenAccount = { openSettingsCenter(DIRECT_ACCOUNT_DETAILS) }" in wire
    opener = CHAT.split('fun openSettingsCenter(page: String = "", fromDrawer: Boolean = false)', 1)[1].split("setSettingsPage(page)", 1)[0]
    assert "!drawerCurrent() || voice.listening || settingsPage != null" in opener
    assert "Prefs.readIdentities()" in opener and ".find { it.userId == catalogIdentity.owner }" in opener
    assert "onOpenDrawer = { scope.launch { drawerState.open() } }" in wire
    assert "Modifier.fillMaxWidth().heightIn(min = 56.dp).background(scheme.surface)" in top
    assert "Column(" not in top
    assert top.index("FenverTopBarAction(onOpenDrawer)") < top.index('Text("Fenver",') < top.index("FenverTopBarAction(onOpenAccount)")
    assert 'contentDescription = "打开会话列表，当前会话：$sessionTitle"' in top
    assert 'contentDescription = "Fenver，切换模型：$modelName"' in top
    assert "heightIn(min = 48.dp)" in top and "role = Role.Button, onClick = onChooseModel" in top
    assert "FenverIcon(FenverIcon.ChevronDown" in top
    assert 'contentDescription = "打开账户：$accountName"' in top
    assert ".background(scheme.primary, CircleShape)" in top
    assert "FenverIcon(FenverIcon.Profile, scheme.onPrimary, Modifier.size(24.dp))" in top
    assert "currentTitle = topTitle," in CHAT and "Text(currentTitle," in DRAWER
    assert "升级" not in top + wire and "临时" not in top + wire
    components = (UI / "FenverComponents.kt").read_text()
    action = components.split("fun FenverTopBarAction(", 1)[1].split("fun FenverSheet(", 1)[0]
    assert "Modifier.size(48.dp).clip(CircleShape).clickable(role = Role.Button" in action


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
    assert main.count("safeDrawingPadding()") == 1
    # Separate opaque account-page window consumes its own safe insets, never the
    # chat/drawer viewport's. The profile branch consumes insets in ProfileCenter.
    account_host = chat.split("if (accountPageHostVisible(", 1)[1].split("private fun Modifier.blockRecordingHistoryTouches", 1)[0]
    assert account_host.count("safeDrawingPadding()") == 1
    assert "background(MaterialTheme.colorScheme.background).safeDrawingPadding()" in account_host
    assert chat.count("safeDrawingPadding()") == 2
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
        (1, "Box(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background).safeDrawingPadding()) {\n                SettingsSheet(", "Box(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background)) {\n                SettingsSheet("),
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


def test_archive_uses_verified_catalogue_and_open_drawer_owner_only():
    assert "remember(searchIdentity)" in DRAWER
    assert "archive.visible(tick, item.session_id, kw.isNotEmpty(), archivedOnly)" in DRAWER
    assert "archive.finishRead(ticket, ids)" in DRAWER
    assert "archive.finishRead(ticket, null)" in DRAWER
    assert "archive.finishMutation(intent)" in DRAWER
    assert "onWriteArchive(id, intent.archived)" in DRAWER
    assert "drawerState.currentValue == DrawerValue.Open && drawerTick == archiveTick" in CHAT
    assert "Api.listSessionArchive(catalogIdentity, archiveCurrent)" in CHAT
    assert "Api.setSessionArchive(id, archived, catalogIdentity, archiveCurrent)" in CHAT
