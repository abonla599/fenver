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

    @Test fun onlyAnIdenticalGroupOnAnotherShownTurnRotates() {
        val rotation = LocalTurnRotation()
        fun preview(id: Long) = rotation.localTurnFollowUps("代码", "函数", id)
        val first = preview(2)
        assertEquals(first, preview(7))
        rotation.recordShown(2, first)
        val second = preview(7)
        assertEquals(localTurnFollowUps("代码", "函数", 3), second)
        assertNotEquals(first, second)
        rotation.recordShown(7, second)
        assertEquals(second, preview(7))
        assertEquals(first, preview(12))
        assertEquals(localTurnFollowUps("代码", "函数", 4), preview(13))
        assertEquals(second, LocalTurnRotation().localTurnFollowUps("代码", "函数", 13))
    }

    @Test fun mealPlanningSuggestionsAreSpecificAndRotateWithoutEchoingText() {
        val question = "今天晚饭吃什么？帮我想个菜单"
        val answer = "搭配两道家常菜和一份汤，先准备食材，再做饭。"
        assertEquals(FollowUpIntent.FOOD, followUpIntent(question, answer))
        val rotated = (-3L..3L).flatMap { localTurnFollowUps(question, answer, it) }.toSet()
        assertEquals(5, rotated.size)
        assertTrue(rotated.any { it.contains("购物清单") })
        assertTrue(rotated.any { it.contains("烹饪顺序") })
        assertFalse(rotated.any { it == "能具体一点吗？" || it == "这样做要准备什么？" })
        assertEquals(FollowUpIntent.CODE, followUpIntent("帮我 debug 代码菜单", "检查函数接口"))
        assertEquals(FollowUpIntent.LIFE, followUpIntent("周末如何休息", "保证睡眠"))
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
