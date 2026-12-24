package xyz.fenever.assistant.nativeapp.retrieval

import org.junit.Assert.*
import org.junit.Test

/** All ports, grants, metadata and effects are fictional and process-local. */
class RetrievalSessionCoordinatorTest {
    private val a = RetrievalSessionAuthority("A", "server-A", "route-A", "session-A", 1, Any())
    private val b = a.copy(owner = "B", generation = 2, host = Any())

    private class FakePort : RetrievalAccessPort {
        val states = mutableMapOf<RetrievalDocumentGrant, RetrievalGrantState>()
        val rows = mutableMapOf<RetrievalDocumentGrant, RetrievalPortMetadata>()
        val checks = mutableListOf<RetrievalDocumentGrant>()
        val reads = mutableListOf<RetrievalDocumentGrant>()
        val opens = mutableListOf<RetrievalDocumentGrant>()
        var beforeCheck: ((RetrievalDocumentGrant) -> Unit)? = null
        var beforeMetadata: ((RetrievalDocumentGrant) -> Unit)? = null
        var beforeOpen: ((RetrievalDocumentGrant) -> Unit)? = null
        var openResult = RetrievalOpenStatus.OPENED
        override fun grantState(grant: RetrievalDocumentGrant): RetrievalGrantState {
            checks.add(grant)
            beforeCheck?.invoke(grant)
            return states[grant] ?: RetrievalGrantState.UNKNOWN
        }
        override fun metadata(grant: RetrievalDocumentGrant): RetrievalPortMetadata? {
            reads.add(grant)
            beforeMetadata?.invoke(grant)
            return rows[grant]
        }
        override fun open(grant: RetrievalDocumentGrant): RetrievalOpenStatus {
            opens.add(grant)
            beforeOpen?.invoke(grant)
            // Only count a simulation; no opening or real file I/O.
            return if (states[grant] == RetrievalGrantState.ALLOWED) openResult else RetrievalOpenStatus.UNAVAILABLE
        }
    }

    private class Fixture(val origin: RetrievalSessionAuthority) {
        var live: RetrievalSessionAuthority? = origin
        val port = FakePort()
        val coordinator = RetrievalSessionCoordinator(origin, { live }, port)
        private var n = 0
        fun request(kind: RetrievalSelectionKind = RetrievalSelectionKind.PICK) =
            coordinator.beginSelection(kind, true)!!
        fun grant(
            req: RetrievalSelectionRequest, doc: String = "D", source: String = "P",
            name: String = "实验报告.pdf", type: MetadataType? = MetadataType.PDF,
            modified: Long? = 120L, tags: Set<String> = emptySet(), label: String = "合成来源",
            id: String = "G_" + (++n),
        ): RetrievalDocumentGrant {
            val g = RetrievalDocumentGrant(SyntheticDocumentKey(source, doc), id, req)
            port.states[g] = RetrievalGrantState.ALLOWED
            port.rows[g] = RetrievalPortMetadata(g, label, name, type, modified, 17L, tags)
            return g
        }
        fun selectOne(grant: RetrievalDocumentGrant): CandidateTicket {
            assertEquals(SelectionResult.Ready(1), coordinator.completeSelection(grant.request, listOf(grant)))
            return one(coordinator.search(RetrievalQuery(filenameFragment = port.rows.getValue(grant).displayName))).ticket
        }
        companion object {
            fun one(result: RetrievalResult): RetrievalCandidate {
                assertTrue(result is RetrievalResult.SingleCandidate)
                return (result as RetrievalResult.SingleCandidate).candidate
            }
            fun many(result: RetrievalResult): List<RetrievalCandidate> {
                assertTrue(result is RetrievalResult.Ambiguous)
                return (result as RetrievalResult.Ambiguous).candidates
            }
        }
    }

    @Test fun explicitSelectionAndClickOnlyNeverAutomaticOpen() {
        val f = Fixture(a)
        val c = f.coordinator
        assertNull(c.beginSelection(RetrievalSelectionKind.PICK, false))
        assertEquals(RetrievalResult.NoAuthorizedScope, c.search(RetrievalQuery(type = MetadataType.PDF)))
        assertTrue(f.port.checks.isEmpty() && f.port.reads.isEmpty() && f.port.opens.isEmpty())
        val req = f.request(RetrievalSelectionKind.SHARE)
        assertEquals(RetrievalSelectionKind.SHARE, req.kind)
        val g = f.grant(req)
        val ticket = f.selectOne(g)
        assertEquals(listOf(g), f.port.reads)
        assertTrue(f.port.opens.isEmpty())
        assertEquals(RetrievalOpenStatus.UNAVAILABLE, c.select(ticket, false))
        assertTrue(f.port.opens.isEmpty())
        assertEquals(RetrievalOpenStatus.OPENED, c.select(ticket, true))
        assertEquals(listOf(g), f.port.opens)
        assertEquals(RetrievalOpenStatus.UNAVAILABLE, c.select(ticket, true))
        assertEquals(listOf(g), f.port.opens)
    }

    @Test fun duplicateIdenticalNamesKeepExactProvenanceAndGrant() {
        val f = Fixture(a)
        val req = f.request()
        val g1 = f.grant(req, "D1", "P1", "会议纪要.txt", MetadataType.TEXT, label = "来源一")
        val g2 = f.grant(req, "D2", "P2", "会议纪要.txt", MetadataType.TEXT, label = "来源二")
        assertEquals(SelectionResult.Ready(2), f.coordinator.completeSelection(req, listOf(g2, g1)))
        val candidates = Fixture.many(f.coordinator.search(RetrievalQuery(filenameFragment = "会议纪要")))
        assertEquals(setOf("来源一", "来源二"), candidates.map { it.sourceLabel }.toSet())
        assertTrue(f.port.opens.isEmpty())
        val second = candidates.single { it.sourceLabel == "来源二" }
        assertEquals(RetrievalOpenStatus.OPENED, f.coordinator.select(second.ticket, true))
        assertEquals(listOf(g2), f.port.opens)
    }

    @Test fun queryChangeIncludingInvalidQueryInvalidatesOldCandidate() {
        val f = Fixture(a)
        val old = f.selectOne(f.grant(f.request()))
        val new = Fixture.one(f.coordinator.search(RetrievalQuery(filenameFragment = "实验"))).ticket
        assertEquals(RetrievalOpenStatus.UNAVAILABLE, f.coordinator.select(old, true))
        assertEquals(RetrievalResult.InvalidQuery, f.coordinator.search(RetrievalQuery()))
        assertEquals(RetrievalOpenStatus.UNAVAILABLE, f.coordinator.select(new, true))
        assertTrue(f.port.opens.isEmpty())
        assertEquals(1, f.port.reads.size)
    }

    @Test fun pendingCancellationAndLateDuplicateCannotReplaceNewSelection() {
        val f = Fixture(a)
        val old = f.request()
        val oldGrant = f.grant(old)
        f.coordinator.cancelSelection(old)
        val new = f.request()
        val newGrant = f.grant(new, name = "新资料.pdf")
        assertEquals(SelectionResult.NoAuthorizedScope, f.coordinator.completeSelection(old, listOf(oldGrant)))
        assertTrue(f.port.reads.isEmpty())
        assertEquals(SelectionResult.Ready(1), f.coordinator.completeSelection(new, listOf(newGrant)))
        assertEquals(SelectionResult.NoAuthorizedScope, f.coordinator.completeSelection(new, listOf(newGrant)))
        assertEquals(listOf(newGrant), f.port.reads)
        assertEquals("新资料.pdf", Fixture.one(f.coordinator.search(RetrievalQuery(filenameFragment = "新资料"))).displayName)
    }

    @Test fun newRequestSupersedesOldAndCannotReusePreviouslyAdmittedGrantId() {
        val f = Fixture(a)
        val old = f.request()
        val oldGrant = f.grant(old)
        val oldTicket = f.selectOne(oldGrant)
        val mid = f.request()
        val later = f.request()
        val midGrant = f.grant(mid)
        assertEquals(SelectionResult.NoAuthorizedScope, f.coordinator.completeSelection(mid, listOf(midGrant)))
        val reused = f.grant(later, id = oldGrant.grantId)
        assertEquals(SelectionResult.Rejected, f.coordinator.completeSelection(later, listOf(reused)))
        assertEquals(RetrievalOpenStatus.UNAVAILABLE, f.coordinator.select(oldTicket, true))
        assertEquals(listOf(oldGrant), f.port.reads)
    }

    @Test fun foreignRequestAndDuplicateIdsRejectedBeforePortCalls() {
        val f = Fixture(a)
        val other = Fixture(a)
        val req = f.request()
        val good = f.grant(req)
        val foreign = other.grant(other.request())
        assertEquals(SelectionResult.Rejected, f.coordinator.completeSelection(req, listOf(good, foreign)))
        assertTrue(f.port.checks.isEmpty() && f.port.reads.isEmpty())
        val next = f.request()
        val g1 = f.grant(next, "D1")
        val g2 = f.grant(next, "D2", id = g1.grantId)
        assertEquals(SelectionResult.Rejected, f.coordinator.completeSelection(next, listOf(g1, g2)))
        assertTrue(f.port.checks.isEmpty())
        val third = f.request()
        val same1 = f.grant(third, "D")
        val same2 = f.grant(third, "D")
        assertEquals(SelectionResult.Rejected, f.coordinator.completeSelection(third, listOf(same1, same2)))
        assertTrue(f.port.checks.isEmpty())
    }

    @Test fun duplicateExactGrantDedupesAndMalformedOpaqueIdsRejected() {
        val f = Fixture(a)
        val req = f.request()
        val grant = f.grant(req)
        assertEquals(SelectionResult.Ready(1), f.coordinator.completeSelection(req, listOf(grant, grant)))
        assertEquals(listOf(grant), f.port.reads)
        val next = f.request()
        val malformed = f.grant(next, "content://invalid")
        val checks = f.port.checks.size
        assertEquals(SelectionResult.Rejected, f.coordinator.completeSelection(next, listOf(malformed)))
        assertEquals(checks, f.port.checks.size)
        assertEquals(listOf(grant), f.port.reads)
    }

    @Test fun deniedOrUnknownGrantPreflightsWholeBatchBeforeMetadata() {
        for (state in listOf(RetrievalGrantState.REVOKED, RetrievalGrantState.MISSING, RetrievalGrantState.UNKNOWN)) {
            val f = Fixture(a)
            val req = f.request()
            val good = f.grant(req, "D1")
            val denied = f.grant(req, "D2")
            f.port.states[denied] = state
            assertEquals(SelectionResult.Rejected, f.coordinator.completeSelection(req, listOf(good, denied)))
            assertTrue(f.port.reads.isEmpty())
            assertTrue(f.port.opens.isEmpty())
            assertEquals(RetrievalResult.NoAuthorizedScope, f.coordinator.search(RetrievalQuery(type = MetadataType.PDF)))
        }
    }

    @Test fun metadataMustEchoExactGrantAndUnsafeMetadataRejectsWholeSelection() {
        val f = Fixture(a)
        val req = f.request()
        val good = f.grant(req, "D1")
        val bad = f.grant(req, "D2")
        f.port.rows[bad] = f.port.rows.getValue(good)
        assertEquals(SelectionResult.Rejected, f.coordinator.completeSelection(req, listOf(good, bad)))
        assertEquals(RetrievalResult.NoAuthorizedScope, f.coordinator.search(RetrievalQuery(type = MetadataType.PDF)))
        val next = f.request()
        val path = f.grant(next, name = "../secret.pdf")
        assertEquals(SelectionResult.Rejected, f.coordinator.completeSelection(next, listOf(path)))
        assertTrue(f.port.opens.isEmpty())
        assertEquals(RetrievalResult.NoAuthorizedScope, f.coordinator.search(RetrievalQuery(type = MetadataType.PDF)))
    }

    @Test fun unknownTypeOrTimeNeverSatisfiesFilterPreservesMetadata() {
        val f = Fixture(a)
        val req = f.request()
        val g = f.grant(req, name = "未知.pdf", type = null, modified = null, tags = setOf("用户标签"))
        assertEquals(SelectionResult.Ready(1), f.coordinator.completeSelection(req, listOf(g)))
        val c = Fixture.one(f.coordinator.search(RetrievalQuery(userTag = "用户标签")))
        assertNull(c.declaredType)
        assertNull(c.modifiedAtMillis)
        assertEquals("未知.pdf", c.displayName)
        assertEquals(RetrievalResult.NoMatch, f.coordinator.search(RetrievalQuery(type = MetadataType.PDF)))
        assertEquals(RetrievalResult.NoMatch, f.coordinator.search(RetrievalQuery(modified = ModifiedWindow(1, 999))))
        assertEquals(1, f.port.reads.size)
        assertTrue(f.port.opens.isEmpty())
    }

    @Test fun eachAuthorityDimensionClosesInstanceAndAbaCannotRevive() {
        val changed = listOf(
            b, a.copy(server = "other"), a.copy(route = "other"), a.copy(session = "other"),
            a.copy(generation = 2), a.copy(host = Any()), null,
        )
        for (newAuthority in changed) {
            val f = Fixture(a)
            val ticket = f.selectOne(f.grant(f.request()))
            f.live = newAuthority
            assertEquals(RetrievalOpenStatus.UNAVAILABLE, f.coordinator.select(ticket, true))
            f.live = a
            assertEquals(RetrievalResult.NoAuthorizedScope, f.coordinator.search(RetrievalQuery(type = MetadataType.PDF)))
            assertNull(f.coordinator.beginSelection(RetrievalSelectionKind.PICK, true))
            assertTrue(f.port.opens.isEmpty())
        }
    }

    @Test fun pendingSelectionLostAuthorityBeforeCallbackNeverRead() {
        val f = Fixture(a)
        val req = f.request()
        val grant = f.grant(req)
        f.live = b
        assertEquals(SelectionResult.NoAuthorizedScope, f.coordinator.completeSelection(req, listOf(grant)))
        f.live = a
        assertEquals(SelectionResult.NoAuthorizedScope, f.coordinator.completeSelection(req, listOf(grant)))
        assertTrue(f.port.checks.isEmpty() && f.port.reads.isEmpty())
    }

    @Test fun revokeWhilePendingAndAfterListingInvalidatesNoOpenFallback() {
        val f = Fixture(a)
        val req = f.request()
        val g = f.grant(req)
        assertTrue(f.coordinator.revoke(g))
        assertEquals(SelectionResult.NoAuthorizedScope, f.coordinator.completeSelection(req, listOf(g)))
        assertTrue(f.port.reads.isEmpty())
        val next = f.request()
        val g2 = f.grant(next)
        val ticket = f.selectOne(g2)
        assertTrue(f.coordinator.revoke(g2))
        assertEquals(RetrievalOpenStatus.UNAVAILABLE, f.coordinator.select(ticket, true))
        assertEquals(RetrievalResult.NoAuthorizedScope, f.coordinator.search(RetrievalQuery(type = MetadataType.PDF)))
        assertTrue(f.port.opens.isEmpty())
    }

    @Test fun revokedOrDeletedAfterSearchRevalidatedBeforeClick() {
        for (state in listOf(RetrievalGrantState.REVOKED, RetrievalGrantState.MISSING, RetrievalGrantState.UNKNOWN)) {
            val f = Fixture(a)
            val grant = f.grant(f.request())
            val ticket = f.selectOne(grant)
            f.port.states[grant] = state
            assertEquals(RetrievalOpenStatus.UNAVAILABLE, f.coordinator.select(ticket, true))
            assertTrue(f.port.opens.isEmpty())
            assertEquals(RetrievalResult.NoAuthorizedScope, f.coordinator.search(RetrievalQuery(type = MetadataType.PDF)))
        }
    }

    @Test fun searchPurgesUnavailableGrantBeforeReturningMetadata() {
        val f = Fixture(a)
        val req = f.request()
        val g1 = f.grant(req, "D1", name = "合同-v1.pdf")
        val g2 = f.grant(req, "D2", name = "合同-v2.pdf")
        assertEquals(SelectionResult.Ready(2), f.coordinator.completeSelection(req, listOf(g1, g2)))
        f.port.states[g1] = RetrievalGrantState.MISSING
        val c = Fixture.one(f.coordinator.search(RetrievalQuery(filenameFragment = "合同")))
        assertEquals("合同-v2.pdf", c.displayName)
        assertEquals(2, f.port.reads.size)
        assertTrue(f.port.opens.isEmpty())
    }

    @Test fun metadataReadCancelledOrLateCannotPublish() {
        val f = Fixture(a)
        val req = f.request()
        val g = f.grant(req)
        f.port.beforeMetadata = { f.coordinator.cancelSelection(req) }
        assertEquals(SelectionResult.NoAuthorizedScope, f.coordinator.completeSelection(req, listOf(g)))
        assertEquals(RetrievalResult.NoAuthorizedScope, f.coordinator.search(RetrievalQuery(type = MetadataType.PDF)))
        assertEquals(listOf(g), f.port.reads)
        val next = f.request()
        val g2 = f.grant(next)
        f.port.beforeMetadata = { f.live = b }
        assertEquals(SelectionResult.NoAuthorizedScope, f.coordinator.completeSelection(next, listOf(g2)))
        f.live = a
        assertEquals(RetrievalResult.NoAuthorizedScope, f.coordinator.search(RetrievalQuery(type = MetadataType.PDF)))
        assertTrue(f.port.opens.isEmpty())
    }

    @Test fun earlierGrantRevokedDuringLaterMetadataReadRejectsAll() {
        val f = Fixture(a)
        val req = f.request()
        val g1 = f.grant(req, "D1")
        val g2 = f.grant(req, "D2")
        f.port.beforeMetadata = { if (it == g2) f.port.states[g1] = RetrievalGrantState.REVOKED }
        assertEquals(SelectionResult.Rejected, f.coordinator.completeSelection(req, listOf(g1, g2)))
        assertEquals(RetrievalResult.NoAuthorizedScope, f.coordinator.search(RetrievalQuery(type = MetadataType.PDF)))
        assertEquals(listOf(g1, g2), f.port.reads)
    }

    @Test fun checkingGrantCanChangeAuthorityBeforeReadOrSimulatedOpen() {
        val f = Fixture(a)
        val req = f.request()
        val grant = f.grant(req)
        f.port.beforeCheck = { f.live = b }
        assertEquals(SelectionResult.NoAuthorizedScope, f.coordinator.completeSelection(req, listOf(grant)))
        assertTrue(f.port.reads.isEmpty())

        val second = Fixture(a)
        val g2 = second.grant(second.request())
        val ticket = second.selectOne(g2)
        second.port.beforeCheck = { second.live = b }
        assertEquals(RetrievalOpenStatus.UNAVAILABLE, second.coordinator.select(ticket, true))
        assertTrue(second.port.opens.isEmpty())
    }

    @Test fun unknownOrLateSimulatedEffectNeverReplayed() {
        val f = Fixture(a)
        val grant = f.grant(f.request())
        val ticket = f.selectOne(grant)
        f.port.beforeOpen = { throw IllegalStateException("synthetic lost result") }
        assertEquals(RetrievalOpenStatus.UNKNOWN, f.coordinator.select(ticket, true))
        assertEquals(RetrievalOpenStatus.UNAVAILABLE, f.coordinator.select(ticket, true))
        assertEquals(listOf(grant), f.port.opens)
        assertEquals(RetrievalResult.NoAuthorizedScope, f.coordinator.search(RetrievalQuery(type = MetadataType.PDF)))

        val second = Fixture(a)
        val g2 = second.grant(second.request())
        val t2 = second.selectOne(g2)
        second.port.beforeOpen = { second.live = b }
        assertEquals(RetrievalOpenStatus.UNKNOWN, second.coordinator.select(t2, true))
        second.live = a
        assertEquals(RetrievalOpenStatus.UNAVAILABLE, second.coordinator.select(t2, true))
        assertEquals(listOf(g2), second.port.opens)
    }

    @Test fun closeAndFakePortErrorsNeverPublishOrRetry() {
        val f = Fixture(a)
        val req = f.request()
        val grant = f.grant(req)
        f.port.beforeCheck = { throw IllegalStateException("synthetic denied") }
        assertEquals(SelectionResult.Rejected, f.coordinator.completeSelection(req, listOf(grant)))
        assertTrue(f.port.reads.isEmpty())
        val next = f.request()
        val g2 = f.grant(next)
        f.port.beforeCheck = null
        f.port.beforeMetadata = { throw IllegalStateException("synthetic unavailable") }
        assertEquals(SelectionResult.Rejected, f.coordinator.completeSelection(next, listOf(g2)))
        assertEquals(listOf(g2), f.port.reads)
        f.coordinator.close()
        assertNull(f.coordinator.beginSelection(RetrievalSelectionKind.SHARE, true))
        assertEquals(RetrievalResult.NoAuthorizedScope, f.coordinator.search(RetrievalQuery(type = MetadataType.PDF)))
        assertTrue(f.port.opens.isEmpty())
    }
}
