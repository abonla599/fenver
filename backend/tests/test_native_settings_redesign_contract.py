"""Guard the Android settings redesign: all entry routes/actions stay reachable."""
import re
from pathlib import Path

UI = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"
SETTINGS = (UI / "SettingsUi.kt").read_text(encoding="utf-8")
ROOT = SETTINGS.split("private fun SettingsList(", 1)[1].split("private fun serverDefaultOf(", 1)[0]


def test_settings_groups_keep_related_actions_and_destinations():
    groups = {name: body for name, body in re.findall(
        r'SetGroup\("([^"]+)"\)(.*?)(?=SetGroup\(|$)', ROOT, re.S)}
    assert list(groups) == ["账户", "模型", "对话与记忆", "任务与日程", "应用偏好", "关于"]
    actions = {
        "账户": ('onOpenPage("accounts")', 'onRequireAuth("recover")'),
        "模型": ("ModelPickRow(", 'onOpenPage("providers")'),
        "对话与记忆": ('onOpenPage("persona")', "startExport(Prefs.lastSessionId)", 'onOpenPage("memory")'),
        "任务与日程": ('onOpenPage("tasks")', 'onOpenPage("schedule")', 'onOpenPage("reminders")'),
        "应用偏好": ("Prefs.hapticsEnabled", "setSmartFollowUp(", "openSystemNotificationSettings(appCtx)", "confirmClearCache = true"),
        "关于": ("Updater.attemptDownload", 'onOpenPage("feedback")', "onOpenUrl(ABOUT_REPO_URL)", "ABOUT_LICENSE", "hostOf(Prefs.baseUrl)", "AccountLogoutRow(accountIdentity, accountHostCurrent, onLoggedOut)"),
    }
    for group, expected in actions.items():
        assert "SetCard {" in groups[group]
        assert all(action in groups[group] for action in expected)
    assert set(re.findall(r'onOpenPage\("([^"]+)"\)', ROOT)) == {
        "accounts", "account-details", "providers", "persona", "memory", "tasks", "schedule", "reminders", "feedback"
    }


def test_profile_and_drawer_continue_to_enter_the_real_settings_page():
    profile = (UI / "ProfileCenter.kt").read_text(encoding="utf-8")
    nav = (UI / "ProfileCenterNavigation.kt").read_text(encoding="utf-8")
    chat = (UI / "ChatUi.kt").read_text(encoding="utf-8")
    assert "onOpenRoute(ProfileCenterRoute.Settings)" in profile
    assert 'Settings("")' in nav
    assert "settingsPage = route.settingsPage" in chat
    assert 'settingsPage = ""; closeDrawer()' in chat
    assert "SettingsSheet(" in chat and "SettingsList(onOpenPage" in SETTINGS
    assert "scrollByPage.getOrPut(page)" in SETTINGS
    assert "widthIn(max = 560.dp).fillMaxWidth()" in SETTINGS


def test_account_details_uses_current_identity_and_shared_avatar_only():
    assert "val hasAccount = me != null" in ROOT
    assert 'if (accountCurrent()) onOpenPage("account-details")' in ROOT
    assert "onClick = openAccountDetails" in ROOT
    assert "if (hasAccount && accountAvatar.display.hasGraphic)" in ROOT
    assert '"account-details" -> AccountDetailsPage(' in SETTINGS
    assert '"account-details" to "账号资料"' in SETTINGS
    page = SETTINGS.split("private fun AccountDetailsPage(", 1)[1].split("private fun AccountLogoutRow(", 1)[0]
    assert "if (current()) Prefs.readIdentities().firstOrNull { it.userId == identity.owner } else null" in page
    assert "?: return" in page and "AccountPageAuthority(identity)" in page
    assert "AvatarArt(avatar.display" in page and "if (current()) onEditAvatar()" in page
    assert "if (current()) onRefreshAvatar()" in page
    assert 'if (current()) onRequireAuth("recover")' in page
    assert 'if (current()) onRequireAuth("register")' in page
    assert 'if (current()) onOpenPage("accounts")' in page
    assert "AccountLogoutRow(identity, hostCurrent, onLoggedOut)" in page
    for not_available in ('"邮箱"', '"年龄"', '"出生日期"', '"会员"'):
        assert not_available not in page
