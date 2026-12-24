"""Dormant staging handoff source boundary; actual platform/permissions untested."""
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "android-native/app/src"
STAGING = APP / "staging/java/xyz/fenever/assistant/nativeapp/retrieval"


def test_handoff_is_staging_only_single_b3_host_no_platform_dispatch_inside_handoff():
    path = STAGING / "DormantRetrievalHandoff.kt"
    assert list(APP.rglob("DormantRetrievalHandoff.kt")) == [path]
    source = path.read_text(encoding="utf-8")
    for variant in ("main", "debug", "release", "staging"):
        for candidate in (APP / variant).rglob("*.kt"):
            if candidate == path or candidate == STAGING.parent / "ui/RealDocumentAuthorizationPage.kt":
                continue
            assert "DormantRetrievalHandoff" not in candidate.read_text(encoding="utf-8")
    assert "private val port = DormantDocumentRetrievalPort" in source
    assert "private val coordinator = RetrievalSessionCoordinator" in source
    assert "private val workerAllowed: () -> Boolean = { false }" in source
    assert "if (!explicitUserAction || !worker())" in source
    assert "fun open(): RetrievalOpenStatus = RetrievalOpenStatus.UNAVAILABLE" in source
    assert "port.close()" in source
    assert "portRetired = true" in source
    assert "if (!retired.get() || !portRetired || workerActive || coreCleanupClaimed)" in source
    assert source.count("finishWorker()") == 3  # both worker finally blocks + declaration
    assert "workerActive = true" in source
    assert "if (clean) coordinator.close()" in source
    for forbidden in ("startActivity(", "registerForActivityResult(", "openInputStream(",
                      "takePersistableUriPermission(", "contentResolver", "DormantSafMetadataResolver",
                      "ACTION_VIEW", "Api.", "OkHttp", "SharedPreferences"):
        assert forbidden not in source
