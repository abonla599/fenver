package xyz.fenever.assistant.nativeapp

import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.ui.LocalReadAloudPolicy
import xyz.fenever.assistant.nativeapp.ui.ReadAloudVoice

class LocalReadAloudPolicyTest {
    @Test fun networkMissingAndWrongLanguageNeverFallback() {
        val remote = ReadAloudVoice("remote", "zh-CN", true, true)
        val missing = ReadAloudVoice("missing", "zh-CN", false, false)
        val english = ReadAloudVoice("en", "en-US", false, true)
        val taiwan = ReadAloudVoice("tw", "zh-TW", false, true)
        val chinese = ReadAloudVoice("cn", "zh-CN", false, true)
        assertNull(LocalReadAloudPolicy.chooseVoice(listOf(remote, missing, english), "zh"))
        assertEquals(chinese, LocalReadAloudPolicy.chooseVoice(listOf(taiwan, remote, chinese), "zh"))
        assertEquals(english, LocalReadAloudPolicy.chooseVoice(listOf(chinese, english), "en"))
        assertNull(LocalReadAloudPolicy.chooseVoice(listOf(ReadAloudVoice("", "zh-CN", false, true)), "zh"))
    }

    @Test fun chineseEnglishAndUnicodeChunksPreserved() {
        val text = "合成回答🙂，".repeat(60)
        val chunks = LocalReadAloudPolicy.split(text)
        assertEquals(text, chunks.joinToString(""))
        assertTrue(chunks.size > 1)
        assertTrue(chunks.all { it.codePointCount(0, it.length) <= LocalReadAloudPolicy.CHUNK })
        assertTrue(chunks.none { Character.isLowSurrogate(it.first()) || Character.isHighSurrogate(it.last()) })
        assertEquals("zh", LocalReadAloudPolicy.language("Fenver 合成语音"))
        assertEquals("en", LocalReadAloudPolicy.language("A synthetic answer."))
        assertTrue(LocalReadAloudPolicy.split(" ").isEmpty())
        assertTrue(LocalReadAloudPolicy.split("x".repeat(LocalReadAloudPolicy.MAX_TEXT + 1)).isEmpty())
    }
}
