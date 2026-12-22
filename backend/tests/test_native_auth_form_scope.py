from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp"
AUTH = (ROOT / "ui/AuthUi.kt").read_text()
API = (ROOT / "Api.kt").read_text()


def test_auth_form_lease_and_accepted_identity_commit():
    assert "AuthFormAuthority(Prefs.requestIdentity())" in AUTH
    assert "onDispose { authority.dispose() }" in AUTH
    body = AUTH.split("suspend fun afterAuth(", 1)[1].split("fun failLike", 1)[0]
    assert body.index("if (!current(lease)) return") < body.index("Prefs.addIdentity(res)") < body.index("onAuthed()")
    assert "val accepted = Prefs.requestIdentity()" in body
    assert "Api.logout(dead, accepted)" in body and "Api.me(accepted)" in body
    assert "Prefs.requestIdentity() == accepted && info.user_id == accepted.owner" in body
    assert "authority.finish(lease)" in body


def test_login_register_recovery_capture_fields_and_scope_every_request():
    for start, end, call in (
        ("fun submitLogin()", "fun regNext()", "Api.login(name, password, lease.identity)"),
        ("fun submitRegister()", "fun rcNext()", "Api.register(name, password, answerSnapshot, lease.identity)"),
        ("fun submitRecovery()", "// 「上一个交互页」", "Api.resetPassword(name, answerSnapshot, password, lease.identity)"),
    ):
        part = AUTH.split(start, 1)[1].split(end, 1)[0]
        assert part.index("authority.begin(Prefs.requestIdentity())") < part.index("scope.launch") < part.index(call)
        assert "if (!current(lease)) return@launch" in part
        assert "catch (ce: CancellationException)" in part and "finally { finish(lease) }" in part
    reset = AUTH.split("fun submitRecovery()", 1)[1].split("// 「上一个交互页」", 1)[0]
    assert reset.index("Api.resetPassword(") < reset.index("if (!current(lease)) return@launch", reset.index("Api.resetPassword(")) < reset.index("Api.login(name, password, lease.identity)")
    assert "authority.invalidate()" in AUTH and "authority.rebind(before, Prefs.requestIdentity())" in AUTH


def test_scoped_anonymous_auth_never_resolves_live_fallback_or_requires_bearer():
    call = API.split("private suspend fun call(", 1)[1].split("private suspend fun callOnce", 1)[0]
    assert "if (expectedIdentity != null && tokenOverride != null)" in call
    assert 'RenewalScope(expectedIdentity, "") else Prefs.requestCapture()' in call
    assert "(tokenOverride == null && requestCapture.token.isEmpty())" in call
    assert API.count('tokenOverride = "", expectedIdentity = identity') == 3
    assert "fun current(captured: RenewalScope?)" in call
    assert "Prefs.requestIdentity() == requestCapture.identity" in call
