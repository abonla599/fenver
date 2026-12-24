"""B2 adapter boundary; only the approved B3 staging host may call it. No device I/O in tests."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "android-native/app/src"
STAGING = APP / "staging/java/xyz/fenever/assistant/nativeapp/retrieval"


def test_dormant_saf_is_staging_only_single_b3_host():
    names = ("DormantSafMetadataAdapter.kt", "ExactDocumentSelection.kt",
             "ExactDocumentBatchSelection.kt", "DormantDocumentRetrievalPort.kt")
    for name in names:
        assert (STAGING / name).is_file()
        assert list(APP.rglob(name)) == [STAGING / name]
    for variant in ("main", "debug", "release", "staging"):
        for path in (APP / variant).rglob("*.kt"):
            if path.parent == STAGING or path == STAGING.parent / "ui/RealDocumentAuthorizationPage.kt":
                continue
            code = path.read_text(encoding="utf-8")
            assert "DormantSafPicker" not in code
            assert "DormantSafMetadataResolver" not in code
            assert "ExactDocumentSelection" not in code
            assert "DormantDocumentRetrievalPort" not in code
            assert "ExactDocumentBatchSelection" not in code


def test_only_explicit_exact_metadata_projection_and_no_open_or_persistence():
    adapter = (STAGING / "DormantSafMetadataAdapter.kt").read_text(encoding="utf-8")
    guard = (STAGING / "ExactDocumentSelection.kt").read_text(encoding="utf-8")
    assert "Intent.ACTION_OPEN_DOCUMENT" in adapter
    assert "Intent.CATEGORY_OPENABLE" in adapter
    assert "Intent.EXTRA_ALLOW_MULTIPLE, false" in adapter
    one_intent = adapter.split("fun newIntent(", 1)[1].split("fun newMultipleIntent(", 1)[0]
    assert "explicitUserAction: Boolean" in one_intent
    assert "!explicitUserAction || !BuildConfig.STAGING_ONLY" in one_intent
    one_result = adapter.split("fun result(", 1)[1].split("internal class DormantSafMetadataResolver", 1)[0]
    assert "clipUris(data)" in one_result
    assert "clip != null && clip != listOf(raw)" in one_result
    assert "catch (_: RuntimeException) { null }" in one_result
    assert "!read || prefix || !ExactDocumentSelection.validExactDocumentUri(raw)" in one_result
    assert "Activity.RESULT_OK" in adapter
    assert "FLAG_GRANT_READ_URI_PERMISSION" in adapter
    assert "FLAG_GRANT_PREFIX_URI_PERMISSION" in adapter
    assert "DocumentsContract.isTreeUri(uri)" in adapter
    assert "DocumentsContract.isDocumentUri(context, uri)" in adapter
    assert "checkUriPermission(exact" in adapter
    assert "Looper.myLooper() == Looper.getMainLooper()" in adapter
    assert "query(exact, projection, null, null, null)?.use" in adapter
    assert "arrayOf(OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE," in adapter
    assert "DocumentsContract.Document.COLUMN_MIME_TYPE, DocumentsContract.Document.COLUMN_LAST_MODIFIED)" in adapter
    assert "if (row.moveToNext()) null else result" in adapter
    assert "consumeRead(handle)" in guard
    assert "!grant(item) || !live(item)" in guard
    for forbidden in ("openInputStream(", "openFileDescriptor(", "openAssetFileDescriptor(",
                      "takePersistableUriPermission(", "ACTION_OPEN_DOCUMENT_TREE", "ACTION_VIEW",
                      "startActivity(", "registerForActivityResult(", "getPersistedUriPermissions(",
                      "SharedPreferences", "OkHttp", "Api.", "HttpURLConnection", "File("):
        assert forbidden not in adapter + guard


def test_batch_and_share_stay_dormant_no_actual_open_or_real_uri_in_core_port():
    adapter = (STAGING / "DormantSafMetadataAdapter.kt").read_text(encoding="utf-8")
    batch = (STAGING / "ExactDocumentBatchSelection.kt").read_text(encoding="utf-8")
    port = (STAGING / "DormantDocumentRetrievalPort.kt").read_text(encoding="utf-8")
    assert "Intent.EXTRA_ALLOW_MULTIPLE, true" in adapter
    assert "Intent.ACTION_SEND_MULTIPLE" in adapter
    assert "Intent.ACTION_SEND ->" in adapter
    assert "MAX_EXACT_DOCUMENT_BATCH = 200" in batch
    assert "raw.size !in 1..MAX_EXACT_DOCUMENT_BATCH" in batch
    assert "if (!checkAll(selected)) return null" in batch
    assert "if (!checkAll(selected) || !complete(selected)) return null" in batch
    assert "RetrievalDocumentGrant(key, UUID.randomUUID().toString(), request)" in port
    assert 'records.mapIndexed { index, record ->' in port
    assert '"本次已选文件 ${index + 1}"' in port
    assert "override fun open(grant: RetrievalDocumentGrant): RetrievalOpenStatus = RetrievalOpenStatus.UNAVAILABLE" in port
    for forbidden in ("openInputStream(", "openFileDescriptor(", "takePersistableUriPermission(",
                      "ACTION_OPEN_DOCUMENT_TREE", "ACTION_VIEW", "startActivity(",
                      "registerForActivityResult(", "SharedPreferences", "OkHttp", "Api."):
        assert forbidden not in batch + port
    for manifest in APP.rglob("AndroidManifest.xml"):
        code = manifest.read_text(encoding="utf-8")
        assert "DormantSaf" not in code
        assert "DormantDocumentRetrievalPort" not in code
