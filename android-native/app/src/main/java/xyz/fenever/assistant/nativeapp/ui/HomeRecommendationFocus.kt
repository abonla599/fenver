package xyz.fenever.assistant.nativeapp.ui

/** In-memory lease over a prefilled draft, scoped to one empty conversation.
 * It cannot turn a user edit (including a revert to the original prompt) into disposable text.
 */
internal data class HomeRecommendationFocus(
    val scope: HomeDeckScope,
    val recommendation: HomeRecommendation,
    val edited: Boolean = false,
) {
    fun recordEdit(before: String, after: String): HomeRecommendationFocus =
        if (edited || before == after) this else copy(edited = true)

    fun canClearDraft(current: HomeDeckScope, text: String): Boolean =
        scope == current && !edited && text == recommendation.prompt
}
