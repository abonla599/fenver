"""Top avatar mounts only a scoped display-only profile; existing pages own writes."""
from pathlib import Path

UI = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"
CHAT = (UI / "ChatUi.kt").read_text()
PROFILE = (UI / "ProfileCenter.kt").read_text()
NAV = (UI / "ProfileCenterNavigation.kt").read_text()
SETTINGS = (UI / "SettingsUi.kt").read_text()


def test_profile_open_does_not_mount_settings_or_modify_chat():
    callback = CHAT.split("onOpenAccount = {", 1)[1].split("// ---------- v0.36.1", 1)[0]
    assert "drawerCurrent() && !voice.listening && settingsPage == null" in callback
    assert "synchronized(Prefs)" in callback
    assert ".find { it.userId == catalogIdentity.owner }" in callback
    assert "if (me != null && drawerCurrent())" in callback
    assert "stashIme()" in callback and "closeModelMenu()" in callback and "closeDrawer()" in callback
    assert "profileIdentity = ProfileCenterIdentity(" in callback
    for forbidden in ('settingsPage = "accounts"', "input =", "sessionId =", "messages =", "token", "homeRecommendationFocus ="):
        assert forbidden not in callback
    assert "val profileOpen = profileIdentity != null && settingsPage == null" in CHAT
    assert "if (displayedSettingsPage == null && displayedProfile != null && profileCurrent)" in CHAT
    assert "if (profileIdentity === displayedIdentity && avatarController.editor == null && settingsPage == null)" in CHAT
    assert "profileIdentity = null; profileDirectPage = null" in CHAT
    assert "Dialog(" not in PROFILE
    assert "dismissOnClickOutside = false, dismissOnBackPress = false" in CHAT
    assert "FenverTopBarAction(onClose)" in PROFILE
    assert "Box(Modifier.align(Alignment.CenterEnd))" in PROFILE
    assert "decorFitsSystemWindows = false" in CHAT and ".safeDrawingPadding()" in PROFILE
    assert "SettingsSheet(" not in PROFILE


def test_real_routes_and_display_only_identity():
    for route in ('Accounts("accounts")', 'Settings("")', 'Feedback("feedback")'):
        assert route in NAV
    for route in ("Accounts", "Settings", "Feedback"):
        assert f"onOpenRoute(ProfileCenterRoute.{route})" in PROFILE
    assert 'Text("管理或切换账号"' in PROFILE and 'title = "意见反馈"' in PROFILE
    assert '"accounts" -> AccountsPage(' in SETTINGS and '"feedback" -> FeedbackPage(' in SETTINGS
    assert "ProfileCenterIdentity(val name: String, val accountLabel: String)" in NAV
    assert "identity.name" in PROFILE and "identity.accountLabel" in PROFILE
    for forbidden in ("Api.", "Prefs.", "https://", "升级", "隐私政策", "服务条款"):
        assert forbidden not in PROFILE


def test_profile_origin_navigation_and_identity_guards():
    assert "profileIdentity by remember(navigationStore)" in CHAT
    assert "profileDirectPage by remember(navigationStore)" in CHAT
    assert "profileIdentity === displayedIdentity && avatarController.editor == null && drawerCurrent() && !voice.listening" in CHAT
    assert "profileDirectPage = route.settingsPage.takeIf { it.isNotEmpty() }" in CHAT
    assert "settingsPage = route.settingsPage" in CHAT
    assert "profileSettingsDestination(p, profileDirectPage," in CHAT
    assert "profileSettingsDestination(settingsPage, profileDirectPage, destination)" in CHAT
    assert CHAT.count("settingsPage = null; profileIdentity = null; profileDirectPage = null") == 2
    assert "if (!profileCurrent && profileIdentity === displayedProfile)" in CHAT
    assert 'onSettings = { profileIdentity = null; profileDirectPage = null; settingsPage = ""; closeDrawer() }' in CHAT
    assert "settingsPage == null && !profileOpen" in CHAT


def test_profile_blocks_late_home_keyboard_and_voice_actions():
    ime = CHAT.split("LaunchedEffect(fieldPending, keyboardUp)", 1)[1].split("val voiceHoldMod", 1)[0]
    assert "voice.listening || profileIdentity != null" in ime
    voice = CHAT.split("val voiceHoldMod = Modifier.voiceHold(", 1)[1].split("onFinish = {", 1)[0]
    assert "voiceCurrent(voiceOrigin) && profileIdentity == null" in voice
    assert "!voiceMode && profileIdentity == null" in voice
    assert "voice.listening || profileIdentity != null) return@start" in voice
    assert "gesturesEnabled = !voice.listening && !profileOpen" in CHAT

def test_profile_and_settings_share_opaque_window_for_rapid_route_switches():
    host = CHAT.split("if (accountPageHostVisible(", 1)[1].split("private fun Modifier.blockRecordingHistoryTouches", 1)[0]
    assert host.count("Dialog(") == 1
    assert "DisposableEffect(hostView)" in host and "setWindowAnimations(0)" in host
    assert "window.statusBarColor = android.graphics.Color.TRANSPARENT" in host
    assert "window.navigationBarColor = android.graphics.Color.TRANSPARENT" in host
    assert "isAppearanceLightStatusBars = false" in host
    assert "isAppearanceLightNavigationBars = false" in host
    assert "isNavigationBarContrastEnforced = false" not in host
    assert "Box(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background))" in host
    assert "Box(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background).safeDrawingPadding())" in host
    assert "scrim" not in host and "AnimatedContent" not in host
    assert "if (settingsPage == displayedSettingsPage && profileIdentity === displayedProfile && avatarController.editor == null)" in host
    assert "BackHandler(enabled = avatarController.editor == null)" in host
    assert "if (avatarController.editor != null) return@BackHandler" in host
    assert "if (p != null)" in host
    assert "else if (profileIdentity === displayedProfile && avatarController.editor == null)" in host

def test_account_details_avatar_editor_reuses_profile_host_and_live_owner():
    host = CHAT.split("if (accountPageHostVisible(", 1)[1].split("private fun Modifier.blockRecordingHistoryTouches", 1)[0]
    assert host.count("AvatarEditor(") == 1
    assert host.index("SettingsSheet(") < host.index("AvatarEditor(")
    assert "accountAvatarRouteAllowsEditing(displayedProfile != null, displayedSettingsPage)" in host
    assert 'settingsPage == "account-details" || (profilePresent && settingsPage == null)' in NAV
    assert "drawerCurrent() && !voice.listening" in host
    assert "avatarController.editable && !avatarController.loading && !avatarController.saving" in host
    assert "if (avatarRouteCurrent() && !voice.listening && avatarController.selectionCurrent(acceptedTicket))" in host
    assert "avatarController.saving" in host
    assert 'avatarController.editor == null && (mode == "login" || drawerCurrent())' in host

def test_nested_account_switch_preserves_details_origin():
    assert 'ACCOUNTS_FROM_DETAILS = "account-details/accounts"' in NAV
    assert 'currentPage == "account-details" && requested == "accounts" -> ACCOUNTS_FROM_DETAILS' in NAV
    assert 'currentPage == ACCOUNTS_FROM_DETAILS && requested == "" -> "account-details"' in NAV
    assert 'if (route == ACCOUNTS_FROM_DETAILS) "accounts" else route' in NAV
    assert "page = settingsContentPage(displayedSettingsPage)" in CHAT
