"""Staging-only GET_CONTENT compatibility UI contracts; no system/device/file IO."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "android-native/app/src"
UI = APP / "staging/java/xyz/fenever/assistant/nativeapp/ui"
PAGE = UI / "TransientContentAuthorizationPage.kt"


def test_distinct_staging_route_and_shared_worker():
    source = PAGE.read_text(encoding="utf8")
    strict = (UI / "RealDocumentAuthorizationPage.kt").read_text(encoding="utf8")
    variant = (UI / "VariantSettingsExtras.kt").read_text(encoding="utf8")
    assert list(APP.rglob(PAGE.name)) == [PAGE]
    assert "TransientContentAuthorizationPage(routeToken, identity" in variant
    assert "routeCurrent = { compatDocument && allowed()" in variant
    assert "RealDocumentAuthorizationPage(routeToken, identity" in variant
    assert "SyntheticRetrievalPage(routeToken, identity" in variant
    assert "ContextPage(routeToken, identity, routeCurrent, onClose)" in variant
    assert "compatMetadataWorker = b3SharedMetadataWorker()" in source
    assert "b3SharedMetadataWorker(): B3BoundedMetadataWorker = realMetadataWorker" in strict
    assert "B3BoundedMetadataWorker()" not in source
    assert "DormantSafPicker" not in source
    assert "TransientContentPicker" not in strict
    for folder in ("main", "debug", "release"):
        for path in (APP / folder).rglob("*.kt"):
            text = path.read_text(encoding="utf8")
            for marker in ("TransientContentAuthorizationPage", "fenver-stage-b3-get-content-",
                           "进入临时内容选择兼容验证"):
                assert marker not in text


def test_explicit_separate_picker_and_confirmation():
    source = PAGE.read_text(encoding="utf8")
    assert "TransientContentTicket" in source
    assert "B3SingleReceiptSlot<CompatPickerTickets>()" in source
    assert "UUID.randomUUID().toString()" in source
    assert "registry?.register(mount.registrationKey" in source
    assert "launcher?.unregister()" in source
    launch = source.split("fun launchPicker()", 1)[1].split("fun onResult(", 1)[0]
    assert launch.index("TransientContentPicker.newIntent(true)") < launch.index("actualLauncher.launch(intent)")
    assert launch.index("handoff.begin(true)") < launch.index("gate.markLaunched(ticket)") < launch.index("actualLauncher.launch(intent)")
    callback = source.split("fun onResult(", 1)[1].split("fun approveMetadata()", 1)[0]
    assert "slot.take() ?: return" in callback and "current !== both" in callback
    assert "TransientContentPicker.result(" in callback
    assert callback.index("gate.acceptReceipt(") < callback.index("handoff.accept(")
    assert "step = CompatDocumentTestStep.Confirm" in callback
    for forbidden in ("complete(", "searchFixture(", "queryMetadata(", "tryExecute", "launch("):
        assert forbidden not in callback
    assert source.index("gate.approveMetadata(both.lifecycle, true)") < source.index("handoff.complete(both.handoff, true)")
    assert "mount::approveMetadata" in source and "mount::searchFixture" in source
    assert "mount::launchPicker" in source


def test_worker_is_bounded_monotonic_and_stale_results_cannot_publish():
    source = PAGE.read_text(encoding="utf8")
    assert "BuildConfig.STAGING_ONLY" in source and "StagingNetwork.permits(it)" in source
    assert "workerUntil = AtomicLong(0L)" in source and "elapsedRealtime() < workerUntil.get()" in source
    assert "workerDeadlineLive() && gate.workerScope()" in source
    assert "compatMetadataWorker.isWorker() && workerDeadlineLive()" in source
    assert source.count("val withinDeadline = workerDeadlineLive()") == 2
    assert "if (!withinDeadline || !ready || !mainScopeCurrent()" in source
    assert "if (!withinDeadline || result == null || !mainScopeCurrent()" in source
    assert "gate.canPublish(both.lifecycle)" in source
    assert "current === both" in source
    assert "routeLease.isLive() && identityCurrent()" in source
    assert "routeLease.allowsPublication(actualRouteCurrent())" in source
    assert "routeLease.retire()" in source and "workerUntil.set(0L)" in source
    assert "gate.close(); handoff.close()" in source and "display = null" in source
    assert "BackHandler { mount.clear(); onBack() }" in source
    assert "mount.dispose()" in source and "mounted.set(false)" in source
    assert "gate.paused()" in source and "gate.stopped()" in source and "gate.resumed()" in source
    assert "isB3FixtureName(it.displayName)" in source
    assert 'Text("修改日期：未知")' in source
    for marker in ("rememberSaveable(", "TextField(", "openInputStream(", "openFileDescriptor(",
                   "openAssetFileDescriptor(", "takePersistableUriPermission(", "ContentResolver",
                   "HttpURLConnection", "OkHttp", "Api.", "Log.", "print(", "println("):
        # Resolver class name contains MetadataResolver but not a direct provider accessor.
        assert marker not in source
