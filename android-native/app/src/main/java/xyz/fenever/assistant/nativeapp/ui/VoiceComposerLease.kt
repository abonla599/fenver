package xyz.fenever.assistant.nativeapp.ui

/** A voice launch approves only its current composer intent. The recognition
 * result can outlive an attachment upload or edit in the very same session.
 * Snapshot rows (including one-shot tokens and readiness), the full draft
 * revision and the exact quote lease; any later change requires manual send.
 */
internal class VoiceComposerLease<O : Any, D, A>(
    val origin: O,
    private val draft: ComposerDraftCapture<D>,
    rows: List<DraftAttachmentRow<A>>,
    private val quoteLease: Any?,
) {
    private val rows = rows.toList()

    fun unchanged(composer: ConversationDraftBook<D, A>, currentQuoteLease: Any?): Boolean =
        composer.current(draft) && composer.rows == rows && quoteLease === currentQuoteLease
}
