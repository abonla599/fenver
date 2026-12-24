package xyz.fenever.assistant.nativeapp.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.size
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import kotlin.math.cos
import kotlin.math.sin

/** Fenver's eight original avatar illustrations, drawn on a 64-unit circular grid.
 * No font, bitmap asset, remote URL or theme-dependent color: each remains
 * distinguishable between the top bar's 24dp and profile/picker's 60dp.
 * Pass null for the description when the surrounding clickable row labels itself. */
@Composable
internal fun AvatarPresetImage(
    preset: AvatarPreset,
    modifier: Modifier = Modifier.size(48.dp),
    contentDescription: String? = preset.label,
) {
    val semantics = contentDescription?.let { label ->
        Modifier.semantics { this.contentDescription = label }
    } ?: Modifier
    Canvas(modifier.then(semantics)) { drawPresetAvatar(preset) }
}

/** A normalized coordinate helper. The avatar remains round even if a caller
 * provides an accidentally rectangular constraint. */
private class AvatarArt(private val scope: DrawScope, preset: AvatarPreset) {
    private val k = minOf(scope.size.width, scope.size.height) / 64f
    private val x = (scope.size.width - 64f * k) / 2f
    private val y = (scope.size.height - 64f * k) / 2f
    private val bg = Color(preset.backgroundArgb)
    private val fg = Color(preset.foregroundArgb)
    private fun pt(px: Float, py: Float) = Offset(x + px * k, y + py * k)

    fun disc() = scope.drawCircle(bg, radius = 32f * k, center = pt(32f, 32f))

    fun circle(cx: Float, cy: Float, radius: Float, cutout: Boolean = false) =
        scope.drawCircle(if (cutout) bg else fg, radius * k, pt(cx, cy))

    fun line(x1: Float, y1: Float, x2: Float, y2: Float, width: Float, cutout: Boolean = false) =
        scope.drawLine(if (cutout) bg else fg, pt(x1, y1), pt(x2, y2),
            strokeWidth = width * k, cap = StrokeCap.Round)

    fun oval(left: Float, top: Float, width: Float, height: Float) =
        scope.drawOval(fg, pt(left, top), Size(width * k, height * k))

    fun rounded(left: Float, top: Float, width: Float, height: Float, radius: Float) =
        scope.drawRoundRect(fg, pt(left, top), Size(width * k, height * k),
            CornerRadius(radius * k, radius * k))

    fun path(cutout: Boolean = false, draw: GlyphPath.() -> Unit) {
        val path = Path()
        GlyphPath(path, k, x, y).draw()
        scope.drawPath(path, if (cutout) bg else fg)
    }
}

private class GlyphPath(private val path: Path, private val k: Float,
                        private val x: Float, private val y: Float) {
    fun move(px: Float, py: Float) = path.moveTo(x + px * k, y + py * k)
    fun line(px: Float, py: Float) = path.lineTo(x + px * k, y + py * k)
    fun curve(ax: Float, ay: Float, bx: Float, by: Float, cx: Float, cy: Float) =
        path.cubicTo(x + ax * k, y + ay * k, x + bx * k, y + by * k, x + cx * k, y + cy * k)
    fun close() = path.close()
}

private fun DrawScope.drawPresetAvatar(preset: AvatarPreset) = with(AvatarArt(this, preset)) {
    disc()
    when (preset) {
        AvatarPreset.Sprout -> {
            line(32f, 48f, 32f, 30f, 4.6f)
            path {
                move(32f, 34f); curve(18f, 35f, 11f, 26f, 13f, 15f)
                curve(25f, 13f, 33f, 21f, 32f, 34f); close()
            }
            path {
                move(32f, 33f); curve(28f, 19f, 39f, 11f, 51f, 13f)
                curve(51f, 25f, 44f, 34f, 32f, 33f); close()
            }
            line(25f, 49f, 39f, 49f, 3.6f)
        }
        AvatarPreset.Moon -> {
            path {
                move(37f, 11f); curve(24f, 8f, 12f, 19f, 12f, 32f)
                curve(12f, 45f, 24f, 55f, 37f, 52f)
                curve(43f, 51f, 49f, 47f, 52f, 41f)
                curve(37f, 46f, 25f, 35f, 26f, 24f)
                curve(27f, 18f, 31f, 14f, 37f, 11f); close()
            }
            path {
                move(45f, 14f); line(47.4f, 20.6f); line(54f, 23f); line(47.4f, 25.4f)
                line(45f, 32f); line(42.6f, 25.4f); line(36f, 23f); line(42.6f, 20.6f); close()
            }
        }
        AvatarPreset.Cloud -> {
            path {
                move(15f, 45f); curve(9f, 45f, 6.5f, 39f, 8.5f, 33.5f)
                curve(10f, 29f, 14f, 27f, 18f, 27f)
                curve(20f, 17f, 27f, 13f, 35f, 16f)
                curve(41f, 18f, 44f, 23f, 45f, 29f)
                curve(53f, 28f, 57f, 34f, 55f, 40f)
                curve(54f, 44f, 50f, 45f, 46f, 45f)
                line(15f, 45f); close()
            }
        }
        AvatarPreset.Mountain -> {
            path {
                move(9f, 49f); line(26f, 16f); line(37f, 35f)
                line(43f, 25f); line(56f, 49f); close()
            }
            path(cutout = true) {
                move(21f, 26f); line(26f, 19f); line(31f, 28f)
                line(27f, 26f); line(24f, 30f); close()
            }
            circle(45f, 17f, 4f)
        }
        AvatarPreset.Sun -> {
            circle(32f, 32f, 13f)
            repeat(8) { i ->
                val a = i * Math.PI / 4.0
                val dx = cos(a).toFloat()
                val dy = sin(a).toFloat()
                line(32f + 19f * dx, 32f + 19f * dy,
                    32f + 25f * dx, 32f + 25f * dy, 4.1f)
            }
        }
        AvatarPreset.Star -> {
            path {
                repeat(10) { i ->
                    val r = if (i % 2 == 0) 24f else 11f
                    val a = -Math.PI / 2 + i * Math.PI / 5
                    val px = 32f + cos(a).toFloat() * r
                    val py = 32f + sin(a).toFloat() * r
                    if (i == 0) move(px, py) else line(px, py)
                }
                close()
            }
        }
        AvatarPreset.Whale -> {
            path {
                move(44f, 31f); curve(37f, 18f, 18f, 19f, 11f, 29f)
                curve(2.5f, 44f, 17f, 51f, 30f, 49f)
                curve(41f, 48f, 48f, 43f, 49f, 36f)
                curve(54f, 35f, 58f, 30f, 58f, 24f)
                curve(53f, 25f, 49f, 27f, 47f, 31f)
                curve(46f, 26f, 43f, 23f, 39f, 22f)
                curve(39f, 26f, 40f, 29f, 44f, 31f); close()
            }
            circle(17f, 34f, 2.2f, cutout = true)
            line(26f, 15f, 26f, 10f, 3.4f)
            line(20f, 13f, 17f, 9f, 3.2f)
            line(32f, 13f, 35f, 9f, 3.2f)
        }
        AvatarPreset.Rabbit -> {
            rounded(17f, 9f, 12f, 27f, 6f)
            rounded(35f, 9f, 12f, 27f, 6f)
            oval(12f, 25f, 40f, 29f)
            line(23f, 16f, 23f, 24f, 3.1f, cutout = true)
            line(41f, 16f, 41f, 24f, 3.1f, cutout = true)
            circle(24f, 39f, 2.3f, cutout = true)
            circle(40f, 39f, 2.3f, cutout = true)
            path(cutout = true) {
                move(29f, 44f); line(35f, 44f); line(32f, 47f); close()
            }
        }
    }
}
