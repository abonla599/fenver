"""Pin public 0.43 installation/usage claims to the released client boundary.

Documentation assertions supplement rather than replace runtime and device tests.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NATIVE = ROOT / "android-native/app/src/main"


def read(relative):
    return (ROOT / relative).read_text(encoding="utf-8")


def test_public_guides_describe_the_native_release_not_retired_shell():
    manual = read("docs/用户手册.md")
    guide = read("android-native/README.md")
    version = re.search(r"本手册面向 \*\*(\d+\.\d+\.\d+) 正式版", manual)
    assert version, "用户手册须标明实际正式版本"
    formal_version = version.group(1)
    assert (ROOT / f"docs/releases/v{formal_version}.md").is_file()
    assert f"fenver-{formal_version}.apk" in manual
    assert f"正式 {formal_version}" in guide
    assert "Compose" in guide and "SecretStore.kt" in guide
    assert "EncryptedSharedPreferences" in (NATIVE / "java/xyz/fenever/assistant/nativeapp/SecretStore.kt").read_text()
    assert "ai-assistant-0.13.apk" not in manual
    assert "约 100 KB" not in manual
    assert "修改界面无需更新" not in manual


def test_file_lookup_is_not_attachment_upload_or_whole_device_search():
    manifest = (NATIVE / "AndroidManifest.xml").read_text()
    lookup = (NATIVE / "java/xyz/fenever/assistant/nativeapp/ui/SingleFileMetadataUi.kt").read_text()
    assert "android.intent.action.SEND" not in manifest
    assert "android.appwidget.action.APPWIDGET_UPDATE" not in manifest
    assert "只核对本次所选文件" in lookup
    for filename in ("README.md", "docs/用户手册.md", "android-native/README.md"):
        text = read(filename)
        assert "查找已选文件" in text
        assert "不上传文件内容" in text
    assert ".docx" in read("README.md") and ".docx" in read("docs/用户手册.md")
    assert "不提供系统分享接收、桌面小组件" in read("android-native/README.md")
    assert "不是本正式版提供的功能" in read("docs/用户手册.md")


def test_installation_guide_follows_real_update_and_server_address_entries():
    auth = (NATIVE / "java/xyz/fenever/assistant/nativeapp/ui/AuthUi.kt").read_text()
    settings = (NATIVE / "java/xyz/fenever/assistant/nativeapp/ui/SettingsUi.kt").read_text()
    assert "!BuildConfig.STAGING_ONLY && serverFixOpen" in auth
    assert 'if (Updater.available != null)' in settings
    install = read("docs/INSTALL.md")
    assert "网络不可达，检查服务地址" in install
    assert "正常登录页没有常驻地址输入框" in install
    assert "没有常驻的检查更新按钮" in install
    assert "发现新版本" in install


def test_guides_distinguish_notification_denial_from_alarm_delay():
    manifest = (NATIVE / "AndroidManifest.xml").read_text()
    assert "android.permission.POST_NOTIFICATIONS" in manifest
    assert "android.permission.SCHEDULE_EXACT_ALARM" in manifest
    for filename in ("README.md", "docs/用户手册.md", "android-native/README.md"):
        text = read(filename)
        assert "通知权限" in text
        assert "精准闹钟权限" in text
        assert "可能延迟" in text or "可能导致提醒延迟" in text
        assert "无法正常送达" in text or "无法正常收到提醒" in text or "不能正常收到提醒" in text


def test_apple_web_is_an_explicit_access_route_not_native_release_claim():
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    page = (root / "backend/app/web/site/index.html").read_text()
    answer = page.split("是否支持 iOS？", 1)[1].split("</details>", 1)[0]
    assert "暂未提供 iOS 客户端" in answer
    assert "iPhone 和 iPad 可通过 Safari" in answer
    assert 'href="https://ai.fenever.xyz/app/"' in answer
    assert "取决于浏览器及设备权限" in answer
    install = (root / "docs/INSTALL.md").read_text()
    assert "iPhone、iPad 用户可用 Safari 直接访问网页版，无需下载 Android APK" in install
