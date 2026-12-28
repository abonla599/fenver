"""Synthetic durable history checks; no model, network, or real records."""
from uuid import uuid4

import pytest

from app.core import suggestions as sg
from app.session.session_store import SessionStore


def make_store(tmp_path):
    store = SessionStore(str(tmp_path / "suggestions.json"))
    owner = "owner-fixture"
    return store, owner, store.create("", owner)["session_id"]


def add_turn(store, sid, owner, *, content="学习计划", memory_ids=None,
             status="completed"):
    user_ref = store.add_chat_user_message(
        sid, owner, content, source_provider_id="fixture-model")
    assert store.add_chat_assistant_message(
        sid, owner, "制定复习计划", str(uuid4()), memory_ids=memory_ids,
        user_message_ref=user_ref, ordinary_status=status)
    return store.get(sid, owner)["messages"][-1]["message_ref"]


def add_event(store, sid, owner, kind):
    if kind == "task":
        result, ref = store.publish_task_result(
            sid, owner, "synthetic-task", "独立后台任务结果")
    else:
        result, ref = store.publish_automation_notice(
            sid, owner, "synthetic-plan", "synthetic-event", "独立自动计划提醒")
    assert result == "published"
    return ref


@pytest.mark.parametrize("kind", ["task", "automation"])
def test_legacy_cannot_predict_from_terminal_server_event(tmp_path, kind):
    store, owner, sid = make_store(tmp_path)
    add_turn(store, sid, owner)
    ref = add_event(store, sid, owner, kind)
    # Client-only completion guards do not secure a directly callable endpoint.
    assert sg.context(store, owner, sid, ref) == {}


@pytest.mark.parametrize("strict", [False, True])
@pytest.mark.parametrize("kind", ["task", "automation", "memory", "attachment",
                                   "quoted_user"])
def test_excluded_recent_rows_never_enter_optional_model_context(tmp_path, kind, strict):
    store, owner, sid = make_store(tmp_path)
    if kind in ("task", "automation"):
        add_event(store, sid, owner, kind)
        ref = add_turn(store, sid, owner)
    elif kind == "memory":
        ref = add_turn(store, sid, owner, memory_ids=["synthetic-memory"])
    elif kind == "attachment":
        ref = add_turn(store, sid, owner, content="分析[附件]中的资料")
    else:
        previous_ref = add_turn(store, sid, owner)
        quote = store.resolve_reply(sid, owner, previous_ref)
        assert quote
        user_ref = store.add_chat_user_message(
            sid, owner, "请解释这句话", source_provider_id="fixture-model",
            reply_to=quote)
        assert store.add_chat_assistant_message(
            sid, owner, "简短解释", str(uuid4()), user_message_ref=user_ref,
            reply_to=quote)
        ref = store.get(sid, owner)["messages"][-1]["message_ref"]
    record = store.get(sid, owner)
    revision = store.history_revision(sid, record) if strict else None
    before = open(store.path, "rb").read()
    assert sg.context(store, owner, sid, ref, base_revision=revision) == {}
    assert open(store.path, "rb").read() == before


def test_legacy_known_cancelled_and_unpaired_assistant_are_not_completed_turns(tmp_path):
    store, owner, sid = make_store(tmp_path)
    ref = add_turn(store, sid, owner, status="cancelled")
    assert sg.context(store, owner, sid, ref) == {}
    assert store.add_message(sid, owner, "assistant", "不属于新普通用户消息的回答")
    ref = store.get(sid, owner)["messages"][-1]["message_ref"]
    assert sg.context(store, owner, sid, ref) == {}


@pytest.mark.parametrize("strict", [False, True])
def test_old_event_outside_minimal_window_does_not_block_normal_text(tmp_path, strict):
    store, owner, sid = make_store(tmp_path)
    add_event(store, sid, owner, "task")
    add_turn(store, sid, owner, content="旧学习问题")
    ref = add_turn(store, sid, owner, content="新学习问题")
    record = store.get(sid, owner)
    revision = store.history_revision(sid, record) if strict else None
    data = sg.context(store, owner, sid, ref, base_revision=revision)
    assert [row["text"] for row in data["conversation"]] == [
        "旧学习问题", "制定复习计划", "新学习问题", "制定复习计划"]
    assert sg.context(store, "other-owner", sid, ref, base_revision=revision) is None


def test_legacy_unproven_but_plain_adjacent_turn_remains_compatible(tmp_path):
    store, owner, sid = make_store(tmp_path)
    assert store.add_message(sid, owner, "user", "旧客户端问题")
    assert store.add_message(sid, owner, "assistant", "旧客户端回答")
    ref = store.get(sid, owner)["messages"][-1]["message_ref"]
    assert sg.context(store, owner, sid, ref) == {
        "conversation": [{"role": "user", "text": "旧客户端问题"},
                         {"role": "assistant", "text": "旧客户端回答"}]}
