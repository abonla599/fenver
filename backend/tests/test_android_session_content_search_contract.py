"""Source wiring only; Native JVM/build workflow verifies Kotlin separately."""
from pathlib import Path

NATIVE = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp"


def test_search_uses_existing_account_bound_transport_and_private_body():
    raw = (NATIVE / "SessionApi.kt").read_text(encoding="utf-8")
    start = raw.index("suspend fun searchSessionContent(")
    end = raw.index("suspend fun createSession(", start)
    method = raw[start:end]
    assert 'messageRequest("/v1/session-search", body, "POST", scope)' in method
    assert 'put("query", JsonPrimitive(query.trim()))' in method
    assert "reply.sessions.size <= 50" in method
    api = (NATIVE / "Api.kt").read_text(encoding="utf-8")
    method = api[api.index("internal suspend fun searchSessionContent("):api.index("internal suspend fun createSession(")]
    assert "messageScope(identity.owner, identity.server)" in method
    assert "scope.renewal?.identity != identity" in method
    assert method.count("!scope.current()") == 2
    assert "sessionApi.searchSessionContent(query, scope)" in method


def test_search_preserves_catalog_and_account_bound_display():
    drawer = (NATIVE / "ui/SessionListUi.kt").read_text(encoding="utf-8")
    assert "remember(searchIdentity, tick, search)" in drawer
    assert "LaunchedEffect(searchIdentity, tick, search)" in drawer
    assert "delay(350)" in drawer
    assert "if (hostCurrent() && search.trim() == query) remoteSearch = reply" in drawer
    assert "throw cancel" in drawer
    assert "s.session_id in remoteIds" in drawer
    assert "groupedListAll.forEach" in drawer
    assert "正文搜索暂不可用，仅显示标题匹配" in drawer
    assert "仅显示部分匹配结果" in drawer
    assert "remoteSearch?.complete == true && !missingCatalog" in drawer
    chat = (NATIVE / "ui/ChatUi.kt").read_text(encoding="utf-8")
    fragment = chat[chat.index("onSearchContent = { query ->"):chat.index("onClose = { closeDrawer() }", chat.index("onSearchContent = { query ->"))]
    assert fragment.count("!drawerCurrent()") == 2
    assert "Api.searchSessionContent(query, catalogIdentity)" in fragment
    assert "androidx.compose.runtime.key(catalogIdentity)" in chat
    assert "sessions.any { it.session_id == id }" in chat
