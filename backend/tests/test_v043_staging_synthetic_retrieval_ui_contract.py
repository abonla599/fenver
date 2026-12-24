"""B2 mock UI must remain isolated from the production app and all device I/O."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "android-native/app"
PKG = Path("java/xyz/fenever/assistant/nativeapp/ui")


def test_ui_fixture_only_in_stage_and_existing_a_kept():
    stage = (APP / "src/staging" / PKG / "VariantSettingsExtras.kt").read_text()
    assert "BuildConfig.STAGING_ONLY" in stage
    assert "StagingNetwork.permits(it)" in stage
    assert "synthetic-context-lab" in stage
    assert "ContextPage(routeToken, identity, routeCurrent, onClose)" in stage
    assert "SyntheticRetrievalPage(routeToken, identity" in stage
    for variant in ("main", "debug", "release"):
        for p in (APP / "src" / variant).rglob("*.kt"):
            source = p.read_text()
            for symbol in ("SyntheticRetrievalPage", "SyntheticRetrievalController", "SyntheticPickerView",
                           "synthetic-retrieval", "合成资料检索验证", "模拟文件选择"):
                assert symbol not in source
    for variant in ("debug", "release"):
        stub = (APP / "src" / variant / PKG / "VariantSettingsExtras.kt").read_text()
        assert "fun handles(page: String) = false" in stub
        assert "fun Entry(onOpenPage: (String?) -> Unit) = Unit" in stub
        assert "routeCurrent: () -> Boolean, onClose: () -> Unit) = Unit" in stub


def test_picker_never_calls_platform_or_accepts_arbitrary_input():
    page = (APP / "src/staging" / PKG / "SyntheticRetrievalPage.kt").read_text()
    controller = (APP / "src/staging" / PKG / "SyntheticRetrievalController.kt").read_text()
    for symbol in ("ContentResolver", "ActivityResult", "ACTION_OPEN_DOCUMENT", "ACTION_GET_CONTENT",
                   "ACTION_SEND", "android.net.Uri", "openInputStream", "java.io.", "java.net.",
                   "rememberSaveable", "TextField", "SharedPreferences", "OkHttpClient", "Permission",
                   "MediaProjection", "AccessibilityService", "getExternalStorage", "requestPermission"):
        assert symbol not in page and symbol not in controller
    assert "SyntheticQuery.entries" in page and "SyntheticQuery" in controller
    assert "controller.confirm(picker.lease, true)" in page
    assert "controller.select(candidate.ticket, true)" in page
    assert "picker.checked.isNotEmpty()" in page
    assert "Lifecycle.Event.ON_PAUSE, Lifecycle.Event.ON_STOP, Lifecycle.Event.ON_DESTROY" in page
    assert "controller.dispose()" in page and "controller.clear()" in page
    assert "remember(routeToken, identity, owner)" in page
    assert "it.lease === lease" in controller and "it.ticket === ticket" in controller
    assert "FakePort" in controller and "RetrievalSessionCoordinator" in controller
