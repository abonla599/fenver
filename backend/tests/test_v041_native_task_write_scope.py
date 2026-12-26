"""Native task writes must not be replayed under the currently selected account."""
from pathlib import Path


NATIVE = (Path(__file__).resolve().parents[2] / "android-native/app/src/main/java"
          / "xyz/fenever/assistant/nativeapp")


def test_task_mutations_use_scoped_transport_without_automatic_replay():
    api = (NATIVE / "Api.kt").read_text(encoding="utf-8")
    section = api.split("private val taskWriteTransport = ", 1)[1].split("/* 续播内核", 1)[0]
    transport = (NATIVE / "TaskWriteTransport.kt").read_text(encoding="utf-8")
    assert "TaskWriteTransport(client)" in section
    assert "taskWriteTransport.exchange(path, body, identity.server, captured.token, ::current)" in section
    assert "write = ::taskWrite" in api
    assert ".followRedirects(false).followSslRedirects(false).retryOnConnectionFailure(false)" in transport
    assert "override fun isOneShot() = true" in transport
    assert '.method(method, if (method == "GET") null else oneShot)' in transport
    assert 'exchangeMethod(path, body, server, token, "POST", current)' in transport
    assert "val captured = Prefs.latestRenewalScope(identity) ?: changed()" in section
    assert "fun current() = Prefs.renewalCurrent(captured)" in section
    assert "if (identity.server.isBlank()) changed()" in section
    prefs = (NATIVE / "Prefs.kt").read_text(encoding="utf-8")
    capture = prefs.split("fun latestRenewalScope(", 1)[1].split("fun renewalScope(", 1)[0]
    assert "identity != requestIdentity() || identity.owner.isEmpty()" in capture
    assert "currentToken.isNotEmpty()" in capture
    current = prefs.split("fun renewalCurrent(", 1)[1].split("fun renewalSecret(", 1)[0]
    assert "scope.identity == requestIdentity()" in current
    assert "tokenFor(scope.identity.owner) == scope.token" in current
    assert "Request.Builder().url(server.trimEnd('/') + path)" in transport
    assert '.header("Authorization", "Bearer " + token)' in transport
    assert "if (!current()) changed()" in section
    assert "SessionRenew.reauthOnce(" not in section
    assert "SessionRenew" not in transport
    assert "response.code == 401" in section
    tasks = (NATIVE / "TaskApi.kt").read_text(encoding="utf-8")
    assert "val identity: RenewalIdentity" in tasks
    for name in ("startTask", "resumeTask", "decideTask", "stopTask", "answerTask"):
        method = tasks.split(f"suspend fun {name}(", 1)[1].split("suspend fun ", 1)[0]
        assert "write(" in method and ", identity)" in method
        assert 'call("/v1/' not in method and "read(" not in method


def test_task_ui_carries_the_displayed_identity_and_origin():
    center = (NATIVE / "ui/TaskCenterUi.kt").read_text(encoding="utf-8")
    actions = (NATIVE / "ui/InlineTaskCardActions.kt").read_text(encoding="utf-8")
    assert "key(identity, taskSessionId) { TaskCenterContent(identity, onRequireAuth, onScrollTop, taskSessionId, onSupplement) }" in center
    assert "val identity = Prefs.requestIdentity()" in center
    assert "fun current() = reads.isMounted() && Prefs.requestIdentity() == identity" in center
    assert "if (identity.owner != owner) return" in center
    assert "val tasks = remember(identity) { Api.tasks(identity) }" in center
    assert "TaskCenterReadRepository(identity.owner, tasks::taskPage, tasks::getTask, tasks::taskActivityPage)" in center
    assert "tasks.startTask(request.goal, request.requestId, request.provider, request.sessionId)" in center
    assert "tasks.stopTask(task.row.id)" in center
    assert "tasks.resumeTask(task.row.id, task.checkpoint)" in center
    assert "tasks.decideTask(task.row.id, task.card.waitingSince, allow)" in center
    assert "task.card.waitingSince, task.row.background" in center
    card = (NATIVE / "ui/InlineTaskCardState.kt").read_text(encoding="utf-8")
    assert "TaskCardUi(identity.owner, identity.server, id, detail," in card
    assert "TaskCard.waitingTaskId(list, identity.owner)" in card
    assert "view.owner != identity.owner" in card
    assert "require(cards.identity == tasks.identity)" in actions
    assert "tasks.answerTask(view.goal, view.taskId, text, view.waitingSince," in actions
