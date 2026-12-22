package xyz.fenever.assistant.shared

internal object MetadataContractCases {
    private fun row(text: String = "same", ref: String? = null, id: String? = null,
                    role: String = "user") = MetadataRow(role, text, id, ref)

    private fun match(local: List<MetadataRow>, remote: List<MetadataRow>, expected: List<MetadataAction>?) {
        val r = MessageMetadataCore.resolve(local, remote)
        check(r.snapshotMatches == (expected != null))
        check(r.actions == (expected ?: emptyList<MetadataAction>()))
    }

    private val yes = MetadataAction.REF_CONFIRMED
    private val no = MetadataAction.REF_UNAVAILABLE

    fun uniqueAndKnownRefs() = match(
        listOf(row("a"), row("b", "b-ref")),
        listOf(row("a", "a-ref"), row("b", "b-ref")), listOf(yes, yes))
    fun unknownTwinsStayUnavailable() = match(
        listOf(row(), row(), row("other")),
        listOf(row(ref = "a"), row(ref = "b"), row("other", "c")), listOf(no, no, yes))
    fun oneConfirmedTwinDisambiguatesRemaining() = match(
        listOf(row(ref = "a"), row()), listOf(row(ref = "a"), row(ref = "b")), listOf(yes, yes))
    fun legacyIdsDisambiguate() = match(
        listOf(row(id = "1"), row(id = "2")),
        listOf(row(ref = "a", id = "1"), row(ref = "b", id = "2")), listOf(yes, yes))

    fun rejectReorderedOrDuplicateOrMissingConfirmed() {
        listOf(
            listOf(row(ref = "a"), row(ref = "b")) to listOf(row(ref = "b"), row(ref = "a")),
            listOf(row(ref = "a"), row()) to listOf(row(ref = "b"), row(ref = "a")),
            listOf(row("a"), row("b")) to listOf(row("a", "ref"), row("b", "ref")),
            listOf(row("a", "ref"), row("b", "ref")) to listOf(row("a", "ref"), row("b", "b")),
            listOf(row(ref = "a")) to listOf(row()),
            listOf(row(ref = "a")) to listOf(row(ref = "b")),
        ).forEach { (local, remote) -> match(local, remote, null) }
    }

    fun legacyServerWithoutRefs() = match(listOf(row(), row()), listOf(row(), row(ref = "")), listOf(no, no))

    fun mismatchRejectsAllActions() {
        listOf(
            listOf(row()) to listOf(row("changed")),
            listOf(row()) to listOf(row(role = "assistant")),
            listOf(row(id = "one")) to listOf(row(id = "two")),
            listOf(row()) to emptyList(),
        ).forEach { (local, remote) -> match(local, remote, null) }
    }

    fun emptySnapshotIsAcceptedButHasNoActions() = match(emptyList(), emptyList(), emptyList())
}
