"""The physical synthetic UI is a build-variant seam, never a production capture entry."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "android-native/app"
PKG = Path("java/xyz/fenever/assistant/nativeapp/ui")


def test_only_staging_contains_the_synthetic_page_and_fixture():
    stage = (APP / "src/staging" / PKG / "VariantSettingsExtras.kt").read_text()
    fixture = (APP / "src/staging" / PKG / "SyntheticContextController.kt").read_text()
    assert 'BuildConfig.STAGING_ONLY' in stage and 'StagingNetwork.permits(it)' in stage
    assert 'synthetic-context-lab' in stage and 'SYNTHETIC_SECRET_CANARY_ONLY' in fixture
    for variant in ("main", "debug", "release"):
        for p in (APP / "src" / variant).rglob("*.kt"):
            source = p.read_text()
            assert "synthetic-context-lab" not in source
            assert "SYNTHETIC_SECRET_CANARY_ONLY" not in source
            assert "SyntheticContextController(" not in source
    for variant in ("debug", "release"):
        stub = (APP / "src" / variant / PKG / "VariantSettingsExtras.kt").read_text()
        assert "fun handles(page: String) = false" in stub
        assert "fun title(page: String): String? = null" in stub
        assert "fun Entry(onOpenPage: (String?) -> Unit) = Unit" in stub
        assert "routeCurrent: () -> Boolean, onClose: () -> Unit) = Unit" in stub
    for manifest in (APP / "src").rglob("AndroidManifest.xml"):
        assert "BIND_ACCESSIBILITY_SERVICE" not in manifest.read_text()


def test_synthetic_only_flow_and_lifecycle_boundary():
    stage = (APP / "src/staging" / PKG / "VariantSettingsExtras.kt").read_text()
    fixture = (APP / "src/staging" / PKG / "SyntheticContextController.kt").read_text()
    settings = (APP / "src/main" / PKG / "SettingsUi.kt").read_text()
    chat = (APP / "src/main" / PKG / "ChatUi.kt").read_text()
    assert "variantRouteToken = displayedRoute" in chat
    assert "variantRouteCurrent = { settingsRoute === displayedRoute && drawerCurrent() }" in chat
    assert "VariantSettingsExtras.Page(variantRouteToken, accountIdentity, variantRouteCurrent" in settings
    assert "VariantSettingsExtras.Entry(onOpenPage)" in settings
    assert "remember(routeToken, identity, owner)" in stage
    assert "Prefs.requestIdentity() == identity" in stage
    assert "Lifecycle.Event.ON_PAUSE, Lifecycle.Event.ON_STOP, Lifecycle.Event.ON_DESTROY" in stage
    assert "controller.clear(); job[0]?.cancel()" in stage
    assert "controller.dispose(); job[0]?.cancel()" in stage
    assert "LocalLifecycleOwner.current" in stage
    for forbidden in ("Api.deviceContext", "Api.privateDeviceQuestions", "MediaProjection", "AccessibilityService", "getRootInActiveWindow", "Clipboard", "rememberSaveable", "TextField", "UiMsg(", "StoredMessage(", "OkHttpClient", "java.net."):
        assert forbidden not in stage and forbidden not in fixture
    assert "DeviceContextPrivateFlow(consent, context, privateApi, origin)" in fixture
    assert "DeviceContextConsent(scope," in fixture and "it === scope && current()" in fixture
    assert "flow.optIn(true)" in fixture and "flow.prepareProviderBinding(true)" in fixture
    assert "flow.confirmUpload(p, true)" in fixture and "flow.sendQuestion(FIXTURE_QUESTION, true)" in fixture
    assert "live.set(false); preview = null; flow.abandon()" in fixture
    assert "fixture-not-a-credential" in fixture and "https://synthetic.invalid" in fixture
    assert 'PrivateDeviceResponse(reply, "no-store")' in fixture
