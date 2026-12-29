package xyz.fenever.assistant.nativeapp

import java.text.SimpleDateFormat
import java.util.Calendar
import java.util.TimeZone
import java.util.Locale
import java.util.UUID
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

/** Only the authenticated, dedicated automation endpoint may produce this type.
 * Ordinary assistant output is never parsed for a proposal or executable action. */
internal enum class ScheduledKind(val wire: String, val label: String) {
    Reminder("reminder", "提醒"),
    SearchMonitor("search_monitor", "搜索监控"),
}
internal enum class ScheduledRecurrence(val wire: String, val label: String) {
    Once("once", "从不重复"), Periodic("periodic", "固定时间间隔"), Daily("daily", "每天"),
    Weekdays("weekdays", "周一至周五"), Weekly("weekly", "每周"), Monthly("monthly", "按月"),
}
internal enum class ProposalState(val wire: String) {
    Pending("pending"), Confirmed("confirmed"), Rejected("rejected"), Expired("expired"),
}
internal enum class ScheduledState(val wire: String, val label: String) {
    Active("active", "已开启"), Paused("paused", "已暂停"), Completed("completed", "已完成"),
    Failed("failed", "失败"), Cancelled("cancelled", "已取消"),
}
internal enum class ProposalDecision(val wire: String) { Allow("allow"), Reject("reject") }
internal enum class ScheduledAction(val wire: String) {
    Pause("pause"), Resume("resume"), Cancel("cancel"), RunNow("run_now"),
}

internal data class ScheduledSpec(
    val kind: ScheduledKind, val title: String, val text: String,
    val dueAt: String, val intervalMinutes: Int?, val query: String?,
    val matchText: String?, val source: String?, val maxRuns: Int,
    val dailySearchCap: Int? = null, val globalDailySearchCap: Int? = null,
    val recurrence: ScheduledRecurrence = if (intervalMinutes == null) ScheduledRecurrence.Once else ScheduledRecurrence.Periodic,
    val timezone: String = "UTC", val notificationEnabled: Boolean? = null,
)

internal data class ScheduledProposal(
    val proposalId: String, val sessionId: String, val assistantMessageId: String?,
    val spec: ScheduledSpec, val state: ProposalState, val expiresAt: String,
    val automationId: String?,
    val automationState: ScheduledState? = null, val canRunNow: Boolean? = null, val nextRunAt: String? = null,
    val automationRevision: Int? = null,
) {
    /** A card belongs only to that canonical assistant message, never a user,
     * a transient result, another session or text that looks like JSON. */
    fun belongsTo(session: String, role: String, messageId: String?, transient: Boolean): Boolean =
        role == "assistant" && !transient && sessionId == session &&
            assistantMessageId != null && assistantMessageId == messageId
}

internal data class ScheduledRun(
    val runId: String, val status: String, val startedAt: String?,
    val finishedAt: String?, val notified: Boolean, val messageRef: String?, val reason: String?,
    val notificationStatus: String? = null, val manual: Boolean? = null,
)

internal data class ConfirmationDelivery(val status: String, val messageRef: String?)

internal data class ScheduledAutomation(
    val automationId: String, val sessionId: String, val spec: ScheduledSpec,
    val state: ScheduledState, val nextRunAt: String?, val lastRun: ScheduledRun?,
    val runsStarted: Int, val confirmationDelivery: ConfirmationDelivery,
    val confirmedManualRun: ScheduledRun? = null,
    val revision: Int? = null, val manualRunsStarted: Int? = null, val canRunNow: Boolean? = null,
    val maxManualRuns: Int? = null, val schedulerPollSeconds: Int? = null, val totalRunsStarted: Int? = null,
) {
    /** A destructive/paid action operates on what was actually displayed. */
    fun sameMutationScope(latest: ScheduledAutomation): Boolean =
        automationId == latest.automationId && sessionId == latest.sessionId && state == latest.state &&
            revision == latest.revision && (revision != null || ScheduledWire.sameConfiguration(spec, latest.spec))
    fun permits(action: ScheduledAction) = when (action) {
        ScheduledAction.Pause -> state == ScheduledState.Active
        ScheduledAction.Resume -> state == ScheduledState.Paused
        ScheduledAction.Cancel -> state == ScheduledState.Active || state == ScheduledState.Paused
        ScheduledAction.RunNow -> lastRun?.status != "running" &&
            (canRunNow ?: (state == ScheduledState.Active && runsStarted < spec.maxRuns))
    }
}
internal data class ScheduledConfirmReceipt(
    val proposalId: String, val state: ProposalState, val automationId: String?, val replayed: Boolean,
)

internal data class ScheduledCapabilities(
    val reminder: Boolean,
    val searchSources: List<String>,
    val recurrences: Set<ScheduledRecurrence>,
    val maxRuns: Int,
    val maxManualRuns: Int,
    val dailySearchCap: Int,
    val globalDailySearchCap: Int,
) {
    val canMonitor: Boolean get() = searchSources.isNotEmpty() && maxRuns >= 3 &&
        dailySearchCap > 0 && globalDailySearchCap > 0 && ScheduledRecurrence.Periodic in recurrences
}

internal data class ManualScheduledProposalCommand(
    val identity: RenewalIdentity,
    val sessionId: String,
    val requestId: String,
    val config: ScheduledSpec,
)

internal object ScheduledWire {
    private val json = Json
    private val idPattern = Regex("[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
    private val referencePattern = Regex("[A-Za-z0-9_-]{1,128}")
    private val datePattern = Regex("(\\d{4}-\\d{2}-\\d{2}T\\d{2}:\\d{2}:\\d{2})(?:\\.\\d{1,9})?(Z|[+-]\\d{2}:\\d{2})")

    fun id(value: String) = value.also { require(idPattern.matches(it)) }
    fun reference(value: String) = value.also { require(referencePattern.matches(it)) }
    private fun obj(raw: String) = json.parseToJsonElement(raw) as? JsonObject
        ?: throw IllegalArgumentException("Invalid automation response")
    private fun JsonObject.optionalString(key: String, max: Int): String? {
        val raw = this[key] ?: return null
        if (raw === JsonNull) return null
        val p = raw as? JsonPrimitive ?: throw IllegalArgumentException("Invalid ${key}")
        require(p.isString && p.content.length <= max)
        return p.content
    }
    private fun JsonObject.string(key: String, max: Int): String =
        requireNotNull(optionalString(key, max)).also { require(it.isNotBlank()) }
    private fun JsonObject.boolean(key: String): Boolean {
        val raw = this[key] as? JsonPrimitive ?: throw IllegalArgumentException("Invalid ${key}")
        require(!raw.isString)
        return when (raw.content) {
            "true" -> true
            "false" -> false
            else -> throw IllegalArgumentException("Invalid ${key}")
        }
    }
    private fun JsonObject.optionalBoolean(key: String): Boolean? {
        val raw = this[key] ?: return null
        if (raw === JsonNull) return null
        return boolean(key)
    }
    private fun JsonObject.optionalInt(key: String): Int? {
        val raw = this[key] ?: return null
        if (raw === JsonNull) return null
        val p = raw as? JsonPrimitive ?: throw IllegalArgumentException("Invalid ${key}")
        require(!p.isString)
        return requireNotNull(p.content.toIntOrNull())
    }
    private fun date(value: String): String {
        val stamp = datePattern.matchEntire(value) ?: throw IllegalArgumentException("Invalid date")
        // Android minSdk 24: verify actual calendar and offset without java.time.
        val fmt = SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ssXXX", Locale.US).also { it.isLenient = false }
        requireNotNull(fmt.parse(stamp.groupValues[1] + stamp.groupValues[2]))
        return value
    }
    private fun JsonObject.optionalDate(key: String) = optionalString(key, 40)?.let(::date)
    private fun JsonObject.spec(): ScheduledSpec {
        val kindText = string("kind", 30)
        val kind = requireNotNull(ScheduledKind.entries.find { it.wire == kindText })
        val title = string("title", 80)
        val text = string("text", 800)
        val due = date(string("due_at", 40))
        val interval = optionalInt("interval_minutes")
        require(interval == null || interval in 5..10080)
        val rule = optionalString("recurrence", 20)?.let { value ->
            requireNotNull(ScheduledRecurrence.entries.find { it.wire == value })
        } ?: if (interval == null) ScheduledRecurrence.Once else ScheduledRecurrence.Periodic
        require((rule == ScheduledRecurrence.Periodic) == (interval != null))
        val zone = optionalString("timezone", 80) ?: "UTC"
        require(Regex("[A-Za-z][A-Za-z0-9_+.-]*(?:/[A-Za-z0-9_+.-]+)*").matches(zone) && ".." !in zone)
        val notify = optionalBoolean("notification_enabled")
        val query = optionalString("query", 160)
        val match = optionalString("match_text", 80)
        val source = optionalString("source", 20)
        val maxRuns = requireNotNull(optionalInt("max_runs"))
        require(maxRuns in 1..30)
        when (kind) {
            ScheduledKind.Reminder -> require(query == null && match == null && source == null &&
                (rule != ScheduledRecurrence.Once || maxRuns == 1))
            ScheduledKind.SearchMonitor -> {
                require(!query.isNullOrBlank() && !match.isNullOrBlank() &&
                    source in setOf("bocha", "tavily") && rule != ScheduledRecurrence.Once &&
                    (interval == null || interval >= 60) && maxRuns >= 3)
            }
        }
        val dailyCap = if (kind == ScheduledKind.SearchMonitor) optionalInt("daily_search_cap") else null
        val globalCap = if (kind == ScheduledKind.SearchMonitor) optionalInt("global_daily_search_cap") else null
        require(dailyCap == null || dailyCap >= 0)
        require(globalCap == null || globalCap >= 0)
        return ScheduledSpec(kind, title, text, due, interval, query, match, source, maxRuns,
            dailyCap, globalCap, rule, zone, notify)
    }
    private fun JsonObject.proposal(): ScheduledProposal {
        val status = string("status", 20)
        val state = requireNotNull(ProposalState.entries.find { it.wire == status })
        val automationId = optionalString("automation_id", 36)?.let(::id)
        require((state == ProposalState.Confirmed) == (automationId != null))
        val currentAutomationState = optionalString("automation_status", 20)?.let { raw ->
            requireNotNull(ScheduledState.entries.find { it.wire == raw })
        }
        val canRun = optionalBoolean("can_run_now")
        val nextRun = optionalDate("next_run_at")
        val revision = optionalInt("automation_revision")
        require(revision == null || revision in 0..30)
        require(state == ProposalState.Confirmed || (currentAutomationState == null && canRun != true && revision == null))
        require(canRun != true || currentAutomationState in setOf(ScheduledState.Active, ScheduledState.Paused))
        return ScheduledProposal(id(string("proposal_id", 36)), reference(string("session_id", 128)),
            optionalString("assistant_message_id", 128)?.let(::reference), spec(), state,
            date(string("expires_at", 40)), automationId, currentAutomationState, canRun, nextRun, revision)
    }
    private fun JsonObject.run(): ScheduledRun {
        val status = string("status", 40)
        return ScheduledRun(reference(string("run_id", 128)), status,
            optionalDate("started_at"), optionalDate("finished_at"), boolean("notified"),
            optionalString("message_ref", 128)?.let(::reference), optionalString("reason", 500),
            optionalString("notification_status", 40), optionalBoolean("manual"))
    }
    private fun JsonObject.automation(): ScheduledAutomation {
        val status = string("status", 20)
        val state = requireNotNull(ScheduledState.entries.find { it.wire == status })
        val run = this["last_run"]
        val lastRun = if (run == null || run === JsonNull) null
            else (run as? JsonObject ?: throw IllegalArgumentException("Invalid run")).run()
        val spec = spec()
        val started = requireNotNull(optionalInt("runs_started"))
        require(started in 0..spec.maxRuns)
        val delivery = this["confirmation_delivery"] as? JsonObject
            ?: throw IllegalArgumentException("Invalid confirmation delivery")
        val deliveredStatus = delivery.string("status", 30)
        require(deliveredStatus in setOf("pending", "published", "session_missing", "owner_unavailable",
            "conflict", "capacity"))
        val deliveredRef = delivery.optionalString("message_ref", 128)?.let(::reference)
        require((deliveredStatus == "published") == (deliveredRef != null))
        val revision = optionalInt("revision")
        val manualCount = optionalInt("manual_runs_started")
        val canRun = optionalBoolean("can_run_now")
        val manualCap = optionalInt("max_manual_runs")
        val poll = optionalInt("scheduler_poll_seconds")
        val totalStarted = optionalInt("total_runs_started")
        require(manualCap == null || manualCap in 0..30)
        require(poll == null || poll > 0)
        require(totalStarted == null || totalStarted >= started)
        require(revision == null || revision in 0..30)
        require(manualCount == null || manualCount in 0..30)
        require(canRun != true || state in setOf(ScheduledState.Active, ScheduledState.Paused))
        return ScheduledAutomation(id(string("automation_id", 36)), reference(string("session_id", 128)),
            spec, state, optionalDate("next_run_at"), lastRun, started,
            ConfirmationDelivery(deliveredStatus, deliveredRef), revision = revision,
            manualRunsStarted = manualCount, canRunNow = canRun, maxManualRuns = manualCap,
            schedulerPollSeconds = poll, totalRunsStarted = totalStarted)
    }
    fun proposals(raw: String, sessionId: String): List<ScheduledProposal> {
        val array = obj(raw)["proposals"] as? JsonArray ?: throw IllegalArgumentException("Invalid proposals")
        require(array.size <= 2000)
        val rows = array.mapNotNull { item ->
            runCatching { (item as JsonObject).proposal() }.getOrNull()
                ?.takeIf { it.sessionId == sessionId }
        }
        // Duplicates are ambiguous and cannot be actionable.
        return rows.groupBy { it.proposalId }.values.mapNotNull { it.singleOrNull() }
    }
    fun automations(raw: String, sessionId: String? = null): List<ScheduledAutomation> {
        val array = obj(raw)["automations"] as? JsonArray ?: throw IllegalArgumentException("Invalid automation list")
        require(array.size <= 2000)
        val rows = array.map { (it as? JsonObject ?: throw IllegalArgumentException("Invalid automation")).automation() }
        require(rows.map { it.automationId }.toSet().size == rows.size)
        if (sessionId != null) require(rows.all { it.sessionId == sessionId })
        return rows
    }
    fun automation(raw: String, id: String, sessionId: String): ScheduledAutomation =
        obj(raw).automation().also { require(it.automationId == id && it.sessionId == sessionId) }

    fun manualRun(raw: String, id: String, sessionId: String, requestId: String): ScheduledAutomation {
        val body = obj(raw)
        val automation = body.automation().also { require(it.automationId == id && it.sessionId == sessionId) }
        val receipt = body["manual_run"] as? JsonObject ?: throw IllegalArgumentException("Missing run receipt")
        require(receipt.string("request_id", 36) == ScheduledWire.id(requestId))
        body.boolean("replayed")
        return automation.copy(confirmedManualRun = receipt.run())
    }

    fun capabilities(raw: String): ScheduledCapabilities {
        val body = obj(raw)
        require(body.string("delivery", 40) == "related_chat")
        fun strings(key: String): List<String> {
            val arr = body[key] as? JsonArray ?: throw IllegalArgumentException("Invalid capabilities")
            require(arr.size <= 16)
            return arr.map { element ->
                val value = element as? JsonPrimitive ?: throw IllegalArgumentException("Invalid capability")
                require(value.isString)
                value.content
            }.also { require(it.toSet().size == it.size) }
        }
        val sources = strings("search_sources")
        require(sources.all { it in setOf("bocha", "tavily") })
        val rules = strings("recurrences").map { value ->
            requireNotNull(ScheduledRecurrence.entries.find { it.wire == value })
        }.toSet()
        val maxRuns = requireNotNull(body.optionalInt("max_runs"))
        val maxManual = requireNotNull(body.optionalInt("max_manual_runs"))
        val daily = requireNotNull(body.optionalInt("daily_search_cap"))
        val global = requireNotNull(body.optionalInt("global_daily_search_cap"))
        require(maxRuns in 1..30 && maxManual in 0..30 && daily >= 0 && global >= 0)
        val reminder = body.boolean("reminder")
        require(!reminder || ScheduledRecurrence.Once in rules)
        return ScheduledCapabilities(reminder, sources, rules, maxRuns, maxManual, daily, global)
    }
    fun sameConfiguration(actual: ScheduledSpec, expected: ScheduledSpec): Boolean =
        actual.kind == expected.kind && actual.title == expected.title && actual.text == expected.text &&
            actual.intervalMinutes == expected.intervalMinutes && actual.recurrence == expected.recurrence &&
            actual.timezone == expected.timezone && actual.maxRuns == expected.maxRuns &&
            actual.notificationEnabled == expected.notificationEnabled && actual.query == expected.query &&
            actual.matchText == expected.matchText && actual.source == expected.source &&
            ScheduleDates.instant(actual.dueAt) == ScheduleDates.instant(expected.dueAt)

    fun createdManualProposal(raw: String, command: ManualScheduledProposalCommand): ScheduledProposal {
        val body = obj(raw)
        require(body.string("request_id", 36) == id(command.requestId))
        val result = body.proposal()
        require(result.sessionId == command.sessionId && result.assistantMessageId == null &&
            sameConfiguration(result.spec, command.config))
        return result
    }

    fun edit(raw: String, command: ScheduledEditCommand): ScheduledAutomation {
        val body = obj(raw)
        require(body.string("request_id", 36) == id(command.requestId))
        val applied = requireNotNull(body.optionalInt("applied_revision"))
        require(applied == command.expectedRevision + 1)
        body.boolean("replayed")
        val row = body.automation()
        require(row.automationId == command.target.automationId && row.sessionId == command.target.sessionId)
        require(row.revision != null && row.revision >= applied)
        if (row.revision == applied) {
            require(sameConfiguration(row.spec, command.config))
        }
        return row
    }

    fun confirm(raw: String, proposal: ScheduledProposal, decision: ProposalDecision): ScheduledConfirmReceipt {
        val body = obj(raw)
        require(body.string("proposal_id", 36) == proposal.proposalId)
        val expected = if (decision == ProposalDecision.Allow) ProposalState.Confirmed else ProposalState.Rejected
        require(body.string("status", 20) == expected.wire)
        val automation = body.optionalString("automation_id", 36)?.let(::id)
        require((expected == ProposalState.Confirmed) == (automation != null))
        return ScheduledConfirmReceipt(proposal.proposalId, expected, automation, body.boolean("replayed"))
    }
}

/** Scoped, one-shot mutation transport shared with the explicit task API.
 * The only paths and commands come from the compiled client, not response JSON. */
internal class ScheduledActionRepository(
    val identity: RenewalIdentity,
    private val read: suspend (String, RenewalIdentity) -> String,
    private val write: suspend (String, String?, RenewalIdentity) -> String,
) {
    private fun ensure(current: () -> Boolean) {
        if (!current() || identity.owner.isBlank() || identity.server.isBlank())
            throw IllegalStateException("Automation scope changed")
    }
    private suspend fun exchangeRead(path: String, current: () -> Boolean): String {
        ensure(current)
        val raw = read(path, identity)
        ensure(current)
        return raw
    }
    private suspend fun exchangeWrite(path: String, body: String, current: () -> Boolean): String {
        ensure(current)
        val raw = write(path, body, identity)
        ensure(current)
        return raw
    }
    suspend fun capabilities(current: () -> Boolean): ScheduledCapabilities =
        ScheduledWire.capabilities(exchangeRead("/v1/automations/capabilities", current))
    suspend fun createManualProposal(command: ManualScheduledProposalCommand,
                                     current: () -> Boolean): ScheduledProposal {
        require(command.identity == identity)
        val payload = buildJsonObject {
            put("expected_user_id", identity.owner)
            put("session_id", ScheduledWire.reference(command.sessionId))
            put("request_id", ScheduledWire.id(command.requestId))
            for ((name, value) in configJson(command.config)) put(name, value)
        }.toString()
        return ScheduledWire.createdManualProposal(
            exchangeWrite("/v1/automations/proposals", payload, current), command)
    }
    suspend fun proposals(sessionId: String, current: () -> Boolean): List<ScheduledProposal> =
        ScheduledWire.proposals(exchangeRead("/v1/automations/proposals?session_id=" +
            ScheduledWire.reference(sessionId), current), sessionId)
    suspend fun list(current: () -> Boolean): List<ScheduledAutomation> =
        ScheduledWire.automations(exchangeRead("/v1/automations", current))
    suspend fun detail(row: ScheduledAutomation, current: () -> Boolean): ScheduledAutomation =
        detail(row.automationId, row.sessionId, current)
    suspend fun detail(id: String, sessionId: String, current: () -> Boolean): ScheduledAutomation =
        ScheduledWire.automation(exchangeRead("/v1/automations/" + ScheduledWire.id(id), current),
            id, ScheduledWire.reference(sessionId))
    suspend fun confirm(proposal: ScheduledProposal, decision: ProposalDecision,
                        current: () -> Boolean): ScheduledConfirmReceipt {
        require(proposal.state == ProposalState.Pending && proposal.assistantMessageId != null)
        return confirmProposal(proposal, decision, current)
    }
    suspend fun confirmManual(proposal: ScheduledProposal, sessionId: String, decision: ProposalDecision,
                              current: () -> Boolean): ScheduledConfirmReceipt {
        require(proposal.state == ProposalState.Pending && proposal.assistantMessageId == null &&
            proposal.sessionId == sessionId)
        return confirmProposal(proposal, decision, current)
    }
    private suspend fun confirmProposal(proposal: ScheduledProposal, decision: ProposalDecision,
                                        current: () -> Boolean): ScheduledConfirmReceipt {
        val path = "/v1/automations/proposals/" + ScheduledWire.id(proposal.proposalId) + "/confirm"
        val payload = buildJsonObject {
            put("expected_user_id", identity.owner)
            put("session_id", ScheduledWire.reference(proposal.sessionId))
            put("decision", decision.wire)
        }.toString()
        return ScheduledWire.confirm(exchangeWrite(path, payload, current), proposal, decision)
    }
    suspend fun edit(command: ScheduledEditCommand, current: () -> Boolean): ScheduledAutomation {
        require(command.identity == identity)
        val cfg = command.config
        val body = buildJsonObject {
            put("expected_user_id", identity.owner)
            put("session_id", ScheduledWire.reference(command.target.sessionId))
            put("expected_revision", command.expectedRevision)
            put("request_id", ScheduledWire.id(command.requestId))
            put("config", configJson(cfg))
        }.toString()
        val path = "/v1/automations/" + ScheduledWire.id(command.target.automationId) + "/edit"
        return ScheduledWire.edit(exchangeWrite(path, body, current), command)
    }

    private fun configJson(cfg: ScheduledSpec) = buildJsonObject {
        put("kind", cfg.kind.wire); put("title", cfg.title); put("text", cfg.text)
        put("due_at", cfg.dueAt); put("recurrence", cfg.recurrence.wire); put("timezone", cfg.timezone)
        put("interval_minutes", cfg.intervalMinutes?.let { JsonPrimitive(it) } ?: JsonNull)
        put("max_runs", cfg.maxRuns); put("notification_enabled", requireNotNull(cfg.notificationEnabled))
        put("query", cfg.query?.let { JsonPrimitive(it) } ?: JsonNull)
        put("match_text", cfg.matchText?.let { JsonPrimitive(it) } ?: JsonNull)
        put("source", cfg.source?.let { JsonPrimitive(it) } ?: JsonNull)
    }

    suspend fun transition(row: ScheduledAutomation, action: ScheduledAction,
                           requestId: String? = null,
                           expectedRevision: Int? = row.revision,
                           expectedState: ScheduledState? = row.state.takeIf { row.revision != null },
                           current: () -> Boolean): ScheduledAutomation {
        if (action == ScheduledAction.RunNow) require(requestId != null)
        else require(requestId == null && row.permits(action))
        val path = "/v1/automations/" + ScheduledWire.id(row.automationId) + "/state"
        val payload = buildJsonObject {
            put("expected_user_id", identity.owner)
            put("session_id", ScheduledWire.reference(row.sessionId))
            put("action", action.wire)
            if (requestId != null) put("request_id", ScheduledWire.id(requestId))
            if (expectedRevision != null) put("expected_revision", expectedRevision)
            if (expectedState != null) put("expected_state", expectedState.wire)
        }.toString()
        val raw = exchangeWrite(path, payload, current)
        if (action == ScheduledAction.RunNow)
            return ScheduledWire.manualRun(raw, row.automationId, row.sessionId, requireNotNull(requestId))
        val updated = ScheduledWire.automation(raw, row.automationId, row.sessionId)
        val expected = when (action) {
            ScheduledAction.Pause -> ScheduledState.Paused
            ScheduledAction.Resume -> ScheduledState.Active
            ScheduledAction.Cancel -> ScheduledState.Cancelled
            ScheduledAction.RunNow -> error("Manual run uses its own verified receipt")
        }
        require(updated.state == expected)
        return updated
    }
}

internal data class ScheduledCardSnapshot(
    val proposals: List<ScheduledProposal> = emptyList(),
    val pending: Set<String> = emptySet(),
    val errors: Map<String, String> = emptyMap(),
    val awaitingVerification: Set<String> = emptySet(),
)

internal class ProposalCommand internal constructor(
    val proposal: ScheduledProposal, val decision: ProposalDecision,
)

/** Per-mounted-chat state. A delayed read may not overwrite a confirmation;
 * a completion from the previous session may not publish into this instance. */
internal class ScheduledProposalBook(
    private val sessionId: String,
    private val publish: (ScheduledCardSnapshot) -> Unit,
) {
    private var snapshot = ScheduledCardSnapshot()
    private val commands = mutableMapOf<String, ProposalCommand>()
    // Keep terminal facts even if a later list omits/filters that row. The
    // server caps proposals per account; bound defensive memory to the wire
    // list limit too, and fail closed rather than evict an irreversible fact.
    private val historyLimit = 2000
    private val terminals = mutableMapOf<String, Pair<ProposalState, String?>>()
    private var active = true
    private var readEpoch = 0L

    private fun update(next: ScheduledCardSnapshot) {
        snapshot = next
        publish(next)
    }
    fun beginRead(current: Boolean): Long? =
        if (!active || !current || commands.isNotEmpty()) null else ++readEpoch
    fun readCurrent(epoch: Long, current: Boolean): Boolean =
        active && current && epoch == readEpoch && commands.isEmpty()
    fun acceptRead(epoch: Long, rows: List<ScheduledProposal>, current: Boolean): Boolean {
        if (!readCurrent(epoch, current) || rows.any { it.sessionId != sessionId }) return false
        // An omitted terminal is still terminal. A restored/stale list must
        // not revive it even after several intervening reads.
        for (next in rows) {
            val terminal = terminals[next.proposalId] ?: continue
            if (terminal != (next.state to next.automationId)) return false
        }
        val terminalRows = rows.filter { it.state != ProposalState.Pending }
        if ((terminals.keys + terminalRows.map { it.proposalId }).size > historyLimit) return false
        terminalRows.forEach { terminals[it.proposalId] = it.state to it.automationId }
        val observed = rows.mapTo(mutableSetOf()) { it.proposalId }
        update(snapshot.copy(proposals = rows,
            errors = snapshot.errors.filterKeys { id -> rows.any { it.proposalId == id && it.state == ProposalState.Pending } }
                .mapValues { "尚未确认创建，可核对后重试。" },
            awaitingVerification = snapshot.awaitingVerification - observed))
        return true
    }
    fun canBegin(proposal: ScheduledProposal, current: Boolean): Boolean =
        active && current && proposal.sessionId == sessionId && proposal.state == ProposalState.Pending &&
            proposal.assistantMessageId != null && proposal.proposalId !in commands &&
            proposal.proposalId !in terminals && proposal.proposalId !in snapshot.awaitingVerification &&
            terminals.size + commands.size < historyLimit &&
            snapshot.awaitingVerification.size + commands.size < historyLimit &&
            snapshot.proposals.any { it == proposal }

    fun begin(proposal: ScheduledProposal, decision: ProposalDecision, current: Boolean): ProposalCommand? {
        if (!canBegin(proposal, current)) return null
        ++readEpoch
        return ProposalCommand(proposal, decision).also {
            commands[proposal.proposalId] = it
            update(snapshot.copy(pending = commands.keys.toSet(), errors = snapshot.errors - proposal.proposalId))
        }
    }
    fun owns(command: ProposalCommand, current: Boolean): Boolean =
        active && current && commands[command.proposal.proposalId] === command
    fun settle(command: ProposalCommand, receipt: ScheduledConfirmReceipt, current: Boolean): Boolean {
        if (!owns(command, current)) return false
        val expected = if (command.decision == ProposalDecision.Allow) ProposalState.Confirmed else ProposalState.Rejected
        require(receipt.proposalId == command.proposal.proposalId && receipt.state == expected)
        require((expected == ProposalState.Confirmed) == (receipt.automationId != null))
        receipt.automationId?.let(ScheduledWire::id)
        // Only a matching authenticated receipt changes a proposal into success.
        terminals[receipt.proposalId] = receipt.state to receipt.automationId
        update(snapshot.copy(proposals = snapshot.proposals.map {
            if (it.proposalId == receipt.proposalId)
                it.copy(state = receipt.state, automationId = receipt.automationId)
            else it
        }))
        return true
    }
    fun fail(command: ProposalCommand, current: Boolean) {
        if (owns(command, current)) update(snapshot.copy(errors = snapshot.errors +
            (command.proposal.proposalId to "确认结果未核实，请刷新或重新打开会话。"),
            awaitingVerification = snapshot.awaitingVerification + command.proposal.proposalId))
    }
    fun finish(command: ProposalCommand, current: Boolean) {
        if (commands[command.proposal.proposalId] !== command) return
        commands.remove(command.proposal.proposalId)
        if (active && current) update(snapshot.copy(pending = commands.keys.toSet()))
    }
    fun dispose() {
        active = false
        ++readEpoch
        commands.clear()
    }
}

internal data class ScheduledAutomationTarget(val automationId: String, val sessionId: String)


/** Preserve the request id across page dismissal within the same identity, even
 * if the original HTTP mutation was cancelled/lost. Never auto-run on reopen. */
internal data class ScheduledManualRunScope(val requestId: String, val expectedRevision: Int?,
                                            val expectedState: ScheduledState?)

internal class ScheduledManualRunTickets(private val nextId: () -> String = { UUID.randomUUID().toString() }) {
    private data class Key(val identity: RenewalIdentity, val target: ScheduledAutomationTarget)
    private val tickets = mutableMapOf<Key, ScheduledManualRunScope>()
    private fun key(identity: RenewalIdentity, row: ScheduledAutomation) =
        Key(identity, ScheduledAutomationTarget(row.automationId, row.sessionId))
    fun pending(identity: RenewalIdentity, row: ScheduledAutomation): String? =
        tickets[key(identity, row)]?.requestId
    fun pending(identity: RenewalIdentity, target: ScheduledAutomationTarget): String? =
        tickets[Key(identity, target)]?.requestId
    fun captured(identity: RenewalIdentity, row: ScheduledAutomation, requestId: String): ScheduledManualRunScope? =
        tickets[key(identity, row)]?.takeIf { it.requestId == requestId }
    fun claim(identity: RenewalIdentity, row: ScheduledAutomation): String? {
        require(identity.owner.isNotBlank() && identity.server.isNotBlank())
        val key = key(identity, row)
        tickets[key]?.let { return it.requestId }
        if (!row.permits(ScheduledAction.RunNow) || tickets.size >= 100) return null
        return ScheduledWire.id(nextId()).also { id ->
            // A lost response belongs to the exact configuration shown when
            // clicked; a retry must not execute newly edited conditions.
            tickets[key] = ScheduledManualRunScope(id, row.revision, row.state.takeIf { row.revision != null })
        }
    }
    fun complete(identity: RenewalIdentity, row: ScheduledAutomation, requestId: String) {
        val key = key(identity, row)
        if (tickets[key]?.requestId == requestId) tickets.remove(key)
    }
}


internal fun ScheduledSpec.planTime(value: String): String = ScheduleDates.display(value, timezone)

// A confirmed card keeps the original spec, but next_run_at follows the live revision.
internal fun ScheduledProposal.nextTime(): String? = nextRunAt?.let {
    if (automationRevision == 0) spec.planTime(it) else "$it（原始时间）"
}

/** Calendar choices use the plan's actual IANA zone, not the device clock or
 * fabricated "daily" intervals. The server owns future recurrence. */
internal object ScheduleDates {
    private val fraction = Regex("\\.\\d+(?=Z|[+-]\\d{2}:\\d{2}$)")
    fun instant(value: String): Long = requireNotNull(SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ssXXX", Locale.US)
        .also { it.isLenient = false }.parse(value.replace(fraction, ""))).time
    fun calendar(value: String, zone: String): Calendar? {
        if (zone !in TimeZone.getAvailableIDs()) return null
        return runCatching {
            Calendar.getInstance(TimeZone.getTimeZone(zone), Locale.getDefault()).also {
                it.isLenient = false
                it.timeInMillis = instant(value)
            }
        }.getOrNull()
    }
    fun display(value: String, zone: String): String {
        val local = calendar(value, zone) ?: return "$value（原始时间，计划时区：$zone）"
        val digits = fraction.find(value)?.value.orEmpty()
        val format = SimpleDateFormat("yyyy-MM-dd HH:mm:ss$digits XXX", Locale.US)
        format.timeZone = local.timeZone
        return "${format.format(local.time)}（$zone）"
    }
    fun aware(calendar: Calendar): String = SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ssXXX", Locale.US)
        .also { it.timeZone = calendar.timeZone }.format(calendar.time)
    fun change(value: String, zone: String, year: Int? = null, month: Int? = null, day: Int? = null,
               hour: Int? = null, minute: Int? = null): String? {
        val old = calendar(value, zone) ?: return null
        return runCatching {
            val next = Calendar.getInstance(old.timeZone).also { it.isLenient = false; it.clear() }
            next.set(year ?: old.get(Calendar.YEAR), month ?: old.get(Calendar.MONTH),
                day ?: old.get(Calendar.DAY_OF_MONTH), hour ?: old.get(Calendar.HOUR_OF_DAY),
                minute ?: old.get(Calendar.MINUTE), 0)
            // Nonexistent local times during a DST gap are rejected explicitly.
            aware(next)
        }.getOrNull()
    }
    fun afterMinutes(now: Long, interval: Int, zone: String): String? {
        if (interval !in 5..10080 || zone !in TimeZone.getAvailableIDs()) return null
        return aware(Calendar.getInstance(TimeZone.getTimeZone(zone)).also {
            it.timeInMillis = now + interval * 60_000L
        })
    }
}

internal data class ScheduledEditDraft(
    val title: String, val text: String, val dueAt: String, val recurrence: ScheduledRecurrence,
    val timezone: String, val interval: String, val maxRuns: String, val notify: Boolean,
    val query: String, val matchText: String,
) {
    companion object {
        fun from(spec: ScheduledSpec) = ScheduledEditDraft(spec.title, spec.text, spec.dueAt, spec.recurrence,
            spec.timezone, spec.intervalMinutes?.toString().orEmpty(), spec.maxRuns.toString(),
            requireNotNull(spec.notificationEnabled), spec.query.orEmpty(), spec.matchText.orEmpty())
    }
    fun choose(rule: ScheduledRecurrence, minimum: Int) = copy(recurrence = rule,
        interval = if (rule == ScheduledRecurrence.Periodic) interval.toIntOrNull()?.takeIf { it >= minimum }
            ?.toString() ?: minimum.toString() else "",
        maxRuns = if (rule == ScheduledRecurrence.Once) "1" else if (recurrence == ScheduledRecurrence.Once) "30" else maxRuns)
    fun config(original: ScheduledSpec, now: Long, runsStarted: Int = 0, creating: Boolean = false): ScheduledSpec {
        val title = title.trim()
        val text = text.trim()
        require(title.length in 1..80 && text.length in 1..800)
        require(timezone == original.timezone && timezone in TimeZone.getAvailableIDs())
        val period = if (recurrence == ScheduledRecurrence.Periodic) requireNotNull(interval.toIntOrNull())
            else null
        require(period == null || period in (if (original.kind == ScheduledKind.SearchMonitor) 60 else 5)..10080)
        val runs = if (recurrence == ScheduledRecurrence.Once) 1 else requireNotNull(maxRuns.toIntOrNull())
        require(runs in 1..30)
        val monitor = original.kind == ScheduledKind.SearchMonitor
        require(!monitor || (recurrence != ScheduledRecurrence.Once && runs >= 3 &&
            query.trim().length in 1..160 && matchText.trim().length in 1..80))
        val scheduleChanged = recurrence != original.recurrence || period != original.intervalMinutes ||
            ScheduleDates.instant(dueAt) != ScheduleDates.instant(original.dueAt)
        val priorRuns = if (scheduleChanged) 0 else runsStarted
        require(runs > priorRuns)
        if (monitor && (query.trim() != original.query || matchText.trim() != original.matchText))
            require(runs - priorRuns >= 3)
        val start = if (monitor && (scheduleChanged || creating) && recurrence == ScheduledRecurrence.Periodic)
            requireNotNull(ScheduleDates.afterMinutes(now, requireNotNull(period), timezone)) else dueAt
        val startCalendar = requireNotNull(ScheduleDates.calendar(start, timezone))
        if (recurrence == ScheduledRecurrence.Weekdays)
            require(startCalendar.get(Calendar.DAY_OF_WEEK) in Calendar.MONDAY..Calendar.FRIDAY)
        require(!(scheduleChanged || creating) || ScheduleDates.instant(start) > now)
        return original.copy(title = title, text = text, dueAt = start, intervalMinutes = period,
            maxRuns = runs, recurrence = recurrence, notificationEnabled = notify,
            query = if (monitor) query.trim() else null, matchText = if (monitor) matchText.trim() else null)
    }
}

internal data class ScheduledEditCommand(
    val identity: RenewalIdentity, val target: ScheduledAutomationTarget, val expectedRevision: Int,
    val requestId: String, val config: ScheduledSpec,
)

/** One pending edit per owner + relation. Unknown response retries reuse the
 * same immutable configuration and request id, even after dismissing the page. */
internal class ScheduledEditTickets(private val nextId: () -> String = { UUID.randomUUID().toString() }) {
    private data class Key(val identity: RenewalIdentity, val target: ScheduledAutomationTarget)
    private val tickets = mutableMapOf<Key, ScheduledEditCommand>()
    private fun key(identity: RenewalIdentity, row: ScheduledAutomation) =
        Key(identity, ScheduledAutomationTarget(row.automationId, row.sessionId))
    fun pending(identity: RenewalIdentity, row: ScheduledAutomation) = tickets[key(identity, row)]
    fun claim(identity: RenewalIdentity, row: ScheduledAutomation, config: ScheduledSpec): ScheduledEditCommand? {
        val key = key(identity, row)
        tickets[key]?.let { return it.takeIf { old -> old.config == config } }
        val revision = row.revision ?: return null
        if (revision !in 0..29) return null
        if (row.spec.notificationEnabled == null || row.lastRun?.status == "running" ||
            row.state !in setOf(ScheduledState.Active, ScheduledState.Paused) ||
            tickets.size >= 100 || config.kind != row.spec.kind) return null
        return ScheduledEditCommand(identity, key.target, revision, ScheduledWire.id(nextId()), config)
            .also { tickets[key] = it }
    }
    fun complete(command: ScheduledEditCommand) {
        val key = Key(command.identity, command.target)
        if (tickets[key] === command) tickets.remove(key)
    }
}


/** One uncertain manual proposal per identity + conversation. Closing the page
 * never sends another proposal or confirms it. A retry uses the original id. */
internal class ManualScheduledProposalTickets(private val nextId: () -> String = { UUID.randomUUID().toString() }) {
    private val pending = mutableMapOf<Pair<RenewalIdentity, String>, ManualScheduledProposalCommand>()
    fun pending(identity: RenewalIdentity, sessionId: String) = pending[identity to sessionId]
    fun claim(identity: RenewalIdentity, sessionId: String, config: ScheduledSpec): ManualScheduledProposalCommand? {
        require(identity.owner.isNotBlank() && identity.server.isNotBlank())
        ScheduledWire.reference(sessionId)
        val key = identity to sessionId
        pending[key]?.let { return it.takeIf { command -> command.config == config } }
        if (pending.size >= 100) return null
        return ManualScheduledProposalCommand(identity, sessionId, ScheduledWire.id(nextId()), config)
            .also { pending[key] = it }
    }
    fun complete(command: ManualScheduledProposalCommand) {
        val key = command.identity to command.sessionId
        if (pending[key] === command) pending.remove(key)
    }
}

/** Metadata-driven defaults for a new, unsubmitted plan. No automation id or
 * server status is assigned to this local editor draft. */
internal fun newScheduledConfig(cap: ScheduledCapabilities, kind: ScheduledKind, source: String?,
                               zone: String, now: Long): ScheduledSpec? {
    if (kind == ScheduledKind.Reminder && !cap.reminder) return null
    if (kind == ScheduledKind.SearchMonitor && (!cap.canMonitor || source !in cap.searchSources)) return null
    val start = ScheduleDates.afterMinutes(now, 60, zone) ?: return null
    val monitor = kind == ScheduledKind.SearchMonitor
    return ScheduledSpec(kind, "", "", start, if (monitor) 60 else null,
        if (monitor) "" else null, if (monitor) "" else null, if (monitor) source else null,
        if (monitor) cap.maxRuns else 1, cap.dailySearchCap, cap.globalDailySearchCap,
        if (monitor) ScheduledRecurrence.Periodic else ScheduledRecurrence.Once, zone, true)
}


internal fun scheduledCardPollMs(snapshot: ScheduledCardSnapshot): Long? = when {
    snapshot.proposals.any { it.assistantMessageId != null && it.state == ProposalState.Pending } -> 15_000L
    snapshot.proposals.any { it.assistantMessageId != null && it.state == ProposalState.Confirmed &&
        (it.automationState == null || it.automationState == ScheduledState.Active ||
            it.automationState == ScheduledState.Paused) } -> 30_000L
    else -> null
}

internal fun scheduledPagePollMs(rows: List<ScheduledAutomation>?, detail: ScheduledAutomation?,
                                 viewingDetail: Boolean): Long? = when {
    !viewingDetail -> if (rows == null) null else 30_000L
    detail == null -> null // failed/missing detail requires intentional refresh
    detail.lastRun?.status == "running" -> 3_000L
    detail.state in setOf(ScheduledState.Active, ScheduledState.Paused) ||
        detail.confirmationDelivery.status == "pending" -> 30_000L
    else -> null
}
