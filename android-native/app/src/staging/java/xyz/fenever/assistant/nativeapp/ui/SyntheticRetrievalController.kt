package xyz.fenever.assistant.nativeapp.ui

import xyz.fenever.assistant.nativeapp.retrieval.*

/** Fixed stage-only examples. No input, document bytes, platform callback or I/O. */
internal enum class SyntheticQuery(val label: String, val query: RetrievalQuery) {
    Exact("文件名含「电路终稿」", RetrievalQuery(filenameFragment = "电路终稿")),
    Ambiguous("文件名含「电路报告」", RetrievalQuery(filenameFragment = "电路报告")),
    Suffix("文件名末尾为「清单」", RetrievalQuery(stemSuffix = "清单")),
    Unicode("文件名含「ＲＥＳＵＭＥ」", RetrievalQuery(filenameFragment = "ＲＥＳＵＭＥ")),
    Type("文件名含「电路」且仅 PDF", RetrievalQuery(filenameFragment = "电路", type = MetadataType.PDF)),
    Date("本周例：12 月 21–27 日的 PDF", RetrievalQuery(type = MetadataType.PDF,
        modified = ModifiedWindow(1797782400000L, 1798387200000L), filenameFragment = "实习材料")),
    Tag("用户显式标签「求职」", RetrievalQuery(userTag = "求职")),
    Contract("文件名含「合同」", RetrievalQuery(filenameFragment = "合同")),
    SameName("文件名含「会议纪要」", RetrievalQuery(filenameFragment = "会议纪要")),
    Missing("文件名含「红色火星证明」", RetrievalQuery(filenameFragment = "红色火星证明")),
    Outside("文件名含「蓝色火星证明」", RetrievalQuery(filenameFragment = "蓝色火星证明")),
    Revoked("文件名含「授权后失效」", RetrievalQuery(filenameFragment = "授权后失效")),
}

internal data class SyntheticFileFixture(val grant: RetrievalDocumentGrant, val metadata: RetrievalPortMetadata)
internal data class SyntheticPickerView(val lease: Any, val kind: RetrievalSelectionKind,
    val files: List<SyntheticFileFixture>, val checked: Set<RetrievalDocumentGrant> = emptySet())
internal data class SyntheticRetrievalView(
    val picker: SyntheticPickerView? = null,
    val authorized: List<SyntheticFileFixture> = emptyList(),
    val preset: SyntheticQuery? = null,
    val result: RetrievalResult? = null,
    val selected: String? = null,
    val notice: String? = null,
)

internal class SyntheticRetrievalController(
    private val routeCurrent: () -> Boolean,
    private val onView: (SyntheticRetrievalView) -> Unit,
) {
    private var mounted = true
    private var attempt: Attempt? = null
    var view = SyntheticRetrievalView(); private set
    private fun current() = mounted && routeCurrent()
    private fun render(next: SyntheticRetrievalView) { view = next; if (mounted) onView(next) }
    private fun checkedAttempt(): Attempt? {
        if (!current()) { clear(); return null }
        return attempt
    }
    fun clear() { val old = attempt; attempt = null; old?.close(); render(SyntheticRetrievalView()) }
    fun dispose() { mounted = false; clear() }

    fun begin(kind: RetrievalSelectionKind, explicit: Boolean) {
        if (!current()) { clear(); return }
        if (!explicit) return
        clear()
        val a = Attempt(::current)
        attempt = a
        val request = a.coordinator.beginSelection(kind, true) ?: run { clear(); return }
        a.request = request
        val files = if (kind == RetrievalSelectionKind.PICK) fixtures(request) else fixtures(request).take(3)
        a.port.files = files
        render(SyntheticRetrievalView(picker = SyntheticPickerView(Any(), kind, files)))
    }
    fun toggle(lease: Any, grant: RetrievalDocumentGrant) {
        checkedAttempt() ?: return
        val picker = view.picker?.takeIf { it.lease === lease } ?: return
        if (picker.files.none { it.grant == grant }) return
        val checked = if (grant in picker.checked) picker.checked - grant else picker.checked + grant
        render(view.copy(picker = picker.copy(checked = checked)))
    }
    fun all(lease: Any) {
        checkedAttempt() ?: return
        val picker = view.picker?.takeIf { it.lease === lease } ?: return
        render(view.copy(picker = picker.copy(checked = picker.files.map { it.grant }.toSet())))
    }
    fun confirm(lease: Any, explicit: Boolean) {
        val a = checkedAttempt() ?: return
        val picker = view.picker?.takeIf { it.lease === lease } ?: return
        if (!explicit || picker.checked.isEmpty()) return
        val request = a.request ?: return
        a.request = null
        val chosen = picker.files.filter { it.grant in picker.checked }
        a.port.revoked.clear()
        a.port.allowed = chosen.map { it.grant }.toSet()
        val result = a.coordinator.completeSelection(request, chosen.map { it.grant })
        if (!current()) { clear(); return }
        if (result is SelectionResult.Ready && result.count == chosen.size) {
            render(SyntheticRetrievalView(authorized = chosen, notice = "已授权仅本次前台模拟检索。"))
        } else {
            clear()
            render(SyntheticRetrievalView(notice = "模拟授权未成立。"))
        }
    }
    fun cancel(lease: Any) {
        val a = checkedAttempt() ?: return
        if (view.picker?.lease !== lease) return
        a.request?.let(a.coordinator::cancelSelection)
        clear()
        render(SyntheticRetrievalView(notice = "已取消，未授权任何资料。"))
    }
    fun search(preset: SyntheticQuery) {
        if (!current()) { clear(); return }
        if (view.picker != null) return
        val a = checkedAttempt()
        val result = a?.coordinator?.search(preset.query) ?: RetrievalResult.NoAuthorizedScope
        if (!current()) { clear(); return }
        render(view.copy(preset = preset, result = result, selected = null, notice = null))
    }
    fun select(ticket: CandidateTicket, explicit: Boolean) {
        val a = checkedAttempt() ?: return
        if (!explicit) return
        val possible = when (val r = view.result) {
            is RetrievalResult.SingleCandidate -> listOf(r.candidate)
            is RetrievalResult.Ambiguous -> r.candidates
            else -> emptyList()
        }
        val candidate = possible.firstOrNull { it.ticket === ticket } ?: return
        val result = a.coordinator.select(ticket, true)
        if (!current()) { clear(); return }
        if (result == RetrievalOpenStatus.OPENED) {
            // OPENED is returned by the in-memory fake port only, never by a file opener.
            render(view.copy(result = null, selected = "模拟已选择：${candidate.displayName}。未打开真实文件。"))
        } else {
            render(view.copy(result = null, selected = null, notice = "模拟选择已失效。请重新检索。"))
        }
    }
    fun revoke(grant: RetrievalDocumentGrant) {
        val a = checkedAttempt() ?: return
        if (view.authorized.none { it.grant == grant }) return
        a.port.revoked.add(grant)
        val removed = a.coordinator.revoke(grant)
        if (!current()) { clear(); return }
        if (!removed) { clear(); return }
        render(SyntheticRetrievalView(authorized = view.authorized.filterNot { it.grant == grant },
            notice = "模拟授权已撤销；先前结果已清除。"))
    }

    private class Attempt(private val current: () -> Boolean) {
        private var live = true
        private val authority = RetrievalSessionAuthority("synthetic-owner", "synthetic-server",
            "synthetic-retrieval", "synthetic-session", 1, Any())
        val port = FakePort { live && current() }
        val coordinator = RetrievalSessionCoordinator(authority, { authority.takeIf { live && current() } }, port)
        var request: RetrievalSelectionRequest? = null
        fun close() { live = false; request = null; port.allowed = emptySet(); port.files = emptyList(); port.revoked.clear(); coordinator.close() }
    }

    private class FakePort(private val current: () -> Boolean) : RetrievalAccessPort {
        var files = emptyList<SyntheticFileFixture>()
        var allowed = emptySet<RetrievalDocumentGrant>()
        val revoked = mutableSetOf<RetrievalDocumentGrant>()
        override fun grantState(grant: RetrievalDocumentGrant): RetrievalGrantState = when {
            !current() -> RetrievalGrantState.UNKNOWN
            grant in revoked -> RetrievalGrantState.REVOKED
            grant in allowed -> RetrievalGrantState.ALLOWED
            else -> RetrievalGrantState.MISSING
        }
        override fun metadata(grant: RetrievalDocumentGrant): RetrievalPortMetadata? =
            files.firstOrNull { it.grant == grant && grantState(grant) == RetrievalGrantState.ALLOWED }?.metadata
        override fun open(grant: RetrievalDocumentGrant): RetrievalOpenStatus =
            if (grantState(grant) == RetrievalGrantState.ALLOWED) RetrievalOpenStatus.OPENED else RetrievalOpenStatus.UNAVAILABLE
    }

    companion object {
        private const val RECENT = 1798012800000L // fixed 2026-12-23 +08 date
        private const val OLD = 1797148800000L
        private fun file(request: RetrievalSelectionRequest, id: String, source: String, label: String, name: String, type: MetadataType,
                         date: Long = RECENT, tags: Set<String> = emptySet()) =
            RetrievalDocumentGrant(SyntheticDocumentKey(source, id), "fixture-$id", request).let { grant ->
                SyntheticFileFixture(grant, RetrievalPortMetadata(grant, label, name, type, date, 1024L, tags))
            }
        private fun fixtures(request: RetrievalSelectionRequest) = listOf(
            file(request, "d1", "lab", "合成实验资料", "实验报告-电路-终稿.pdf", MetadataType.PDF),
            file(request, "d2", "lab", "合成实验资料", "实验报告-电路-初稿.docx", MetadataType.DOCX),
            file(request, "d3", "desk", "合成办公资料", "2026-12-差旅报销清单.xlsx", MetadataType.XLSX),
            file(request, "d4", "desk", "合成办公资料", "resume.pdf", MetadataType.PDF, tags = setOf("求职")),
            file(request, "d5", "desk", "合成办公资料", "实习材料-提交版.pdf", MetadataType.PDF),
            file(request, "d6", "desk", "合成办公资料", "实习材料-旧版.pdf", MetadataType.PDF, OLD),
            file(request, "d7", "desk", "合成办公资料", "合同-v1.pdf", MetadataType.PDF),
            file(request, "d8", "desk", "合成办公资料", "合同-v2.pdf", MetadataType.PDF),
            file(request, "d9", "desk", "合成办公资料", "会议纪要.txt", MetadataType.TEXT),
            file(request, "d10", "team", "合成协作资料", "会议纪要.txt", MetadataType.TEXT),
            file(request, "d11", "team", "合成协作资料", "授权后失效.pdf", MetadataType.PDF),
        )
    }
}
