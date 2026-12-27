package xyz.fenever.assistant.nativeapp.ui

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.put
import xyz.fenever.assistant.core.TaskCard
import xyz.fenever.assistant.nativeapp.ChatEvent

/* ---------------- 过程留痕（v0.29.0） ----------------
 * 步的形状与服务端 core/stream_events.py 的 step_* 同构（kind 分 thinking/tool/
 * search/omitted），网页 accumulateTrace 的 UI 原生化：流上四类过程帧并进一份列表，
 * 历史回放（StoredMessage.trace / done.trace）翻译成同一模型，面板只渲染一份。
 * 安全纪律与网页逐条对齐：所有字段一律纯文本渲染，绝不从不安全文本里造可点区间；
 * 链接只在客户端复查 http(s) 前缀之后才挂点击（服务端那道过滤不算信任前提）。 */
data class TraceHit(val title: String, val url: String, val snippet: String)

data class TraceItem(
    val kind: String,                 // thinking / tool / search / omitted（认不出的原样留 kind）
    val text: String = "",            // thinking 正文；认不出的步的回退文案
    val id: String = "",              // tool_call ↔ tool_result 的配对键
    val name: String = "",
    val label: String = "",
    val pending: Boolean = false,     // tool_call 已发、tool_result 还没等到
    val ok: Boolean = false,
    val summary: String = "",
    val elapsedMs: Int = 0,
    val truncated: Boolean = false,
    val query: String = "",
    val results: List<TraceHit> = emptyList(),
    val source: String = "",          // 降级链实际出结果的源名（v0.32 W3 上屏；老步没有）
    val omitted: Int = 0,
)

/* 落盘步 → UI 步：全量读法（缺键给空值），认不出的 kind 不猜形状、只把能给的字留下。 */
private fun jtStr(o: JsonObject, k: String): String =
    (o[k] as? JsonPrimitive)?.contentOrNull.orEmpty()
private fun jtBool(o: JsonObject, k: String): Boolean =
    (o[k] as? JsonPrimitive)?.contentOrNull?.toBooleanStrictOrNull() ?: false
private fun jtInt(o: JsonObject, k: String): Int =
    (o[k] as? JsonPrimitive)?.contentOrNull?.toIntOrNull() ?: 0

internal fun traceFromStored(steps: List<JsonObject>?): List<TraceItem> =
    (steps ?: emptyList()).mapNotNull { o ->
        val kind = jtStr(o, "kind")
        if (kind.isEmpty()) return@mapNotNull null
        when (kind) {
            "thinking" -> TraceItem(kind, text = jtStr(o, "text"))
            "omitted" -> TraceItem(kind, omitted = jtInt(o, "count"))
            "tool" -> TraceItem(kind, id = jtStr(o, "id"), name = jtStr(o, "name"),
                label = jtStr(o, "label"), pending = jtBool(o, "pending"),
                ok = jtBool(o, "ok"), summary = jtStr(o, "summary"),
                elapsedMs = jtInt(o, "elapsed_ms"), truncated = jtBool(o, "truncated"))
            "search" -> TraceItem(kind, id = jtStr(o, "id"), query = jtStr(o, "query"),
                source = jtStr(o, "source"),
                results = (o["results"] as? JsonArray)?.mapNotNull { r ->
                    val rj = r as? JsonObject ?: return@mapNotNull null
                    TraceHit(jtStr(rj, "title"), jtStr(rj, "url"), jtStr(rj, "snippet"))
                } ?: emptyList())
            else -> TraceItem(kind, text = jtStr(o, "text")
                .ifEmpty { jtStr(o, "summary") }.ifEmpty { jtStr(o, "label") })
        }
    }

/* UI 步 → 落盘步：PUT 全量替换会把不带 trace 的消息在服务端抹平，这里必须把
 * 四型步原样写回（未知 kind 退化成 kind+text 回环，不再丢整步）。 */
internal fun traceToJson(steps: List<TraceItem>): List<JsonObject> = steps.map { t ->
    buildJsonObject {
        put("kind", t.kind)
        when (t.kind) {
            "thinking" -> put("text", t.text)
            "omitted" -> put("count", t.omitted)
            "tool" -> {
                put("id", t.id); put("name", t.name); put("label", t.label)
                put("ok", t.ok); put("summary", t.summary)
                put("elapsed_ms", t.elapsedMs); put("truncated", t.truncated)
            }
            "search" -> {
                put("id", t.id); put("query", t.query)
                // 与服务端 step_search 同一先例：没有 source 就不出现这个键
                if (t.source.isNotEmpty()) put("source", t.source)
                put("results", JsonArray(t.results.map { r ->
                    buildJsonObject {
                        put("title", r.title); put("url", r.url); put("snippet", r.snippet)
                    }
                }))
            }
            else -> put("text", t.text)
        }
    }
}

/** 流已经不会再有 tool_result 了：把还挂着"进行中"的步收落成一句话，别让它永远悬着。 */
private fun closePendingTrace(steps: List<TraceItem>): List<TraceItem> = steps.map {
    if (it.kind == "tool" && it.pending)
        it.copy(pending = false, ok = false,
            summary = it.summary.ifEmpty { "没等到这一步的结果" })
    else it
}

/**
 * Per-run domain reducer. Only the active, navigation-scoped stream collector feeds
 * frames. It owns no Compose state, credential, request, or account/session authority.
 * The caller alone decides whether a live snapshot may be rendered.
 */
internal class StreamTraceBuffer {
    private val live = ArrayList<TraceItem>()
    private var authoritative = emptyList<JsonObject>()

    // Thinking fragments can arrive in a burst (for example after reconnect).
    // Append to a private buffer; only copy the visible accumulated text at a
    // publication or a structural/terminal boundary, not for every fragment.
    private val pendingThinking = StringBuilder()
    var hasUnpublishedChanges: Boolean = false
        private set

    private fun materializeThinking() {
        if (pendingThinking.isEmpty()) return
        val last = live.lastIndex
        live[last] = live[last].copy(text = live[last].text + pendingThinking.toString())
        pendingThinking.setLength(0)
    }

    /** First fragment of a new thinking step is immediately visible. Further
     * fragments wait for the existing guarded publication ticker. Structural
     * frames still use accept() and publish immediately, including pending text. */
    fun acceptThinkingForPublication(event: ChatEvent.Thinking): Boolean {
        val newStep = live.lastOrNull()?.kind != "thinking"
        return accept(event) && newStep
    }

    // This prefix is a hint to read task state, never proof that a task is waiting.
    var sawSuspend: Boolean = false
        private set

    /** True iff visible live trace changed; content/terminal/approval remain separate. */
    fun accept(event: ChatEvent): Boolean = when (event) {
        is ChatEvent.Thinking -> {
            if (event.text.isEmpty()) false
            else {
                if (live.lastOrNull()?.kind != "thinking")
                    live.add(TraceItem("thinking"))
                pendingThinking.append(event.text)
                true
            }
        }
        is ChatEvent.ToolCall -> {
            materializeThinking()
            live.add(TraceItem("tool", id = event.id, name = event.name,
                label = event.label.ifEmpty { event.name }, pending = true))
            true
        }
        is ChatEvent.ToolResult -> {
            materializeThinking()
            if (event.summary.startsWith(TaskCard.SUSPEND_PREFIX)) sawSuspend = true
            // An explicit id cannot accidentally complete another outstanding call.
            // A legacy id-less event pairs with the most recent pending tool.
            val at = live.indexOfLast {
                it.kind == "tool" && it.pending && (event.id.isEmpty() || it.id == event.id)
            }
            if (at < 0) {
                live.add(TraceItem("tool", id = event.id, name = event.name,
                    label = event.name.ifEmpty { "工具调用" }, ok = event.ok,
                    summary = event.summary, elapsedMs = event.elapsedMs, truncated = event.truncated))
            } else {
                live[at] = live[at].copy(pending = false,
                    name = event.name.ifEmpty { live[at].name }, ok = event.ok,
                    summary = event.summary, elapsedMs = event.elapsedMs, truncated = event.truncated)
            }
            true
        }
        is ChatEvent.Search -> {
            materializeThinking()
            live.add(TraceItem("search", id = event.id, query = event.query,
                source = event.source, results = event.results.map {
                    TraceHit(it.title, it.url, it.snippet)
                }))
            true
        }
        is ChatEvent.Done -> {
            // Keep the server's bounded canonical trace; old servers omit it.
            if (event.trace.isNotEmpty()) authoritative = event.trace.toList()
            false
        }
        else -> false
    }.also { if (it) hasUnpublishedChanges = true }

    /** Snapshot must not mutate when a following frame replaces a live item. */
    fun liveSnapshot(): List<TraceItem> {
        materializeThinking()
        hasUnpublishedChanges = false
        return live.toList()
    }

    /** On settlement, prefer authoritative server step order and close pending steps.
     * The legacy fallback includes every fragment, even if no tick rendered it. */
    fun settledTrace(): List<TraceItem> {
        if (authoritative.isNotEmpty()) return closePendingTrace(traceFromStored(authoritative))
        materializeThinking()
        return closePendingTrace(live)
    }
}
