"""Static boundaries for the offline APK pair. Does not certify a device run."""
import json
import hashlib
import runpy
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[2] / "android-native"
DRIVER = ROOT / "ime-benchmark"
TARGET = DRIVER / "target"
FIXTURE = runpy.run_path(str(ROOT / "tests/ime-capture/capture.py"))["fixture"]()
PLAN = json.loads(FIXTURE)
A = "{http://schemas.android.com/apk/res/android}"


def test_opt_in_only():
    settings = (ROOT / "settings.gradle").read_text()
    assert 'gradleProperty("imeBenchmark").orNull == "true"' in settings
    assert "imeBenchmark" not in (ROOT / "app/build.gradle").read_text()
    build = (TARGET / "build.gradle").read_text()
    assert "debuggable false" in build and "signingConfigs.debug" in build
    assert "signingConfigs.release" not in build and 'project(":app")' not in build
    assert PLAN["target_package"] in build
    assert "ImePresentationPolicy.kt" in build and "ChatUi.kt" not in build


def test_offline_entry():
    manifest = ET.parse(TARGET / "src/main/AndroidManifest.xml")
    assert not manifest.findall("uses-permission")
    app = manifest.find("application")
    assert app.get(A + "allowBackup") == app.get(A + "usesCleartextTraffic") == "false"
    assert app.find("profileable").get(A + "shell") == "true"
    assert len(app.findall("activity")) == 1
    source = (TARGET / "src/main/java/OfflineActivity.kt").read_text()
    assert hashlib.sha256(FIXTURE).hexdigest() in source
    for token in ("BasicTextField(", "ImeVisualProgress()", "WindowInsets.Type.ime()",
                  "WindowInsetsAnimation.Callback", "onPrepare(", "onEnd(",
                  "Choreographer.FrameCallback", "stable >= 3", "hasWindowFocus()"):
        assert token in source


def test_driver_protocol():
    build = (DRIVER / "build.gradle").read_text()
    assert 'id "com.android.test"' in build
    assert 'targetProjectPath = ":ime-target"' in build
    assert "benchmark-macro-junit4:" + PLAN["benchmark_version"] in build
    source = (DRIVER / "src/main/java/KeyboardBenchmark.kt").read_text()
    assert PLAN["target_package"] in source
    assert hashlib.sha256(FIXTURE).hexdigest() in source
    for token in ("fun openClose()", "FrameTimingMetric()", "BaselineProfileMode.Disable",
                  "warmupIterations = 5", "iterations = 5", "device.click(", "device.pressBack()",
                  "rounds.size == 10", "SystemClock.elapsedRealtimeNanos()"):
        assert token in source
    assert "suppressErrors" not in build + source


def test_driver_package_visibility():
    manifest = ET.parse(DRIVER / "src/main/AndroidManifest.xml")
    assert [p.get(A + "name") for p in manifest.findall("queries/package")] == [PLAN["target_package"]]
    broad = manifest.find("uses-permission")
    assert broad.get(A + "name") == "android.permission.QUERY_ALL_PACKAGES"
    assert broad.get("{http://schemas.android.com/tools}node") == "remove"
    assert manifest.find("application").get(A + "usesCleartextTraffic") == "false"
