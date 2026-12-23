package xyz.fenever.assistant.nativeapp.ui

import kotlin.math.abs
import kotlin.random.Random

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
        "给一件普通物品想个新用途", "设计一个朋友聚会小游戏",
        "构思一部微电影的开场", "设计一套自己的表情包", "给一张照片写有趣的配文",
        "把普通房间想象成科幻场景", "给礼物设计创意包装", "构思一个悬疑故事的反转",
        "设计一张个人名片", "给虚构城市起几个名字", "想几个有趣的播客主题",
        "给一天的经历起个电影片名", "设计一个雨天寻宝游戏", "写一首关于小事的诗"),
    listOf("给旧物改造一些灵感", "设计一份一人食菜单", "布置一个舒适的阅读角",
        "想几个低成本收纳点子", "尝试一种简单的周末手作", "给阳台布置一些灵感",
        "想一个不花太多钱的礼物", "想几个简单的减压小习惯",
        "用家里的材料做个小花瓶", "想几个不费力的早餐搭配", "改善书桌的照明布置",
        "设计一个十分钟放松活动", "想几个在家也能玩的双人游戏", "给普通白衬衫想几种搭配",
        "找一些适合午休的轻松活动", "想个有心意的生日祝福", "设计一个不买东西的快乐挑战",
        "给冰箱里的剩菜想个新做法", "想几种给花盆装饰的方法", "给家里留一个无手机角落"),
    listOf("设计一条城市漫游路线", "想几个免费文化活动点子", "制定一次博物馆观察游戏",
        "想几个周末户外活动点子", "设计一次独处小旅行", "构思一场主题摄影散步",
        "给一份陌生城市探索清单", "想几个适合朋友的体验活动",
        "设计一场夜间街景摄影练习", "想想如何观察一棵树", "规划一次骑行主题漫游",
        "设计一个街道建筑寻宝任务", "想几个公园写生日记的主题", "制定一次旧书店探索任务",
        "设计一个观云记录小游戏", "想几种认识身边街区的方法", "策划一场雨天室内探索",
        "想个适合远足的观察挑战", "设计一张城市声音地图", "构思一次不花钱的假日体验"),
    listOf("出一道有趣的逻辑题", "解释一个反直觉的科学现象", "设计一个英语口语游戏",
        "想一个五分钟观察实验", "给我一个记单词小游戏", "推荐一个有趣的学习主题",
        "构思一个零基础编程练习", "出一道训练想象力的题",
        "用生活例子解释一个数学概念", "出一道需要换角度思考的题", "设计一个听力记忆练习",
        "解释一个有趣的语言现象", "用比喻讲讲计算机网络", "设计一个自己能做的小物理实验",
        "给我一个看图讲故事的练习", "介绍一种有趣的动物行为", "想一个练习逻辑推理的小游戏",
        "解释生活中常见的一种错觉", "给我设计一个观察细节的练习", "用一个小游戏理解概率")
)

/** Exactly three independent starter picks, each from a different category.
 * Inject the RNG for reproducible tests; production uses [Random.Default].
 * A used category rotates through its eligible catalog before reusing a prompt.
 * Even when exhausted, the immediately previous visible set is always excluded. */
internal fun homeQuickPrompts(weekday: Int, previous: Set<String>, seen: Set<String>,
                              random: Random = Random.Default): List<String> =
    HOME_QUICK_PROMPT_GROUPS.shuffled(random).take(3).map { group ->
        val eligible = if (weekday == 1 || weekday == 7) group else group.filterNot { it.contains("周末") }
        val available = eligible.filterNot { it in previous }
        val unused = available.filterNot { it in seen }
        (unused.ifEmpty { available }).random(random)
    }

/** In-memory lease for the current owner/server only. Holding it above the mounted
 * home viewport makes the random sample survive typing, drawer activity and remount.
 * No private records are read, persisted, or retained on account/server change. */
internal class HomeStarterRotation(private val random: Random = Random.Default) {
    private var lastScope: HomeDeckScope? = null
    private var snapshot = emptyList<String>()
    private val seen = mutableSetOf<String>()

    fun forScope(scope: HomeDeckScope, weekday: Int): List<String> {
        if (scope == lastScope) return snapshot
        // Defense in depth: the host recreates this holder when identity/server changes.
        if (scope.owner != lastScope?.owner || scope.server != lastScope?.server) {
            snapshot = emptyList()
            seen.clear()
        }
        val next = homeQuickPrompts(weekday, snapshot.toSet(), seen, random)
        next.forEach { prompt ->
            if (prompt in seen) {
                // This category has exhausted its eligible bag. Reset only that group.
                seen.removeAll(HOME_QUICK_PROMPT_GROUPS.first { prompt in it }.toSet())
            }
            seen.add(prompt)
        }
        lastScope = scope
        snapshot = next
        return snapshot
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
