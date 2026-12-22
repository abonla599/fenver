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
        public final String id, goal, status, label, progress;
        public final boolean running, waiting, interrupted, stopping, background, approval;

        private Row(Map<?, ?> record) {
            id = text(record, "task_id");
            goal = text(record, "goal");
            status = text(record, "status");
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
    }

    public static final class Page {
        public final List<Row> rows;
        public final int total, waiting;
        public final long refreshMs;

        private Page(Map<?, ?> root, String owner, String filter, int offset) {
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
            mine.sort((a, b) -> Boolean.compare(b.waiting, a.waiting));
            boolean paged = root.containsKey("waiting_total");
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

    public static final class Detail {
        public final Row row;
        public final TaskCard.View card;
        public final List<String> steps, results;
        public final int done;
        public final String checkpoint, outcome, issue, usage, statusLine;
        public final boolean canStop, canDecide;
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
            canDecide = row.background && row.approval && Boolean.TRUE.equals(approval.get("pending"))
                    && !card.waitingSince.isEmpty() && !approvalPlan.isEmpty() && approvalDeadline > 0;
            steps = texts(record.get("subtasks"));
            results = texts(record.get("step_results") instanceof List
                    ? record.get("step_results") : record.get("results"));
            done = Math.min(steps.size(), count(record.get("current_subtask")));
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
            statusLine = state + (steps.isEmpty() ? "" : " · 已完成 " + done + " / " + steps.size() + " 步");
            outcome = text(record, "final_answer");
            String error = text(record, "error");
            issue = paused && uncertain ? (error + "\n工具可能已经执行，请先核对结果，避免重复操作。").trim() : error;
            usage = usageLine(record.get("task_usage"));
        }
    }

    public static Page page(String raw, String owner) {
        return page(raw, owner, "", 0);
    }

    public static Page page(String raw, String owner, String filter, int offset) {
        return new Page(object(raw), owner == null ? "" : owner,
                filter == null ? "" : filter, offset);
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
