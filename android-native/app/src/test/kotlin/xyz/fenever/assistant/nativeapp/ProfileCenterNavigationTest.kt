package xyz.fenever.assistant.nativeapp.ui

import org.junit.Assert.*
import org.junit.Test

class ProfileCenterNavigationTest {
    @Test fun childBackReturnsToRootAndRootBackReturnsToChat() {
        for (page in listOf("accounts", "feedback", "providers", "memory", "account-details", "tasks")) {
            assertEquals("", settingsBackDestination(page))
        }
        assertNull(settingsBackDestination(""))
    }

    @Test fun rapidSettingsChildSwitchesMaintainHostUntilRootCloses() {
        repeat(20) {
            val root = SettingsRoute("")
            assertTrue(accountPageHostVisible(root, true))
            val details = SettingsRoute(settingsDestination(root.page, "account-details")!!)
            assertTrue(accountPageHostVisible(details, true))
            val child = SettingsRoute(settingsDestination(details.page, "accounts")!!)
            assertTrue(accountPageHostVisible(child, true))
            assertEquals("account-details", settingsBackDestination(child.page))
            val detailsAgain = SettingsRoute(settingsBackDestination(child.page)!!)
            assertNotSame(details, detailsAgain)
            assertTrue(accountPageHostVisible(detailsAgain, true))
            val rootAgain = SettingsRoute(settingsBackDestination(detailsAgain.page)!!)
            assertNotSame(root, rootAgain)
            assertEquals("", rootAgain.page)
            assertTrue(accountPageHostVisible(rootAgain, true))
            assertNull(settingsBackDestination(rootAgain.page))
            assertFalse(accountPageHostVisible(null, true))
        }
    }

    @Test fun staleAccountClosesEveryHostAndCanNeverOpenAnEditor() {
        for (page in listOf("", "account-details", "accounts", "feedback", "providers")) {
            assertFalse(accountPageHostVisible(SettingsRoute(page), false))
        }
        assertFalse(accountPageHostVisible(null, true))
    }

    @Test fun onlyUniqueDetailsPageOwnsAvatarEditor() {
        assertTrue(accountAvatarRouteAllowsEditing("account-details"))
        for (page in listOf(null, "", "accounts", "feedback", "providers", "tasks", "account-details/accounts")) {
            assertFalse(accountAvatarRouteAllowsEditing(page))
        }
    }

    @Test fun nestedAccountSwitchReturnsToDetailsAndNormalAccountsToRoot() {
        val nested = settingsDestination("account-details", "accounts")!!
        assertEquals("accounts", settingsContentPage(nested))
        assertEquals("account-details", settingsBackDestination(nested))
        assertEquals("accounts", settingsDestination("", "accounts"))
        assertEquals("", settingsBackDestination("accounts"))
        assertEquals("account-details", settingsContentPage("account-details"))
    }
}
