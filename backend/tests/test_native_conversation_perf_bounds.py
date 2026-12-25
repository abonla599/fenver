"""Source wiring guards; actual parser/sizing behavior is exercised by JVM tests."""
from pathlib import Path

UI = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"


def test_thumbnail_cache_is_byte_bounded_and_decode_stays_off_main():
    host = (UI / "ChatUi.kt").read_text()
    presentation = (UI / "ConversationPresentation.kt").read_text()
    cache = host.split("val thumbnailCache = remember(navigationStore)", 1)[1].split("DisposableEffect(thumbnailCache)", 1)[0]
    assert "ATTACHMENT_PREVIEW_CACHE_BYTES" in cache
    assert "override fun sizeOf" in cache and "value.allocationByteCount" in cache
    preview = presentation.split("private fun AttPreview(", 1)[1].split("private fun decodeAttachmentPreview", 1)[0]
    assert "withContext(Dispatchers.Default)" in preview
    assert "decodeAttachmentPreview(bytes)" in preview
    assert "b != null && current() && scope.current()" in preview
    decode = presentation.split("private fun decodeAttachmentPreview", 1)[1].split("/* 轻量 Markdown", 1)[0]
    assert decode.index("inJustDecodeBounds = true") < decode.index("attachmentPreviewSample") < decode.index("inSampleSize = sample")
    assert "bitmap.allocationByteCount > ATTACHMENT_PREVIEW_MAX_BYTES" in decode
    assert "bitmap.recycle()" in decode
    assert "cache.put(cacheKey, b)" in preview


def test_markdown_parsers_do_not_copy_the_remaining_text_per_pair():
    presentation = (UI / "ConversationPresentation.kt").read_text()
    bold = presentation.split("internal fun boldSegments", 1)[1].split("private fun boldAnnotated", 1)[0]
    rich = presentation.split("internal fun parseRichTextParts", 1)[1].split("/** 正文渲染", 1)[0]
    for parser in (bold, rich):
        assert "var cursor = 0" in parser and "var rest" not in parser
    assert "minOf(40, text.length - start)" in rich
    assert "for (i in start until end)" in rich


def test_preference_read_optimizations_keep_current_values_authoritative():
    prefs = (UI.parent / "Prefs.kt").read_text()
    host = (UI / "ChatUi.kt").read_text()
    followup = prefs.split("private fun followUpModelKey", 1)[1].split("fun setFollowUpModelEnabled", 1)[0]
    assert 'lowerHex(java.security.MessageDigest.getInstance("SHA-256").digest(scope))' in followup
    assert 'sp.getBoolean(followUpModelKey(owner, server), false)' in followup
    assert 'budgetCache.read(sp.getString(budgetMapKey(), "{}") ?: "{}")' in prefs
    assert "val map = budgetMap().toMutableMap()" in prefs
    current_provider = host.split("fun currentProvider()", 1)[1].split("fun modelCapK()", 1)[0]
    assert current_provider.count("Prefs.defaultProviderId") == 1
    assert "providers.firstOrNull { it.id == preferredId }" in current_provider
    assert "if (listed != null && listed.usable) listed else serverDefaultProvider()" in current_provider
    followup_coordinator = (UI / "TurnFollowUpCoordinator.kt").read_text()
    final_user = followup_coordinator.split("fun finalUser", 1)[1].split("fun modelKey", 1)[0]
    assert 'lastMatchingBeforeTail(messages) { it.role == "user" }' in final_user
    # Privacy and freshness guards still use actual mounted identity.
    assert "fun identityCurrent() = identityId.isNotBlank() && Prefs.currentId == identityId" in host
    assert "Prefs.requestIdentity() != identity" in (UI / "ConversationPresentation.kt").read_text()


def test_drag_hot_path_avoids_boundary_read_but_start_end_still_validate():
    deck = (UI / "HomeDeckUi.kt").read_text()
    start = deck.split("onDragStart = {", 1)[1].split("onDrag =", 1)[0]
    move = deck.split("onDrag = { delta, range ->", 1)[1].split("onDragEnd =", 1)[0]
    end = deck.split("onDragEnd = {", 1)[1].split("onDragCancel =", 1)[0]
    assert "latestValidate()" in start and "latestValidate()" in end
    assert "motion.move(" in move
    assert not any(token in move for token in ("Prefs.", "latestValidate()", "publishBoundary()", "Api."))
