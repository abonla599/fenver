package xyz.fenever.assistant.nativeapp.ui

import java.util.Locale

/** Offline category/intent inference only. No raw text is ever copied to a suggested prompt. */
internal enum class FollowUpIntent { EXPLAIN, PLAN, COMPARE, WRITE, CODE, STUDY, FOOD, LIFE, GENERAL }

private val intentTerms = linkedMapOf(
    FollowUpIntent.CODE to listOf("代码", "编程", "函数", "报错", "接口", "kotlin", "python", "debug", "code"),
    FollowUpIntent.COMPARE to listOf("区别", "比较", "对比", "怎么选", "哪个", "优缺点", "comparison", "versus"),
    FollowUpIntent.WRITE to listOf("文案", "措辞", "邮件", "请假", "消息", "润色", "写作", "draft", "email"),
    FollowUpIntent.PLAN to listOf("计划", "阶段", "项目", "任务", "进度", "步骤", "时间表", "plan", "project"),
    FollowUpIntent.STUDY to listOf("学习", "复习", "考试", "知识点", "公式", "练习", "study", "lesson"),
    // Meal planning has useful next steps distinct from generic daily-life
    // advice. Avoid "menu" alone (software menus are not meals).
    FollowUpIntent.FOOD to listOf("晚饭", "晚餐", "吃什么", "早餐", "午饭", "午餐", "菜谱",
        "菜单", "食材", "做饭", "烹饪", "recipe", "meal", "dinner"),
    FollowUpIntent.LIFE to listOf("休息", "周末", "睡眠", "生活"),
    FollowUpIntent.EXPLAIN to listOf("为什么", "什么意思", "原理", "解释", "如何", "是什么", "explain", "why"),
)

private fun scoreIntent(text: String, weight: Int, scores: MutableMap<FollowUpIntent, Int>) {
    // Bounded, transient classification; never persist a transcript or derive a personal profile.
    val safe = text.take(800).lowercase(Locale.ROOT)
    intentTerms.forEach { (intent, terms) ->
        scores[intent] = (scores[intent] ?: 0) + terms.count { safe.contains(it) } * weight
    }
}

internal fun followUpIntent(user: String, assistant: String): FollowUpIntent {
    val scores = linkedMapOf<FollowUpIntent, Int>()
    scoreIntent(user, 3, scores)
    scoreIntent(assistant, 1, scores)
    return scores.maxByOrNull { it.value }?.takeIf { it.value > 0 }?.key ?: FollowUpIntent.GENERAL
}

private val continuationTemplates = mapOf(
    FollowUpIntent.CODE to listOf("有哪些边界情况？", "怎么验证这个方案？", "解释一下关键逻辑", "能补个测试示例吗？", "还有更简洁的写法吗？"),
    FollowUpIntent.COMPARE to listOf("关键差异是什么？", "结合我的情况怎么选？", "列一下优缺点", "还有哪些因素要考虑？", "给个具体建议"),
    FollowUpIntent.WRITE to listOf("再给一个版本", "换个更自然的表达", "再简洁一些", "更正式一点怎么写？", "有哪些措辞需要注意？"),
    FollowUpIntent.PLAN to listOf("先做哪一步？", "按优先级排一下", "有哪些可能的阻塞？", "每一步需要多久？", "给一个检查清单"),
    FollowUpIntent.STUDY to listOf("举个例子", "出一道练习题", "怎么记住这个知识点？", "总结三个重点", "哪里最容易出错？"),
    FollowUpIntent.FOOD to listOf("列一份食材购物清单", "哪些菜可以提前准备？", "换成省时的快手做法",
        "怎么安排烹饪顺序？", "换个更省预算的搭配"),
    FollowUpIntent.LIFE to listOf("有没有更省事的办法？", "再推荐两个选择", "这样做要准备什么？", "能具体一点吗？", "换一个简单的方案"),
    FollowUpIntent.EXPLAIN to listOf("用简单的话解释一下", "举个具体例子", "总结一下重点", "还有什么例外？", "能画个思路框架吗？"),
    FollowUpIntent.GENERAL to listOf("继续展开说说", "举个具体例子", "给一个下一步建议", "总结一下重点", "还有什么要注意的？")
)

/** A small rotation of relevant continuations, not a claim of model prediction. */
internal fun localTurnFollowUps(
    user: String, assistant: String, turnSeed: Long, previous: List<String> = emptyList(),
): List<String> {
    val choices = continuationTemplates.getValue(followUpIntent(user, assistant))
    val start = ((turnSeed % choices.size) + choices.size).rem(choices.size).toInt()
    fun pick(offset: Int) = (0..2).map { choices[(start + offset + it) % choices.size] }
    val prompts = pick(0)
    return if (prompts == previous) pick(1) else prompts
}

/** One mounted session. Only a committed offline row advances the rotation. */
internal class LocalTurnRotation {
    private var lastId: Long? = null
    private var lastPrompts = emptyList<String>()

    fun localTurnFollowUps(user: String, assistant: String, turnId: Long): List<String> =
        if (turnId == lastId) lastPrompts
        else localTurnFollowUps(user, assistant, turnId, lastPrompts)

    fun recordShown(turnId: Long, prompts: List<String>) {
        lastId = turnId
        lastPrompts = prompts
    }
}

/** Defence-in-depth for server-proposed phrases; do not echo credentials or addresses. */
internal fun safeFollowUpPhrases(values: List<String>): List<String> = values.asSequence()
    .map { it.trim() }
    .filter { it.length in 3..56 && it.none { ch -> ch.isISOControl() } &&
        !Regex("(?i)(https?://|www\\.|@|\\b(?:api[_ -]?key|password|bearer|token)\\b|密码|密钥|验证码|\\d{7,})").containsMatchIn(it) }
    .distinct().take(3).toList()

internal fun completedAssistantForFollowUp(role: String, content: String, transient: Boolean): Boolean =
    role == "assistant" && !transient && content.isNotBlank() &&
        !content.trimEnd().endsWith("（已停止生成）")
