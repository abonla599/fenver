from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp"
SETTINGS = (ROOT / "ui/SettingsUi.kt").read_text()
CHAT = (ROOT / "ui/ChatUi.kt").read_text()
API = (ROOT / "Api.kt").read_text()


def test_logout_mount_and_exact_commit():
    assert "accountIdentity = catalogIdentity, accountHostCurrent = ::drawerCurrent" in CHAT
    body = SETTINGS.split("private fun AccountLogoutRow(", 1)[1].split("private fun AccountsPage(", 1)[0]
    assert "val tok = synchronized(Prefs)" in body
    assert "accountActions.claimLogout(Prefs.requestIdentity(), ref)" in body
    assert "activeTarget = true" in body
    assert "revokeThenForgetAccount({ stillCurrent(ref) }" in body
    assert "Api.logout(tok, accountIdentity)" in body and "Api.logout(tok)" not in body
    assert body.index("if (!stillCurrent(ref)) false") < body.index("Prefs.dropIdentity(ref.userId)") < body.index("onLoggedOut()")
    assert "DisposableEffect(accountActions) { onDispose { accountActions.dispose() } }" in body
    assert "mutableStateOf<LocalAccountRef?>(null)" in body
    assert 'title = { Text("退出登录？") }' in body
    assert body.index("confirming?.let { ref ->") < body.index("accountActions.claimLogout")
    assert "!stillCurrent(ref) || !accountActions.claimLogout" in body
    assert SETTINGS.count("AccountLogoutRow(") == 2  # unique account-detail entry plus declaration


def test_noncurrent_target_and_revoke_scope():
    body = SETTINGS.split("private fun AccountsPage(", 1)[1].split("/* ---------------- 角色设定页", 1)[0]
    assert "LocalAccountRef(x.userId, x.addedAt)" in body
    assert "activeTarget = false" in body
    assert "if (targetCurrent(target) && Prefs.switchTo(target.userId)) onSwitched()" in body
    before, after = body.split("confirming?.let { ticket ->", 1)
    assert "accountActions.requestRemoval(Prefs.requestIdentity(), target," in before
    assert "confirming == null && current()" in before
    assert "Prefs.readIdentities().map { LocalAccountRef(it.userId, it.addedAt) }" in before
    for mutation in ("Prefs.tokenFor(", "Prefs.dropIdentity(", "Api.logout(", "onTick()"):
        assert mutation not in before, f"confirmation opened before side effect: {mutation}"
    assert "remember(identity) { mutableStateOf<AccountRemovalConfirmation?>(null) }" in before
    assert 'title = { Text("移除本机账号？") }' in after
    assert 'ticket.displayName' in after and '不会删除服务器账号' in after
    assert '该账号其他设备可能需重新登录' in after
    assert "if (confirming !== ticket) return@TextButton" in after
    assert "val target = ticket.target" in after
    assert "val dead = synchronized(Prefs)" in after
    assert "if (!current() || !accountActions.claimRemoval(Prefs.requestIdentity(), ticket," in after
    assert "Prefs.readIdentities().map { LocalAccountRef(it.userId, it.addedAt) }" in after
    assert after.index("accountActions.claimRemoval") < after.index("return@TextButton", after.index("accountActions.claimRemoval")) < after.index("Prefs.tokenFor(target.userId)") < after.index("Prefs.dropIdentity(target.userId)") < after.index("Api.logout(dead, identity)")
    assert "accountActions.dismissRemoval(ticket)" in after
    assert "if (!current()) return@launch" in after
    assert "Api.logout(dead, identity)" in body and "Api.logout(dead)" not in body
    assert "catch (ce: CancellationException)" in body
    assert "Prefs.currentEntry()" not in body
    assert 'call("/v1/auth/logout", "POST", "{}", tokenOverride, expectedIdentity)' in API



def test_account_actions_keep_short_visible_labels_with_unique_target_semantics():
    helper = SETTINGS.split("private fun AccountMiniAction(", 1)[1].split("private fun AccountsPage(", 1)[0]
    assert "heightIn(min = 48.dp).widthIn(min = 48.dp)" in helper
    assert ".clickable(role = Role.Button, onClick = onClick)" in helper
    assert "contentDescription = description" in helper
    assert "Text(text," in helper and "Modifier.clearAndSetSemantics {}" in helper
    body = SETTINGS.split("private fun AccountsPage(", 1)[1].split("/* ---------------- 角色设定页", 1)[0]
    assert 'val accessibleAccount = "$displayName（第${i + 1}项）"' in body
    assert 'AccountMiniAction("切换", "切换账号：$accessibleAccount")' in body
    assert 'AccountMiniAction("移除", "移除本机账号：$accessibleAccount", danger = true)' in body
    assert 'if (isHere) SetValText("当前")' in body and 'SetMini("删除账号"' not in body


def test_top_level_settings_close_has_icon_only_accessible_action():
    bar = SETTINGS.split("private fun SetBar(", 1)[1].split("/* ---------------- 一行的积木", 1)[0]
    assert 'FenverTopBarAction(onClick = { onOpenPage(null) })' in bar
    assert 'FenverIcon(FenverIcon.Close' in bar
    assert 'contentDescription = "关闭设置"' in bar
    assert 'Text("关闭设置")' not in bar
