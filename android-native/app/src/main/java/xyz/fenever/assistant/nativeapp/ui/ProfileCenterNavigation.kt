package xyz.fenever.assistant.nativeapp.ui

/** Identity-by-reference route scope: even a rapid A -> B -> A transition
 * cannot authorize a callback captured by the old A page. */
internal class SettingsRoute(val page: String)

private const val ACCOUNTS_FROM_DETAILS = "account-details/accounts"
internal const val DIRECT_ACCOUNT_DETAILS = "chat/account-details"
private const val ACCOUNTS_FROM_DIRECT = "chat/account-details/accounts"
private const val USAGE_FROM_DETAILS = "account-details/personalusage"
private const val USAGE_FROM_DIRECT = "chat/account-details/personalusage"

internal fun settingsDestination(currentPage: String?, requested: String?): String? =
    when {
        currentPage == DIRECT_ACCOUNT_DETAILS && requested == "personalusage" -> USAGE_FROM_DIRECT
        currentPage == USAGE_FROM_DIRECT && requested == "" -> DIRECT_ACCOUNT_DETAILS
        currentPage == "account-details" && requested == "personalusage" -> USAGE_FROM_DETAILS
        currentPage == USAGE_FROM_DETAILS && requested == "" -> "account-details"
        currentPage == DIRECT_ACCOUNT_DETAILS && requested == "accounts" -> ACCOUNTS_FROM_DIRECT
        currentPage == ACCOUNTS_FROM_DIRECT && requested == "" -> DIRECT_ACCOUNT_DETAILS
        currentPage == DIRECT_ACCOUNT_DETAILS && requested == "" -> null
        currentPage == "account-details" && requested == "accounts" -> ACCOUNTS_FROM_DETAILS
        currentPage == ACCOUNTS_FROM_DETAILS && requested == "" -> "account-details"
        else -> requested
    }

internal fun settingsBackDestination(currentPage: String): String? =
    settingsDestination(currentPage, if (currentPage.isNotEmpty()) "" else null)

/** Render the existing accounts page for either entry; retain origin for navigation. */
internal fun settingsContentPage(route: String): String =
    when (route) {
        ACCOUNTS_FROM_DETAILS, ACCOUNTS_FROM_DIRECT -> "accounts"
        USAGE_FROM_DETAILS, USAGE_FROM_DIRECT -> "personalusage"
        DIRECT_ACCOUNT_DETAILS -> "account-details"
        else -> route
    }

/** One opaque host is visible for any live settings route. */
internal fun accountPageHostVisible(route: SettingsRoute?, ownerCurrent: Boolean): Boolean =
    route != null && ownerCurrent

/** Only the unique account-details page owns the shared avatar editor. */
internal fun accountAvatarRouteAllowsEditing(settingsPage: String?): Boolean =
    settingsPage == "account-details" || settingsPage == DIRECT_ACCOUNT_DETAILS
