package xyz.fenever.assistant.nativeapp.ui

import kotlin.properties.ReadWriteProperty
import kotlin.reflect.KProperty

internal data class ComposerDraftCapture<D>(val value: D, val revision: Long, val contentRevision: Long, val owner: Any)

/** Mounted memory-only composer. Capture the actual TextFieldValue (selection
 * and IME composition included) and attachment set before any suspended send. */
internal class ComposerDraftState<D, A>(
    private val readDraft: () -> D,
    private val writeDraft: (D) -> Unit,
    private val readAttachments: () -> List<A>,
    private val writeAttachments: (List<A>) -> Unit,
    private val empty: () -> D,
    private val text: (D) -> String,
    private val attachmentId: (A) -> String,
) {
    private val owner = Any()
    private var revision = 0L
    private var contentRevision = 0L
    var editorLease: Any = Any()
        private set
    private var mounted = true
    val draft: ReadWriteProperty<Any?, D> = object : ReadWriteProperty<Any?, D> {
        override fun getValue(thisRef: Any?, property: KProperty<*>): D = readDraft()
        override fun setValue(thisRef: Any?, property: KProperty<*>, value: D) { setDraft(value) }
    }
    val attachments: ReadWriteProperty<Any?, List<A>> = object : ReadWriteProperty<Any?, List<A>> {
        override fun getValue(thisRef: Any?, property: KProperty<*>): List<A> = readAttachments()
        override fun setValue(thisRef: Any?, property: KProperty<*>, value: List<A>) {
            if (mounted) writeAttachments(value.toList())
        }
    }
    fun setDraft(value: D) {
        if (!mounted) return
        revision++
        if (text(readDraft()) != text(value)) contentRevision++
        writeDraft(value)
    }
    fun capture() = ComposerDraftCapture(readDraft(), revision, contentRevision, owner)
    fun ownsEditor(lease: Any): Boolean = mounted && editorLease === lease

    // A retained bucket may return to focus after a different composer. Its
    // draft/attachment ownership survives, but a TextField/platform callback
    // from the previous visible activation must not become current again.
    fun renewEditorLease() {
        if (mounted) editorLease = Any()
    }
    // An edited draft is still the same mounted composer; recovery may append
    // a valid unsent speech transcript without treating a new edit as disposable.
    fun owns(capture: ComposerDraftCapture<D>): Boolean = mounted && capture.owner === owner
    fun current(capture: ComposerDraftCapture<D>): Boolean =
        owns(capture) && capture.revision == revision && readDraft() == capture.value
    fun accepted(capture: ComposerDraftCapture<D>, sentText: String, sentAttachments: List<A>) {
        if (!mounted || capture.owner !== owner) return
        val sentIds = sentAttachments.map(attachmentId).toSet()
        writeAttachments(readAttachments().filterNot { attachmentId(it) in sentIds })
        if (capture.contentRevision == contentRevision && text(readDraft()) == text(capture.value) &&
            sentText == text(capture.value).trim()) {
            // Cursor, composition and identical-value callbacks are not a new draft.
            // Retire only the consumed editor, not a genuinely edited draft.
            editorLease = Any()
            setDraft(empty())
        }
    }
    fun dispose() {
        mounted = false
        writeDraft(empty())
        writeAttachments(emptyList())
    }
}
