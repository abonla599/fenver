package xyz.fenever.assistant.nativeapp.ui

import org.junit.Assert.*
import org.junit.Test

class ProfileCenterNavigationTest {
    @Test fun directAccountAndFeedbackPagesReturnToProfileNotSettingsList() {
        for (route in listOf(ProfileCenterRoute.Accounts, ProfileCenterRoute.Feedback)) {
            val destination = route.settingsPage
            assertNull(profileSettingsDestination(destination, destination, ""))
        }
    }

    @Test fun ordinarySettingsChildrenAndDrawerRoutesRetainBackBehavior() {
        for (page in listOf("accounts", "feedback", "providers", "memory")) {
            assertEquals("", profileSettingsDestination(page, null, ""))
        }
        assertNull(profileSettingsDestination("", null, null))
    }

    @Test fun enteringExistingSettingsRootOrChildIsUnchanged() {
        assertEquals("", profileSettingsDestination(null, null, ProfileCenterRoute.Settings.settingsPage))
        assertEquals("accounts", profileSettingsDestination("", null, ProfileCenterRoute.Accounts.settingsPage))
        assertEquals("feedback", profileSettingsDestination("", null, ProfileCenterRoute.Feedback.settingsPage))
    }

    @Test fun rapidProfileSettingsSwitchesKeepOneHostUntilProfileCloses() {
        assertTrue(accountPageHostVisible(true, true, null))
        repeat(20) {
            assertTrue(accountPageHostVisible(true, true, ""))
            assertTrue(accountPageHostVisible(true, true, "providers"))
            val root = profileSettingsDestination("providers", null, "")
            assertTrue(accountPageHostVisible(true, true, root))
            val profile = profileSettingsDestination(root, null, null)
            assertNull(profile)
            assertTrue(accountPageHostVisible(true, true, profile))
            val direct = ProfileCenterRoute.Feedback.settingsPage
            assertTrue(accountPageHostVisible(true, true, direct))
            assertTrue(accountPageHostVisible(true, true, profileSettingsDestination(direct, direct, "")))
        }
        assertFalse(accountPageHostVisible(false, true, null))
    }

    @Test fun invalidProfileClosesHostAndDrawerSettingsRemainIndependent() {
        for (page in listOf(null, "", "accounts", "feedback")) {
            assertFalse(accountPageHostVisible(true, false, page))
        }
        assertTrue(accountPageHostVisible(false, true, "accounts"))
        assertTrue(accountPageHostVisible(false, true, ""))
        assertFalse(accountPageHostVisible(false, true, null))
    }
}
