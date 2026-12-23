package xyz.fenever.assistant.nativeapp.ui

import org.junit.Assert.*
import org.junit.Test

class HomeRecommendationFocusTest {
    private val scope = HomeDeckScope("owner", "server", "session", 3)
    private val item = HomeRecommendation("test-id", "示例标题", "示例场景", "开始整理",
        "请帮我整理完整内容。", HomeRecommendationKind.PLAN)

    @Test fun onlyAnUntouchedPrefillMayBeCleared() {
        val focus = HomeRecommendationFocus(scope, item)
        assertTrue(focus.canClearDraft(scope, item.prompt))
        assertSame(focus, focus.recordEdit(item.prompt, item.prompt)) // cursor/selection only
        assertFalse(focus.canClearDraft(scope, "用户另写的内容"))
        val edited = focus.recordEdit(item.prompt, "用户另写的内容")
        assertTrue(edited.edited)
        assertFalse(edited.canClearDraft(scope, "用户另写的内容"))
        val reverted = edited.recordEdit("用户另写的内容", item.prompt)
        assertFalse(reverted.canClearDraft(scope, item.prompt))
        assertFalse(edited.recordEdit("用户另写的内容", "").canClearDraft(scope, ""))
    }

    @Test fun leaseDoesNotClearAcrossSessionAccountOrServerBoundary() {
        val focus = HomeRecommendationFocus(scope, item)
        for (current in listOf(scope.copy(owner = "else"), scope.copy(server = "else"),
            scope.copy(session = "else"), scope.copy(epoch = 4))) {
            assertFalse(focus.canClearDraft(current, item.prompt))
        }
    }
}
