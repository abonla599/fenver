package xyz.fenever.assistant.nativeapp.ui

/** Identity-by-reference route scope: even a rapid A -> B -> A transition
 * cannot authorize a callback captured by the old A page. */
internal class SettingsRoute(val page: String)

private const val ACCOUNTS_FROM_DETAILS = "account-details/accounts"

internal fun settingsDestination(currentPage: String?, requested: String?): String? =
    when {
        currentPage == "account-details" && requested == "accounts" -> ACCOUNTS_FROM_DETAILS
        currentPage == ACCOUNTS_FROM_DETAILS && requested == "" -> "account-details"
        else -> requested
    }

internal fun settingsBackDestination(currentPage: String): String? =
    settingsDestination(currentPage, if (currentPage.isNotEmpty()) "" else null)

/** Render the existing accounts page for either entry; retain origin for navigation. */
internal fun settingsContentPage(route: String): String =
    if (route == ACCOUNTS_FROM_DETAILS) "accounts" else route

/** One opaque host is visible for any live settings route. */
internal fun accountPageHostVisible(route: SettingsRoute?, ownerCurrent: Boolean): Boolean =
    route != null && ownerCurrent

/** Only the unique account-details page owns the shared avatar editor. */
internal fun accountAvatarRouteAllowsEditing(settingsPage: String?): Boolean =
    settingsPage == "account-details"
