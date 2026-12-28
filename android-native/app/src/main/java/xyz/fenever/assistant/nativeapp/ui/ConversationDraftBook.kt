package xyz.fenever.assistant.nativeapp.ui

import java.util.concurrent.atomic.AtomicBoolean
import kotlin.properties.ReadWriteProperty
import kotlin.reflect.KProperty
import xyz.fenever.assistant.nativeapp.canHandOffDraft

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

internal enum class DraftAttachmentProgress(val display: String) {
    QUEUED("排队中"), READING("读取中"), UPLOADING("上传中"),
}

internal data class DraftAttachmentRow<A>(
    val token: DraftAttachmentToken,
    val label: String,
    val image: Boolean,
    val ready: A? = null,
    val failure: DraftAttachmentFailure? = null,
    val progress: DraftAttachmentProgress = DraftAttachmentProgress.QUEUED,
) {
    val failed get() = failure != null

    fun feedback(index: Int, total: Int, readyText: String = "已就绪"): String {
        val status = if (ready != null) readyText else failure?.display ?: progress.display
        return if (total > 1) "${index + 1}/$total $status" else status
    }
}

/** A bucket survives navigation, not logout or process death. A completed
 * upload only replaces its own reservation, preserving picker order. */
internal class ConversationDraftBucket<D, A>(
    private val readDraft: () -> D,
    private val writeDraft: (D) -> Unit,
    private val readRows: () -> List<DraftAttachmentRow<A>>,
    private val writeRows: (List<DraftAttachmentRow<A>>) -> Unit,
    private val empty: () -> D,
    private val text: (D) -> String,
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
    fun hasDraft() = current() && (text(readDraft()).isNotEmpty() || rows.isNotEmpty())
    fun handoffValue(sessionId: String): D? =
        if (current()) readDraft().takeIf { canHandOffDraft(sessionId, text(it)) } else null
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

    fun beginRead(token: DraftAttachmentToken) {
        if (!owns(token)) return
        writeRows(rows.map { if (it.token === token) it.copy(progress = DraftAttachmentProgress.READING) else it })
    }

    fun identify(token: DraftAttachmentToken, label: String, image: Boolean) {
        if (!owns(token)) return
        writeRows(rows.map { if (it.token === token) it.copy(label = label, image = image,
            progress = DraftAttachmentProgress.UPLOADING) else it })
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

/** Snapshot an editor activation alongside its retained bucket. Observers see
 * a new record even when A→B→A occurs in one Compose snapshot. The bucket
 * (text, attachment tokens and send captures) itself is never recreated. */
internal data class DraftEditorActivation<D, A>(
    val bucket: ConversationDraftBucket<D, A>,
    val lease: Any = bucket.state.editorLease,
)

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
    private data class ReplyKey(val sessionId: String, val messageRef: String)
    private val replies = linkedMapOf<ReplyKey, ConversationDraftBucket<D, A>>()
    private var selectedReply: ReplyKey? = null
    private var local = create()
    private var mounted = true
    private var selected = initialSession
    init { activate(if (initialSession.isEmpty()) local else named.getOrPut(initialSession, create)) }

    private fun activate(bucket: ConversationDraftBucket<D, A>) {
        if (readActive() === bucket) return
        bucket.state.renewEditorLease()
        writeActive(bucket)
    }

    val active: ConversationDraftBucket<D, A> get() = checkNotNull(readActive())
    fun isActive(bucket: ConversationDraftBucket<D, A>) = mounted && hostCurrent() && active === bucket
    fun ownsActiveEditor(lease: Any) = mounted && hostCurrent() && active.state.ownsEditor(lease)
    private fun ordinaryBucket() = if (selected.isEmpty()) local else named.getOrPut(selected, create)

    fun isReplyActive(sessionId: String, messageRef: String): Boolean =
        mounted && hostCurrent() && selectedReply == ReplyKey(sessionId, messageRef) &&
            replies[ReplyKey(sessionId, messageRef)] === active

    /** Reply drafts and staged attachments are separate from the ordinary session draft.
     * Empty reply buckets are retired on exit; nonempty drafts remain at the same ref. */
    fun selectReply(sessionId: String, messageRef: String): Boolean {
        if (!mounted || !hostCurrent() || sessionId.isBlank() || messageRef.isBlank() ||
            sessionId != selected) return false
        val key = ReplyKey(sessionId, messageRef)
        if (selectedReply == key) return isReplyActive(sessionId, messageRef)
        closeReply()
        selectedReply = key
        activate(replies.getOrPut(key, create))
        return true
    }

    fun closeReply() {
        if (!mounted || !hostCurrent()) return
        val key = selectedReply ?: return
        selectedReply = null
        replies[key]?.takeUnless { it.hasDraft() }?.let {
            replies.remove(key)
            it.dispose()
        }
        activate(ordinaryBucket())
    }

    fun select(id: String) {
        if (!mounted || !hostCurrent()) return
        closeReply()
        if (id == selected) return
        selected = id
        activate(if (id.isEmpty()) local else named.getOrPut(id, create))
    }
    fun freshLocal() {
        if (!mounted || !hostCurrent()) return
        closeReply()
        local.dispose()
        local = create()
        selected = ""
        activate(local)
    }
    fun canAdoptLocal(id: String) = mounted && hostCurrent() && id.isNotBlank() && id !in named
    fun adoptLocal(id: String) {
        if (!canAdoptLocal(id)) return
        if (selected != "") { select(id); return }
        named[id] = local
        selected = id
        local = create()
        activate(named.getValue(id))
    }
    fun drop(id: String) {
        if (!mounted || !hostCurrent() || id.isEmpty()) return
        if (selectedReply?.sessionId == id) closeReply()
        replies.keys.filter { it.sessionId == id }.forEach { replies.remove(it)?.dispose() }
        named.remove(id)?.dispose()
        if (selected == id) activate(named.getOrPut(id, create))
    }
    fun reserve(bucket: ConversationDraftBucket<D, A>, labels: List<Pair<String, Boolean>>): List<DraftAttachmentToken>? {
        if (!isActive(bucket)) return null
        val outstanding = (named.values + replies.values + local).sumOf { it.unfinishedCount }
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
    /** Only ordinary draft values, prioritizing the selected conversation. */
    fun ordinaryDraftValues(): Map<String, D> {
        if (!mounted || !hostCurrent()) return emptyMap()
        val ordinary = ordinaryBucket()
        // Count only transferable text against the archive limit. Empty editors
        // and attachment-only buckets must not displace later conversations.
        val result = linkedMapOf<String, D>()
        ordinary.handoffValue(selected)?.let { result[selected] = it }
        if (selected.isNotEmpty()) local.handoffValue("")?.let { result[""] = it }
        for ((id, bucket) in named.entries) {
            if (result.size >= 32) break
            if (id != selected) bucket.handoffValue(id)?.let { result[id] = it }
        }
        return result
    }
    /** Called once on a new, current composer; text only, no old editor/attachment authority. */
    fun restoreOrdinaryDraftValues(values: Map<String, D>) {
        if (!mounted || !hostCurrent()) return
        values.forEach { (id, value) ->
            val bucket = if (id.isEmpty()) local else named.getOrPut(id, create)
            if (!bucket.hasDraft()) bucket.state.setDraft(value)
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
        (named.values + replies.values + local).distinct().forEach { it.dispose() }
        named.clear()
        replies.clear()
        selectedReply = null
        mounted = false
    }
}
