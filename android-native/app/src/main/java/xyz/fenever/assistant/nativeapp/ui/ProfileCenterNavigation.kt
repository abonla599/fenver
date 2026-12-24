package xyz.fenever.assistant.nativeapp.ui

/** Display-only snapshot of the currently validated identity, not credentials,
 * another account's record, or a new account-management implementation. */
internal data class ProfileCenterIdentity(val name: String, val accountLabel: String)

internal enum class ProfileCenterRoute(val settingsPage: String) {
    Accounts("accounts"), Settings(""), Feedback("feedback")
}

/** Direct account/feedback subpages return to their caller (profile), not the
 * settings list. Ordinary settings subpages continue to return to settings. */
internal fun profileSettingsDestination(currentPage: String?, directPage: String?, requested: String?): String? =
    if (requested == "" && directPage != null && currentPage == directPage) null else requested
