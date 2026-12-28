"""History protection must not discard verified server-owned receipt metadata."""
from tests.history_write_fixture import replace_history
from app import main
from app.session.session_store import SessionStore


def test_older_web_history_does_not_erase_true_trace_and_memory_links(client, enforced, monkeypatch, tmp_path):
    store = SessionStore(str(tmp_path / "sessions.json"))
    monkeypatch.setattr(main, "sessions_store", store)
    owner = enforced("跨端元数据属主")
    sid = client.post("/v1/sessions", headers=owner).json()["session_id"]
    identity = store._sessions[sid]["owner"]
    user = store.add_chat_user_message(sid, identity, "Q", source_provider_id="model")
    assert store.add_chat_assistant_message(
        sid, identity, "A", "answer", ["mem"], [{"kind": "thinking", "text": "actual trace"}], user_message_ref=user)
    path = f"/v1/sessions/{sid}"
    old = client.get(path, headers=owner).json()["messages"]
    # Old client retained immutable row identities/content but omitted the
    # metadata it did not project into its history view.
    payload = [{k: v for k, v in m.items() if k in ("role", "content", "message_ref", "message_id")} for m in old]
    assert client.put(path + "/messages", headers=owner, json={"messages": payload}).status_code == 409
    assert replace_history(client, path, payload, headers=owner).status_code == 200
    assert client.get(path, headers=owner).json()["messages"] == old
    # An echoed but changed metadata field is not a newly authored trace.
    payload[-1]["memory_ids"] = ["different"]
    payload[-1]["trace"] = [{"kind": "thinking", "text": "not the real trace"}]
    assert client.put(path + "/messages", headers=owner, json={"messages": payload}).status_code == 409
    assert replace_history(client, path, payload, headers=owner).status_code == 200
    assert client.get(path, headers=owner).json()["messages"] == old


def test_mixed_immutable_results_are_preserved_without_client_authored_trace(client, enforced, monkeypatch, tmp_path):
    store = SessionStore(str(tmp_path / "sessions.json"))
    monkeypatch.setattr(main, "sessions_store", store)
    owner = enforced("跨端结果属主")
    sid = client.post("/v1/sessions", headers=owner).json()["session_id"]
    identity = store._sessions[sid]["owner"]
    assert store.add_chat_user_message(sid, identity, "Q", source_provider_id="model")
    assert store.publish_automation_notice(sid, identity, "plan", "event1", "notice1")[0] == "published"
    assert store.publish_task_result(sid, identity, "job1", "task1")[0] == "published"
    assert store.publish_automation_notice(sid, identity, "plan", "event2", "notice2")[0] == "published"
    assert store.publish_task_result(sid, identity, "job2", "task2")[0] == "published"
    assert store.add_chat_user_message(sid, identity, "Q2", source_provider_id="model")
    path = f"/v1/sessions/{sid}"
    history = client.get(path, headers=owner).json()["messages"]
    # Stale old client saw only first user and last user.
    assert client.put(path + "/messages", headers=owner, json={"messages": [history[0], history[-1]]}).status_code == 409
    assert replace_history(client, path, [history[0], history[-1]], headers=owner).status_code == 200
    assert client.get(path, headers=owner).json()["messages"] == history
    # A matched genuine event must not acquire fabricated tool/memory metadata.
    intent = [dict(m) for m in history]
    for row in intent[1:-1]:
        row["memory_ids"] = ["fake"]
        row["trace"] = [{"kind": "thinking", "text": "invented"}]
    assert client.put(path + "/messages", headers=owner, json={"messages": intent}).status_code == 409
    assert replace_history(client, path, intent, headers=owner).status_code == 200
    assert client.get(path, headers=owner).json()["messages"] == history


def test_only_legacy_unstamped_rows_can_accept_previously_absent_metadata(client, enforced, monkeypatch, tmp_path):
    store = SessionStore(str(tmp_path / "sessions.json"))
    monkeypatch.setattr(main, "sessions_store", store)
    owner = enforced("跨端空元数据属主")
    sid = client.post("/v1/sessions", headers=owner).json()["session_id"]
    identity = store._sessions[sid]["owner"]
    user = store.add_chat_user_message(sid, identity, "Q", source_provider_id="model")
    # Actual answer with no memory or tool use: absence itself is authoritative.
    assert store.add_chat_assistant_message(sid, identity, "A", "answer", user_message_ref=user)
    path = f"/v1/sessions/{sid}"
    old = client.get(path, headers=owner).json()["messages"]
    assert old[-1].get("created_at") and "memory_ids" not in old[-1] and "trace" not in old[-1]
    intent = [dict(m) for m in old]
    intent[-1]["memory_ids"] = ["fictional"]
    intent[-1]["trace"] = [{"kind": "thinking", "text": "fictional trace"}]
    assert client.put(path + "/messages", headers=owner, json={"messages": intent}).status_code == 409
    assert replace_history(client, path, intent, headers=owner).status_code == 200
    assert client.get(path, headers=owner).json()["messages"] == old

    # Old imported/client-authored history never had a server-admission time.
    # It may legitimately be supplemented by the legacy trace backfill caller.
    legacy = {"role": "assistant", "content": "old imported reply", "message_id": "legacy"}
    assert replace_history(client, path, [*old, legacy], headers=owner).status_code == 200
    actual = client.get(path, headers=owner).json()["messages"]
    assert "created_at" not in actual[-1]
    extra = [dict(m) for m in actual]
    extra[-1]["memory_ids"] = ["legacy-link"]
    extra[-1]["trace"] = [{"kind": "thinking", "text": "legacy trace"}]
    # A caller may try to forge server admission timestamp; it is not accepted.
    extra[-1]["created_at"] = old[-1]["created_at"]
    assert client.put(path + "/messages", headers=owner, json={"messages": extra}).status_code == 409
    assert replace_history(client, path, extra, headers=owner).status_code == 200
    hydrated = client.get(path, headers=owner).json()["messages"][-1]
    assert hydrated["memory_ids"] == ["legacy-link"]
    assert hydrated["trace"] == extra[-1]["trace"]
    assert "created_at" not in hydrated
