package xyz.fenever.assistant.core;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Map;

/** 两端都按详情提供的恢复编号操作。状态字只用于展示，不据此猜一个断点。 */
public final class TaskCenter {
    private TaskCenter() {}

    public static final int PAGE_SIZE = 20;

    /** A task mutation never adopts an identity, server or token from a different request. */
    public static boolean sameRequestScope(String owner, String server, String token,
            String currentOwner, String currentServer, String currentToken) {
        return owner != null && !owner.isEmpty() && owner.equals(currentOwner)
                && server != null && !server.isEmpty() && server.equals(currentServer)
                && token != null && !token.isEmpty() && token.equals(currentToken);
    }

    public static final class Row {
        public final String id, goal, status, label, progress, createdAt, updatedAt, summary;
        public final boolean running, waiting, interrupted, stopping, background, approval;

        private Row(Map<?, ?> record) {
            id = text(record, "task_id");
            goal = text(record, "goal");
            status = text(record, "status");
            createdAt = text(record, "created_at");
            updatedAt = text(record, "updated_at");
            summary = text(record, "activity_summary");
            interrupted = Boolean.TRUE.equals(record.get("interrupted_by_restart"));
            stopping = Boolean.TRUE.equals(record.get("stop_requested"));
            background = Boolean.TRUE.equals(record.get("background"));
            running = !interrupted && ("running".equals(status) || "pending".equals(status));
            waiting = "waiting_user".equals(status);
            approval = waiting && (Boolean.TRUE.equals(record.get("awaiting_approval"))
                    || record.get("approval") instanceof Map);
            String count = text(record, "progress");
            progress = "0/0".equals(count) ? "" : count;
            label = interrupted ? "已中断" : stopping ? "正在停止"
                    : approval ? "等待授权" : TaskCard.statusText(status);
        }

        private int activityRank() {
            if (interrupted || "failed".equals(status) || "cancelled".equals(status)) return 3;
            if ("completed".equals(status)) return 2;
            if (waiting) return 0;
            if (running) return 1;
            return 4;
        }

        public String activitySection() {
            switch (activityRank()) {
                case 0:
                case 1: return "处理中";
                case 2: return "已完成";
                case 3: return "未完成";
                default: return "其他";
            }
        }

        private String activityOrderTime() {
            return updatedAt.isEmpty() ? createdAt : updatedAt;
        }
    }

    public static final class Page {
        public final List<Row> rows;
        public final int total, waiting;
        public final long refreshMs;
        public final boolean activitySortApplied;

        private Page(Map<?, ?> root, String owner, String filter, int offset, String activitySort) {
            List<Row> mine = new ArrayList<>();
            int replies = 0;
            boolean active = false;
            Object tasks = root.get("tasks");
            if (!(tasks instanceof List)) throw new IllegalArgumentException("任务清单格式不正确");
            for (Object item : (List<?>) tasks) {
                if (!(item instanceof Map)) continue;
                Map<?, ?> record = (Map<?, ?>) item;
                if (owner.isEmpty() || !owner.equals(text(record, "user_id"))) continue;
                Row row = new Row(record);
                if (row.id.isEmpty()) continue;
                if (row.waiting) replies++;
                if (row.running) active = true;
                mine.add(row);
            }
            // Old servers ignore query status/offset/limit and may return an admin
            // list. Only owner-scoped rows can contribute to local filtering/counts.
            boolean paged = root.containsKey("waiting_total");
            boolean supported = "status".equals(activitySort) || "updated".equals(activitySort);
            activitySortApplied = supported && (!paged || activitySort.equals(text(root, "activity_sort")));
            if (!activitySortApplied) {
                mine.sort((a, b) -> Boolean.compare(b.waiting, a.waiting));
            } else if (!paged) {
                // Only a legacy full list may be locally sorted; a modern
                // sorted response is globally ordered before server pagination.
                mine.sort((a, b) -> b.activityOrderTime().compareTo(a.activityOrderTime()));
                if ("status".equals(activitySort))
                    mine.sort((a, b) -> Integer.compare(a.activityRank(), b.activityRank()));
            }
            if (paged) {
                rows = Collections.unmodifiableList(mine);
                total = count(root.get("total"));
                waiting = count(root.get("waiting_total"));
            } else {
                if (!filter.isEmpty()) {
                    mine.removeIf(row -> "interrupted".equals(filter) ? !row.interrupted
                            : row.interrupted || !filter.equals(row.status));
                }
                total = mine.size();
                waiting = replies;
                int from = Math.min(total, Math.max(0, offset));
                int to = from + Math.min(PAGE_SIZE, total - from);
                rows = Collections.unmodifiableList(new ArrayList<>(mine.subList(from, to)));
            }
            // Legacy reports all owned rows: an active hidden task may change filter
            // membership later, so keep polling even if the current page is settled.
            refreshMs = active ? 3000L : replies > 0 ? 10000L : 0L;
        }

        public String selected(String current) {
            for (Row row : rows) if (row.id.equals(current)) return current;
            return rows.isEmpty() ? "" : rows.get(0).id;
        }
    }

    /** In-memory only, scoped by the chat host to one identity and conversation.
     * No message body, credentials or write capability. */
    public static final class Followup {
        private final String task, session, provider, attempt, ref, request;
        private String status;

        public Followup(String task, String session, String provider, String attempt,
                        String ref, String request, String status) {
            this.task = task;
            this.session = session;
            this.provider = provider;
            this.attempt = attempt;
            this.ref = ref;
            this.request = request;
            this.status = status;
        }

        // Same strict receipt fields as TaskFollowupWire.recoveredReceipt.
        private void reconcile(Object rows) {
            if (!(rows instanceof List) || "included".equals(status)) return;
            String found = null;
            for (Object item : (List<?>) rows) {
                if (!(item instanceof Map)) continue;
                Map<?, ?> row = (Map<?, ?>) item;
                Object value = row.get("status");
                if (!ref.equals(row.get("message_ref")) || !request.equals(row.get("request_id"))
                        || !(row.get("replayed") instanceof Boolean)
                        || !("included".equals(value) || "recorded".equals(value))) continue;
                if (found != null) return;
                found = (String) value;
            }
            if (found != null) status = found;
        }
    }

    public static final class Detail {
        private final Map<?, ?> steering;

        /** Reconcile every local submission in send order, even behind a pending one. */
        public String followupLine(List<Followup> sent) {
            if (!row.background) return "";
            String latest = "";
            boolean pending = false;
            for (Followup entry : sent) {
                if (!entry.task.equals(row.id) || !entry.session.equals(steering.get("session_id"))
                        || !entry.provider.equals(steering.get("provider_id"))
                        || !entry.attempt.equals(steering.get("attempt_id"))) continue;
                entry.reconcile(steering.get("followups"));
                pending |= "unknown".equals(entry.status);
                latest = entry.status;
            }
            if (pending) return "有一次补充结果未确认，请刷新任务状态核对，不要重复发送。";
            if ("included".equals(latest)) return "补充已纳入一次模型输入，不代表已执行或批准操作。";
            return "recorded".equals(latest) ? "补充已记录，尚未确认任务读取。" : "";
        }

        public final Row row;
        public final TaskCard.View card;
        public final List<String> steps, results;
        public final int done;
        public final String checkpoint, outcome, issue, usage, statusLine, steeringSessionId;
        public final boolean canStop, canDecide, canSupplement;
        public final String publicationLine;
        public final boolean publicationPending;
        public final String approvalPlan;
        public final long approvalDeadline;

        /** A polling refresh may replace a snapshot without changing the question. */
        public boolean sameAnswerQuestion(Detail other) {
            return other != null && card.canAnswer && other.card.canAnswer
                    && card.sameQuestion(other.card);
        }

        private Detail(Map<?, ?> record, String raw) {
            row = new Row(record);
            card = TaskCard.view(raw, false);
            Map<?, ?> approval = record.get("approval") instanceof Map
                    ? (Map<?, ?>) record.get("approval") : Collections.emptyMap();
            approvalPlan = text(approval, "plan_summary");
            Object expires = approval.get("expires_at");
            approvalDeadline = expires instanceof Number ? (long) (((Number) expires).doubleValue() * 1000) : 0L;
            steering = record.get("steering") instanceof Map
                    ? (Map<?, ?>) record.get("steering") : Collections.emptyMap();
            steeringSessionId = text(steering, "session_id");
            // This is only a display capability. The actual followup operation
            // re-reads the owner-scoped task and validates the exact target.
            canSupplement = row.background && row.running && !row.stopping
                    && Boolean.TRUE.equals(steering.get("accepts_input"))
                    && !steeringSessionId.isEmpty()
                    && !text(steering, "provider_id").isEmpty()
                    && !text(steering, "attempt_id").isEmpty();
            canDecide = row.background && row.approval && Boolean.TRUE.equals(approval.get("pending"))
                    && !card.waitingSince.isEmpty() && !approvalPlan.isEmpty() && approvalDeadline > 0;
            steps = texts(record.get("subtasks"));
            results = texts(record.get("step_results") instanceof List
                    ? record.get("step_results") : record.get("results"));
            Long cursor = TaskCard.progressNumber(record.get("current_subtask"));
            // -1 means unknown, not zero completed steps.
            done = cursor != null && cursor <= steps.size() ? cursor.intValue() : -1;
            String phase = text(record, "phase");
            boolean uncertain = "tool".equals(phase) || "answer".equals(phase);
            boolean paused = row.interrupted || "failed".equals(row.status);
            checkpoint = row.background && paused && !uncertain
                    ? text(record, "checkpoint_id") : "";
            canStop = !row.stopping && (row.waiting || row.interrupted
                    || "pending".equals(row.status) || (row.running && row.background
                    && !"answer".equals(phase) && !"summary".equals(phase)));
            String state = row.approval && !canDecide ? "授权已失效" : row.label;
            if (row.running && !row.stopping) {
                if ("plan".equals(phase)) state = "正在规划";
                if ("summary".equals(phase)) state = "正在汇总";
                if ("answer".equals(phase)) state = "正在处理回答";
            } else if ("cancelled".equals(row.status)) state = card.state;
            statusLine = state + (steps.isEmpty() ? "" : done < 0 ? " · 步骤进度尚未确认"
                    : " · 已完成 " + done + " / " + steps.size() + " 步");
            outcome = text(record, "final_answer");
            Map<?, ?> publication = record.get("result_publication") instanceof Map
                    ? (Map<?, ?>) record.get("result_publication") : Collections.emptyMap();
            publicationLine = resultDeliveryLine(record, row, steeringSessionId, outcome, publication);
            publicationPending = !publicationLine.isEmpty() && "pending".equals(text(publication, "status"));
            String error = text(record, "error");
            issue = paused && uncertain ? (error + "\n工具可能已经执行，请先核对结果，避免重复操作。").trim() : error;
            usage = usageLine(record.get("task_usage"));
        }
    }

    /** A completed task and a delivered result are independent server facts. */
    private static String resultDeliveryLine(Map<?, ?> record, Row row, String session,
            String outcome, Map<?, ?> publication) {
        if (!"completed".equals(row.status) || !row.background || row.interrupted || row.stopping
                || Boolean.TRUE.equals(record.get("cancelled")) || outcome.trim().isEmpty()
                || session.trim().isEmpty() || session.length() > 128 || !publication.containsKey("message_ref")) return "";
        String status = text(publication, "status");
        Object ref = publication.get("message_ref");
        if ("published".equals(status)) {
            return ref instanceof String && ((String) ref).matches("[a-f0-9]{8}-[a-f0-9]{4}-5[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}")
                    ? "结果已写入相关聊天。" : "";
        }
        if (ref != null) return "";
        switch (status) {
            case "pending": return "结果待写入相关聊天，可先在这里查看。";
            case "session_missing": return "相关聊天已不可用，结果保留在此。";
            case "conflict": return "聊天送达未确认，结果保留在此。";
            case "too_large": return "结果太长，未写入聊天，可在这里查看。";
            case "capacity": return "聊天记录已达上限，结果保留在此。";
            case "not_ready": return "结果未确认写入聊天。";
            default: return "";
        }
    }

    public static Page page(String raw, String owner) {
        return page(raw, owner, "", 0);
    }

    public static Page page(String raw, String owner, String filter, int offset) {
        return page(raw, owner, filter, offset, "");
    }

    public static Page page(String raw, String owner, String filter, int offset, String activitySort) {
        return new Page(object(raw), owner == null ? "" : owner,
                filter == null ? "" : filter, offset, activitySort == null ? "" : activitySort);
    }

    public static Detail detail(String raw, String owner, String taskId) {
        Map<?, ?> record = object(raw);
        if (owner == null || owner.isEmpty() || !owner.equals(text(record, "user_id"))
                || taskId == null || taskId.isEmpty() || !taskId.equals(text(record, "task_id"))) {
            throw new IllegalArgumentException(TaskCard.GONE_TEXT);
        }
        return new Detail(record, raw);
    }

    public static String acceptedId(String raw) {
        String id = text(object(raw), "task_id");
        if (id.isEmpty()) throw new IllegalArgumentException("未读到任务编号，请刷新任务列表。");
        return id;
    }

    private static String usageLine(Object value) {
        if (!(value instanceof Map)) return "";
        Map<?, ?> usage = (Map<?, ?>) value;
        int calls = count(usage.get("calls"));
        if (calls == 0) return "";
        boolean partial = count(usage.get("unknown_usage")) > 0;
        Object credits = usage.get("credits");
        return calls + " 次模型调用 · " + (partial ? "已知 " : "")
                + count(usage.get("total_tokens")) + " token · "
                + (partial ? "部分用量未知" : credits instanceof Number ? "约 " + credits + " 积分" : "积分未知");
    }

    private static Map<?, ?> object(String raw) {
        Object parsed = MiniJson.decode(raw);
        if (!(parsed instanceof Map)) throw new IllegalArgumentException("任务数据格式不正确");
        return (Map<?, ?>) parsed;
    }

    private static int count(Object number) {
        return number instanceof Number ? Math.max(0, ((Number) number).intValue()) : 0;
    }

    private static String text(Map<?, ?> record, String key) {
        Object value = record.get(key);
        return value instanceof String ? (String) value : "";
    }

    private static List<String> texts(Object value) {
        if (!(value instanceof List)) return Collections.emptyList();
        List<String> result = new ArrayList<>();
        for (Object entry : (List<?>) value) result.add(entry instanceof String ? (String) entry : "");
        return Collections.unmodifiableList(result);
    }
}
