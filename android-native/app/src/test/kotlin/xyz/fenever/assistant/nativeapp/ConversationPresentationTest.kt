package xyz.fenever.assistant.nativeapp

import org.junit.Assert.assertEquals
import org.junit.Test
import xyz.fenever.assistant.nativeapp.ui.boldSegments
import xyz.fenever.assistant.nativeapp.ui.parseRichTextParts
import xyz.fenever.assistant.nativeapp.ui.searchSourceName

/** Real parser tests; the presentation move must not reinterpret Markdown. */
class ConversationPresentationTest {
    @Test fun pairedBoldAndUnfinishedMarkersKeepExistingRules() {
        assertEquals(listOf("前" to false, "粗体" to true, " 2 * 3 " to false,
            "**未完成" to false), boldSegments("前**粗体** 2 * 3 **未完成"))
        assertEquals(emptyList<Pair<String, Boolean>>(), boldSegments(""))
    }

    @Test fun codeFenceStaysVerbatimAndUnclosedFenceRemainsVisible() {
        val code = "val x = \"**literal**\"\n"
        assertEquals(listOf("前**粗体**\n" to false, code to true, "后" to false),
            parseRichTextParts("前**粗体**\n```kotlin\n" + code + "```\n后"))
        assertEquals(listOf("前" to false, "unfinished" to true),
            parseRichTextParts("前```kt\nunfinished"))
        assertEquals(listOf("" to false), parseRichTextParts(""))
    }

    @Test fun sourceLabelsRetainExistingUnknownAndEmptyFallback() {
        assertEquals("博查", searchSourceName(" bocha "))
        assertEquals("Tavily", searchSourceName("tavily"))
        assertEquals("必应", searchSourceName("bing"))
        assertEquals("custom-source", searchSourceName("  custom-source "))
        assertEquals("", searchSourceName(" "))
    }
}
