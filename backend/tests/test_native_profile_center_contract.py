"""One owner-scoped host, direct profile for avatar and settings root for drawer gear."""
from pathlib import Path

UI = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"
CHAT = (UI / "ChatUi.kt").read_text(encoding="utf-8")
NAV = (UI / "ProfileCenterNavigation.kt").read_text(encoding="utf-8")
SETTINGS = (UI / "SettingsUi.kt").read_text(encoding="utf-8")
HOST = CHAT.split("if (accountPageHostVisible(", 1)[1].split("private fun Modifier.blockRecordingHistoryTouches", 1)[0]


def test_avatar_and_gear_enter_same_host_at_distinct_routes_without_mutating_chat():
    assert "onOpenAccount = { openSettingsCenter(DIRECT_ACCOUNT_DETAILS) }" in CHAT
    assert "onSettings = { openSettingsCenter(fromDrawer = true) }" in CHAT
    # Inspect the complete helper, including the synchronized current account guard.
    callback = CHAT.split('fun openSettingsCenter(page: String = "", fromDrawer: Boolean = false)', 1)[1].split("setSettingsPage(page)", 1)[0]
    assert "!drawerCurrent() || voice.listening || settingsPage != null || avatarController.editor != null" in callback
    assert "synchronized(Prefs)" in callback
    assert ".find { it.userId == catalogIdentity.owner }" in callback
    assert "if (me == null || !drawerCurrent()) return" in callback
    assert "stashIme()" in callback and "closeModelMenu()" in callback and "closeDrawer()" in callback
    assert "if (!fromDrawer || drawerState.currentValue != DrawerValue.Open ||" in callback
    assert "drawerState.targetValue != DrawerValue.Open) closeDrawer()" in callback
    for forbidden in ("input =", "sessionId =", "messages =", "token", "homeRecommendationFocus ="):
        assert forbidden not in callback
    for removed in ("ProfileCenter(", "profileIdentity", "profileDirectPage", "profileOpen"):
        assert removed not in CHAT
    assert not (UI / "ProfileCenter.kt").exists()


def test_routes_preserve_existing_shortcuts_and_no_duplicate_state():
    for name, page in (("onMemory", "memory"), ("onTasks", "tasks"), ("onModelService", "providers")):
        assert f'{name} = {{ openSettingsCenter("{page}") }}' in CHAT
    assert 'if (settingsPage == null) setSettingsPage("providers")' in CHAT
    assert '"accounts" -> AccountsPage(' in SETTINGS and '"feedback" -> FeedbackPage(' in SETTINGS
    assert '"account-details" -> AccountDetailsPage(' in SETTINGS
    assert "internal class SettingsRoute(val page: String)" in NAV
    assert "var settingsRoute by remember(navigationStore)" in CHAT
    assert "derivedStateOf { settingsRoute?.page }" in CHAT
    assert "settingsRoute = page?.let { SettingsRoute(it) }" in CHAT
    assert "if (!settingsOwnerCurrent && settingsRoute === displayedRoute)" in CHAT
    assert "settingsRoute === displayedRoute && avatarController.editor == null && drawerCurrent()" in HOST


def test_settings_blocks_late_home_keyboard_and_voice_actions():
    ime = CHAT.split("LaunchedEffect(fieldPending, keyboardUp)", 1)[1].split("val voiceHoldMod", 1)[0]
    assert "voice.listening || settingsPage != null" in ime
    voice = CHAT.split("val voiceHoldMod = Modifier.voiceHold(", 1)[1].split("onFinish = {", 1)[0]
    assert "voiceCurrent(voiceOrigin) && settingsPage == null" in voice
    assert "!voiceMode && settingsPage == null" in voice
    assert "voice.listening || voice.finalizing || settingsPage != null) return@start" in voice
    assert "gesturesEnabled = !voice.listening && settingsPage == null" in CHAT


def test_settings_share_one_opaque_window_for_rapid_route_switches():
    assert HOST.count("Dialog(") == 1 and HOST.count("SettingsSheet(") == 1
    assert "DisposableEffect(hostView)" in HOST and "setWindowAnimations(0)" in HOST
    assert "window.statusBarColor = android.graphics.Color.TRANSPARENT" in HOST
    assert "window.navigationBarColor = android.graphics.Color.TRANSPARENT" in HOST
    assert "isAppearanceLightStatusBars = false" in HOST
    assert "isAppearanceLightNavigationBars = false" in HOST
    assert "isNavigationBarContrastEnforced = false" not in HOST
    assert "dismissOnClickOutside = false, dismissOnBackPress = false" in HOST
    assert "decorFitsSystemWindows = false" in HOST
    assert "Box(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background).safeDrawingPadding())" in HOST
    assert "scrim" not in HOST and "AnimatedContent" not in HOST
    assert "BackHandler(enabled = avatarController.editor == null)" in HOST
    assert "if (avatarController.editor != null || settingsRoute !== displayedRoute) return@BackHandler" in HOST
    assert "setSettingsPage(settingsBackDestination(displayedRoute.page))" in HOST
    assert "if (destination == null) settingsBackDestination(displayedRoute.page)" in HOST


def test_account_details_avatar_editor_reuses_settings_host_and_live_owner():
    assert HOST.count("AvatarEditor(") == 1
    assert HOST.index("SettingsSheet(") < HOST.index("AvatarEditor(")
    assert "accountAvatarRouteAllowsEditing(displayedRoute.page) && drawerCurrent()" in HOST
    assert 'settingsPage == "account-details"' in NAV
    assert "avatarController.editable && !avatarController.loading && !avatarController.saving" in HOST
    assert "if (avatarRouteCurrent() && !voice.listening && avatarController.selectionCurrent(acceptedTicket))" in HOST
    assert 'avatarController.editor == null && (mode == "login" || drawerCurrent())' in HOST


def test_nested_account_switch_preserves_details_origin():
    assert 'ACCOUNTS_FROM_DETAILS = "account-details/accounts"' in NAV
    assert 'currentPage == "account-details" && requested == "accounts" -> ACCOUNTS_FROM_DETAILS' in NAV
    assert 'currentPage == ACCOUNTS_FROM_DETAILS && requested == "" -> "account-details"' in NAV
    assert 'ACCOUNTS_FROM_DETAILS, ACCOUNTS_FROM_DIRECT -> "accounts"' in NAV
    assert 'DIRECT_ACCOUNT_DETAILS -> "account-details"' in NAV
    assert 'currentPage == DIRECT_ACCOUNT_DETAILS && requested == "" -> null' in NAV
    assert 'currentPage == ACCOUNTS_FROM_DIRECT && requested == "" -> DIRECT_ACCOUNT_DETAILS' in NAV
    assert "page = settingsContentPage(displayedRoute.page)" in CHAT
