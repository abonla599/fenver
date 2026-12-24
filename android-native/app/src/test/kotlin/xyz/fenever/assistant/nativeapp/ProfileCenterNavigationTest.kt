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
}
