from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp"
CHAT = (ROOT / "ui/ChatUi.kt").read_text()
API = (ROOT / "Api.kt").read_text()
SESSION_API = (ROOT / "SessionApi.kt").read_text()
PREFS = (ROOT / "Prefs.kt").read_text()
STATE = (ROOT / "ui/SessionCatalogState.kt").read_text()
DRAWER = (ROOT / "ui/SessionListUi.kt").read_text()
VM = (ROOT / "ui/SessionCatalogViewModel.kt").read_text()


def test_proven_catalog_only_warms_and_persists_original_origin():
    assert 'val sessionsOrigin: String = ""' in PREFS
    assert "canWarmSessionSnapshot(bootSnapshot.owner, bootSnapshot.sessionsOrigin, catalogIdentity)" in CHAT
    assert "val sessions by catalogVm.sessionsState" in CHAT
    assert "var sessions by remember" not in CHAT
    assert "if (warm) initial.toList() else emptyList()" in VM
    assert "catalog.dispose()" in VM
    assert "hostCurrent() && sessionCatalog.publish(ticket, fresh, Prefs.requestIdentity())" in CHAT
    assert "Api.listSessions()" not in CHAT
    assert "if (!sessionProof && !modelProof) return" in CHAT
    assert "if (sessionProof) next = next.copy(sessions = sessions, sessionsOrigin = current.server)" in CHAT
    assert "if (modelProof && proof != null) next = next.copy(models = providers," in CHAT


def test_drawer_projection_and_confirmed_delete_scope():
    assert "var sessions by remember" not in DRAWER
    assert "sessions = if (drawerCurrent()) sessions else emptyList()" in CHAT
    assert "onPrepareDelete(s.session_id)" in DRAWER
    assert "删除这个会话？" in DRAWER
    assert "Api.deleteSession(" not in DRAWER
    delete = CHAT.split("suspend fun deleteConfirmedSession(", 1)[1].split("// 离开任务中心", 1)[0]
    assert "Prefs.latestRenewalScope(ticket.identity)" in delete
    assert delete.index("sessionCatalog.claimDelete(ticket") < delete.index("Api.deleteSession(ticket.sessionId, requestScope)") < delete.index("sessionCatalog.completeDelete(ticket")
    assert "intent.shouldResetSelection(navigation, Prefs.requestIdentity())" in delete
    assert 'sessionApi.deleteSession(id, scope)' in API
    assert 'messageRequest = ::messageRequest' in API
    assert 'messageRequest("/v1/sessions/" + enc(id), null, "DELETE", scope)' in SESSION_API


def test_create_reserve_before_post_and_publish_confirmed_row_before_refresh():
    drawer = CHAT.split("onNewChat = {", 1)[1].split("onOpen =", 1)[0]
    create = CHAT.split("suspend fun ensureSession(", 1)[1].split("/* app.js pullFromHistory", 1)[0]
    assert drawer.index("sessionCatalog.creationBusy()") < drawer.index('sessionId = ""')
    assert "scope.launch(start = CoroutineStart.UNDISPATCHED)" in drawer
    assert create.index("sessionCatalog.beginCreation(catalogIdentity)") < create.index("Api.createSession(currentProvider()?.id, creation.identity)")
    assert create.index("created.session_id.isBlank()") < create.index("sessionCatalog.recordCreated") < create.index("Api.listSessions(listTicket.identity)")
    assert "sessionCatalog.finishCreation(creation)" in create
    assert "sessionApi.createSession(model, identity)" in API.split("internal suspend fun createSession(", 1)[1].split("suspend fun getSession", 1)[0]
    assert "call(path, method, expectedIdentity = identity)" in API
    assert 'enc(model)), "POST", identity)' in SESSION_API.split("suspend fun createSession(", 1)[1].split("suspend fun getSession", 1)[0]
    record = STATE.split("fun recordCreated(", 1)[1].split("fun finishCreation", 1)[0]
    assert "latest = null" in record and "proof =" not in record
