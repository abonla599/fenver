from pathlib import Path
import xml.etree.ElementTree as ET

APP = Path(__file__).resolve().parents[2] / "android-native/app"
def test_preview_debug_only_and_official_release_not_renamed():
    gradle = (APP / "build.gradle").read_text()
    assert 'applicationId "xyz.fenever.assistant.native"' in gradle
    debug = gradle.split("debug {", 1)[1].split("}", 1)[0]
    assert 'applicationIdSuffix ".v042avatar.mvvm.preview"' in debug
    assert 'versionNameSuffix "-v042-avatar-preview"' in debug
    release = gradle.split("    buildTypes {", 1)[1].split("release {", 1)[1].split("    staging {", 1)[0]
    assert "applicationIdSuffix" not in release
    assert gradle.count("applicationIdSuffix") == 2
    assert 'applicationIdSuffix ".staging.p" + stagingNamespace' in gradle
    manifest = ET.parse(APP / "src/debug/AndroidManifest.xml").getroot()
    p = manifest.find("uses-permission")
    assert p.attrib["{http://schemas.android.com/apk/res/android}name"] == "android.permission.REQUEST_INSTALL_PACKAGES"
    assert p.attrib["{http://schemas.android.com/tools}node"] == "remove"
    assert ET.parse(APP / "src/debug/res/values/strings.xml").find("string").text == "Fenver 0.42 头像预览"
    assert ET.parse(APP / "src/main/res/values/strings.xml").find("string").text == "Fenver"
    assert '${applicationId}.apkprovider' in (APP / "src/main/AndroidManifest.xml").read_text()
def test_preview_has_no_official_updater_entry():
    src = (APP / "src/main/java/xyz/fenever/assistant/nativeapp/update/Updater.kt").read_text()
    assert 'BuildConfig.APPLICATION_ID.endsWith(".mvvm.preview")' in src
    # Both independently installed previews must be blocked by the same update guard.
    assert "xyz.fenever.assistant.native.v042avatar.mvvm.preview".endswith(".mvvm.preview")
    assert "xyz.fenever.assistant.native.v042ime.mvvm.preview".endswith(".mvvm.preview")
    assert "xyz.fenever.assistant.native.recommendation.mvvm.preview".endswith(".mvvm.preview")
    assert "xyz.fenever.assistant.native.mvvm.preview".endswith(".mvvm.preview")
    assert not "xyz.fenever.assistant.native".endswith(".mvvm.preview")
    for fn in ("offer", "openInstallPermissionSettings", "attemptDownload", "startDownload"):
        block = src.split("fun " + fn + "(", 1)[1].split("{", 1)[1]
        assert block.strip().startswith("if (preview)")
