"""Guard the Android settings redesign: all entry routes/actions stay reachable."""
import re
from pathlib import Path

UI = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"
SETTINGS = (UI / "SettingsUi.kt").read_text(encoding="utf-8")
ROOT = SETTINGS.split("private fun SettingsList(", 1)[1].split("private fun serverDefaultOf(", 1)[0]


def test_settings_groups_keep_related_actions_and_destinations():
    groups = {name: body for name, body in re.findall(
        r'SetGroup\("([^"]+)"\)(.*?)(?=SetGroup\(|$)', ROOT, re.S)}
    assert list(groups) == ["模型与对话", "数据与存储", "任务与日程", "应用偏好", "关于"]
    actions = {
        "模型与对话": ("ModelPickRow(", 'onOpenPage("providers")', 'onOpenPage("persona")', "setSmartFollowUp("),
        "数据与存储": ("startExport(Prefs.lastSessionId)", 'onOpenPage("memory")', "confirmClearCache = true", '"/site/privacy.html"'),
        "任务与日程": ('onOpenPage("tasks")', 'onOpenPage("automations")', 'onOpenPage("schedule")', 'onOpenPage("reminders")'),
        "应用偏好": ("Prefs.hapticsEnabled", "openSystemNotificationSettings(appCtx)", 'onOpenPage("voice-input")'),
        "关于": ("Updater.attemptDownload", 'onOpenPage("feedback")', "onOpenUrl(ABOUT_REPO_URL)", "ABOUT_LICENSE"),
    }
    for group, expected in actions.items():
        assert "SetCard {" in groups[group]
        assert all(action in groups[group] for action in expected)
    assert set(re.findall(r'onOpenPage\("([^"]+)"\)', ROOT)) == {
        "account-details", "providers", "persona", "memory", "tasks", "automations", "schedule", "reminders", "voice-input", "feedback"
    }
    for duplicate in ('onOpenPage("accounts")', 'onRequireAuth("recover")', 'onRequireAuth("register")',
                      "AccountLogoutRow(", "FenverIcon.ServiceAddress"):
        assert duplicate not in ROOT
    assert ROOT.count('onOpenPage("feedback")') == 1
    assert ROOT.count('onOpenPage("automations")') == 1
    assert ROOT.count('onOpenPage("voice-input")') == 1
    assert 'if (accountCurrent()) onOpenPage("voice-input")' in groups["应用偏好"]
    assert '"automations" ->' in SETTINGS
    assert "if (accountCurrent()) onOpenUrl(accountIdentity.server.trimEnd('/') + \"/site/privacy.html\")" in ROOT
    privacy = Path(__file__).resolve().parents[2] / "backend/app/web/site/privacy.html"
    # The native entry uses the configured service's real, existing page.
    assert privacy.is_file()


def test_profile_and_drawer_enter_distinct_pages_of_same_settings_host():
    chat = (UI / "ChatUi.kt").read_text(encoding="utf-8")
    assert 'fun openSettingsCenter(page: String = "", fromDrawer: Boolean = false)' in chat
    assert "onOpenAccount = { openSettingsCenter(DIRECT_ACCOUNT_DETAILS) }" in chat
    assert "onSettings = { openSettingsCenter(fromDrawer = true) }" in chat
    assert "setSettingsPage(page)" in chat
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
    assert '.clickable(enabled = canEdit, role = Role.Button, onClickLabel = "编辑头像")' in page
    assert 'contentDescription = if (canEdit) "编辑头像" else "当前头像"' in page
    assert 'if (!avatar.editable || avatar.loading || avatar.saving) return@clickable' in page
    assert 'Text("编辑头像"' not in page
    assert "FenverIcon(FenverIcon.Edit" not in page
    assert "if (current()) onRefreshAvatar()" in page
    assert 'if (current()) onRequireAuth("recover")' in page
    assert 'if (current()) onRequireAuth("register")' in page
    assert 'if (current()) onOpenPage("accounts")' in page
    assert "AccountLogoutRow(identity, hostCurrent, onLoggedOut)" in page
    assert SETTINGS.count('onRequireAuth("register")') == 1
    assert SETTINGS.count('onRequireAuth("recover")') == 1
    for not_available in ('"邮箱"', '"年龄"', '"出生日期"', '"会员"'):
        assert not_available not in page
