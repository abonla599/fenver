from pathlib import Path
NATIVE = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp"


def test_mounted_inline_task_card_read_and_exact_rendered_question():
    chat = (NATIVE / "ui/ChatUi.kt").read_text()
    vm = (NATIVE / "ui/InlineTaskCardViewModel.kt").read_text()
    state = (NATIVE / "ui/InlineTaskCardState.kt").read_text()
    api = (NATIVE / "Api.kt").read_text()
    assert "remember(navigationStore) { InlineTaskCardViewModel.obtain(" in chat
    assert "val taskCard by taskCardVm.cardState" in chat and "var taskCard by" not in chat
    assert "cards.dispose()" in vm
    assert "Api.listTasks(taskCardVm.identity)" in chat
    assert "Api.getTask(it, taskCardVm.identity)" in chat
    assert 'call("/v1/tasks", expectedIdentity = identity)' in api
    assert 'call("/v1/tasks/" + enc(taskId), expectedIdentity = identity)' in api
    assert "activeRead === ticket && current(now())" in state
    assert "questionLease = same?.questionLease ?: Any()" in state
    assert "taskCards.edit(tc, t, Prefs.requestIdentity())" in chat
    assert "taskCards.rendered(rendered, Prefs.requestIdentity()) ?: return" in chat
    assert "now.questionLease !== cur.questionLease" in chat
    assert "Api.answerTask(view.goal, view.taskId, text, view.waitingSince, owner, server," in chat
    assert "Api.answerTask" not in state
