"""Product local metadata-only file lookup UI, no Android device/provider."""
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "android-native/app/src"
UI = APP / "main/java/xyz/fenever/assistant/nativeapp/ui"
PAGE = UI / "SingleFileMetadataUi.kt"
CHAT = UI / "ChatUi.kt"

def test_explicit_product_chat_tool_is_not_attachment_upload():
    source = CHAT.read_text(encoding="utf8")
    page = PAGE.read_text(encoding="utf8")
    assert 'FenverRow(title = "核对文件信息"' in source
    assert 'subtitle = "本机核对名称、类型和大小，不发送附件"' in source
    for marker in ('picker.launch("*/*")', 'picker.launch("image/*")', 'camera.launch(null)'):
        assert marker in source
    entry = source.split('FenverRow(title = "核对文件信息"', 1)[1].split("ContextPage", 1)[0].split("})", 1)[0]
    assert "fileMetadataRoute = SingleFileMetadataRoute(catalogIdentity, navigation.capture())" in entry
    assert "beginAttachment(" not in entry and "sendNow(" not in entry
    assert "SingleFileMetadataDialog(" in source
    assert "securePolicy = SecureFlagPolicy.SecureOn" in page
    for marker in ("Fenver-B3-Test", "测试状态码", "STAGING_ONLY", "rememberSaveable(", "Api.", "OkHttp",
                   "sendNow(", "beginAttachment(", "openInputStream(", "openFileDescriptor(",
                   "takePersistableUriPermission(", "ContentResolver", "SharedPreferences"):
        assert marker not in page


def test_non_saveable_route_and_one_shot_explicit_consent():
    page = PAGE.read_text(encoding="utf8")
    chat = CHAT.read_text(encoding="utf8")
    assert "AtomicBoolean(true)" in page and "fun retire() { live.set(false) }" in page
    assert "fileMetadataRoute?.retire()" in chat
    assert "navigation.current(displayedFileRoute.navigation, ::identityCurrent)" in chat
    assert "route.identity.owner.isNotBlank() && Prefs.requestIdentity() == route.identity" in page
    assert "active.get() && route.isLive() && identityCurrent()" in page
    assert "UUID.randomUUID()" in page and "launcher?.unregister()" in page
    select = page.split("fun selectFile()", 1)[1].split("fun result(", 1)[0]
    assert "SingleFileMetadataPicker.newIntent(true)" in select
    assert select.index("gate.markLaunched(") < select.index("actualLauncher.launch(intent)")
    callback = page.split("fun result(", 1)[1].split("fun approve()", 1)[0]
    assert "pending = null" in callback
    assert "gate.acceptReceipt(" in callback and "handoff.accept(" in callback
    assert "step = FileStep.Confirm" in callback
    for marker in ("handoff.complete(", "handoff.search(", "tryExecute", "ContentResolver"):
        assert marker not in callback
    assert page.index("gate.approveMetadata(") < page.index("handoff.complete(")
    assert "mount::approve" in page
    assert "routeToken.retire()" in page
    lines = chat.splitlines()
    for idx, line in enumerate(lines):
        if "sessionId =" in line and "==" not in line and "sessionId = it" not in line:
            # Retire first. Only the synchronous navigation epoch and draft
            # bookkeeping may intervene before committing a new session.
            prefix = [s.strip().split("//", 1)[0].rstrip() for s in lines[max(0, idx - 4):idx]]
            assert "retireFileMetadataRoute()" in prefix
            between = prefix[prefix.index("retireFileMetadataRoute()") + 1:]
            assert all(s in {"sessionEpoch++", "composer.drop(sessionId)", "composer.freshLocal()",
                             "composer.adoptLocal(created.session_id)"} for s in between)
    assert "retireFileMetadataRoute()\n        composer.select(id)\n        val ticket = navigation.beginRead(id)" in chat


def test_query_metadata_only_bounded_and_stale_results_refused():
    page = PAGE.read_text(encoding="utf8")
    assert "FILE_PICKER_TIMEOUT = 120_000L" in page
    assert "FILE_WORKER_TIMEOUT = 15_000L" in page
    assert "elapsedRealtime() < workerUntil.get()" in page
    assert "singleFileMetadataWorker.isWorker() && beforeDeadline()" in page
    assert "workerAllowed = ::workerScope" in page
    assert "generation == requestGeneration" in page
    assert "tickets === both" in page
    assert "if (!timely) clear(FileNotice.Expired)" in page
    assert "else if (!mainScope() || !gate.canPublish(both.roundtrip)) clear()" in page
    assert "SingleFileQuery(filenameFragment = query)" in page
    assert "SingleFileQuery(stemSuffix = query)" in page
    assert page.count("metadata = result.metadata") == 1
    assert "if (mount.available()) mount.metadata?.let" in page
    clear = page.split("private fun clear(reason: FileNotice)", 1)[1].split("fun dispose()", 1)[0]
    for marker in ("active.set(false)", "workerUntil.set(0L)", "pending = null", "tickets = null",
                   "gate.close()", "handoff.close()", 'query = ""', "metadata = null"):
        assert marker in clear
    assert "gate.paused()" in page and "gate.stopped()" in page
    assert "BackHandler { close() }" in page
    assert "routeToken.retire()" in page
