"""Source contracts for the shared auth-only field geometry and scroll layout.
Physical Android visual acceptance is separate from these host source checks.
"""
from pathlib import Path

UI = Path(__file__).resolve().parents[2] / (
    "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"
)
AUTH = (UI / "AuthUi.kt").read_text(encoding="utf-8")
COMPONENTS = (UI / "FenverComponents.kt").read_text(encoding="utf-8")


def body(start, end):
    return AUTH.split(start, 1)[1].split(end, 1)[0]


def test_all_auth_fields_have_equal_minimum_size_and_trailing_slot():
    field = body("private fun AuthField(", "private fun EyeToggle(")
    assert "Column(Modifier.fillMaxWidth())" in field
    assert "modifier = Modifier.fillMaxWidth()" in field
    assert "minHeight = 70.dp" in field
    assert "trailing = {" in field
    assert "Box(Modifier.size(48.dp), contentAlignment = Alignment.Center)" in field
    assert "trailing?.invoke()" in field
    assert "trailing = trailing," not in field
    # The shared component's 11dp vertical padding plus the fixed 48dp
    # slot is the auth-only 70dp minimum for both text and password fields.
    component = COMPONENTS.split("fun FenverTextField(", 1)[1].split("fun FenverTopBar(", 1)[0]
    assert ".padding(horizontal = 12.dp, vertical = 11.dp)" in component
    assert "Row(verticalAlignment = Alignment.CenterVertically)" in component
    assert "visualTransformation = if (secret) PasswordVisualTransformation()" in field
    assert ".height(70.dp)" not in field  # allow tall fonts to grow


def test_auth_controls_are_accessible_and_form_scroll_is_ime_bounded():
    eye = body("private fun EyeToggle(", "private fun AuthLink(")
    link = body("private fun AuthLink(", "private fun AuthGo(")
    assert "Modifier.size(48.dp)" in eye
    assert "clickable(role = Role.Button, onClick = onToggle)" in eye
    assert 'contentDescription = if (shown) "隐藏密码" else "显示密码"' in eye
    assert "heightIn(min = 48.dp)" in link
    assert "clickable(enabled = enabled, role = Role.Button, onClick = onClick)" in link
    assert ".padding(top = if (canGoBack) 48.dp else 0.dp)" in AUTH
    assert AUTH.index(".imePadding()") < AUTH.index(".verticalScroll(")
    assert "widthIn(max = 392.dp).fillMaxWidth()" in AUTH
    assert "Modifier.fillMaxWidth().heightIn(min = 52.dp)" in AUTH


def test_login_registration_and_recovery_share_visual_hierarchy():
    screen = body("if (!recovering) {", "private fun AuthHeading(")
    assert screen.index("AuthGo(enabled = !busy,") < screen.index('AuthLink("忘记密码"')
    assert 'title = if (reg) "注册账号" else "登录账号"' in screen
    assert 'title = "找回密码"' in screen
    assert "对话与记忆保存在你连接的服务器上；登录凭据只保存在本机安全存储中。" in screen
    assert screen.count("AuthField(") == 8
    assert "if (reg && regStep == 2)" in screen
    assert "submitLogin()" in screen and "submitRegister()" in screen and "submitRecovery()" in screen
