from pathlib import Path
NATIVE = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp"


def test_mounted_inline_task_card_read_and_exact_rendered_question():
    chat = (NATIVE / "ui/ChatUi.kt").read_text(encoding="utf-8")
    vm = (NATIVE / "ui/InlineTaskCardViewModel.kt").read_text(encoding="utf-8")
    state = (NATIVE / "ui/InlineTaskCardState.kt").read_text(encoding="utf-8")
    api = (NATIVE / "Api.kt").read_text(encoding="utf-8")
    assert "remember(navigationStore) { InlineTaskCardViewModel.obtain(" in chat
    assert "val taskCard by taskCardVm.cardState" in chat and "var taskCard by" not in chat
    assert "cards.dispose()" in vm
    actions = (NATIVE / "ui/InlineTaskCardActions.kt").read_text(encoding="utf-8")
    tasks = (NATIVE / "TaskApi.kt").read_text(encoding="utf-8")
    ui = (NATIVE / "ui/InlineTaskCardUi.kt").read_text(encoding="utf-8")
    assert "InlineTaskCardActions(cards, Api.tasks(identity), Prefs::requestIdentity)" in vm
    assert "taskCardVm.actions.refresh(::hostCurrent, ::logoutIf401)" in chat
    assert "listRaw = tasks::listTasks" in actions and "detailRaw = tasks::getTask" in actions
    assert "read = { path, expected -> call(path, expectedIdentity = expected) }" in api
    assert 'read("/v1/tasks", identity)' in tasks and "read(path(taskId), identity)" in tasks
    assert "internal fun TaskWaitingCard(" in ui and "TaskWaitingCard(" in chat
    assert "activeRead === ticket && current(now())" in state
    assert "questionLease = same?.questionLease ?: Any()" in state
    assert "taskCards.edit(tc, t, Prefs.requestIdentity())" in chat
    assert "taskCardVm.actions.submit(tc, ::hostCurrent, ::logoutIf401)" in chat
    assert "cards.rendered(rendered, identityNow()) ?: return" in actions
    assert "now.questionLease === cur.questionLease" in actions
    assert "now.answerAttempt === attempt" in actions
    assert "tasks.answerTask(view.goal, view.taskId, text, view.waitingSince," in actions
    assert "answerTask(" not in state and "answerTask(" not in chat and "answerTask(" not in ui
