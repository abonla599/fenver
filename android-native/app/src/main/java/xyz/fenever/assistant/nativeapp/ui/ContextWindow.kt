package xyz.fenever.assistant.nativeapp.ui

import xyz.fenever.assistant.nativeapp.Api
import xyz.fenever.assistant.nativeapp.ChatMessageDto
import xyz.fenever.assistant.nativeapp.ModelInfo
import xyz.fenever.assistant.nativeapp.Usage

/* ---------------- v0.39.x 驾驶舱 Task 6：环与账本的读数快照 ----------------
 * 单位在字段名里写死：*Tokens 一律是 estimateTokens 的 token 原值，*K 一律是
 * 千 token（显示口径）；两者之间只许在显式 ×1000 / 除 1000.0 处换算——Task 4 网页侧
 * 那个 "叫 K 存的是 token" 的命名坑不复制（Api.calibrateUsedK 的名字是沿用网页
 * 公式的例外，语义与注释都以 token 为准）。 */
internal data class ContextRingInfo(
    val available: Boolean,
    val modelName: String,
    val providerId: String,
    val personaTokens: Int,
    val historyTokens: Int,
    val inputTokens: Int,
    val knownTokens: Int,
    val usedTokens: Int,
    val usedK: Int,
    val residualTokens: Int,
    val budgetK: Int,
    val capK: Int,
    val pct: Int,
    val hasUsage: Boolean,
    val lastPromptTokens: Int,
    val lastClientTokens: Int,
    val dropped: Int,
)

/** clientCtx 的打包：发送截断与环读数吃同一份（同一条 .drop(drop)）。 */
internal data class ClientCtx(val personaTokens: Int, val historyTokens: Int,
                             val msgs: List<ChatMessageDto>, val persona: String)

/**
 * The display estimate and actual outbound request share one history-selection
 * rule. Drop applies to the raw history before empty/transient filtering, as
 * before. No input mutation, session lookup, preferences, or transport occurs
 * here; callers must supply the mounted conversation and provider.
 */
internal fun contextHistory(messages: List<UiMsg>, drop: Int): List<ChatMessageDto> {
    return messages.drop(drop).filter { it.content.isNotEmpty() && !it.transient }
        .map { ChatMessageDto(it.role, it.content) }
}

internal fun clientContext(messages: List<UiMsg>, drop: Int, persona: String): ClientCtx {
    val msgs = contextHistory(messages, drop)
    val personaTokens = if (persona.isNotEmpty()) Api.estimateTokens(persona) + 4 else 0
    val historyTokens = msgs.sumOf { Api.estimateTokens(it.content) + 4 }
    return ClientCtx(personaTokens, historyTokens, msgs, persona)
}

internal fun outboundContext(messages: List<UiMsg>, drop: Int, persona: String,
                            budgetK: Int, capK: Int): List<ChatMessageDto> {
    return Api.outbound(contextHistory(messages, drop), persona, budgetK, capK)
}

/** The caller selects a session/model-specific usage anchor. K is display/budget
 * only; all estimated and measured costs remain in raw tokens. */
internal fun projectContextRing(ctx: ClientCtx, inputTokens: Int, cm: ModelInfo?,
                                pid: String, requestedBudgetK: Int, capK: Int,
                                last: Usage?, lastClient: Int, dropped: Int): ContextRingInfo {
    val known = ctx.personaTokens + ctx.historyTokens
    val used = Api.calibrateUsedK(known, last?.prompt_tokens ?: 0, lastClient)
    val budgetK = if (cm != null) minOf(requestedBudgetK, capK) else 0
    val budgetTokens = maxOf(1, budgetK * 1000)
    val pct = if (cm == null) 0 else minOf(100, used * 100 / budgetTokens)
    return ContextRingInfo(
        available = cm != null,
        modelName = cm?.name ?: "",
        providerId = pid,
        personaTokens = ctx.personaTokens,
        historyTokens = ctx.historyTokens,
        inputTokens = inputTokens,
        knownTokens = known,
        usedTokens = used,
        usedK = Math.round(used / 1000.0).toInt(),
        residualTokens = Api.contextSegments(used, ctx.personaTokens,
            ctx.historyTokens, inputTokens),
        budgetK = budgetK,
        capK = capK,
        pct = pct,
        hasUsage = last != null,
        lastPromptTokens = last?.prompt_tokens ?: 0,
        lastClientTokens = lastClient,
        dropped = dropped,
    )
}

/** Plan only; the existing per-session drop map owns applying/resetting the plan.
 * Preserve the previous count-based semantics (no deletion of user history). */
internal fun planContextTidy(ctx: ClientCtx, budgetK: Int): Int {
    val kept = Api.dropOldestToBudget(ctx.msgs, budgetK * 1000)
    return maxOf(0, ctx.msgs.size - kept.size)
}
