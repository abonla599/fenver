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
    assert body.index("if (!targetCurrent(target)) return@SetMini") < body.index("Prefs.dropIdentity(target.userId)")
    assert "Api.logout(dead, identity)" in body and "Api.logout(dead)" not in body
    assert "catch (ce: CancellationException)" in body
    assert "Prefs.currentEntry()" not in body
    assert 'call("/v1/auth/logout", "POST", "{}", tokenOverride, expectedIdentity)' in API
