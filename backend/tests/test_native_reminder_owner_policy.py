from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp"
SETTINGS = (ROOT / "ui/SettingsUi.kt").read_text()
REMINDERS = (ROOT / "Reminders.kt").read_text()
MAIN = (ROOT / "MainActivity.kt").read_text()


def test_reminder_edits_and_reads_original_mounted_owner_only():
    page = SETTINGS.split("private fun RemindersPage(",1)[1].split("/* reminderStatusCard",1)[0]
    assert "RemindersPage(accountIdentity, accountHostCurrent" in SETTINGS
    assert "authority.current(Prefs.requestIdentity(), ReminderStore.activeOwner())" in page
    assert "onDispose { authority.dispose() }" in page
    assert "ReminderStore.list(identity.owner)" in page
    assert "ReminderStore.add(identity.owner" in page
    assert "ReminderStore.cancel(identity.owner, r.id)" in page
    assert "if (!current() || r.owner != identity.owner)" in page
    assert "if (ReminderScheduler.schedule(ctx, item)) true" in page
    assert "ReminderStore.cancel(identity.owner, item.id)" in page
    assert "if (owner != expectedOwner || expectedOwner.isBlank()) return false" in REMINDERS
    assert "it.owner == expectedOwner && it.id == id" in REMINDERS
    assert "AtomicFile(file)" in REMINDERS


def test_logout_and_receiver_use_current_persisted_owner_without_fallback():
    assert 'ReminderStore.setOwner("")' in MAIN.split("onLoggedOut = {",1)[1]
    assert "ReminderStore.setOwner(Prefs.currentEntry()?.userId.orEmpty())" in MAIN
    for cls in ("class ReminderReceiver", "class BootReceiver"):
        receiver=REMINDERS.split(cls,1)[1]
        assert "Prefs.persistedReminderOwner(context)" in receiver
        assert "ReminderStore.activeOwner() != expectedOwner" in receiver
    assert "val delivered = granted && runCatching" in REMINDERS
    assert "else ReminderStore.markMissed(r)" in REMINDERS
    assert "ReminderStore.advance(r, now)" in REMINDERS
    assert "scheduleReminderAlarm(exactAllowed(ctx)" in REMINDERS
    assert "manager?.areNotificationsEnabled() ?: false" in REMINDERS


def test_reminder_status_distinguishes_delivery_from_alarm_timing():
    page = SETTINGS.split("private fun RemindersPage(", 1)[1].split("/* reminderStatusCard", 1)[0]
    assert 'ReminderStatusRow("提醒通知", notifGranted, "已开启", "通知权限、应用通知或提醒渠道未开启，无法收到提醒"' in page
    assert 'ReminderStatusRow("精准闹钟", exactOk, "已允许，仍可能受系统限制", "未允许，提醒可能延迟"' in page
    assert page.index('ReminderStatusRow("提醒通知"') < page.index('FormRow("提醒我什么"')
    assert 'Lifecycle.Event.ON_RESUME && current()' in page
    assert 'Settings.ACTION_APP_NOTIFICATION_SETTINGS' in page
    assert 'Settings.ACTION_REQUEST_SCHEDULE_EXACT_ALARM' in page


def test_reminder_status_copy_can_wrap_and_general_settings_does_not_claim_all_channels():
    row = SETTINGS.split("private fun ReminderStatusRow(", 1)[1].split("/** fmtReminderAt", 1)[0]
    assert 'Column(Modifier.weight(1f)' in row
    assert 'Text(if (granted) okText else badText' in row
    assert 'SetValText(' not in row
    assert 'maxLines' not in row
    assert 'SetMini("去设置", onClick = onGo)' in row
    assert 'SetValText(if (notifGranted) "提醒通知已开启" else "提醒通知未开启")' in SETTINGS
