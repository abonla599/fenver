package xyz.fenever.assistant.nativeapp.ui

import org.junit.Assert.*
import org.junit.Test
import kotlin.random.Random

class HomeDeckStateTest {
    @Test fun continuousDragClampsAndReverses() {
        assertEquals(0.25f, homeDeckDragProgress(0f, -45f, 180f), 0.001f)
        assertEquals(0.50f, homeDeckDragProgress(0.25f, -45f, 180f), 0.001f)
        assertEquals(0.25f, homeDeckDragProgress(0.50f, 45f, 180f), 0.001f)
        assertEquals(1f, homeDeckDragProgress(0.25f, -500f, 180f), 0.001f)
        assertEquals(0f, homeDeckDragProgress(0.8f, 500f, 180f), 0.001f)
    }
    @Test fun expandedViewportHandoffWaitsForTopAndUsesOnlyFreshDelta() {
        assertNull(homeDeckClaimDelta(true, true, false, 36f, 20f, 8f))
        assertNull(homeDeckClaimDelta(true, true, true, 280f, 20f, 8f))
        assertNull(homeDeckClaimDelta(true, false, true, 280f, -5f, 8f))
        val delta = homeDeckClaimDelta(true, false, true, 290f, 10f, 8f)!!
        assertEquals(10f, delta, 0.001f)
        val progress = homeDeckDragProgress(1f, delta, 100f)
        assertEquals(0.9f, progress, 0.001f)
        val intent = HomeDeckDragIntent().apply { start(true); record(delta, 100f) }
        assertTrue(homeDeckSettleExpanded(intent, 0f, 500f))
        intent.record(11f, 100f)
        assertFalse(homeDeckSettleExpanded(intent, 0f, 500f))
        assertEquals(1f, homeDeckDragProgress(progress, -10f, 100f), 0.001f)
    }

    @Test fun initialSwipeClaimsOnlyDeckDirectionAfterSlop() {
        assertNull(homeDeckClaimDelta(true, false, false, 7f, 7f, 8f))
        assertNull(homeDeckClaimDelta(true, false, false, -30f, -30f, 8f))
        assertEquals(22f, homeDeckClaimDelta(true, false, false, 30f, 30f, 8f)!!, 0.001f)
        assertNull(homeDeckClaimDelta(false, false, false, 30f, 30f, 8f))
        assertEquals(-22f, homeDeckClaimDelta(false, false, false, -30f, -30f, 8f)!!, 0.001f)
    }

    @Test fun shortSlowSwipeCommitsInEitherDirection() {
        val intent = HomeDeckDragIntent()
        intent.start(false)
        intent.record(-19f, 100f)
        assertFalse(homeDeckSettleExpanded(intent, 0f, 500f))
        intent.record(-1f, 100f)
        assertTrue(homeDeckSettleExpanded(intent, 0f, 500f))
        intent.start(true)
        intent.record(20f, 100f)
        assertFalse(homeDeckSettleExpanded(intent, 0f, 500f))
    }

    @Test fun fastSmallFlickNeedsRealTravelAndCorrectDirection() {
        val intent = HomeDeckDragIntent()
        intent.start(false)
        intent.record(-5f, 100f)
        assertFalse(homeDeckSettleExpanded(intent, -900f, 500f))
        intent.record(-2f, 100f)
        assertTrue(homeDeckSettleExpanded(intent, -600f, 500f))
        assertFalse(homeDeckSettleExpanded(intent, 600f, 500f))
        intent.start(true)
        intent.record(7f, 100f)
        assertFalse(homeDeckSettleExpanded(intent, 600f, 500f))
        assertTrue(homeDeckSettleExpanded(intent, -600f, 500f))
    }

    @Test fun meaningfulReverseWithdrawsAndFreshGestureStartsClean() {
        val intent = HomeDeckDragIntent()
        intent.start(false)
        intent.record(-45f, 100f)
        assertTrue(homeDeckSettleExpanded(intent, 0f, 500f))
        intent.record(22f, 100f)
        assertFalse(homeDeckSettleExpanded(intent, 0f, 500f))
        intent.record(-18f, 100f)
        assertTrue(homeDeckSettleExpanded(intent, 0f, 500f))
        intent.start(true)
        assertEquals(0f, intent.travel, 0.001f)
        assertEquals(0f, intent.peak, 0.001f)
        intent.record(45f, 100f)
        intent.record(-22f, 100f)
        assertTrue(homeDeckSettleExpanded(intent, 0f, 500f))
    }

    @Test fun intentIsIndependentOfInterruptedProgressAndHasBoundedDuration() {
        val intent = HomeDeckDragIntent().apply { start(false); record(-20f, 100f) }
        assertEquals(1f, homeDeckDragProgress(0.98f, -20f, 100f), 0.001f)
        assertTrue(homeDeckSettleExpanded(intent, 0f, 500f))
        assertEquals(150, homeDeckSettleDurationMs(1f, 1f))
        assertEquals(390, homeDeckSettleDurationMs(0f, 1f))
        assertEquals(270, homeDeckSettleDurationMs(0.5f, 0f))
        assertTrue(homeDeckSettleDurationMs(0.9f, 1f) < homeDeckSettleDurationMs(0.4f, 1f))
    }
    @Test fun curatedStartersRandomizeAcrossSeedsAndUseDistinctKinds() {
        val catalog = HOME_QUICK_PROMPT_GROUPS.flatten()
        assertEquals(80, catalog.size)
        assertEquals(80, catalog.distinct().size)
        val samples = (0..31).map { seed ->
            homeQuickPrompts(2, emptySet(), emptySet(), Random(seed))
        }
        assertTrue(samples.distinct().size > 20)
        samples.forEach { sample ->
            assertEquals(3, sample.distinct().size)
            assertEquals(3, sample.map(::homeStarterKind).distinct().size)
            assertTrue(sample.all { it in catalog && !it.contains("周末") })
        }
        assertTrue((0..100).any { seed ->
            homeQuickPrompts(7, emptySet(), emptySet(), Random(seed)).any { it.contains("周末") }
        })
    }

    @Test fun starterLeaseSurvivesHomeRemountWithoutAdvancingRandomState() {
        val rotation = HomeStarterRotation(Random(42))
        val control = HomeStarterRotation(Random(42))
        val scope = HomeDeckScope("owner", "server", "session", 1)
        val first = rotation.forScope(scope, 2)
        assertEquals(control.forScope(scope, 2), first)
        // A same-scope call (including calendar change) is not a new sample.
        repeat(30) { assertEquals(first, rotation.forScope(scope, 7)) }
        val next = HomeDeckScope("owner", "server", "new-session", 2)
        assertEquals(control.forScope(next, 2), rotation.forScope(next, 2))
    }

    @Test fun starterLeaseNeverRepeatsAdjacentEvenWhenCategoryBagsRefill() {
        val rotation = HomeStarterRotation(Random(8))
        var previous = emptySet<String>()
        val perKind = HomeStarterKind.values().associateWith { mutableSetOf<String>() }
        val eligibleByKind = HOME_QUICK_PROMPT_GROUPS.map { group -> group.filterNot { it.contains("周末") }.toSet() }
        repeat(200) { epoch ->
            val next = rotation.forScope(HomeDeckScope("owner", "server", "s$epoch", epoch), 2)
            assertEquals(3, next.size)
            assertEquals(3, next.map(::homeStarterKind).distinct().size)
            assertTrue(next.toSet().intersect(previous).isEmpty())
            next.forEach { prompt ->
                val kind = homeStarterKind(prompt)
                val seen = perKind.getValue(kind)
                if (prompt in seen) {
                    assertEquals(eligibleByKind[kind.ordinal], seen)
                    seen.clear()
                }
                assertTrue(seen.add(prompt))
            }
            previous = next.toSet()
        }
    }

    @Test fun starterLeaseClearsGeneratedHistoryOnOwnerOrServerChange() {
        // Compare against the same RNG stream with deliberately empty prior sets.
        val rotation = HomeStarterRotation(Random(11))
        val expectedRandom = Random(11)
        val first = homeQuickPrompts(2, emptySet(), emptySet(), expectedRandom)
        assertEquals(first, rotation.forScope(HomeDeckScope("a", "x", "s", 1), 2))
        val second = homeQuickPrompts(2, emptySet(), emptySet(), expectedRandom)
        assertEquals(second, rotation.forScope(HomeDeckScope("b", "x", "s", 1), 2))
        val third = homeQuickPrompts(2, emptySet(), emptySet(), expectedRandom)
        assertEquals(third, rotation.forScope(HomeDeckScope("b", "y", "s", 1), 2))
    }

    @Test fun starterLeaseExcludesPreviousAcrossCalendarChange() {
        val rotation = HomeStarterRotation(Random(73))
        var previous = emptySet<String>()
        repeat(100) { epoch ->
            val day = if (epoch % 2 == 0) 7 else 2
            val next = rotation.forScope(HomeDeckScope("owner", "server", "s$epoch", epoch), day)
            assertTrue(next.toSet().intersect(previous).isEmpty())
            if (day == 2) assertTrue(next.none { it.contains("周末") })
            previous = next.toSet()
        }
    }

    @Test fun layerInterpolationUsesFixedEndpoints() {
        assertEquals(180f, homeDeckLayerTranslation(180f, 0f, 0f), 0.001f)
        assertEquals(90f, homeDeckLayerTranslation(180f, 0f, 0.5f), 0.001f)
        assertEquals(-40f, homeDeckLayerTranslation(180f, 260f, 0.5f), 0.001f)
        assertEquals(0f, homeDeckLayerTranslation(180f, 260f, 1f), 0.001f)
        assertEquals(0.4f, homeDeckLayerScale(0.4f, 0f), 0.001f)
        assertEquals(0.7f, homeDeckLayerScale(0.4f, 0.5f), 0.001f)
        assertEquals(1f, homeDeckLayerScale(0.4f, 1f), 0.001f)
    }
    @Test fun shortIntentCommitsWithoutTeleportingDeckGeometry() {
        val m = HomeDeckMotion()
        assertTrue(m.begin(true))
        val partial = m.move(0f, -100f, 100f, true)
        assertEquals(100f / 220f, partial, 0.001f)
        assertTrue(partial < 0.5f)
        m.finish(0f, 500f, true)
        assertTrue(m.expanded)
        assertTrue(m.begin(true))
        val reverse = m.move(1f, 20f, 100f, true)
        assertTrue(reverse > 0.90f)
        m.finish(0f, 500f, true)
        assertFalse(m.expanded)
    }

    @Test fun opaqueSurfaceRevealsNativeScaleAndStaggeredContent() {
        assertEquals(72f, homeDeckVisibleHeight(72f, 160f, 0f), 0.001f)
        assertEquals(116f, homeDeckVisibleHeight(72f, 160f, 0.5f), 0.001f)
        assertEquals(160f, homeDeckVisibleHeight(72f, 160f, 1f), 0.001f)
        assertEquals(52f, homeDeckVisibleHeight(72f, 52f, 0.5f), 0.001f)
        assertEquals(0f, homeDeckVisibleHeight(72f, 0f, 0.5f), 0.001f)
        assertEquals(1f, homeDeckCompactContentAlpha(0f), 0.001f)
        assertEquals(0f, homeDeckCompactContentAlpha(0.4f), 0.001f)
        repeat(3) { i ->
            assertEquals(0f, homeDeckDetailAlpha(i, 0f), 0.001f)
            assertEquals(1f, homeDeckDetailAlpha(i, 1f), 0.001f)
        }
        var previous = -1f
        for (i in 0..100) {
            val p = i / 100f
            val front = homeDeckDetailAlpha(0, p)
            assertTrue(front >= previous)
            assertTrue(front >= homeDeckDetailAlpha(1, p))
            assertTrue(homeDeckDetailAlpha(1, p) >= homeDeckDetailAlpha(2, p))
            previous = front
        }
    }
    @Test fun localMotionRejectsIneligibleAndCancelledGestures() {
        val m = HomeDeckMotion()
        assertFalse(m.begin(false))
        assertEquals(0f, m.move(0f, -30f, 100f, true), 0.001f)
        assertTrue(m.begin(true))
        assertFalse(m.begin(true))
        val p = m.move(0f, -25f, 100f, true)
        assertEquals(25f / 220f, p, 0.001f)
        assertEquals(p, m.move(p, -30f, 100f, false), 0.001f)
        m.finish(-700f, 500f, false)
        assertFalse(m.dragging)
        assertFalse(m.expanded)
        assertTrue(m.begin(true))
        m.move(0f, -25f, 100f, true)
        m.cancel()
        m.finish(-900f, 500f, true)
        assertFalse(m.expanded)
    }

    @Test fun localMotionCommitsShortBothDirectionsAndBackIsLocal() {
        val m = HomeDeckMotion()
        assertTrue(m.begin(true))
        m.move(0f, -20f, 100f, true)
        m.finish(0f, 500f, true)
        assertTrue(m.expanded)
        assertTrue(m.begin(true))
        m.move(1f, 20f, 100f, true)
        m.finish(0f, 500f, true)
        assertFalse(m.expanded)
        m.setTarget(true)
        assertTrue(m.begin(true))
        m.cancel()
        assertTrue(m.expanded)
        m.setTarget(false)
        assertFalse(m.dragging)
        assertFalse(m.expanded)
    }

    @Test fun eachScopeOwnsIndependentMotion() {
        val k = HomeDeckScope("a", "b", "c", 1)
        assertNotEquals(k, k.copy(owner = "z"))
        assertNotEquals(k, k.copy(server = "z"))
        assertNotEquals(k, k.copy(session = "z"))
        assertNotEquals(k, k.copy(epoch = 2))
        val old = HomeDeckMotion()
        val fresh = HomeDeckMotion()
        assertTrue(old.begin(true))
        old.move(0f, -45f, 100f, true)
        old.finish(0f, 500f, true)
        assertTrue(old.expanded)
        assertFalse(fresh.expanded)
        assertFalse(fresh.dragging)
    }
}
