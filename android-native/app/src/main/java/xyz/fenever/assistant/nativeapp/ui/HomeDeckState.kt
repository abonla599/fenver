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

/** Travel beyond system touch slop is normalized by the 100dp deck range.
 * This keeps slow and fast short swipes independent of where an interrupted animation began. */
internal class HomeDeckDragIntent {
    var wasExpanded = false
        private set
    var travel = 0f
        private set
    var peak = 0f
        private set

    fun start(expanded: Boolean) {
        wasExpanded = expanded
        travel = 0f
        peak = 0f
    }

    fun record(deltaPx: Float, rangePx: Float) {
        if (rangePx <= 0f) return
        val directed = if (wasExpanded) deltaPx else -deltaPx
        travel = (travel + directed / rangePx).coerceIn(-1f, 1f)
        peak = maxOf(peak, travel)
    }
}

/** A deliberate short swipe commits; tiny/withdrawn movement restores the original target.
 * A quick flick needs less travel, but not just a noisy velocity sample. */
internal fun homeDeckSettleExpanded(intent: HomeDeckDragIntent, velocityY: Float,
                                    velocityThreshold: Float): Boolean {
    val travel = intent.travel
    val directedVelocity = if (intent.wasExpanded) velocityY else -velocityY
    val withdrew = intent.peak - travel >= 0.20f && travel < 0.50f
    val accepted = !withdrew && (travel >= 0.20f ||
        (travel >= 0.06f && directedVelocity >= velocityThreshold))
    return if (accepted) !intent.wasExpanded else intent.wasExpanded
}

/** A short purposeful swipe still commits at 20dp, but visual travel spans a
 * larger distance than intent. A 100dp gesture must not teleport the entire deck. */
internal fun homeDeckVisualRange(intentRangePx: Float): Float = intentRangePx * 2.2f

/** Finish from the actual release position, without bouncing or skipping the
 * card separation phase on a short swipe. Longer remaining travel gets more time. */
internal fun homeDeckSettleDurationMs(start: Float, target: Float): Int =
    (150f + 240f * abs(target - start).coerceIn(0f, 1f)).toInt()

/** Reveal interior content only as cards have room to separate. The actual
 * opaque card surfaces stay visible from start to finish. Rear cards reveal
 * their text later, avoiding overlaid ghost text in the compact stack. */
internal fun homeDeckDetailAlpha(index: Int, progress: Float): Float {
    val start = 0.16f + index.coerceIn(0, 2) * 0.09f
    val end = 0.72f + index.coerceIn(0, 2) * 0.09f
    return ((progress.coerceIn(0f, 1f) - start) / (end - start)).coerceIn(0f, 1f)
}

internal fun homeDeckCompactContentAlpha(progress: Float): Float =
    (1f - progress.coerceIn(0f, 1f) / 0.40f).coerceIn(0f, 1f)

/** Non-secret identity of one mounted empty chat. Never shared across a scope change. */
internal data class HomeDeckScope(val owner: String, val server: String, val session: String, val epoch: Int)

/** Local motion controller. Progress is supplied separately by the host's draw-layer state;
 * only gesture boundaries publish expanded/dragging to the host composition. */
internal class HomeDeckMotion {
    private val intent = HomeDeckDragIntent()
    var expanded = false
        private set
    var dragging = false
        private set

    fun begin(allowed: Boolean): Boolean {
        if (!allowed || dragging) return false
        intent.start(expanded)
        dragging = true
        return true
    }

    fun move(progress: Float, delta: Float, range: Float, allowed: Boolean): Float {
        if (!dragging || !allowed) return progress
        intent.record(delta, range)
        return homeDeckDragProgress(progress, delta, homeDeckVisualRange(range))
    }

    fun finish(velocity: Float, threshold: Float, allowed: Boolean) {
        if (dragging && allowed) expanded = homeDeckSettleExpanded(intent, velocity, threshold)
        dragging = false
    }

    fun cancel() {
        dragging = false
    }

    fun setTarget(target: Boolean) {
        expanded = target
        dragging = false
    }
}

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

/** Reveal a real surface at native glyph scale. No geometry is read in measure. */
internal fun homeDeckVisibleHeight(compactHeight: Float, expandedHeight: Float, progress: Float): Float {
    val end = expandedHeight.coerceAtLeast(0f)
    val start = compactHeight.coerceIn(0f, end)
    return start + (end - start) * progress.coerceIn(0f, 1f)
}
