package xyz.fenever.assistant.nativeapp.ui

/** Width-only sizing. The composer already fills the window's usable width;
 * IME motion shortens that viewport but must not resize/recompose its controls.
 * All action hit targets stay 48dp even when their painted surfaces get smaller.
 */
internal data class ComposerControlsMetrics(
    val visualDiameterDp: Int,
    val iconDp: Int,
    val horizontalPaddingDp: Int,
    val verticalPaddingDp: Int,
    val gapDp: Int,
)

internal fun composerControlsMetrics(availableWidthDp: Int): ComposerControlsMetrics =
    if (availableWidthDp < 336)
        ComposerControlsMetrics(38, 22, 6, 7, 4)
    else
        ComposerControlsMetrics(40, 24, 8, 8, 6)
