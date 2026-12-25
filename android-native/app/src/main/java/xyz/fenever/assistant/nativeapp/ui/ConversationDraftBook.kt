package xyz.fenever.assistant.nativeapp.ui

import java.util.concurrent.atomic.AtomicBoolean
import kotlin.properties.ReadWriteProperty
import kotlin.reflect.KProperty

internal const val MAX_DRAFT_ATTACHMENTS = 5
internal const val MAX_HOST_STAGED_ATTACHMENTS = 20

/** Private one-shot work authority. Only the alive flag is read by IO; the
 * bucket, row and navigation state are owned by Main. No URI or file contents
 * are stored in the draft book. */
internal class DraftAttachmentToken {
    private val alive = AtomicBoolean(true)
    fun alive(): Boolean = alive.get()
    fun retire() { alive.set(false) }
}

internal enum class DraftAttachmentFailure(val display: String) {
    TOO_LARGE("超过大小限制"),
    UNAVAILABLE("文件不可读取"),
    PERMISSION("读取授权已失效"),
    UPLOAD("上传失败"),
    RESELECT("请重新选择"),
}

internal data class DraftAttachmentRow<A>(
    val token: DraftAttachmentToken,
    val label: String,
    val image: Boolean,
    val ready: A? = null,
    val failure: DraftAttachmentFailure? = null,
) {
    val failed get() = failure != null
}

/** A bucket survives navigation, not logout or process death. A completed
 * upload only replaces its own reservation, preserving picker order. */
internal class ConversationDraftBucket<D, A>(
    readDraft: () -> D,
    private val writeDraft: (D) -> Unit,
    private val readRows: () -> List<DraftAttachmentRow<A>>,
    private val writeRows: (List<DraftAttachmentRow<A>>) -> Unit,
    private val empty: () -> D,
    text: (D) -> String,
    private val attachmentId: (A) -> String,
    private val attachmentLabel: (A) -> String,
    private val attachmentImage: (A) -> Boolean,
    private val hostCurrent: () -> Boolean,
) {
    private var mounted = true
    fun current() = mounted && hostCurrent()
    val rows: List<DraftAttachmentRow<A>> get() = if (current()) readRows() else emptyList()
    val ready: List<A> get() = rows.mapNotNull { it.ready }
    val unfinishedCount: Int get() = rows.count { it.ready == null && !it.failed }
    val hasUnready: Boolean get() = rows.any { it.ready == null }
    val state = ComposerDraftState(
        { if (current()) readDraft() else empty() },
        { if (current()) writeDraft(it) },
        { ready }, ::replaceReady, empty, text, attachmentId)

    private fun replaceReady(next: List<A>) {
        if (!current()) return
        val normalized = next.distinctBy(attachmentId)
        val ids = normalized.map(attachmentId).toSet()
        // Retain staged rows when an accepted send only removes captured IDs.
        val retained = rows.filter { row ->
            val item = row.ready
            if (item == null || attachmentId(item) in ids) true
            else { row.token.retire(); false }
        }
        val retainedIds = retained.mapNotNull { it.ready?.let(attachmentId) }.toSet()
        val extras = normalized.filterNot { attachmentId(it) in retainedIds }
        writeRows(retained + extras.map { DraftAttachmentRow(DraftAttachmentToken().also { t -> t.retire() },
            attachmentLabel(it), attachmentImage(it), ready = it) })
    }

    fun reserve(labels: List<Pair<String, Boolean>>): List<DraftAttachmentToken>? {
        if (!current() || labels.isEmpty() || rows.size + labels.size > MAX_DRAFT_ATTACHMENTS) return null
        val added = labels.map { DraftAttachmentRow<A>(DraftAttachmentToken(), it.first, it.second) }
        writeRows(rows + added)
        return added.map { it.token }
    }

    fun owns(token: DraftAttachmentToken): Boolean =
        current() && token.alive() && rows.any { it.token === token && it.ready == null && !it.failed }

    fun identify(token: DraftAttachmentToken, label: String, image: Boolean) {
        if (!owns(token)) return
        writeRows(rows.map { if (it.token === token) it.copy(label = label, image = image) else it })
    }

    fun complete(token: DraftAttachmentToken, attachment: A) {
        if (!owns(token)) return
        val duplicate = ready.any { attachmentId(it) == attachmentId(attachment) }
        token.retire()
        writeRows(if (duplicate) rows.filterNot { it.token === token } else rows.map {
            if (it.token === token) it.copy(label = attachmentLabel(attachment),
                image = attachmentImage(attachment), ready = attachment) else it
        })
    }

    fun fail(token: DraftAttachmentToken, reason: DraftAttachmentFailure = DraftAttachmentFailure.RESELECT) {
        if (!owns(token)) return
        token.retire()
        writeRows(rows.map { if (it.token === token) it.copy(failure = reason) else it })
    }

    fun remove(token: DraftAttachmentToken) {
        if (!current() || rows.none { it.token === token }) return
        token.retire()
        writeRows(rows.filterNot { it.token === token })
    }

    fun dispose() {
        if (!mounted) return
        // Retire before clearing even if the old account is already gone.
        readRows().forEach { it.token.retire() }
        state.dispose()
        writeRows(emptyList())
        writeDraft(empty())
        mounted = false
    }
}

/** One mounted identity's drafts. Selection/adoption is synchronous with the
 * navigation event, not a LaunchedEffect that could publish an old composer
 * for a frame. Blank sessions are unique local buckets; adoption moves the
 * same object so a pre-send draft capture remains valid after creation. */
internal class ConversationDraftBook<D, A>(
    initialSession: String,
    private val create: () -> ConversationDraftBucket<D, A>,
    private val readActive: () -> ConversationDraftBucket<D, A>?,
    private val writeActive: (ConversationDraftBucket<D, A>) -> Unit,
    private val hostCurrent: () -> Boolean,
) {
    private val named = linkedMapOf<String, ConversationDraftBucket<D, A>>()
    private var local = create()
    private var mounted = true
    private var selected = initialSession
    init { writeActive(if (initialSession.isEmpty()) local else named.getOrPut(initialSession, create)) }

    val active: ConversationDraftBucket<D, A> get() = checkNotNull(readActive())
    fun isActive(bucket: ConversationDraftBucket<D, A>) = mounted && hostCurrent() && active === bucket
    fun select(id: String) {
        if (!mounted || !hostCurrent()) return
        if (id == selected) return
        selected = id
        writeActive(if (id.isEmpty()) local else named.getOrPut(id, create))
    }
    fun freshLocal() {
        if (!mounted || !hostCurrent()) return
        local.dispose()
        local = create()
        selected = ""
        writeActive(local)
    }
    fun canAdoptLocal(id: String) = mounted && hostCurrent() && id.isNotBlank() && id !in named
    fun adoptLocal(id: String) {
        if (!canAdoptLocal(id)) return
        if (selected != "") { select(id); return }
        named[id] = local
        selected = id
        local = create()
        writeActive(named.getValue(id))
    }
    fun drop(id: String) {
        if (!mounted || !hostCurrent() || id.isEmpty()) return
        named.remove(id)?.dispose()
        if (selected == id) writeActive(named.getOrPut(id, create))
    }
    fun reserve(bucket: ConversationDraftBucket<D, A>, labels: List<Pair<String, Boolean>>): List<DraftAttachmentToken>? {
        if (!isActive(bucket)) return null
        val outstanding = (named.values + local).sumOf { it.unfinishedCount }
        if (outstanding + labels.size > MAX_HOST_STAGED_ATTACHMENTS) return null
        return bucket.reserve(labels)
    }
    val rows get() = active.rows
    val hasUnready get() = active.hasUnready
    val draft: ReadWriteProperty<Any?, D> = object : ReadWriteProperty<Any?, D> {
        override fun getValue(thisRef: Any?, property: KProperty<*>) = active.state.draft.getValue(thisRef, property)
        override fun setValue(thisRef: Any?, property: KProperty<*>, value: D) {
            if (mounted && hostCurrent()) active.state.setDraft(value)
        }
    }
    val attachments: ReadWriteProperty<Any?, List<A>> = object : ReadWriteProperty<Any?, List<A>> {
        override fun getValue(thisRef: Any?, property: KProperty<*>) = active.ready
        override fun setValue(thisRef: Any?, property: KProperty<*>, value: List<A>) {
            if (mounted && hostCurrent()) active.state.attachments.setValue(thisRef, property, value)
        }
    }
    fun capture() = active.state.capture()
    fun owns(capture: ComposerDraftCapture<D>) = mounted && hostCurrent() && active.state.owns(capture)
    fun current(capture: ComposerDraftCapture<D>) = owns(capture) && active.state.current(capture)
    fun accepted(capture: ComposerDraftCapture<D>, sentText: String, sentAttachments: List<A>) {
        if (owns(capture)) active.state.accepted(capture, sentText, sentAttachments)
    }
    fun dispose() {
        if (!mounted) return
        (named.values + local).distinct().forEach { it.dispose() }
        named.clear()
        mounted = false
    }
}
