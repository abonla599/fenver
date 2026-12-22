"""Native task writes must not be replayed under the currently selected account."""
from pathlib import Path


NATIVE = (Path(__file__).resolve().parents[2] / "android-native/app/src/main/java"
          / "xyz/fenever/assistant/nativeapp")


def test_task_mutations_use_scoped_transport_without_automatic_replay():
    api = (NATIVE / "Api.kt").read_text(encoding="utf-8")
    section = api.split("private val taskWriteTransport = ", 1)[1].split("/* 续播内核", 1)[0]
    transport = (NATIVE / "TaskWriteTransport.kt").read_text(encoding="utf-8")
    assert "TaskWriteTransport(client)" in section
    assert "taskWriteTransport.exchange(path, body, server, token, ::current)" in section
    assert ".followRedirects(false).followSslRedirects(false).retryOnConnectionFailure(false)" in transport
    assert "override fun isOneShot() = true" in transport
    assert '.method(method, if (method == "GET") null else oneShot)' in transport
    assert 'exchangeMethod(path, body, server, token, "POST", current)' in transport
    assert "Prefs.tokenFor(owner)" in section
    assert "TaskCenter.sameRequestScope(" in section
    assert "Request.Builder().url(server.trimEnd('/') + path)" in transport
    assert '.header("Authorization", "Bearer " + token)' in transport
    assert "if (!current()) changed()" in section
    assert "SessionRenew.reauthOnce(" not in section
    assert "SessionRenew" not in transport
    assert "response.code == 401" in section
    for name in ("startTask", "resumeTask", "decideTask", "stopTask", "answerTask"):
        method = section.split(f"suspend fun {name}(", 1)[1].split("suspend fun ", 1)[0]
        assert "owner: String" in method and "server: String" in method
        assert "taskWrite(" in method
        assert 'call("/v1/' not in method


def test_task_ui_carries_the_displayed_identity_and_origin():
    center = (NATIVE / "ui/TaskCenterUi.kt").read_text(encoding="utf-8")
    chat = (NATIVE / "ui/ChatUi.kt").read_text(encoding="utf-8")
    assert "key(identity) { TaskCenterContent(owner, server, identity, onRequireAuth) }" in center
    assert "val identity = Prefs.requestIdentity()" in center
    assert "fun current() = reads.isMounted() && Prefs.requestIdentity() == identity" in center
    assert "if (identity.owner != owner) return" in center
    assert "Api.startTask(target, requestId, provider, owner, server)" in center
    assert "Api.stopTask(task.row.id, owner, server)" in center
    assert "Api.resumeTask(task.row.id, task.checkpoint, owner, server)" in center
    assert "Api.decideTask(task.row.id, task.card.waitingSince, allow, owner, server)" in center
    assert "task.card.waitingSince, owner, server, task.row.background" in center
    card = (NATIVE / "ui/InlineTaskCardState.kt").read_text(encoding="utf-8")
    assert "TaskCardUi(identity.owner, identity.server, id, detail," in card
    assert "TaskCard.waitingTaskId(list, identity.owner)" in card
    assert "view.owner != identity.owner" in card
    assert "Api.answerTask(view.goal, view.taskId, text, view.waitingSince, owner, server," in chat
