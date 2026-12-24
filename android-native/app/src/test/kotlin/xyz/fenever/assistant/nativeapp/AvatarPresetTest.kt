package xyz.fenever.assistant.nativeapp.ui

import kotlin.math.pow
import org.junit.Assert.*
import org.junit.Test

class AvatarPresetTest {
    @Test fun stableWireIdsAreUniqueAndLookupNeverAssignsAFallback() {
        val expected = listOf("sprout", "moon", "cloud", "mountain", "sun", "star", "whale", "rabbit")
        assertEquals(expected, AvatarPreset.entries.map { it.id })
        assertEquals(8, AvatarPreset.entries.map { it.id }.toSet().size)
        for (preset in AvatarPreset.entries)
            assertSame(preset, AvatarPreset.fromId(preset.id))
        assertNull(AvatarPreset.fromId(null))
        assertNull(AvatarPreset.fromId(""))
        assertNull(AvatarPreset.fromId("Sprout"))
        assertNull(AvatarPreset.fromId("future-preset"))
        assertEquals(8, AvatarPreset.entries.map { it.label }.toSet().size)
    }

    @Test fun exactOpaquePaletteAndHighContrastSilhouettes() {
        val expected = listOf(
            0xFF24483D to 0xFFC2F2D9, 0xFF343B69 to 0xFFF0E7CE,
            0xFF255563 to 0xFFD6F2F5, 0xFF36496B to 0xFFDDEAFF,
            0xFF794639 to 0xFFFFE0C6, 0xFF54416B to 0xFFF1E3FF,
            0xFF25566C to 0xFFD7F3FF, 0xFF704650 to 0xFFFFE1E6,
        )
        val palette = AvatarPreset.entries.map { it.backgroundArgb.toUInt().toLong() to it.foregroundArgb.toUInt().toLong() }
        assertEquals(expected, palette)
        for (preset in AvatarPreset.entries) {
            assertEquals(255, preset.backgroundArgb ushr 24)
            assertEquals(255, preset.foregroundArgb ushr 24)
            val contrast = (luminance(preset.foregroundArgb) + .05) /
                (luminance(preset.backgroundArgb) + .05)
            assertTrue("Insufficient contrast for ${preset.id}: $contrast", contrast >= 4.5)
        }
    }

    private fun luminance(argb: Int): Double {
        fun channel(shift: Int): Double {
            val value = ((argb ushr shift) and 255) / 255.0
            return if (value <= .04045) value / 12.92 else ((value + .055) / 1.055).pow(2.4)
        }
        return .2126 * channel(16) + .7152 * channel(8) + .0722 * channel(0)
    }
}
