package xyz.fenever.assistant.nativeapp.ui

import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.sin

/** Original wave geometry, computed only when count changes. Values in dp. */
internal data class VoiceWaveWeight(val center: Float, val jitter: Float) {
    val alpha: Float get() = 0.55f + 0.45f * center
    fun height(level: Float, pulse: Float): Float =
        (4f + 24f * (0.2f + 0.8f * level) * center * (0.4f + 0.6f * jitter) * pulse)
            .coerceIn(3f, 28f)
}

internal fun voiceWaveWeights(bars: Int): List<VoiceWaveWeight> = List(bars.coerceAtLeast(0)) { i ->
    val t = if (bars > 1) i / (bars - 1).toFloat() else 0.5f
    val center = sin(t * PI.toFloat()) * 0.7f + 0.3f
    val raw = sin(i * 12.9898f) * 43758.5453f
    VoiceWaveWeight(center, abs(raw - raw.toInt()))
}
