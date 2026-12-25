package xyz.fenever.assistant.nativeapp

import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.ui.*
import kotlin.random.Random

/** Compare the actual renderer helpers with the previous tail-copying semantics. */
class ConversationPerformanceTest {
    private fun previousBold(src: String): List<Pair<String, Boolean>> {
        val out = ArrayList<Pair<String, Boolean>>()
        var rest = src
        while (true) {
            val open = rest.indexOf("**")
            if (open < 0) { if (rest.isNotEmpty()) out.add(rest to false); break }
            if (open > 0) out.add(rest.substring(0, open) to false)
            rest = rest.substring(open + 2)
            val close = rest.indexOf("**")
            if (close < 0) { out.add("**" + rest to false); break }
            out.add(rest.substring(0, close) to true)
            rest = rest.substring(close + 2)
        }
        return out
    }

    private fun previousParts(text: String): List<Pair<String, Boolean>> {
        val parts = ArrayList<Pair<String, Boolean>>()
        var rest = text
        while (true) {
            val open = rest.indexOf("```")
            if (open < 0) { parts.add(rest to false); break }
            if (open > 0) parts.add(rest.substring(0, open) to false)
            rest = rest.substring(open + 3)
            val nl = rest.indexOf('\n').takeIf { it >= 0 && it < 40 } ?: 0
            if (nl > 0) rest = rest.substring(nl + 1)
            val close = rest.indexOf("```")
            if (close < 0) { parts.add(rest to true); break }
            parts.add(rest.substring(0, close) to true)
            rest = rest.substring((close + 3).let {
                val after = rest.indexOf('\n', it)
                if (after >= 0 && after - it < 40) after + 1 else it
            })
        }
        return parts
    }

    @Test fun exactEquivalenceAcrossRandomInputsAndBoundaryLengths() {
        val rng = Random(4417)
        val tokens = listOf("*", "**", "***", "`", "```", "````", "\n", " ", "甲", "😀", "abc")
        val edgeCases = listOf("", "**", "****", "*****", "```", "``````", "```\n",
            "prefix```${"a".repeat(39)}\ncode```end",
            "prefix```${"a".repeat(40)}\ncode```end",
            "```kt\ncode```${"a".repeat(39)}\nend",
            "```kt\ncode```${"a".repeat(40)}\nend")
        val inputs = edgeCases + List(5000) {
            buildString { repeat(rng.nextInt(0, 180)) { append(tokens[rng.nextInt(tokens.size)]) } }
        }
        for (input in inputs) {
            assertEquals(input, previousBold(input), boldSegments(input))
            assertEquals(input, previousParts(input), parseRichTextParts(input))
        }
    }

    @Test fun longMultiSegmentAndNoNewlineFencesAreEquivalent() {
        val bold = "开头**强调**尾".repeat(2000)
        val closed = "prefix```kt\nval x = \"**literal**\"\n```\n".repeat(1000)
        val noNewline = "prefix```**literal**```".repeat(2000)
        assertEquals(previousBold(bold), boldSegments(bold))
        assertEquals(previousParts(closed), parseRichTextParts(closed))
        assertEquals(previousParts(noNewline), parseRichTextParts(noNewline))
    }

    @Test fun largeThumbnailsUsePowerOfTwoSamplesAndBoundBothAxes() {
        assertEquals(2, attachmentPreviewSample(1920, 1080))
        assertEquals(4, attachmentPreviewSample(4096, 3072))
        assertEquals(8, attachmentPreviewSample(8000, 6000))
        assertEquals(16, attachmentPreviewSample(600, 16000))
        assertEquals(4, attachmentPreviewSample(2049, 40))
        assertEquals(ATTACHMENT_PREVIEW_MAX_BYTES * 4, ATTACHMENT_PREVIEW_CACHE_BYTES)
        val rng = Random(4418)
        repeat(10000) {
            val width = rng.nextInt(1, 32769)
            val height = rng.nextInt(1, 32769)
            val sample = attachmentPreviewSample(width, height)
            if (width.toLong() * height > 80_000_000L) assertNull(sample)
            else {
                assertNotNull(sample)
                val s = sample!!
                assertTrue(s >= 2 && s and (s - 1) == 0)
                assertTrue((width + s - 1) / s <= ATTACHMENT_PREVIEW_MAX_EDGE)
                assertTrue((height + s - 1) / s <= ATTACHMENT_PREVIEW_MAX_EDGE)
            }
        }
    }

    @Test fun invalidAndImplausiblyLargeHeadersFallBackWithoutPixels() {
        for ((w, h) in listOf(0 to 1, -1 to 100, 100 to 0, 32769 to 1,
                Int.MAX_VALUE to Int.MAX_VALUE, 10000 to 10000)) {
            assertNull(attachmentPreviewSample(w, h))
        }
    }
}
