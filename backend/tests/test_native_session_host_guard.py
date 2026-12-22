"""Shape-level guards for actual Compose dispatch and publication boundaries."""
from pathlib import Path

UI = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"
CHAT = (UI / "ChatUi.kt").read_text()


def section(start, end):
    return CHAT.split(start, 1)[1].split(end, 1)[0]


def test_destroyed_host_never_behaves_like_a_fresh_draft():
    guard = section("fun historyWritesBlocked()", "LaunchedEffect(status)")
    assert "!hostCurrent()" in guard
    assert "if (!hostCurrent()) return false" in guard
    logout = section("fun logoutIf401(", "fun taskReadError(")
    assert logout.index("if (!hostCurrent()) return true") < logout.index("Prefs.forgetCurrent()")


def test_create_session_bound_before_and_after_both_awaits():
    create = section("suspend fun ensureSession(", "/* app.js pullFromHistory")
    assert create.index("if (!requestCurrent() || !allowHistoryWrite()) return false") < create.index("Api.createSession")
    assert create.index("val ticket = navigation.capture()") < create.index("Api.createSession")
    assert create.index("Api.createSession") < create.index("if (!requestCurrent() || !navigation.current(ticket, ::identityCurrent)) return false") < create.index("Prefs.lastSessionId =")
    assert create.index("val createdTicket = navigation.capture()") < create.index("Api.listSessions(listTicket.identity)") < create.index("if (!requestCurrent() || !navigation.current(createdTicket, ::identityCurrent)) return false") < create.index("publishCatalog(listTicket, fresh)")
    assert "navigation.current(createdTicket, ::identityCurrent)" in create
    assert create.rindex("if (!requestCurrent() || !navigation.current(ticket, ::identityCurrent)) return false") < create.index("logoutIf401(e)")


def test_old_persist_result_does_not_reset_active_session():
    persist = section("suspend fun persist(", "suspend fun refreshMessageMetadata(")
    assert persist.index("val ticket = navigation.capture()") < persist.index("Api.replaceMessages(ticket.sessionId")
    assert persist.index("Api.replaceMessages(ticket.sessionId") < persist.index("if (!messageScope.current() || !navigation.current(ticket, ::identityCurrent)) return false") < persist.index("NetMinder.noteSuccess()")
    assert persist.rindex("if (!messageScope.current() || !navigation.current(ticket, ::identityCurrent)) return false") < persist.index("logoutIf401(e)") < persist.index('Prefs.lastSessionId = ""')
    assert "if (navigation.current(resetTicket, ::identityCurrent)) publishCatalog(listTicket, it)" in persist


def test_stale_startup_read_cannot_update_global_prefs():
    load = section("suspend fun loadModelsNow(", "fun saveModelCapabilities(")
    assert load.index("if (!hostCurrent()) return") < load.index("Api.models(identity)")
    assert load.index("Api.models(identity)") < load.rindex("if (!hostCurrent()) return") < load.index("Prefs.defaultProviderId =")
    assert "it.sameMountAs(bootProviderScope)" in load
    assert load.index("if (providerProvenance != null && providerProvenance != requestModelScope)") < load.index("Api.models(identity)")
    assert load.index("providerProvenance = null") < load.index("Api.models(identity)")
    assert load.index("val requestModelScope") < load.index("Api.models(identity)")
    assert load.index("Api.models(identity)") < load.index("if (requestModelScope != currentProviderScope()) return") < load.index("providers = r.models")
    assert "providerProvenance = requestModelScope" in load
    refresh = section("suspend fun refreshSessionsNow()", "fun refreshSessions()")
    assert refresh.index("if (!hostCurrent()) return null") < refresh.index("Api.listSessions(ticket.identity)")
    assert refresh.index("Api.listSessions(ticket.identity)") < refresh.index("publishCatalog(ticket, fresh)")
    assert "hostCurrent() && sessionCatalog.publish(ticket, fresh, Prefs.requestIdentity())" in CHAT
