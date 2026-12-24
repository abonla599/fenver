package xyz.fenever.assistant.nativeapp.retrieval

import org.junit.Assert.*
import org.junit.Test
import java.time.OffsetDateTime

/** All metadata, identities, provider labels, times and grants are fictional. */
class SyntheticMetadataIndexTest {
    private val a = RetrievalScope("owner_A", "namespace_A", "session_A", 1)
    private val b = RetrievalScope("owner_B", "namespace_A", "session_B", 1)
    private fun time(day: String) = OffsetDateTime.parse("2026-12-${day}T12:00:00+08:00").toInstant().toEpochMilli()
    private fun boundary(day: String) = OffsetDateTime.parse("2026-12-${day}T00:00:00+08:00").toInstant().toEpochMilli()
    private fun doc(
        id: String, name: String, type: MetadataType? = MetadataType.PDF,
        day: String? = "23", source: String = "P1", label: String = "合成来源一",
        scope: RetrievalScope = a, tags: Set<String> = emptySet(),
    ): SyntheticDocument {
        val key = SyntheticDocumentKey(source, id)
        return SyntheticDocument(key, SyntheticGrant(scope, key, "G_${source}_$id"), label,
            name, type, day?.let(::time), 123L, tags)
    }
    private val d1 = doc("D1", "实验报告-电路-终稿.pdf")
    private val d1b = doc("D1b", "实验报告-电路-初稿.docx", MetadataType.DOCX, "21")
    private val d2 = doc("D2", "2026-12-差旅报销清单.xlsx", MetadataType.XLSX, "20")
    private val d3 = doc("D3", "resume.pdf", day = "22", tags = setOf("求职"))
    private val d4 = doc("D4", "实习材料-提交版.pdf")
    private val d4old = doc("D4old", "实习材料-旧版.pdf", day = "13")
    private val d5 = doc("D5", "合同-v1.pdf")
    private val d6 = doc("D6", "合同-v2.pdf")
    private val d7 = doc("D7", "会议纪要.txt", MetadataType.TEXT, source = "P1", label = "合成来源一")
    private val d8 = doc("D8", "会议纪要.txt", MetadataType.TEXT, source = "P2", label = "合成来源二")
    private val d10 = doc("D10", "授权后失效.pdf")
    private val d99 = doc("D99", "蓝色火星证明.pdf", scope = b)
    private val unselected = doc("D100", "蓝色火星证明.pdf")
    private val granted = listOf(d1, d1b, d2, d3, d4, d4old, d5, d6, d7, d8, d10)
    private fun SyntheticMetadataIndex.replaceSelection(
        currentScope: RetrievalScope, explicitConsent: Boolean,
        grants: Collection<SyntheticGrant>, records: Collection<SyntheticDocument>,
    ): SelectionResult {
        val ticket = beginSelection(currentScope, explicitConsent) ?: return SelectionResult.NoAuthorizedScope
        return completeSelection(currentScope, ticket, grants, records)
    }
    private fun index(): SyntheticMetadataIndex = SyntheticMetadataIndex(a).also {
        assertEquals(SelectionResult.Ready(granted.size),
            it.replaceSelection(a, true, granted.map { row -> row.grant }, granted + d99 + unselected))
    }
    private fun one(result: RetrievalResult): RetrievalCandidate {
        assertTrue(result is RetrievalResult.SingleCandidate)
        return (result as RetrievalResult.SingleCandidate).candidate
    }
    private fun many(result: RetrievalResult): List<RetrievalCandidate> {
        assertTrue(result is RetrievalResult.Ambiguous)
        return (result as RetrievalResult.Ambiguous).candidates
    }

    @Test fun case01ExactFilenamePreservesOriginalAndProvenance() {
        val c = one(index().search(a, RetrievalQuery(filenameFragment = d1.displayName)))
        assertEquals(d1.displayName, c.displayName)
        assertEquals(d1.sourceLabel, c.sourceLabel)
        assertEquals(d1.declaredType, c.declaredType)
        assertEquals(d1.modifiedAtMillis, c.modifiedAtMillis)
        assertEquals(MatchBasis.EXACT_FILENAME, c.basis)
    }

    @Test fun case02FragmentsAndNormalizedSeparatorsDoNotHideAmbiguity() {
        val index = index()
        assertEquals(d1.displayName, one(index.search(a, RetrievalQuery(filenameFragment = "电路终稿"))).displayName)
        assertEquals(d1.displayName, one(index.search(a, RetrievalQuery(filenameFragment = "电路－终稿"))).displayName)
        assertEquals(d1.displayName, one(index.search(a, RetrievalQuery(filenameFragment = "电路_终稿"))).displayName)
        val candidates = many(index.search(a, RetrievalQuery(filenameFragment = "电路报告")))
        assertEquals(setOf(d1.displayName, d1b.displayName), candidates.map { it.displayName }.toSet())
        assertTrue(candidates.all { it.basis == MatchBasis.TWO_FRAGMENTS })
    }

    @Test fun case03RememberedStemSuffixNotExtension() {
        val index = index()
        assertEquals(d2.displayName, one(index.search(a, RetrievalQuery(stemSuffix = "报销清单"))).displayName)
        assertEquals(d2.displayName, one(index.search(a, RetrievalQuery(stemSuffix = "清单"))).displayName)
        assertEquals(RetrievalResult.NoMatch, index.search(a, RetrievalQuery(stemSuffix = "xlsx")))
    }

    @Test fun case04UnicodeCaseFoldKeepsOriginalName() {
        val c = one(index().search(a, RetrievalQuery(filenameFragment = "ＲＥＳＵＭＥ")))
        assertEquals("resume.pdf", c.displayName)
        assertEquals(MatchBasis.EXACT_STEM, c.basis)
    }

    @Test fun case05TypeFilterAndFragment() {
        val index = index()
        val c = one(index.search(a, RetrievalQuery(filenameFragment = "电路", type = MetadataType.PDF)))
        assertEquals(d1.displayName, c.displayName)
        assertEquals(MetadataType.PDF, c.declaredType)
        assertEquals(d1b.displayName, one(index.search(a,
            RetrievalQuery(filenameFragment = "电路", type = MetadataType.DOCX))).displayName)
    }

    @Test fun case06ExplicitTimeWindowUsesKnownModifiedDate() {
        val week = ModifiedWindow(boundary("21"), boundary("28"))
        val c = one(index().search(a, RetrievalQuery(filenameFragment = "实习材料", modified = week)))
        assertEquals(d4.displayName, c.displayName)
        assertEquals(d4.modifiedAtMillis, c.modifiedAtMillis)
    }

    @Test fun case07ExplicitUserTagNotInferredByFilename() {
        val c = one(index().search(a, RetrievalQuery(userTag = "求职")))
        assertEquals(d3.displayName, c.displayName)
        assertEquals(setOf("求职"), c.userTags)
    }

    @Test fun case08SimilarNamesReturnBothInStableOrder() {
        val index = index()
        val first = many(index.search(a, RetrievalQuery(filenameFragment = "合同")))
        assertEquals(listOf(d5.displayName, d6.displayName), first.map { it.displayName })
        assertEquals(first.map { it.displayName }, many(index.search(a,
            RetrievalQuery(filenameFragment = "合同"))).map { it.displayName })
    }

    @Test fun case09IdenticalNamesDifferentSourcesDoNotCollapse() {
        val index = index()
        val candidates = many(index.search(a, RetrievalQuery(filenameFragment = "会议纪要")))
        assertEquals(2, candidates.size)
        assertTrue(candidates.all { it.displayName == d7.displayName })
        assertEquals(setOf(d7.sourceLabel, d8.sourceLabel), candidates.map { it.sourceLabel }.toSet())
        assertEquals(2, candidates.map { it.ticket }.toSet().size)
    }

    @Test fun case10NoMatchDoesNotGuess() {
        assertEquals(RetrievalResult.NoMatch, index().search(a, RetrievalQuery(filenameFragment = "红色火星证明")))
    }

    @Test fun case11UnselectedAndCrossOwnerRecordsNotSearchable() {
        val index = index()
        assertEquals(RetrievalResult.NoMatch, index.search(a, RetrievalQuery(filenameFragment = "蓝色火星证明")))
        assertEquals(RetrievalResult.NoAuthorizedScope, index.search(b, RetrievalQuery(filenameFragment = "合同")))
        // An A -> B -> A call sequence cannot resurrect this instance.
        assertEquals(RetrievalResult.NoAuthorizedScope, index.search(a, RetrievalQuery(filenameFragment = "合同")))
    }

    @Test fun case12RevokedGrantInvalidatesReturnedTicketAndNoFallback() {
        val index = index()
        val c = one(index.search(a, RetrievalQuery(filenameFragment = "授权后失效")))
        assertNotNull(index.resolveCandidate(a, c.ticket))
        assertTrue(index.revoke(a, d10.grant))
        assertNull(index.resolveCandidate(a, c.ticket))
        assertEquals(RetrievalResult.NoMatch, index.search(a, RetrievalQuery(filenameFragment = "授权后失效")))
        // The same retired grant cannot be reinstalled by a stale callback.
        assertEquals(SelectionResult.NoAuthorizedScope,
            index.replaceSelection(a, true, listOf(d10.grant), listOf(d10)))
        assertNull(index.resolveCandidate(a, c.ticket))
    }

    @Test fun unknownFieldsDoNotSatisfyFiltersAndInvalidQueryNeverMatchesAll() {
        val unknown = doc("UNKNOWN", "unknown.pdf", type = null, day = null)
        val index = SyntheticMetadataIndex(a)
        assertEquals(SelectionResult.Ready(1), index.replaceSelection(a, true, listOf(unknown.grant), listOf(unknown)))
        val c = one(index.search(a, RetrievalQuery(filenameFragment = "unknown")))
        assertNull(c.declaredType)
        assertNull(c.modifiedAtMillis)
        assertEquals(RetrievalResult.NoMatch, index.search(a, RetrievalQuery(type = MetadataType.PDF)))
        assertEquals(RetrievalResult.NoMatch, index.search(a, RetrievalQuery(modified = ModifiedWindow(0, Long.MAX_VALUE))))
        assertEquals(RetrievalResult.InvalidQuery, index.search(a, RetrievalQuery()))
        assertEquals(RetrievalResult.InvalidQuery, index.search(a, RetrievalQuery(filenameFragment = " －__ ")))
        assertEquals(RetrievalResult.InvalidQuery, index.search(a, RetrievalQuery(modified = ModifiedWindow(5, 5))))
        assertEquals(RetrievalResult.InvalidQuery, index.search(a, RetrievalQuery(filenameFragment = "a".repeat(129))))
    }

    @Test fun explicitConsentAndIndependentGrantsAreRequired() {
        val index = SyntheticMetadataIndex(a)
        assertEquals(RetrievalResult.NoAuthorizedScope, index.search(a, RetrievalQuery(filenameFragment = "电路")))
        assertEquals(SelectionResult.NoAuthorizedScope,
            index.replaceSelection(a, false, listOf(d1.grant), listOf(d1)))
        assertEquals(SelectionResult.NoAuthorizedScope,
            index.replaceSelection(a, true, emptyList(), listOf(d1)))
        assertEquals(SelectionResult.NoAuthorizedScope,
            index.replaceSelection(a, true, listOf(d99.grant), listOf(d99)))
        assertEquals(RetrievalResult.NoAuthorizedScope, index.search(a, RetrievalQuery(filenameFragment = "蓝色火星证明")))
        assertEquals(SelectionResult.Rejected,
            index.replaceSelection(a, true, listOf(d1.grant), listOf(d1.copy(key = d2.key))))
        assertEquals(SelectionResult.Rejected, index.replaceSelection(a, true,
            listOf(d1.grant, d2.grant), listOf(d1, d2.copy(key = d1.key))))
        assertEquals(RetrievalResult.NoAuthorizedScope, index.search(a, RetrievalQuery(filenameFragment = "电路")))
    }

    @Test fun duplicateExactRecordDedupesButConflictingIdentityRejects() {
        val index = SyntheticMetadataIndex(a)
        assertEquals(SelectionResult.Ready(1),
            index.replaceSelection(a, true, listOf(d1.grant, d1.grant), listOf(d1, d1)))
        assertEquals(SelectionResult.Rejected,
            index.replaceSelection(a, true, listOf(d1.grant), listOf(d1, d1.copy(displayName = "different.pdf"))))
        assertEquals(RetrievalResult.NoAuthorizedScope, index.search(a, RetrievalQuery(filenameFragment = "电路")))
        val alternative = d1.grant.copy(grantId = "another")
        assertEquals(SelectionResult.Rejected,
            index.replaceSelection(a, true, listOf(d1.grant, alternative), listOf(d1)))
        val duplicateGrantId = d2.grant.copy(grantId = d1.grant.grantId)
        assertEquals(SelectionResult.Rejected, index.replaceSelection(a, true,
            listOf(d1.grant, duplicateGrantId), listOf(d1, d2.copy(grant = duplicateGrantId))))
    }

    @Test fun maliciousPathAndOverlargeBatchRejectWithoutLeavingEarlierMetadata() {
        val index = index()
        val path = d1.copy(displayName = "../secret.pdf")
        assertEquals(SelectionResult.Rejected, index.replaceSelection(a, true, listOf(path.grant), listOf(path)))
        assertEquals(RetrievalResult.NoAuthorizedScope, index.search(a, RetrievalQuery(filenameFragment = "电路")))
        val oversize = List(201) { n -> doc("B$n", "valid$n.pdf") }
        assertEquals(SelectionResult.Rejected,
            index.replaceSelection(a, true, oversize.map { it.grant }, oversize))
        assertEquals(SelectionResult.Rejected,
            index.replaceSelection(a, true, listOf(d1.grant), listOf(d1.copy(sourceLabel = "content://fake"))))
        assertEquals(SelectionResult.Rejected,
            index.replaceSelection(a, true, listOf(d1.grant), listOf(d1.copy(displayName = "fake\u202Efdp.exe"))))
        assertEquals(SelectionResult.Rejected,
            index.replaceSelection(a, true, listOf(d1.grant), listOf(d1.copy(sourceLabel = "假的\u202E来源"))))
        assertEquals(SelectionResult.Rejected,
            index.replaceSelection(a, true, listOf(d1.grant), listOf(d1.copy(displayName = "..／secret.pdf"))))
        assertEquals(SelectionResult.Rejected,
            index.replaceSelection(a, true, listOf(d1.grant), listOf(d1.copy(displayName = "invalid\uD800.pdf"))))
        val emoji = d1.copy(displayName = "😀-报告.pdf")
        assertEquals(SelectionResult.Ready(1),
            index.replaceSelection(a, true, listOf(emoji.grant), listOf(emoji)))
        assertEquals(emoji.displayName, one(index.search(a, RetrievalQuery(filenameFragment = "报告"))).displayName)
    }

    @Test fun replacementGenerationAndCloseInvalidateTicketsAcrossInstances() {
        val index = index()
        val ticket = one(index.search(a, RetrievalQuery(stemSuffix = "清单"))).ticket
        assertEquals(SelectionResult.Ready(1),
            index.replaceSelection(a, true, listOf(d2.grant), listOf(d2)))
        assertNull(index.resolveCandidate(a, ticket))
        assertNull(index().resolveCandidate(a, ticket))
        assertNull(index.resolveCandidate(a, CandidateTicket(Any(), Long.MIN_VALUE, d2.key)))
        val newer = one(index.search(a, RetrievalQuery(stemSuffix = "清单"))).ticket
        assertNull(index.resolveCandidate(a.copy(generation = 2), newer))
        assertNull(index.resolveCandidate(a, newer))
        val reopened = index()
        val active = one(reopened.search(a, RetrievalQuery(stemSuffix = "清单"))).ticket
        reopened.close()
        assertNull(reopened.resolveCandidate(a, active))
    }

    @Test fun recordsAndDisplayTagsCannotMutateStoredSelection() {
        val tags = mutableSetOf("原标签")
        val doc = d1.copy(userTags = tags)
        val index = SyntheticMetadataIndex(a)
        assertEquals(SelectionResult.Ready(1), index.replaceSelection(a, true, listOf(doc.grant), listOf(doc)))
        tags.add("后来添加")
        assertEquals(RetrievalResult.NoMatch, index.search(a, RetrievalQuery(userTag = "后来添加")))
        assertEquals(setOf("原标签"), one(index.search(a, RetrievalQuery(userTag = "原标签"))).userTags)
    }
    @Test fun singleUseSelectionCannotRebindLateCallbackOrReuseCancelledGrant() {
        val index = SyntheticMetadataIndex(a)
        val old = index.beginSelection(a, true)!!
        val fresh = index.beginSelection(a, true)!!
        assertEquals(SelectionResult.NoAuthorizedScope, index.completeSelection(a, old, listOf(d1.grant), listOf(d1)))
        assertEquals(SelectionResult.Ready(1), index.completeSelection(a, fresh, listOf(d2.grant), listOf(d2)))
        assertEquals(SelectionResult.NoAuthorizedScope, index.completeSelection(a, fresh, listOf(d1.grant), listOf(d1)))
        assertEquals(d2.displayName, one(index.search(a, RetrievalQuery(stemSuffix = "清单"))).displayName)

        val cancelled = index.beginSelection(a, true)!!
        index.cancelSelection(a, cancelled)
        assertEquals(SelectionResult.NoAuthorizedScope,
            index.completeSelection(a, cancelled, listOf(d1.grant), listOf(d1)))
        val outstanding = index.beginSelection(a, true)!!
        assertTrue(index.revoke(a, d1.grant))
        assertEquals(SelectionResult.NoAuthorizedScope,
            index.completeSelection(a, outstanding, listOf(d1.grant), listOf(d1)))
        val newTicket = index.beginSelection(a, true)!!
        val forgedKey = d2.grant.copy(grantId = d1.grant.grantId)
        assertEquals(SelectionResult.NoAuthorizedScope,
            index.completeSelection(a, newTicket, listOf(forgedKey), listOf(d2.copy(grant = forgedKey))))
    }

    @Test fun pendingSelectionCannotCrossIdentityOrGeneration() {
        val index = SyntheticMetadataIndex(a)
        val old = index.beginSelection(a, true)!!
        assertEquals(SelectionResult.NoAuthorizedScope,
            index.completeSelection(b, old, listOf(d1.grant), listOf(d1)))
        assertEquals(SelectionResult.NoAuthorizedScope,
            index.completeSelection(a, old, listOf(d1.grant), listOf(d1)))
        val newInstance = SyntheticMetadataIndex(a.copy(generation = 2))
        assertEquals(SelectionResult.NoAuthorizedScope,
            newInstance.completeSelection(a.copy(generation = 2), old, listOf(d1.grant), listOf(d1)))
    }

    @Test fun twoFragmentMatchRequiresNonoverlappingOccurrences() {
        val fixture = doc("OVERLAP", "abcdef.pdf")
        val index = SyntheticMetadataIndex(a)
        assertEquals(SelectionResult.Ready(1), index.replaceSelection(a, true, listOf(fixture.grant), listOf(fixture)))
        assertEquals(RetrievalResult.NoMatch, index.search(a, RetrievalQuery(filenameFragment = "abcdcdef")))
        assertEquals(fixture.displayName, one(index.search(a, RetrievalQuery(filenameFragment = "efab"))).displayName)
    }
    @Test fun explicitModifiedWindowIsStartInclusiveAndEndExclusive() {
        val start = boundary("21")
        val end = boundary("28")
        val rows = listOf(
            doc("START", "时间边界-起点.pdf").copy(modifiedAtMillis = start),
            doc("BEFORE", "时间边界-此前.pdf").copy(modifiedAtMillis = start - 1),
            doc("LAST", "时间边界-最后.pdf").copy(modifiedAtMillis = end - 1),
            doc("END", "时间边界-终点.pdf").copy(modifiedAtMillis = end),
        )
        val index = SyntheticMetadataIndex(a)
        assertEquals(SelectionResult.Ready(4), index.replaceSelection(a, true, rows.map { it.grant }, rows))
        val candidates = many(index.search(a, RetrievalQuery(filenameFragment = "时间边界", modified = ModifiedWindow(start, end))))
        assertEquals(setOf("时间边界-起点.pdf", "时间边界-最后.pdf"), candidates.map { it.displayName }.toSet())
    }

}
