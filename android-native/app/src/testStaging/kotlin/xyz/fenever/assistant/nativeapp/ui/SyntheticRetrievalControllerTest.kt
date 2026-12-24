package xyz.fenever.assistant.nativeapp.ui

import org.junit.Assert.*
import org.junit.Test
import xyz.fenever.assistant.nativeapp.retrieval.*

class SyntheticRetrievalControllerTest {
    private fun grantAll(c: SyntheticRetrievalController, kind: RetrievalSelectionKind = RetrievalSelectionKind.PICK) {
        c.begin(kind, true)
        val picker = checkNotNull(c.view.picker)
        c.all(picker.lease)
        c.confirm(picker.lease, true)
    }

    @Test fun noAuthorityWithoutBothExplicitSteps() {
        val c = SyntheticRetrievalController({ true }, {})
        c.search(SyntheticQuery.Exact); assertEquals(RetrievalResult.NoAuthorizedScope, c.view.result)
        c.begin(RetrievalSelectionKind.PICK, false); assertNull(c.view.picker)
        c.begin(RetrievalSelectionKind.PICK, true)
        val picker = checkNotNull(c.view.picker)
        assertTrue(picker.checked.isEmpty())
        c.confirm(picker.lease, true); assertTrue(c.view.authorized.isEmpty())
        c.all(picker.lease); c.confirm(picker.lease, false)
        assertTrue(c.view.authorized.isEmpty())
        c.confirm(picker.lease, true)
        assertEquals(11, c.view.authorized.size)
        assertNull(c.view.result); assertNull(c.view.selected)
    }

    @Test fun exactAmbiguousSuffixUnicodeDateTagAndNoMatchAreVisibleNotOpened() {
        val c = SyntheticRetrievalController({ true }, {})
        grantAll(c)
        val singles = mapOf(
            SyntheticQuery.Exact to "实验报告-电路-终稿.pdf",
            SyntheticQuery.Suffix to "2026-12-差旅报销清单.xlsx",
            SyntheticQuery.Unicode to "resume.pdf",
            SyntheticQuery.Tag to "resume.pdf",
            SyntheticQuery.Type to "实验报告-电路-终稿.pdf",
            SyntheticQuery.Date to "实习材料-提交版.pdf",
        )
        singles.forEach { (query, name) ->
            c.search(query)
            val candidate = (c.view.result as RetrievalResult.SingleCandidate).candidate
            assertEquals(name, candidate.displayName)
            assertNull(c.view.selected)
        }
        for (query in listOf(SyntheticQuery.Ambiguous, SyntheticQuery.Contract, SyntheticQuery.SameName)) {
            c.search(query)
            val result = c.view.result as RetrievalResult.Ambiguous
            assertEquals(2, result.candidates.size)
            assertNull(c.view.selected)
            if (query == SyntheticQuery.SameName) assertEquals(2, result.candidates.map { it.sourceLabel }.toSet().size)
        }
        for (query in listOf(SyntheticQuery.Missing, SyntheticQuery.Outside)) {
            c.search(query); assertEquals(RetrievalResult.NoMatch, c.view.result)
        }
    }

    @Test fun selectedCandidateMustBeCurrentAndExplicit() {
        val c = SyntheticRetrievalController({ true }, {})
        grantAll(c)
        c.search(SyntheticQuery.Contract)
        val old = (c.view.result as RetrievalResult.Ambiguous).candidates.first().ticket
        c.search(SyntheticQuery.Exact)
        val single = (c.view.result as RetrievalResult.SingleCandidate).candidate
        c.select(old, true); c.select(single.ticket, false)
        assertNull(c.view.selected)
        c.select(single.ticket, true)
        assertEquals("模拟已选择：实验报告-电路-终稿.pdf。未打开真实文件。", c.view.selected)
        assertNull(c.view.result)
        c.search(SyntheticQuery.Tag); assertNull(c.view.selected)
        c.select(single.ticket, true); assertNull(c.view.selected)
    }

    @Test fun sharingAndPartialSelectionAreNarrowAndNeverGuessOtherFiles() {
        val c = SyntheticRetrievalController({ true }, {})
        c.begin(RetrievalSelectionKind.SHARE, true)
        val picker = checkNotNull(c.view.picker)
        assertEquals(3, picker.files.size)
        c.toggle(picker.lease, picker.files.first().grant)
        c.confirm(picker.lease, true)
        assertEquals(1, c.view.authorized.size)
        c.search(SyntheticQuery.Tag); assertEquals(RetrievalResult.NoMatch, c.view.result)
        c.search(SyntheticQuery.Exact); assertTrue(c.view.result is RetrievalResult.SingleCandidate)
        c.begin(RetrievalSelectionKind.PICK, true)
        assertTrue(c.view.authorized.isEmpty()); assertNull(c.view.result)
        val next = checkNotNull(c.view.picker)
        c.toggle(next.lease, picker.files.first().grant)
        c.confirm(picker.lease, true)
        assertTrue(c.view.picker!!.checked.isEmpty()); assertTrue(c.view.authorized.isEmpty())
    }

    @Test fun revokeInvalidatesOldResultsWithoutBroadeningScope() {
        val c = SyntheticRetrievalController({ true }, {})
        grantAll(c)
        c.search(SyntheticQuery.Revoked)
        val old = (c.view.result as RetrievalResult.SingleCandidate).candidate
        val grant = c.view.authorized.first { it.metadata.displayName == old.displayName }.grant
        c.revoke(grant)
        assertNull(c.view.result); assertEquals(10, c.view.authorized.size)
        c.select(old.ticket, true); assertNull(c.view.selected)
        c.search(SyntheticQuery.Revoked); assertEquals(RetrievalResult.NoMatch, c.view.result)
        c.clear()
        c.search(SyntheticQuery.Exact); assertEquals(RetrievalResult.NoAuthorizedScope, c.view.result)
    }

    @Test fun cancelClearRouteChangeAndDisposalDiscardAllAuthority() {
        var route = true
        val seen = mutableListOf<SyntheticRetrievalView>()
        val c = SyntheticRetrievalController({ route }, { seen.add(it) })
        c.begin(RetrievalSelectionKind.PICK, true)
        val old = checkNotNull(c.view.picker)
        c.cancel(old.lease); c.confirm(old.lease, true)
        assertTrue(c.view.authorized.isEmpty()); assertNull(c.view.picker)
        grantAll(c)
        c.search(SyntheticQuery.Exact)
        val ticket = (c.view.result as RetrievalResult.SingleCandidate).candidate.ticket
        // Same clear action used by pause, stop, route exit.
        c.clear(); assertEquals(SyntheticRetrievalView(), c.view)
        c.select(ticket, true); assertEquals(SyntheticRetrievalView(), c.view)
        grantAll(c); route = false; c.search(SyntheticQuery.Exact)
        assertEquals(SyntheticRetrievalView(), c.view)
        route = true; c.search(SyntheticQuery.Exact)
        assertEquals(RetrievalResult.NoAuthorizedScope, c.view.result)
        c.dispose(); val before = seen.size
        c.begin(RetrievalSelectionKind.PICK, true); c.confirm(old.lease, true)
        assertEquals(before, seen.size); assertEquals(SyntheticRetrievalView(), c.view)
    }
}
