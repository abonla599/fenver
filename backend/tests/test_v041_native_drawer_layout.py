"""Source contracts for a bottom-anchored, border-free session drawer."""
import re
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
    assert "Column(Modifier.fillMaxSize().navigationBarsPadding().imePadding())" in DRAWER
    lazy = DRAWER.index("LazyColumn(Modifier.fillMaxWidth().weight(1f, fill = true)")
    end = block_end(DRAWER.index("{", lazy))
    assert DRAWER.index('item(key = "drawer-navigation")') < end
    assert DRAWER.index('item(key = "drawer-search")') < end
    assert DRAWER.index("items(list, key = { it.session_id })") < end
    footer = DRAWER.index("Prefs.username.ifBlank")
    assert footer > end, "account must not scroll away with the session list"
    assert '.clickable(role = Role.Button, onClick = { onSettings(); onClose() })' in DRAWER[end:footer]
    assert ".heightIn(min = 56.dp)" in DRAWER[end:footer]
    assert "Spacer(Modifier.height" not in DRAWER[end:footer]


def test_drawer_search_open_delete_and_modal_gesture_wiring_preserved():
    assert 'var search by remember { mutableStateOf("") }' in DRAWER
    assert "onValueChange = { search = it }" in DRAWER
    assert "val groupedListAll = remember(sessions)" in DRAWER
    assert "onOpen = { onOpen(s.session_id); onClose() }" in DRAWER
    assert "Api.deleteSession(target.session_id)" in DRAWER and "onDeleted(target.session_id)" in DRAWER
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
    # Only the original avatar has a colored background: the account row itself is transparent.
    assert footer.count(".background(") == 1
    assert ".background(scheme.primaryContainer, CircleShape)" in footer
    assert "color = scheme.primary" in footer and "color = scheme.onSurfaceVariant" in footer
    assert "FenverIcon(FenverIcon.Settings, xyz.fenever.assistant.nativeapp.theme.text3Color()" in footer
    row = DRAWER.split("private fun SessionDrawerRow(", 1)[1]
    assert ".then(if (active) Modifier.background(scheme.primaryContainer) else Modifier)" in row
