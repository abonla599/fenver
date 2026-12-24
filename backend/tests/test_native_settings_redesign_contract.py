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
        "关于": ("Updater.attemptDownload", 'onOpenPage("feedback")', "onOpenUrl(ABOUT_REPO_URL)", "ABOUT_LICENSE", "hostOf(Prefs.baseUrl)", "revokeThenForgetAccount"),
    }
    for group, expected in actions.items():
        assert "SetCard {" in groups[group]
        assert all(action in groups[group] for action in expected)
    assert set(re.findall(r'onOpenPage\("([^"]+)"\)', ROOT)) == {
        "accounts", "providers", "persona", "memory", "tasks", "schedule", "reminders", "feedback"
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
