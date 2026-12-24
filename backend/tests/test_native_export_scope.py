"""No real account, network, backend or data: check the wired export entry points."""
from pathlib import Path

NATIVE = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp"
API = (NATIVE / "Api.kt").read_text()
SESSION_API = (NATIVE / "SessionApi.kt").read_text()
UI = (NATIVE / "ui/SettingsUi.kt").read_text()
TRACKER = (NATIVE / "export/ExportTracker.kt").read_text()
TRANSPORT = (NATIVE / "export/TicketRedeemTransport.kt").read_text()


def test_export_click_keeps_one_captured_scope_across_title_ticket_and_download():
    body = UI.split("fun startExport(sid: String)", 1)[1].split("val me = synchronized(Prefs)", 1)[0]
    assert "val exportIdentity = Prefs.requestIdentity()" in UI
    assert body.index("ExportIntent(exportIdentity, sid)") < body.index("scope.launch")
    assert "Api.getSessionForExport(sid, intent.identity)" in body
    assert "detail.session_id == sid" in body
    assert "Api.exportTicket(sid, intent.identity)" in body
    assert "intent.identity.server.trimEnd('/') + ticket.path" in body
    assert "Prefs.baseUrl" not in body
    assert "ExportTracker.watch(ctx, downloadId, intent)" in body
    assert "ExportTracker.savePrivateCopy(ctx, ticket.path, fileName, intent)" in body


def test_background_retry_never_resigns_under_live_identity_or_caches_ticket():
    assert "fun watch(ctx: Context, downloadId: Long, intent: ExportIntent)" in TRACKER
    body = TRACKER.split("private suspend fun poll(", 1)[1].split("private fun manager", 1)[0]
    assert body.index("retryBudget.claim(intent, Prefs.requestIdentity())") < body.index("Api.getSessionForExport")
    assert "check(intent.current(Prefs.requestIdentity()))" in body
    assert "Api.exportTicket(sid, intent.identity)" in body
    assert "savePrivateCopy(ctx, ticket.path, ExportName.exportFileName(title), intent)" in body
    assert "Api.getSession(sid)" not in body and "Prefs.baseUrl" not in body
    assert "SessionDownloads.enqueue" not in body
    fallback = TRACKER.split("suspend fun savePrivateCopy(", 1)[1].split("fun watch(", 1)[0]
    assert fallback.index("Api.fetchTicketBytes(ticketPath, intent.identity)") < fallback.index("check(intent.current(Prefs.requestIdentity()))")
    assert fallback.index("check(intent.current(Prefs.requestIdentity()))") < fallback.index("PrivateExportWriter.save")


def test_api_sign_and_redeem_are_origin_scoped_one_use():
    call = API.split("private suspend fun call(path:", 1)[1].split("private suspend fun callOnce", 1)[0]
    assert call.index("Prefs.requestIdentity() != expectedIdentity") < call.index("Prefs.requestCapture()")
    assert "requestCapture.identity != expectedIdentity" in call
    assert "sessionApi.exportTicket(id, identity)" in API
    assert "call(path, method, expectedIdentity = identity)" in API
    assert 'call("/v1/sessions/" + enc(id) + "/export-ticket", "POST", identity)' in SESSION_API
    fetch = API.split("internal suspend fun fetchTicketBytes(", 1)[1].split("private fun enc(", 1)[0]
    assert "ticketRedeemTransport.fetch(identity.server, path, ::current)" in fetch
    assert "Prefs.requestIdentity() == identity" in fetch
    assert "Prefs.baseUrl" not in fetch
    assert "ExportName.isTicketPath(path)" in TRANSPORT
    assert "origin.trimEnd('/') + path" in TRANSPORT
    assert ".followRedirects(false).followSslRedirects(false).retryOnConnectionFailure(false)" in TRANSPORT
    assert "attempt.sent.compareAndSet(false, true)" in TRANSPORT
    assert "if (!attempt.current())" in TRANSPORT
    assert "Authorization" not in TRANSPORT
