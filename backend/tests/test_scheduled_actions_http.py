"""Real protected API and actual streamed proposal tool path, synthetic only."""
from datetime import datetime, timedelta, timezone
import json
import uuid

from app import main
from app.core import scheduled_actions as sa, stream_events, streaming
from app.session.session_store import SessionStore
from app.tools.executor import execute_tool_detailed


def _id():
    return str(uuid.uuid4())


def test_real_chat_proposal_confirmation_and_due_reply(client, enforced, monkeypatch, tmp_path):
    owner, foreign = enforced("定时属主"), enforced("定时旁人")
    uid = client.get("/v1/auth/me", headers=owner).json()["user_id"]
    now = [datetime(2030, 1, 1, tzinfo=timezone.utc)]
    actions = sa.ScheduledActions(str(tmp_path / "actions.json"), clock=lambda: now[0])
    sessions = SessionStore(str(tmp_path / "sessions.json"))
    monkeypatch.setattr(sa, "service", lambda: actions)
    monkeypatch.setattr(main, "sessions_store", sessions)
    monkeypatch.setattr(main, "USE_PIPELINE", True)
    sid = client.post("/v1/sessions", headers=owner).json()["session_id"]

    def synthetic_stream(*args, **kwargs):
        assert "propose_scheduled_action" in [row["function"]["name"] for row in kwargs["tools"]]
        outcome = execute_tool_detailed("propose_scheduled_action", {
            "kind": "reminder", "title": "真实待确认计划", "text": "测试提醒",
            "due_at": (now[0] + timedelta(minutes=5)).isoformat()}, user_id=kwargs["user_id"])
        assert outcome.ok
        yield stream_events.content_frame("请确认这项提醒计划。")

    monkeypatch.setattr(streaming, "stream_chat_events", synthetic_stream)
    response = client.post("/v1/chat/stream", headers=owner,
                           json={"messages": [{"role": "user", "content": "提醒我测试"}],
                                 "session_id": sid})
    assert response.status_code == 200, response.text
    frames = [json.loads(line[6:]) for line in response.text.splitlines()
              if line.startswith("data: ")]
    assert frames[-1]["type"] == "done"
    assert client.get("/v1/automations", headers=owner).json()["automations"] == []
    prop_path = f"/v1/automations/proposals?session_id={sid}"
    proposals = client.get(prop_path, headers=owner).json()["proposals"]
    assert len(proposals) == 1 and proposals[0]["status"] == "pending"
    prop = proposals[0]
    assert prop["assistant_message_id"] == frames[0]["message_id"]
    assert client.get(prop_path, headers=foreign).status_code == 404
    assert client.get(prop_path, headers={"Authorization": "Bearer boot-token"}).status_code == 404
    path = f"/v1/automations/proposals/{prop['proposal_id']}/confirm"
    confirm = {"expected_user_id": uid, "session_id": sid, "decision": "allow"}
    assert client.post(path, headers=foreign,
                       json={**confirm, "expected_user_id": client.get("/v1/auth/me", headers=foreign).json()["user_id"]}).status_code == 404
    assert client.post(path, headers=owner, json={**confirm, "expected_user_id": "wrong"}).status_code == 409
    approved = client.post(path, headers=owner, json=confirm)
    assert approved.status_code == 202 and approved.json()["status"] == "confirmed"
    aid = approved.json()["automation_id"]
    assert client.post(path, headers=owner, json=confirm).json()["replayed"]
    detail = f"/v1/automations/{aid}"
    assert client.get(detail, headers=foreign).status_code == 404
    assert client.get(detail, headers=owner).json()["confirmation_delivery"]["status"] == "published"
    now[0] += timedelta(minutes=5)
    # The real scheduler service runs without a client listener.
    actions.run_due(sessions, lambda user: user == uid)
    row = client.get(detail, headers=owner).json()
    assert row["status"] == "completed" and row["last_run"]["notified"]
    history = client.get("/v1/sessions/" + sid, headers=owner).json()["messages"]
    notices = [m for m in history if m.get("automation_id") == aid]
    assert len(notices) == 2 and notices[-1]["content"] == "提醒：测试提醒"


def test_manual_run_http_replays_exact_receipt_and_default_monitor_disabled(client, enforced,
                                                                          monkeypatch, tmp_path):
    owner = enforced("手动执行属主")
    uid = client.get("/v1/auth/me", headers=owner).json()["user_id"]
    now = datetime(2030, 1, 1, tzinfo=timezone.utc)
    actions = sa.ScheduledActions(str(tmp_path / "actions.json"), clock=lambda: now)
    sessions = SessionStore(str(tmp_path / "sessions.json"))
    monkeypatch.setattr(sa, "service", lambda: actions)
    monkeypatch.setenv("FENVER_SCHEDULED_SEARCH_ENABLED", "0")
    monkeypatch.setattr(main, "sessions_store", sessions)
    sid = sessions.create("model", uid)["session_id"]
    url = "/v1/automations/proposals"
    body = {"request_id": _id(), "session_id": sid, "kind": "reminder", "title": "test",
            "text": "synthetic reminder", "due_at": (now + timedelta(minutes=10)).isoformat(),
            "interval_minutes": 30}
    disabled = {**body, "request_id": _id(), "kind": "search_monitor", "interval_minutes": 60,
                "query": "synthetic", "match_text": "synthetic", "source": "bocha"}
    assert client.post(url, headers=owner, json=disabled).status_code == 409
    prop = client.post(url, headers=owner, json=body)
    assert prop.status_code == 202
    path = url + f"/{prop.json()['proposal_id']}/confirm"
    accepted = client.post(path, headers=owner, json={"expected_user_id": uid, "session_id": sid, "decision": "allow"})
    aid = accepted.json()["automation_id"]
    state = f"/v1/automations/{aid}/state"
    run = {"expected_user_id": uid, "session_id": sid, "action": "run_now", "request_id": _id(),
           "expected_revision": 0, "expected_state": "active"}
    first = client.post(state, headers=owner, json=run)
    second = client.post(state, headers=owner, json=run)
    assert first.status_code == second.status_code == 200
    assert first.json()["manual_run"] == second.json()["manual_run"]
    assert second.json()["replayed"] and second.json()["runs_started"] == 0
    assert second.json()["manual_runs_started"] == 1
    assert second.json()["next_run_at"] == first.json()["next_run_at"]
    assert first.json()["manual_run"]["request_id"] == run["request_id"]
    edit = {"expected_user_id": uid, "session_id": sid, "expected_revision": 0,
            "request_id": _id(), "config": {"kind": "reminder", "title": "changed",
            "text": "synthetic reminder", "due_at": (now + timedelta(minutes=10)).isoformat(),
            "recurrence": "periodic", "interval_minutes": 30, "timezone": "UTC",
            "notification_enabled": False}}
    endpoint = f"/v1/automations/{aid}/edit"
    saved = client.post(endpoint, headers=owner, json=edit)
    assert saved.status_code == 200 and saved.json()["revision"] == 1
    assert saved.json()["next_run_at"] == first.json()["next_run_at"]
    assert not saved.json()["notification_enabled"]
    assert client.post(endpoint, headers=owner, json=edit).json()["replayed"]
    assert client.post(endpoint, headers=owner, json={**edit, "request_id": _id()}).status_code == 409
    replay_after_edit = client.post(state, headers=owner, json=run)
    assert replay_after_edit.status_code == 200
    assert replay_after_edit.json()["manual_run"] == first.json()["manual_run"]
    assert replay_after_edit.json()["revision"] == 1
    assert client.post(state, headers=owner, json={**run, "request_id": _id()}).status_code == 412
    assert client.get(f"/v1/automations/{aid}", headers=owner).json()["manual_runs_started"] == 1



def test_manual_configuration_capability_and_proposal_confirm_real_route(client, enforced, monkeypatch, tmp_path):
    from app.core import search_keys
    owner, foreign = enforced("手工计划属主"), enforced("手工计划旁人")
    uid = client.get("/v1/auth/me", headers=owner).json()["user_id"]
    now = datetime(2030, 1, 1, tzinfo=timezone.utc)
    actions = sa.ScheduledActions(str(tmp_path / "actions.json"), clock=lambda: now)
    sessions = SessionStore(str(tmp_path / "sessions.json"))
    monkeypatch.setattr(sa, "service", lambda: actions)
    monkeypatch.setattr(main, "sessions_store", sessions)
    sid = sessions.create("model", uid)["session_id"]
    capability = "/v1/automations/capabilities"
    monkeypatch.setenv("FENVER_SCHEDULED_SEARCH_ENABLED", "0")
    assert client.get(capability).status_code == 401
    default = client.get(capability, headers=owner).json()
    assert default["reminder"] is True
    assert default["search_sources"] == [] and default["delivery"] == "related_chat"
    monkeypatch.setenv("FENVER_SCHEDULED_SEARCH_ENABLED", "1")
    monkeypatch.setenv("FENVER_SCHEDULED_SEARCH_OWNER_DAILY_CAP", "7")
    monkeypatch.setattr(search_keys, "get", lambda source: "fixture-provider-key" if source == "tavily" else None)
    config = client.get(capability, headers=owner).json()
    assert config["search_sources"] == ["tavily"] and config["daily_search_cap"] == 7
    assert "fixture-provider-key" not in json.dumps(config)
    assert set(config["recurrences"]) == sa.RULES
    # No real search is invoked by either capability discovery or proposal drafting.
    body = {"expected_user_id": uid, "request_id": _id(), "session_id": sid,
            "kind": "reminder", "title": "手工复习提醒", "text": "复习",
            "due_at": (now + timedelta(hours=1)).isoformat(),
            "recurrence": "once", "timezone": "UTC", "notification_enabled": False, "max_runs": 1}
    path = "/v1/automations/proposals"
    assert client.post(path, headers=owner, json={**body, "expected_user_id": "wrong"}).status_code == 409
    assert client.post(path, headers=foreign, json={**body, "expected_user_id":
        client.get("/v1/auth/me", headers=foreign).json()["user_id"]}).status_code == 404
    first = client.post(path, headers=owner, json=body)
    assert first.status_code == 202, first.text
    pending = first.json()
    assert pending["session_id"] == sid and pending["assistant_message_id"] is None
    assert pending["status"] == "pending" and pending["automation_id"] is None
    assert pending["request_id"] == body["request_id"]
    assert client.post(path, headers=owner, json=body).json() == pending
    assert client.get("/v1/automations", headers=owner).json()["automations"] == []
    confirm = path + "/" + pending["proposal_id"] + "/confirm"
    decision = {"expected_user_id": uid, "session_id": sid, "decision": "allow"}
    accepted = client.post(confirm, headers=owner, json=decision)
    assert accepted.status_code == 202 and accepted.json()["status"] == "confirmed"
    aid = accepted.json()["automation_id"]
    assert client.post(confirm, headers=owner, json=decision).json()["replayed"]
    row = client.get("/v1/automations/" + aid, headers=owner).json()
    assert row["notification_enabled"] is False and row["session_id"] == sid and row["runs_started"] == 0


def test_model_proposal_cannot_follow_client_rewritten_assistant_message(client, enforced, monkeypatch, tmp_path):
    owner = enforced("计划锚点属主")
    uid = client.get("/v1/auth/me", headers=owner).json()["user_id"]
    clock = lambda: datetime(2030, 1, 1, tzinfo=timezone.utc)
    actions = sa.ScheduledActions(str(tmp_path / "actions.json"), clock=clock)
    sessions = SessionStore(str(tmp_path / "sessions.json"))
    monkeypatch.setattr(sa, "service", lambda: actions)
    monkeypatch.setattr(main, "sessions_store", sessions)
    monkeypatch.setattr(main, "USE_PIPELINE", True)

    def synthetic_stream(*args, **kwargs):
        result = execute_tool_detailed("propose_scheduled_action", {
            "kind": "reminder", "title": "真实提议", "text": "合成测试提醒",
            "due_at": (clock() + timedelta(minutes=5)).isoformat()}, user_id=kwargs["user_id"])
        assert result.ok
        yield stream_events.content_frame("请确认原方案。")

    monkeypatch.setattr(streaming, "stream_chat_events", synthetic_stream)
    for mode in ("edited", "recreated", "duplicate", "unchanged"):
        sid = client.post("/v1/sessions", headers=owner).json()["session_id"]
        response = client.post("/v1/chat/stream", headers=owner, json={
            "messages": [{"role": "user", "content": "测试提醒"}], "session_id": sid})
        assert response.status_code == 200
        list_path = f"/v1/automations/proposals?session_id={sid}"
        proposal = client.get(list_path, headers=owner).json()["proposals"][0]
        history_path = f"/v1/sessions/{sid}"
        messages = client.get(history_path, headers=owner).json()["messages"]
        original = messages[-1]
        assert original["message_id"] == proposal["assistant_message_id"]
        assert original["created_at"] and original["message_ref"]
        if mode == "edited":
            messages[-1] = {**original, "content": "不同的内容，保留旧 id 及伪造时间。"}
        elif mode == "recreated":
            assert client.put(history_path + "/messages", headers=owner,
                              json={"messages": messages[:-1], "base_revision": client.get(history_path, headers=owner).headers["X-Fenver-History-Revision"]}).status_code == 200
        elif mode == "duplicate":
            messages.append({"role": "assistant", "content": "重复 id",
                             "message_id": original["message_id"]})
        else:
            # Old clients may omit refs yet preserve the uniquely unchanged
            # row. This should not disable valid, real pending cards.
            messages[-1] = {k: v for k, v in original.items() if k != "message_ref"}
        assert client.put(history_path + "/messages", headers=owner,
                          json={"messages": messages, "base_revision": client.get(history_path, headers=owner).headers["X-Fenver-History-Revision"]}).status_code == 200
        stored = client.get(history_path, headers=owner).json()["messages"]
        if mode in ("edited", "recreated"):
            assert stored[-1].get("created_at") is None
            assert stored[-1]["message_ref"] != original["message_ref"]
        confirm_path = f"/v1/automations/proposals/{proposal['proposal_id']}/confirm"
        decision = {"expected_user_id": uid, "session_id": sid, "decision": "allow"}
        if mode == "unchanged":
            assert stored[-1]["message_ref"] == original["message_ref"]
            assert stored[-1]["created_at"] == original["created_at"]
            assert client.get(list_path, headers=owner).json()["proposals"][0]["status"] == "pending"
            accepted = client.post(confirm_path, headers=owner, json=decision)
            assert accepted.status_code == 202
            assert accepted.json()["status"] == "confirmed"
            # Existing confirmation remains available by exact idempotent receipt
            # after the original assistant text is removed from history.
            assert client.put(history_path + "/messages", headers=owner,
                              json={"messages": [], "base_revision": client.get(history_path, headers=owner).headers["X-Fenver-History-Revision"]}).status_code == 200
            assert client.post(confirm_path, headers=owner, json=decision).json()["replayed"]
            assert client.get(f"/v1/automations/{accepted.json()['automation_id']}",
                              headers=owner).status_code == 200
        else:
            rejected = client.post(confirm_path, headers=owner, json=decision)
            assert rejected.status_code == 409, (mode, rejected.text)
            assert client.get(list_path, headers=owner).json()["proposals"] == []
            assert actions.actions(uid, sid) == []


def test_resume_retry_keeps_due_occurrence(client, enforced, monkeypatch, tmp_path):
    owner, foreign = enforced("周期属主"), enforced("周期旁人")
    uid = client.get("/v1/auth/me", headers=owner).json()["user_id"]
    other = client.get("/v1/auth/me", headers=foreign).json()["user_id"]
    now = [datetime(2030, 1, 1, tzinfo=timezone.utc)]
    actions = sa.ScheduledActions(str(tmp_path / "actions.json"), clock=lambda: now[0])
    sessions = SessionStore(str(tmp_path / "sessions.json"))
    monkeypatch.setattr(sa, "service", lambda: actions)
    monkeypatch.setattr(main, "sessions_store", sessions)
    sid = sessions.create("model", uid)["session_id"]
    sibling = sessions.create("model", uid)["session_id"]
    proposal = actions.propose(uid, sid, _id(), {
        "kind": "reminder", "title": "周期提醒", "text": "合成任务",
        "due_at": (now[0] + timedelta(minutes=5)).isoformat(), "interval_minutes": 10})
    aid = actions.confirmation(uid, proposal["proposal_id"], sid, "allow", sessions)["automation_id"]
    url = f"/v1/automations/{aid}/state"
    body = {"expected_user_id": uid, "session_id": sid, "expected_revision": 0, "action": "resume"}
    assert client.post(url, headers=owner, json={**body, "action": "pause"}).status_code == 200
    now[0] += timedelta(minutes=14)
    resumed = client.post(url, headers=owner, json=body)
    assert resumed.status_code == 200
    now[0] += timedelta(minutes=1)
    assert datetime.fromisoformat(resumed.json()["next_run_at"]) == now[0]
    assert client.post(url, headers=foreign, json={**body, "expected_user_id": other}).status_code == 404
    assert client.post(url, headers=owner, json={**body, "session_id": sibling}).status_code == 404
    assert client.post(url, headers=owner, json={**body, "expected_state": "paused"}).status_code == 409

    # A retry without the optional state precondition arrives before the worker polls.
    retry = client.post(url, headers=owner, json=body)
    assert retry.status_code == 200
    for _ in range(2):
        actions.run_due(sessions, lambda user: user == uid)
    assert retry.json()["next_run_at"] == resumed.json()["next_run_at"]
    assert actions.detail(uid, aid)["runs_started"] == 1
    messages = sessions.get(sid, uid)["messages"]
    assert [m["content"] for m in messages].count("提醒：合成任务") == 1
    assert not sessions.get(sibling, uid)["messages"]
