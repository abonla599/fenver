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

    @Test fun directAvatarRouteBackReturnsToChatAndNestedAccountsToProfile() {
        val direct = SettingsRoute(DIRECT_ACCOUNT_DETAILS)
        assertEquals("account-details", settingsContentPage(direct.page))
        assertTrue(accountAvatarRouteAllowsEditing(direct.page))
        assertNull(settingsBackDestination(direct.page))
        val nested = SettingsRoute(settingsDestination(direct.page, "accounts")!!)
        assertEquals("accounts", settingsContentPage(nested.page))
        assertFalse(accountAvatarRouteAllowsEditing(nested.page))
        assertEquals(direct.page, settingsBackDestination(nested.page))
        assertNull(settingsBackDestination(settingsBackDestination(nested.page)!!))
        assertFalse(accountPageHostVisible(direct, false))
        assertFalse(accountPageHostVisible(nested, false))
        assertEquals("", settingsBackDestination("account-details"))
    }

    @Test fun nestedAccountSwitchReturnsToDetailsAndNormalAccountsToRoot() {
        val nested = settingsDestination("account-details", "accounts")!!
        assertEquals("accounts", settingsContentPage(nested))
        assertEquals("account-details", settingsBackDestination(nested))
        assertEquals("accounts", settingsDestination("", "accounts"))
        assertEquals("", settingsBackDestination("accounts"))
        assertEquals("account-details", settingsContentPage("account-details"))
    }
    @Test fun personalUsageReturnsToItsOwnProfileOrigin() {
        val direct = settingsDestination(DIRECT_ACCOUNT_DETAILS, "personalusage")!!
        assertEquals("personalusage", settingsContentPage(direct))
        assertEquals(DIRECT_ACCOUNT_DETAILS, settingsBackDestination(direct))
        assertFalse(accountAvatarRouteAllowsEditing(direct))
        val details = settingsDestination("account-details", "personalusage")!!
        assertEquals("personalusage", settingsContentPage(details))
        assertEquals("account-details", settingsBackDestination(details))
    }
}
