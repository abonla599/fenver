package xyz.fenever.assistant.nativeapp.ui

internal sealed interface BlankTapTarget

/** Only one layer is dismissed per otherwise unclaimed tap. */
internal enum class BlankDismissTarget : BlankTapTarget { Attachments, Keyboard }

internal fun blankDismissTarget(attachmentsOpen: Boolean, typing: Boolean): BlankDismissTarget? =
    when {
        attachmentsOpen -> BlankDismissTarget.Attachments
        typing -> BlankDismissTarget.Keyboard
        else -> null
    }

internal enum class BlankTapStep { Cancel, Wait, Dismiss }

/** The observer terminates the gesture on Cancel (even if the finger later
 * returns to its starting position). It never consumes a pointer change. */
internal fun blankTapStep(
    samePointer: Boolean,
    consumed: Boolean,
    movement: Float,
    slop: Float,
    elapsedMs: Long,
    holdMs: Long,
    pressed: Boolean,
): BlankTapStep = when {
    !samePointer || consumed || !movement.isFinite() || movement < 0f ||
        !slop.isFinite() || movement >= slop || elapsedMs < 0L || elapsedMs >= holdMs -> BlankTapStep.Cancel
    pressed -> BlankTapStep.Wait
    else -> BlankTapStep.Dismiss
}

/** Bind the whole gesture to the displayed reply, even after a same-row reselect. */
internal data class ReplyBlankTap(val lease: Any, val layer: BlankDismissTarget?) : BlankTapTarget {
    fun dismiss(currentLease: Any?, currentLayer: BlankDismissTarget?, editing: Boolean,
                dismissLayer: (BlankDismissTarget) -> Unit, exitReply: () -> Unit) {
        if (lease !== currentLease || layer != currentLayer || editing) return
        if (layer != null) dismissLayer(layer) else exitReply()
    }
}
