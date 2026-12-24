package xyz.fenever.assistant.nativeapp.ui

/** Display-only snapshot of the currently validated identity, not credentials,
 * another account's record, or a new account-management implementation. */
internal data class ProfileCenterIdentity(val name: String, val accountLabel: String)

internal enum class ProfileCenterRoute(val settingsPage: String) {
    Accounts("accounts"), Settings(""), Feedback("feedback")
}

/** Direct account/feedback subpages return to their caller (profile), not the
 * settings list. Ordinary settings subpages continue to return to settings. */
// The nested route carries its origin in the route itself (not mutable
// auxiliary state that could survive a quick close/reopen from the drawer).
private const val ACCOUNTS_FROM_DETAILS = "account-details/accounts"

internal fun profileSettingsDestination(currentPage: String?, directPage: String?, requested: String?): String? =
    when {
        currentPage == "account-details" && requested == "accounts" -> ACCOUNTS_FROM_DETAILS
        currentPage == ACCOUNTS_FROM_DETAILS && requested == "" -> "account-details"
        requested == "" && directPage != null && currentPage == directPage -> null
        else -> requested
    }

/** Render the existing accounts page for either entry; retain origin for navigation. */
internal fun settingsContentPage(route: String): String =
    if (route == ACCOUNTS_FROM_DETAILS) "accounts" else route


// One host for any valid profile or settings page. A stale profile must not
// keep settings visible while its identity invalidation effect clears the route.
internal fun accountPageHostVisible(profilePresent: Boolean, profileCurrent: Boolean, settingsPage: String?): Boolean =
    if (profilePresent) profileCurrent else settingsPage != null


// Only explicit, visible account surfaces own the shared avatar editor.
// The owner/current-route check is evaluated again before opening or saving.
internal fun accountAvatarRouteAllowsEditing(profilePresent: Boolean, settingsPage: String?): Boolean =
    settingsPage == "account-details" || (profilePresent && settingsPage == null)
