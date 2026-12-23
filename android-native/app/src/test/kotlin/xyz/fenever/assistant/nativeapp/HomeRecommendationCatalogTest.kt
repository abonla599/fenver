package xyz.fenever.assistant.nativeapp.ui

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class HomeRecommendationCatalogTest {
    @Test fun catalogOffersDistinctActionableWorkflowsNotQuickStarters() {
        val catalog = HOME_RECOMMENDATIONS
        assertEquals(48, catalog.size)
        assertEquals(catalog.size, catalog.map { it.id }.distinct().size)
        assertEquals(catalog.size, catalog.map { it.title }.distinct().size)
        assertEquals(catalog.size, catalog.map { it.description }.distinct().size)
        assertEquals(catalog.size, catalog.map { it.action }.distinct().size)
        assertEquals(catalog.size, catalog.map { it.prompt }.distinct().size)
        val starters = HOME_QUICK_PROMPT_GROUPS.flatten().toSet()
        for (card in catalog) {
            assertTrue(card.prompt.length > card.description.length)
            assertTrue(card.title !in starters && card.prompt !in starters)
            assertTrue(card.action !in listOf("填入输入框", "开始一段对话"))
            assertFalse(card.title == card.action || card.title == card.description)
        }
    }

    @Test fun everyDeckIsStableAndRotatesThroughEntireCatalogBeforeRepeating() {
        val seen = mutableSetOf<String>()
        repeat(16) { epoch ->
            val deck = homeRecommendations(8, 2, 355, epoch)
            assertEquals(deck, homeRecommendations(8, 2, 355, epoch))
            assertEquals(3, deck.size)
            assertEquals(3, deck.map { it.kind }.distinct().size)
            for (card in deck) assertTrue("card repeated at epoch $epoch: ${card.id}", seen.add(card.id))
        }
        assertEquals(HOME_RECOMMENDATIONS.map { it.id }.toSet(), seen)
    }

    @Test fun adjacentEpochsNeverRepeatEvenWhenCalendarChanges() {
        for (epoch in -30..30) {
            val before = homeRecommendations(23, 7, 366, epoch).map { it.id }.toSet()
            val after = homeRecommendations(0, 1, 1, epoch + 1).map { it.id }.toSet()
            assertTrue(before.intersect(after).isEmpty())
        }
        for (day in listOf(1, 100, 366)) {
            for (epoch in 0..31) {
                val before = homeRecommendations(5, 1, day, epoch).map { it.id }.toSet()
                val after = homeRecommendations(6, 1, day, epoch + 1).map { it.id }.toSet()
                assertTrue(before.intersect(after).isEmpty())
            }
        }
    }

    @Test fun rotationHandlesEpochAndCalendarBoundariesWithoutOutOfBounds() {
        for (epoch in listOf(Int.MIN_VALUE, Int.MAX_VALUE, -1, 0, 1)) {
            val result = homeRecommendations(-1, 10, 0, epoch)
            assertEquals(3, result.size)
            assertEquals(3, result.map { it.id }.distinct().size)
        }
    }
}
