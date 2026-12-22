package xyz.fenever.assistant.nativeapp.ui

import org.junit.Assert.*
import org.junit.Test

class FollowUpSuggestionPolicyTest {
    @Test fun intentUsesBothBoundedTurnMessagesWithoutCopyingThem() {
        assertEquals(FollowUpIntent.CODE, followUpIntent("帮我调试代码", "检查函数边界"))
        assertEquals(FollowUpIntent.COMPARE, followUpIntent("这个怎么选？", "优缺点的比较"))
        val text = "写邮件给私人号码 13812345678 和 secret@example.com"
        val choices = localTurnFollowUps(text, "这是一份邮件草稿", 2)
        assertEquals(3, choices.distinct().size)
        assertTrue(choices.none { it.contains("13812345678") || it.contains("secret") })
        assertNotEquals(choices, localTurnFollowUps(text, "这是一份邮件草稿", 3))
        assertNotEquals(choices, localTurnFollowUps("帮我看代码", "函数报错", 2))
    }

    @Test fun doNotSuggestForCancelledOrTransientOrIncompleteTurns() {
        assertTrue(completedAssistantForFollowUp("assistant", "正常回答", false))
        assertFalse(completedAssistantForFollowUp("assistant", "部分回答\n（已停止生成）", false))
        assertFalse(completedAssistantForFollowUp("assistant", "错误", true))
        assertFalse(completedAssistantForFollowUp("assistant", "", false))
        assertFalse(completedAssistantForFollowUp("user", "问题", false))
    }

    @Test fun untrustedServerTextIsBoundedAndFiltered() {
        assertEquals(listOf("下一步怎么做？", "再举个例子", "总结一下"), safeFollowUpPhrases(
            listOf("下一步怎么做？", "密钥是什么", "发给 13812345678", "发给 a@b.cn",
                "下一步怎么做？", "再举个例子", "总结一下", "更多选择")))
        assertTrue(safeFollowUpPhrases(listOf("https://example.com", "token abc", "x\ny")).isEmpty())
    }
}
