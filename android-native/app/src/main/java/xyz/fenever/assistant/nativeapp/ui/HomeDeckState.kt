package xyz.fenever.assistant.nativeapp.ui

import kotlin.math.abs

/** Pure state math: input delta is negative for upward motion. */
internal fun homeDeckDragProgress(current: Float, deltaPx: Float, rangePx: Float): Float =
    if (rangePx <= 0f) current.coerceIn(0f, 1f)
    else (current - deltaPx / rangePx).coerceIn(0f, 1f)

/** A deliberate flick can settle early; small movement always settles to the closest endpoint. */
internal fun homeDeckSettleExpanded(progress: Float, velocityY: Float, startProgress: Float,
                                    velocityThreshold: Float): Boolean =
    if (abs(progress - startProgress) >= 0.08f && abs(velocityY) >= velocityThreshold)
        velocityY < 0f
    else progress >= 0.5f

internal val HOME_QUICK_PROMPT_GROUPS = listOf(
    listOf("帮我规划一顿简单又省事的早餐", "午饭怎么吃得清爽又营养？",
        "今天晚饭吃什么？帮我想个菜单", "帮我列一份一周采购清单",
        "帮我安排一次简单的房间整理", "给我一个轻松的作息调整方案",
        "帮我规划周末的家务和休息时间", "怎样把日常开销记录得更简单？"),
    listOf("给我一个专注学习的小技巧", "用简单例子解释我接下来发的知识点",
        "帮我想个笔记标题", "给我一个记单词的小方法",
        "帮我出一道小练习题", "解释一下我接下来发的公式",
        "学习累了，怎么短暂休息一下？", "给我一个适合周末练习的英语小话题"),
    listOf("帮我写条请假消息，自然一点", "这段话帮我改得更客气一点",
        "帮我写一句简短的感谢", "帮我准备一条礼貌的提醒消息",
        "怎样婉拒一个不方便接受的邀请？", "帮我把一件事解释得更清楚",
        "帮我想一句关心朋友的话", "给我一个给同事反馈的委婉表达"),
    listOf("给我几个下班后放松的小点子", "推荐几个不费钱的休闲方式",
        "周末在家无聊，推荐点事做", "帮我规划一次附近散步",
        "推荐一些适合独处的活动", "帮我想几个可以一起玩的小游戏",
        "给我一个轻松的周末安排", "帮我列一份周末电影观影主题清单")
)

/** Uses local calendar only. Stable for an epoch; advancing by one rotates each category. */
internal fun homeQuickPrompts(hour: Int, weekday: Int, dayOfYear: Int, epoch: Int): List<String> {
    val bucket = hour.coerceIn(0, 23) / 6
    return HOME_QUICK_PROMPT_GROUPS.mapIndexed { i, group ->
        // The category remains varied, but do not suggest breakfast in the evening
        // or dinner early in the morning. The other five life prompts are time-neutral.
        val meal = when (hour) {
            in 5..10 -> 0
            in 11..15 -> 1
            in 16..21 -> 2
            else -> -1
        }
        val timeEligible = if (i == 0) group.filterIndexed { index, _ -> index >= 3 || index == meal } else group
        // Calendar uses Sunday=1 and Saturday=7. Weekday home never suggests
        // activities explicitly framed as "周末"; generic planning remains available.
        val eligible = if (weekday == 1 || weekday == 7) timeEligible
            else timeEligible.filterNot { it.contains("周末") }
        val offset = dayOfYear.toLong() + weekday * 3L + bucket * 2L + epoch + i * 2L
        val index = ((offset % eligible.size) + eligible.size).rem(eligible.size).toInt()
        eligible[index]
    }
}

/** Layer-only interpolation. At 1f every expanded card ends at its measured slot. */
internal fun homeDeckLayerTranslation(collapsedY: Float, finalY: Float, progress: Float): Float =
    (collapsedY - finalY) * (1f - progress.coerceIn(0f, 1f))

internal fun homeDeckLayerScale(compactScale: Float, progress: Float): Float =
    compactScale + (1f - compactScale) * progress.coerceIn(0f, 1f)
