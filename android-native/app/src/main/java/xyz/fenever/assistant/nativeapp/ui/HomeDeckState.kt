package xyz.fenever.assistant.nativeapp.ui

import kotlin.math.abs

/** Pure state math: input delta is negative for upward motion. */
internal fun homeDeckDragProgress(current: Float, deltaPx: Float, rangePx: Float): Float =
    if (rangePx <= 0f) current.coerceIn(0f, 1f)
    else (current - deltaPx / rangePx).coerceIn(0f, 1f)

/** First deck delta. After list scrolling established vertical intent, only the new
 * movement at its top counts, never distance already consumed by the list. */
internal fun homeDeckClaimDelta(expanded: Boolean, listAwayFromTop: Boolean,
                                verticalIntent: Boolean, totalY: Float, stepY: Float,
                                slop: Float): Float? {
    if (expanded && listAwayFromTop) return null
    val delta = if (verticalIntent) stepY else {
        if (abs(totalY) <= slop) return null
        totalY - if (totalY > 0f) slop else -slop
    }
    return delta.takeIf { if (expanded) it > 0f else it < 0f }
}

/** A deliberate flick can settle early; small movement always settles to the closest endpoint. */
internal fun homeDeckSettleExpanded(progress: Float, velocityY: Float, startProgress: Float,
                                    velocityThreshold: Float): Boolean =
    if (abs(progress - startProgress) >= 0.08f && abs(velocityY) >= velocityThreshold)
        velocityY < 0f
    else progress >= 0.5f

/** Curated new-chat starters: no recent titles, transcript, location, account or model reads. */
internal enum class HomeStarterKind { CREATIVE, LIFE, EXPLORE, LEARN }

internal val HOME_QUICK_PROMPT_GROUPS = listOf(
    listOf("构思一个出人意料的结尾", "设计一个室内小游戏", "想几个有趣的手工点子",
        "设计一张主题海报", "构思一个短篇故事角色", "想几个有趣的视频创意",
        "给一件普通物品想个新用途", "设计一个朋友聚会小游戏"),
    listOf("给旧物改造一些灵感", "设计一份一人食菜单", "布置一个舒适的阅读角",
        "想几个低成本收纳点子", "尝试一种简单的周末手作", "给阳台布置一些灵感",
        "想一个不花太多钱的礼物", "想几个简单的减压小习惯"),
    listOf("设计一条城市漫游路线", "想几个免费文化活动点子", "制定一次博物馆观察游戏",
        "想几个周末户外活动点子", "设计一次独处小旅行", "构思一场主题摄影散步",
        "给一份陌生城市探索清单", "想几个适合朋友的体验活动"),
    listOf("出一道有趣的逻辑题", "解释一个反直觉的科学现象", "设计一个英语口语游戏",
        "想一个五分钟观察实验", "给我一个记单词小游戏", "推荐一个有趣的学习主题",
        "构思一个零基础编程练习", "出一道训练想象力的题")
)

/** Exactly three from varied categories; stable for the epoch and local time snapshot. */
internal fun homeQuickPrompts(hour: Int, weekday: Int, dayOfYear: Int, epoch: Int): List<String> {
    val bucket = hour.coerceIn(0, 23) / 6
    val groupCount = HOME_QUICK_PROMPT_GROUPS.size
    val start = (((epoch.toLong() + bucket + weekday) % groupCount) + groupCount).rem(groupCount).toInt()
    return (0..2).map { step ->
        val category = (start + step) % groupCount
        val group = HOME_QUICK_PROMPT_GROUPS[category]
        val eligible = if (weekday == 1 || weekday == 7) group else group.filterNot { it.contains("周末") }
        // Decouple phrase rotation from the rotating category. Otherwise a phrase
        // can be permanently skipped when the same epoch excludes its category.
        val offset = dayOfYear.toLong() + weekday * 3L + bucket * 2L + epoch +
            epoch.toLong() / groupCount + category * 2L
        val index = ((offset % eligible.size) + eligible.size).rem(eligible.size).toInt()
        eligible[index]
    }
}

internal fun homeStarterKind(prompt: String): HomeStarterKind =
    HomeStarterKind.values().getOrElse(HOME_QUICK_PROMPT_GROUPS.indexOfFirst { prompt in it }) {
        HomeStarterKind.CREATIVE
    }

/** Layer-only interpolation. At 1f every expanded card ends at its measured slot. */
internal fun homeDeckLayerTranslation(collapsedY: Float, finalY: Float, progress: Float): Float =
    (collapsedY - finalY) * (1f - progress.coerceIn(0f, 1f))

internal fun homeDeckLayerScale(compactScale: Float, progress: Float): Float =
    compactScale + (1f - compactScale) * progress.coerceIn(0f, 1f)
