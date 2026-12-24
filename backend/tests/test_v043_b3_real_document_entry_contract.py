"""B3 staging-only ENTRY CODE. These tests never launch a system picker or use files."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "android-native/app/src"
UI = APP / "staging/java/xyz/fenever/assistant/nativeapp/ui"
PAGE = UI / "RealDocumentAuthorizationPage.kt"


def test_real_document_entry_is_only_staging_and_keeps_synthetic_panels():
    source = PAGE.read_text(encoding="utf8")
    variant = (UI / "VariantSettingsExtras.kt").read_text(encoding="utf8")
    assert list(APP.rglob(PAGE.name)) == [PAGE]
    assert "BuildConfig.STAGING_ONLY" in source and "StagingNetwork.permits(it)" in source
    assert "RealDocumentAuthorizationPage(routeToken, identity" in variant
    assert "SyntheticRetrievalPage(routeToken, identity" in variant
    assert "ContextPage(routeToken, identity, routeCurrent, onClose)" in variant
    for directory in ("main", "debug", "release"):
        for path in (APP / directory).rglob("*.kt"):
            other = path.read_text(encoding="utf8")
            for symbol in ("RealDocumentAuthorizationPage", "B3BoundedMetadataWorker",
                           "B3SingleReceiptSlot", "B3MountLease", "B3FixtureMetadataResolver",
                           "ExplicitPickerRoundtripGate", "fenver-stage-b3-", "进入真实系统授权验证"):
                assert symbol not in other
    for manifest in APP.rglob("AndroidManifest.xml"):
        text = manifest.read_text(encoding="utf8")
        for symbol in ("RealDocumentAuthorizationPage", "B3FixtureMetadataResolver",
                       "MANAGE_EXTERNAL_STORAGE", "READ_EXTERNAL_STORAGE", "ACTION_OPEN_DOCUMENT_TREE",
                       "android.intent.action.SEND"):
            assert symbol not in text


def test_one_explicit_launch_single_exact_result_metadata_free_callback():
    source = PAGE.read_text(encoding="utf8")
    assert "UUID.randomUUID().toString()" in source
    assert "registry?.register(mount.registrationKey" in source
    assert "ActivityResultContracts.StartActivityForResult()" in source
    assert "launcher?.unregister()" in source and "rememberSaveable(" not in source
    assert "mount::launchPicker" in source
    launch = source.split("fun launchPicker()", 1)[1].split("fun onResult(", 1)[0]
    assert launch.index("DormantSafPicker.newIntent(true)") < launch.index("actualLauncher.launch(intent)")
    assert launch.index("gate.begin(true)") < launch.index("gate.markLaunched(ticket)") < launch.index("actualLauncher.launch(intent)")
    assert "slot.arm(both)" in launch
    callback = source.split("fun onResult(", 1)[1].split("fun approveMetadata()", 1)[0]
    assert "slot.take() ?: return" in callback
    assert "current !== both" in callback and "mainScopeCurrent()" in callback
    assert "DormantSafPicker.result(result.resultCode, result.data)" in callback
    assert "ExactDocumentBatchResult.validate(DocumentSelectionSource.OPEN_DOCUMENT, listOf(it))" in callback
    assert "gate.acceptReceipt(both.lifecycle, envelope != null)" in callback
    assert callback.index("gate.acceptReceipt(") < callback.index("handoff.accept(")
    for forbidden in ("complete(", "search(", "queryMetadata(", "tryExecute", "launch("):
        assert forbidden not in callback
    assert "step = DocumentTestStep.Confirm" in callback


def test_metadata_is_explicit_bounded_current_route_and_never_opened():
    source = PAGE.read_text(encoding="utf8")
    helper = (UI / "B3TestDocumentBoundary.kt").read_text(encoding="utf8")
    assert "B3FixtureMetadataResolver(DormantSafMetadataResolver(context.applicationContext))" in source
    assert "private val realMetadataWorker = B3BoundedMetadataWorker()" in source
    worker = (APP / "main/java/xyz/fenever/assistant/nativeapp/retrieval/SingleFileMetadataWorker.kt").read_text(encoding="utf8")
    assert "private val delegate = SingleFileMetadataWorker()" in helper
    assert "delegate.isWorker()" in helper and "delegate.tryExecute(action)" in helper
    assert "ThreadPoolExecutor(" not in helper
    assert "ThreadPoolExecutor(1, 1" in worker and "SynchronousQueue<Runnable>()" in worker
    assert "ThreadLocal<Boolean>()" in worker and "SingleFileMetadataExecutor.executor.execute" in worker
    assert "workerAllowed = { realMetadataWorker.isWorker() && gate.workerScope() }" in source
    assert source.index("gate.approveMetadata(both.lifecycle, true)") < source.index("handoff.complete(both.handoff, true)")
    assert "mount::approveMetadata" in source and "确认仅读取本次测试文档元数据" in source
    assert "deadline(PICKER_DEADLINE_MILLIS, DocumentTestStep.Picker, DocumentTestStep.Confirm)" in source
    assert "deadline(WORKER_DEADLINE_MILLIS, DocumentTestStep.Reading)" in source
    assert "deadline(WORKER_DEADLINE_MILLIS, DocumentTestStep.Searching)" in source
    assert "current === both" in source
    assert "mainScopeCurrent() || !gate.metadataReady" in source
    assert "mainScopeCurrent() || !gate.canPublish" in source
    assert "routeLease.isLive() && identityCurrent()" in source
    assert "routeLease.allowsPublication(actualRouteCurrent())" in source
    assert "routeLease.retire()" in source and "slot.close()" in source
    assert "gate.close(); handoff.close()" in source and "display = null" in source
    assert "Lifecycle.Event.ON_PAUSE" in source and "gate.paused()" in source
    assert "Lifecycle.Event.ON_STOP" in source and "gate.stopped()" in source
    assert "Lifecycle.Event.ON_RESUME" in source and "gate.resumed()" in source
    assert "mount.dispose()" in source and "mounted.set(false)" in source
    assert "BackHandler { mount.clear(); onBack() }" in source
    assert "B3_FIXTURE_STEM" in source and "isB3FixtureName(c.displayName)" in helper
    for forbidden in ("newMultipleIntent(", "batchResult(", "shareResult(", "ACTION_SEND",
                      "ACTION_OPEN_DOCUMENT_TREE", "ACTION_VIEW", "getPersistedUriPermissions(",
                      "takePersistableUriPermission(", "openInputStream(", "openFileDescriptor(",
                      "openAssetFileDescriptor(", "handoff.open(", "startActivity(", "ContentResolver",
                      "SharedPreferences", "rememberSaveable(", "TextField(", "HttpURLConnection",
                      "OkHttp", "Api.", "Log.", "print(", "println("):
        assert forbidden not in source + helper
