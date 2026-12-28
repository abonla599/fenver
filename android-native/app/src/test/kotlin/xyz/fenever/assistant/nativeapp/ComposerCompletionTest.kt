package xyz.fenever.assistant.nativeapp

import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.ui.localComposerCompletion

class ComposerCompletionTest {
    @Test fun strictPrefixOnlyAndCompletedTurnTakesPriority() {
        val p = localComposerCompletion("帮我", 2, 2, false,
            listOf("帮我列一下重点"), listOf("帮我设计海报"))!!
        assertEquals("列一下重点", p.suffix)
        assertEquals("帮我列一下重点", p.appendIfCurrent("帮我", 2, 2, false))
        assertNull(localComposerCompletion("未知前缀", 4, 4, false, emptyList(), emptyList()))
        assertNull(localComposerCompletion("帮", 1, 1, false, emptyList(), emptyList()))
        assertNull(localComposerCompletion("帮我整理一下重点", 8, 8, false, emptyList(), emptyList()))
    }

    @Test fun localGeneralAndHomeFallbacksDoNotSendOrReplaceDraft() {
        val home = localComposerCompletion("想几", 2, 2, false,
            emptyList(), listOf("想几个视频创意"))!!
        assertEquals("个视频创意", home.suffix)
        val common = localComposerCompletion("请用", 2, 2, false, emptyList(), emptyList())!!
        assertEquals("简单的话解释一下", common.suffix)
        assertNull(common.appendIfCurrent("请给", 2, 2, false))
        assertNull(common.appendIfCurrent("请用", 1, 1, false))
    }

    @Test fun imeAndSelectionsAreNeverInterrupted() {
        assertNull(localComposerCompletion("帮我", 2, 2, true, emptyList(), emptyList()))
        assertNull(localComposerCompletion("帮我", 0, 2, false, emptyList(), emptyList()))
        assertNull(localComposerCompletion("帮我", 2, 0, false, emptyList(), emptyList()))
        assertNull(localComposerCompletion("帮我", 1, 1, false, emptyList(), emptyList()))
        assertNull(localComposerCompletion("帮我\n", 3, 3, false, emptyList(), emptyList()))
        val p = localComposerCompletion("帮我", 2, 2, false, emptyList(), emptyList())!!
        assertNull(p.appendIfCurrent("帮我", 2, 2, true))
        assertNull(p.appendIfCurrent("帮我", 0, 2, false))
        assertNull(p.appendIfCurrent("帮我啊", 3, 3, false))
    }
}
