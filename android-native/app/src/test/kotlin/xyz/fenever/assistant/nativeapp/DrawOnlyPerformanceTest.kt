package xyz.fenever.assistant.nativeapp.ui

import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.sin
import org.junit.Assert.*
import org.junit.Test

class DrawOnlyPerformanceTest {
    private class CountingBuffer : CharSequence {
        val content = StringBuilder()
        var materializations = 0
        override val length get() = content.length
        override fun get(index: Int) = content[index]
        override fun subSequence(startIndex: Int, endIndex: Int) = content.subSequence(startIndex, endIndex)
        override fun toString(): String { materializations++; return content.toString() }
    }
    @Test fun idleTicksDoNotMaterializeAppendOnlySnapshot() {
        val acc = CountingBuffer()
        val cursor = AppendOnlySnapshot()
        repeat(100) { assertNull(cursor.next(acc)) }
        assertEquals(0, acc.materializations)
        acc.content.append("你好")
        assertEquals("你好", cursor.next(acc))
        repeat(100) { assertNull(cursor.next(acc)) }
        assertEquals(1, acc.materializations)
        acc.content.append(" 🌱")
        assertEquals("你好 🌱", cursor.next(acc))
        assertEquals(2, acc.materializations)
    }
    @Test fun oneRunCannotInheritAnotherRunsCursor() {
        val first = CountingBuffer().apply { content.append("A") }
        val second = CountingBuffer().apply { content.append("B") }
        assertEquals("A", AppendOnlySnapshot().next(first))
        assertEquals("B", AppendOnlySnapshot().next(second))
    }
    @Test fun canvasWeightsAndAlphaExactlyMatchOriginalFormula() {
        for (bars in listOf(1, 24, 30)) {
            val weights = voiceWaveWeights(bars)
            assertEquals(bars, weights.size)
            for (i in 0 until bars) {
                val t = if (bars > 1) i / (bars - 1).toFloat() else 0.5f
                val center = sin(t * PI.toFloat()) * 0.7f + 0.3f
                val raw = sin(i * 12.9898f) * 43758.5453f
                val jitter = abs(raw - raw.toInt())
                assertEquals(0.55f + 0.45f * center, weights[i].alpha, 0.00001f)
                for (level in listOf(0f, 0.15f, 1f)) for (pulse in listOf(0.85f, 1f, 1.15f)) {
                    val amp = 0.2f + 0.8f * level
                    val old = (4f + 24f * amp * center * (0.4f + 0.6f * jitter) * pulse).coerceIn(3f, 28f)
                    assertEquals(old, weights[i].height(level, pulse), 0.00001f)
                }
            }
        }
    }
}
