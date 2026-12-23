package xyz.fenever.assistant.nativeapp.ui

internal enum class HomeRecommendationMode { BODY, ACTION }

/** In-memory lease over a selected topic or prefilled draft, scoped to one
 * empty conversation. A user edit (even a revert) can never become disposable.
 * A fresh focus token distinguishes two separate taps on the same card.
 */
internal data class HomeRecommendationFocus(
    val scope: HomeDeckScope,
    val recommendation: HomeRecommendation,
    val mode: HomeRecommendationMode = HomeRecommendationMode.ACTION,
    val edited: Boolean = false,
    val token: Any = Any(),
) {
    fun recordEdit(before: String, after: String): HomeRecommendationFocus =
        if (edited || before == after) this else copy(edited = true)

    fun sameLease(other: HomeRecommendationFocus?): Boolean =
        other != null && scope == other.scope && token === other.token

    fun canClearDraft(current: HomeDeckScope, text: String): Boolean =
        mode == HomeRecommendationMode.ACTION && scope == current && !edited && text == recommendation.prompt

    /** A body tap publishes nothing. Only explicit text send may materialize
     * the visible local title as ordinary user text (never the CTA prompt).
     */
    fun contextualBodyText(current: HomeDeckScope, text: String): String? {
        val clean = text.trim()
        if (mode != HomeRecommendationMode.BODY || scope != current || clean.isEmpty()) return null
        val prefix = "围绕「${recommendation.title}」："
        return if (clean.startsWith(prefix)) clean else prefix + clean
    }
}
