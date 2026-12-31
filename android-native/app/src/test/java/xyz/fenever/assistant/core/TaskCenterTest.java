package xyz.fenever.assistant.core;

import org.junit.Test;
import static org.junit.Assert.*;

public class TaskCenterTest {
    private static final String OWNER = "{\"user_id\":\"u\",\"task_id\":\"task-1\",";
    private static final String WAITING = OWNER + "\"status\":\"waiting_user\",\"background\":true,"
            + "\"waiting_since\":\"when\",\"can_resume\":true,\"resume_cursor\":{\"question\":\"哪一天？\"}}";


    private static TaskCenter.Detail reopen(String rows) {
        return TaskCenter.detail(OWNER + "\"background\":true,\"status\":\"completed\","
                + "\"steering\":{\"session_id\":\"s\",\"provider_id\":\"p\",\"attempt_id\":\"a\","
                + "\"followups\":[" + rows + "]}}", "u", "task-1");
    }

    private static final String SECOND = "{\"message_ref\":\"m2\",\"request_id\":\"r2\","
            + "\"status\":\"included\",\"replayed\":false}";

    @Test public void reopeningPrioritizesUnconfirmedThenLatestSubmissionEvenWhenRowsReversed() {
        String first = SECOND.replace("m2", "m1").replace("r2", "r1").replace("included", "recorded");
        java.util.List<TaskCenter.Followup> sent = java.util.Arrays.asList(
                new TaskCenter.Followup("task-1", "s", "p", "a", "m1", "r1", "recorded"),
                new TaskCenter.Followup("task-1", "s", "p", "a", "m2", "r2", "unknown"));
        assertTrue(reopen(first).followupLine(sent).contains("结果未确认"));
        for (String invalid : new String[]{SECOND + "," + SECOND, SECOND.replace("r2", "other"),
                SECOND.replace("m2", "other"), SECOND.replace("false", "\"false\""),
                SECOND.replace("included", "completed")}) {
            assertTrue(reopen(invalid).followupLine(sent).contains("结果未确认"));
        }
        assertTrue(reopen(SECOND + "," + first).followupLine(sent).contains("已纳入"));
        assertTrue(reopen(first).followupLine(sent).contains("已纳入"));
        assertEquals("", reopen(SECOND).followupLine(java.util.Collections.emptyList()));
    }

    @Test public void olderPendingStillWinsAndUnrelatedTargetsStayHidden() {
        java.util.List<TaskCenter.Followup> sent = java.util.Arrays.asList(
                new TaskCenter.Followup("task-1", "s", "p", "a", "m2", "r2", "unknown"),
                new TaskCenter.Followup("task-1", "s", "p", "a", "m3", "r3", "recorded"));
        assertTrue(reopen("").followupLine(sent).contains("结果未确认"));
        assertTrue(reopen(SECOND).followupLine(sent).contains("补充已记录"));
        assertEquals("", reopen(SECOND).followupLine(java.util.Arrays.asList(
                new TaskCenter.Followup("other", "s", "p", "a", "m2", "r2", "unknown"),
                new TaskCenter.Followup("task-1", "other", "p", "a", "m2", "r2", "unknown"),
                new TaskCenter.Followup("task-1", "s", "other", "a", "m2", "r2", "unknown"),
                new TaskCenter.Followup("task-1", "s", "p", "other", "m2", "r2", "unknown"))));
    }

    @Test public void linkedTaskDeliveryUsesOnlyExplicitReceiptAndKeepsTaskOutcome() {
        String linked = OWNER + "\"status\":\"completed\",\"background\":true,"
                + "\"final_answer\":\"synthetic result\",\"steering\":{\"session_id\":\"s\"}";
        String ref = "\"22222222-2222-5222-8222-222222222222\"";
        String[][] cases = {
                {"pending", "null", "结果待写入相关聊天，可先在这里查看。"},
                {"published", ref, "结果已写入相关聊天。"},
                {"session_missing", "null", "相关聊天已不可用，结果保留在此。"},
                {"conflict", "null", "聊天送达未确认，结果保留在此。"},
                {"too_large", "null", "结果太长，未写入聊天，可在这里查看。"},
                {"capacity", "null", "聊天记录已达上限，结果保留在此。"},
                {"not_ready", "null", "结果未确认写入聊天。"},
                {"published", "null", ""},
                {"pending", ref, ""},
                {"future", "null", ""}
        };
        for (String[] value : cases) {
            String raw = linked + ",\"result_publication\":{\"status\":\"" + value[0]
                    + "\",\"message_ref\":" + value[1] + "}}";
            TaskCenter.Detail result = TaskCenter.detail(raw, "u", "task-1");
            assertEquals(value[2], result.publicationLine);
            assertEquals("pending".equals(value[0]) && !value[2].isEmpty(), result.publicationPending);
            assertEquals("completed", result.row.status);
            assertEquals("synthetic result", result.outcome);
        }
        String pending = linked + ",\"result_publication\":{\"status\":\"pending\",\"message_ref\":null}}";
        for (String raw : new String[]{linked + "}", pending.replace("\"session_id\":\"s\"", "\"session_id\":\"\""),
                pending.replace("\"completed\"", "\"running\""),
                pending.replace("\"final_answer\":\"synthetic result\"", "\"final_answer\":\"\""),
                pending.replace("\"background\":true", "\"background\":false")}) {
            TaskCenter.Detail result = TaskCenter.detail(raw, "u", "task-1");
            assertEquals("", result.publicationLine);
            assertFalse(result.publicationPending);
        }
    }

    @Test public void taskMutationScopeRequiresSameOwnerServerAndToken() {
        assertTrue(TaskCenter.sameRequestScope("a", "https://one", "old", "a", "https://one", "old"));
        assertFalse(TaskCenter.sameRequestScope("a", "https://one", "old", "b", "https://one", "old"));
        assertFalse(TaskCenter.sameRequestScope("a", "https://one", "old", "a", "https://two", "old"));
        assertFalse(TaskCenter.sameRequestScope("a", "https://one", "old", "a", "https://one", "new"));
        assertFalse(TaskCenter.sameRequestScope("a", "https://one", "", "a", "https://one", ""));
        assertFalse(TaskCenter.sameRequestScope("", "https://one", "old", "", "https://one", "old"));
    }

    @Test public void legacyServerFiltersAndPagesAfterOwnerIsolation() {
        StringBuilder raw = new StringBuilder("{\"tasks\":[");
        // A legacy admin listing can contain other users, so count and page only mine.
        raw.append(WAITING);
        raw.append(",{\"user_id\":\"someone-else\",\"task_id\":\"private\",\"status\":\"waiting_user\"}");
        for (int i = 0; i < 25; i++) {
            raw.append(",{\"user_id\":\"u\",\"task_id\":\"done-").append(i)
                    .append("\",\"status\":\"completed\"}");
        }
        raw.append(",{\"user_id\":\"u\",\"task_id\":\"running\",\"status\":\"running\"}");
        raw.append(",{\"user_id\":\"u\",\"task_id\":\"interrupted\",\"status\":\"running\",\"interrupted_by_restart\":true}");
        raw.append(",{\"user_id\":\"u\",\"task_id\":\"unknown\",\"status\":\"unrecognized\"}");
        raw.append(",{\"user_id\":\"u\",\"task_id\":\"wrong-shape\",\"status\":123}");
        raw.append(",{\"user_id\":123,\"task_id\":\"bad-owner\",\"status\":\"waiting_user\"}");
        raw.append(",{\"user_id\":\"u\",\"status\":\"waiting_user\"}");
        raw.append(",false");
        raw.append("],\"total\":999}");
        String list = raw.toString();
        TaskCenter.Page first = TaskCenter.page(list, "u", "completed", 0);
        assertEquals(25, first.total);
        assertEquals(20, first.rows.size());
        assertEquals(1, first.waiting);
        assertEquals(3000L, first.refreshMs);
        TaskCenter.Page next = TaskCenter.page(list, "u", "completed", 20);
        assertEquals(5, next.rows.size());
        assertEquals("done-20", next.rows.get(0).id);
        assertTrue(TaskCenter.page(list, "u", "completed", Integer.MAX_VALUE).rows.isEmpty());
        assertEquals(20, TaskCenter.page(list, "u", "completed", -4).rows.size());
        assertEquals("running", TaskCenter.page(list, "u", "running", 0).rows.get(0).id);
        assertEquals(1, TaskCenter.page(list, "u", "running", 0).total);
        assertEquals("interrupted", TaskCenter.page(list, "u", "interrupted", 0).rows.get(0).id);
        assertEquals("task-1", TaskCenter.page(list, "u", "waiting_user", 0).rows.get(0).id);
        assertTrue(TaskCenter.page(list, "", "waiting_user", 0).rows.isEmpty());
        assertEquals(0, TaskCenter.page(list, "", "waiting_user", 0).waiting);
        assertEquals(0, TaskCenter.page(list, "u", "no-such-state", 0).total);
        assertEquals(30, TaskCenter.page(list, "u").total);
    }

    @Test public void modernServerPageIsNotFilteredOrSlicedAgain() {
        String raw = "{\"tasks\":[" + WAITING + "],\"total\":43,\"waiting_total\":7}";
        // The server owns filtering/paging. Do not reapply either to its one page.
        TaskCenter.Page page = TaskCenter.page(raw, "u", "completed", 20);
        assertEquals(43, page.total);
        assertEquals(7, page.waiting);
        assertEquals(1, page.rows.size());
        assertEquals("task-1", page.rows.get(0).id);
        assertThrows(IllegalArgumentException.class, () -> TaskCenter.page("{\"tasks\":{}}", "u", "", 0));
    }

    @Test public void ownerOnlyAndSelectionSurvivesReordering() {
        String running = "{\"task_id\":\"task-2\",\"user_id\":\"u\",\"status\":\"running\"}";
        String other = "{\"task_id\":\"other\",\"user_id\":\"v\",\"status\":\"waiting_user\"}";
        String raw = "{\"tasks\":[" + other + "," + running + "," + WAITING + "],\"total\":3}";
        TaskCenter.Page page = TaskCenter.page(raw, "u");
        assertEquals(2, page.total);
        assertEquals(1, page.waiting);
        assertEquals("task-1", page.selected("gone"));
        assertEquals("task-2", page.selected("task-2"));
        assertEquals(3000L, page.refreshMs);
        assertTrue(TaskCenter.page(raw, "").rows.isEmpty());
        assertThrows(IllegalArgumentException.class, () -> TaskCenter.detail(WAITING, "u", "wrong"));
        assertThrows(IllegalArgumentException.class, () -> TaskCenter.detail(WAITING, "v", "task-1"));
    }

    @Test public void activitySortPreservesModernServerOrderAndLegacyScope() {
        String completed = "{\"user_id\":\"u\",\"task_id\":\"done\",\"status\":\"completed\","
                + "\"created_at\":\"2026-12-01T00:00:00\",\"updated_at\":\"2026-12-03T00:00:00\"}";
        String waiting = "{\"user_id\":\"u\",\"task_id\":\"wait\",\"status\":\"waiting_user\","
                + "\"created_at\":\"2026-12-02T00:00:00\"}";
        String interrupted = "{\"user_id\":\"u\",\"task_id\":\"interrupted\",\"status\":\"running\","
                + "\"interrupted_by_restart\":true}";
        String unknown = "{\"user_id\":\"u\",\"task_id\":\"unknown\",\"status\":\"future\"}";
        String privateRow = waiting.replace("\"u\"", "\"other\"");
        String list = completed + "," + waiting + "," + interrupted + "," + unknown + "," + privateRow;
        TaskCenter.Page modern = TaskCenter.page("{\"tasks\":[" + list + "],\"total\":4,"
                + "\"waiting_total\":1,\"activity_sort\":\"updated\"}", "u", "", 0, "updated");
        assertTrue(modern.activitySortApplied);
        assertEquals("done", modern.rows.get(0).id);
        assertEquals("已完成", modern.rows.get(0).activitySection());
        assertEquals("处理中", modern.rows.get(1).activitySection());
        assertEquals("未完成", modern.rows.get(2).activitySection());
        assertEquals("其他", modern.rows.get(3).activitySection());
        assertEquals("2026-12-03T00:00:00", modern.rows.get(0).updatedAt);
        assertEquals("", modern.rows.get(1).updatedAt);
        assertEquals(4, modern.rows.size());

        TaskCenter.Page legacy = TaskCenter.page("{\"tasks\":[" + list + "]}", "u", "", 0, "status");
        assertTrue(legacy.activitySortApplied);
        assertEquals("wait", legacy.rows.get(0).id);
        assertEquals("done", legacy.rows.get(1).id);
        TaskCenter.Page oldPaged = TaskCenter.page("{\"tasks\":[" + list + "],\"total\":4,\"waiting_total\":1}",
                "u", "", 0, "updated");
        assertFalse(oldPaged.activitySortApplied);
        assertEquals("wait", oldPaged.rows.get(0).id);
    }

    @Test public void supplementIsOnlyOfferedForExplicitBoundRunningCapability() {
        String active = OWNER + "\"status\":\"running\",\"background\":true,"
                + "\"steering\":{\"accepts_input\":true,\"session_id\":\"s\",\"provider_id\":\"p\",\"attempt_id\":\"a\"}}";
        assertTrue(TaskCenter.detail(active, "u", "task-1").canSupplement);
        assertEquals("s", TaskCenter.detail(active, "u", "task-1").steeringSessionId);
        assertFalse(TaskCenter.detail(active.replace("\"accepts_input\":true", "\"accepts_input\":false"),
                "u", "task-1").canSupplement);
        assertFalse(TaskCenter.detail(active.replace("\"session_id\":\"s\"", "\"session_id\":\"\""),
                "u", "task-1").canSupplement);
        assertFalse(TaskCenter.detail(active.replace("\"running\"", "\"waiting_user\""),
                "u", "task-1").canSupplement);
        assertFalse(TaskCenter.detail(active.replace("\"background\":true", "\"background\":false"),
                "u", "task-1").canSupplement);
        assertFalse(TaskCenter.detail(active.replace("\"background\":true", "\"background\":true,\"stop_requested\":true"),
                "u", "task-1").canSupplement);
    }

    @Test public void questionIsScopedAndPageTotalsArePreserved() {
        String raw = "{\"tasks\":[" + WAITING + "],\"total\":43,\"waiting_total\":7}";
        TaskCenter.Page page = TaskCenter.page(raw, "u");
        assertEquals(43, page.total);
        assertEquals(7, page.waiting);
        assertEquals(10000L, page.refreshMs);
        TaskCenter.Detail task = TaskCenter.detail(WAITING, "u", "task-1");
        assertTrue(task.card.canAnswer && task.canStop && task.row.background);
        assertTrue(TaskCard.isBackground(WAITING));
        assertEquals("哪一天？", task.card.question);
        assertEquals("when", task.card.waitingSince);
        assertTrue(task.checkpoint.isEmpty());
    }

    @Test public void pollingSnapshotKeepsOnlyTheSameAnswerQuestion() {
        TaskCenter.Detail initial = TaskCenter.detail(WAITING, "u", "task-1");
        TaskCenter.Detail refresh = TaskCenter.detail(WAITING, "u", "task-1");
        assertNotSame(initial, refresh);
        assertTrue(initial.sameAnswerQuestion(refresh));
        assertFalse(initial.sameAnswerQuestion(TaskCenter.detail(
                WAITING.replace("when", "later"), "u", "task-1")));
        assertFalse(initial.sameAnswerQuestion(TaskCenter.detail(
                WAITING.replace("true,\"resume_cursor", "false,\"resume_cursor"), "u", "task-1")));
        assertFalse(initial.sameAnswerQuestion(TaskCenter.detail(
                WAITING.replace("task-1", "task-2"), "u", "task-2")));
        assertFalse(initial.sameAnswerQuestion(null));
    }

    @Test public void approvalRequiresItsOwnDecisionAndCannotTakeAChatReply() {
        String raw = OWNER + "\"background\":true,\"status\":\"waiting_user\",\"waiting_since\":\"now\","
                + "\"can_resume\":true,\"approval\":{\"pending\":true,\"plan_summary\":\"计算\","
                + "\"expires_at\":1234.5}}";
        TaskCenter.Detail request = TaskCenter.detail(raw, "u", "task-1");
        assertTrue(request.canDecide && request.row.approval && !request.card.canAnswer);
        assertEquals("计算", request.approvalPlan);
        assertEquals(1234500L, request.approvalDeadline);
        assertFalse(TaskCenter.detail(raw.replace("\"pending\":true", "\"pending\":false"),
                "u", "task-1").canDecide);
        assertFalse(TaskCenter.detail(raw.replace("\"now\"", "\"\""), "u", "task-1").canDecide);
        String rows = "{\"tasks\":[" + OWNER + "\"status\":\"waiting_user\",\"awaiting_approval\":true},"
                + WAITING.replace("task-1", "task-2") + "]}";
        assertEquals("task-2", TaskCard.waitingTaskId(rows, "u"));
        assertEquals("等待授权", TaskCenter.page(rows, "u").rows.get(0).label);
    }

    @Test public void partialResultsAreNotACompletedTask() {
        String raw = OWNER + "\"background\":true,\"status\":\"running\",\"interrupted_by_restart\":true,"
                + "\"phase\":\"step\",\"checkpoint_id\":\"run-2\",\"subtasks\":[\"甲\",\"乙\"],"
                + "\"current_subtask\":1,\"step_results\":[\"一\"],\"task_usage\":{\"calls\":2,"
                + "\"total_tokens\":24,\"credits\":null,\"unknown_usage\":1}}";
        TaskCenter.Detail task = TaskCenter.detail(raw, "u", "task-1");
        assertEquals(1, task.done);
        assertEquals("一", task.results.get(0));
        assertEquals("run-2", task.checkpoint);
        assertTrue(task.canStop && !task.row.running);
        assertTrue(task.statusLine.contains("已中断") && task.statusLine.contains("1 / 2"));
        assertTrue(task.usage.contains("已知 24") && task.usage.contains("部分用量未知"));
        assertEquals(0L, TaskCenter.page("{\"tasks\":[" + raw + "]}", "u").refreshMs);
        for (String phase : new String[] {"tool", "answer"}) {
            TaskCenter.Detail unsure = TaskCenter.detail(raw.replace("\"step\"", "\"" + phase + "\""),
                    "u", "task-1");
            assertTrue(unsure.checkpoint.isEmpty() && unsure.issue.contains("先核对"));
        }
    }

    @Test public void olderRecordsAndMissingMetadataStayReadable() {
        String raw = OWNER + "\"status\":\"completed\",\"subtasks\":[\"步骤\"],"
                + "\"results\":[\"回答\"],\"current_subtask\":1,\"final_answer\":\"汇总\"}";
        TaskCenter.Detail task = TaskCenter.detail(raw, "u", "task-1");
        assertEquals("回答", task.results.get(0));
        assertEquals("汇总", task.outcome);
        assertFalse(task.canStop || task.card.visible || task.row.background);
        assertTrue(task.usage.isEmpty() && task.checkpoint.isEmpty());
        assertEquals("task-1", TaskCenter.acceptedId(raw));
        assertThrows(IllegalArgumentException.class, () -> TaskCenter.acceptedId("{}"));
        assertThrows(IllegalArgumentException.class, () -> TaskCenter.page("[]", "u"));
    }
    @Test public void detailShowsUnknownForMissingOrInvalidStepCursor() {
        String prefix = OWNER + "\"status\":\"running\",\"subtasks\":[\"a\",\"b\"],\"step_results\":[\"result\"]";
        for (String value : new String[] {"", ",\"current_subtask\":null", ",\"current_subtask\":-1",
                ",\"current_subtask\":1.5", ",\"current_subtask\":3", ",\"current_subtask\":false",
                ",\"current_subtask\":\"\""}) {
            TaskCenter.Detail d = TaskCenter.detail(prefix + value + "}", "u", "task-1");
            assertEquals(-1, d.done);
            assertTrue(d.statusLine.contains("步骤进度尚未确认"));
            assertEquals("result", d.results.get(0));
        }
        for (String v : new String[] {"1", "\"1\""}) {
            TaskCenter.Detail d = TaskCenter.detail(prefix + ",\"current_subtask\":" + v + "}", "u", "task-1");
            assertEquals(1, d.done);
            assertTrue(d.statusLine.endsWith("已完成 1 / 2 步"));
        }
        assertEquals(2, TaskCenter.detail(prefix + ",\"current_subtask\":2}", "u", "task-1").done);
    }
}
