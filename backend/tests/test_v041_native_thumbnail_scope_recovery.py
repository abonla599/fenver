from pathlib import Path
UI = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui/ChatUi.kt"


def test_thumbnail_cache_is_mounted_and_fetch_does_not_rebind_identity():
    c = UI.read_text()
    assert "private object AttCache" not in c
    assert "val thumbnailCache = remember(navigationStore)" in c
    assert "thumbnailCache.evictAll()" in c
    assert "thumbnailIdentity = catalogIdentity" in c
    assert "thumbnailEligible = live && card.sid == sessionId" in c
    assert "messages.any { it.localId == m.localId && it.attachments == m.attachments }" in c
    presentation = UI.with_name("ConversationPresentation.kt").read_text()
    assert "AttachmentPreviewKey(val identity: RenewalIdentity, val id: String)" in presentation
    preview = presentation.split("internal fun AttPreview(", 1)[1].split("/* 轻量 Markdown", 1)[0]
    assert "Prefs.requestIdentity() != identity" in preview
    assert "Api.messageScope(identity.owner, identity.server)" in preview
    assert "scope.renewal?.identity != identity || !scope.current()" in preview
    assert "Api.uploadBytes(a.id, scope)" in preview
    assert "if (!current() || !scope.current()) return@LaunchedEffect" in preview
    assert "b != null && current() && scope.current()" in preview
    assert "cache.put(cacheKey, b)" in preview
    assert "withContext(Dispatchers.Default)" in preview
