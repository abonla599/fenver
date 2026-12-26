"""Assistant quote links are server receipts, not inferred history adjacency."""
import json
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import uuid

import pytest

from app.core import stream_events, stream_runs
from app.session.session_store import SessionStore


@pytest.fixture
def scoped(tmp_path):
    store = SessionStore(str(tmp_path / "sessions.json"))
    sid = store.create("model", "owner")["session_id"]
    assert store.add_message(sid, "owner", "assistant", "original target")
    first = store.get(sid, "owner")["messages"][0]
    quote = store.resolve_reply(sid, "owner", first["message_ref"])
    return store, sid, first, quote


def _source(store, sid, quote, text="same user text"):
    return store.add_chat_user_message(sid, "owner", text,
                                       source_provider_id="real-provider", reply_to=quote)


def _answer(store, sid, quote, user_ref, message_id=None, text="actual reply"):
    return store.add_chat_assistant_message(sid, "owner", text, message_id or str(uuid.uuid4()),
                                            user_message_ref=user_ref, reply_to=quote)


def _rows(store, sid):
    return store.get(sid, "owner")["messages"]


def test_same_text_and_interleaving_attach_exact_durable_user_refs(scoped):
    store, sid, target, quote = scoped
    first = _source(store, sid, quote)
    second = _source(store, sid, quote)
    assert first != second
    ids = [str(uuid.uuid4()), str(uuid.uuid4())]
    # Replies need not be adjacent to the user. Other devices and independent
    # work may append in between; only the server receipt determines the link.
    with ThreadPoolExecutor(max_workers=2) as pool:
        calls = [(second, ids[1]), (first, ids[0])]
        assert all(pool.map(lambda pair: _answer(store, sid, quote, *pair), calls))
    replies = {row["message_id"]: row for row in _rows(store, sid) if row.get("message_id") in ids}
    assert len(replies) == 2
    for ref, mid in zip((first, second), ids):
        assert replies[mid]["reply_to"] == quote
        assert replies[mid]["reply_user_ref"] == ref
        assert replies[mid]["content"] == "actual reply"
    assert "reply_to" not in _rows(store, sid)[0]
    assert target["message_ref"] == quote["message_ref"]
    reopened = SessionStore(store.path)
    assert _rows(reopened, sid) == _rows(store, sid)
    assert reopened.get(sid, "other") is None
    # The same already-authored exact reply is idempotent, not a new bubble.
    assert _answer(reopened, sid, quote, first, ids[0])
    assert len(_rows(reopened, sid)) == 5
    assert not _answer(reopened, sid, quote, first, ids[0], "changed reply")
    assert len(_rows(reopened, sid)) == 5


def test_ordinary_reply_missing_receipt_and_cross_scope_are_never_guessed(scoped):
    store, sid, target, quote = scoped
    actual_ref = _source(store, sid, quote)
    foreign = store.create("model", "other")["session_id"]
    assert store.add_message(foreign, "other", "assistant", "foreign target")
    foreign_ref = store.get(foreign, "other")["messages"][0]["message_ref"]
    foreign_quote = store.resolve_reply(foreign, "other", foreign_ref)
    foreign_user = store.add_chat_user_message(foreign, "other", "same user text",
        source_provider_id="real-provider", reply_to=foreign_quote)

    # A separate conversation of the same owner is still not the same scope.
    another = store.create("model", "owner")["session_id"]
    assert store.add_message(another, "owner", "assistant", "original target")
    another_quote = store.resolve_reply(another, "owner", _rows(store, another)[0]["message_ref"])
    another_user = _source(store, another, another_quote)

    no_quote = _source(store, sid, None)
    cases = [
        (None, actual_ref), (quote, None), (quote, foreign_user),
        (quote, another_user), (quote, target["message_ref"]), (foreign_quote, actual_ref),
        (quote, no_quote), ({**quote, "excerpt": "forged"}, actual_ref),
    ]
    for expected_quote, ref in cases:
        assert _answer(store, sid, expected_quote, ref)
        row = _rows(store, sid)[-1]
        assert row["content"] == "actual reply"
        assert "reply_to" not in row and "reply_user_ref" not in row
    assert not store.add_chat_assistant_message(sid, "other", "private attempt",
        str(uuid.uuid4()), user_message_ref=actual_ref, reply_to=quote)
    assert len(_rows(store, sid)) == 3 + len(cases)


@pytest.mark.parametrize("change", ["delete_target", "edit_target", "delete_user", "edit_user"])
def test_target_or_user_changed_before_generation_finishes_does_not_bind(scoped, change):
    store, sid, _, quote = scoped
    source = _source(store, sid, quote)
    rows = _rows(store, sid)
    position = 0 if change.endswith("target") else 1
    if change.startswith("delete"):
        del rows[position]
    else:
        rows[position]["content"] = "replacement"
    assert store.replace(sid, "owner", rows)
    assert _answer(store, sid, quote, source)
    row = _rows(store, sid)[-1]
    assert row["content"] == "actual reply"
    assert "reply_to" not in row and "reply_user_ref" not in row


def test_history_replace_preserves_only_server_authored_unchanged_links(scoped):
    store, sid, _, quote = scoped
    source = _source(store, sid, quote, "unique source")
    assert _answer(store, sid, quote, source, "actual-id")
    original = _rows(store, sid)
    linked = original[-1]
    # Even an unchanged row ignores replacement metadata supplied by the client.
    forged = deepcopy(original)
    forged[-1]["reply_user_ref"] = "forged"
    forged[-1]["reply_to"] = {"message_ref": "fake", "role": "user", "excerpt": "fake"}
    assert store.replace(sid, "owner", forged)
    assert _rows(store, sid)[-1] == linked

    # Older clients omit server metadata. Unique unchanged real records may
    # preserve what was already authored by the server, but never synthesize it.
    legacy = [{k: v for k, v in row.items() if k not in
               ("message_ref", "reply_to", "reply_user_ref")} for row in _rows(store, sid)]
    assert store.replace(sid, "owner", legacy)
    assert _rows(store, sid)[-1] == linked

    # A client cannot create a new assistant link by supplying existing refs
    # or copying the actual user's source provider provenance.
    forged = _rows(store, sid)
    forged += [{"role": "assistant", "content": "fake duplicate", "message_id": "fake-id",
                "reply_to": quote, "reply_user_ref": source,
                "message_ref": linked["message_ref"]}]
    assert store.replace(sid, "owner", forged)
    fake = _rows(store, sid)[-1]
    assert "reply_to" not in fake and "reply_user_ref" not in fake
    assert fake["message_ref"] != linked["message_ref"]


@pytest.mark.parametrize("change", ["delete_target", "edit_target", "delete_user", "edit_user", "edit_assistant"])
def test_edit_or_delete_after_commit_drops_only_invalid_association(scoped, change):
    store, sid, _, quote = scoped
    source = _source(store, sid, quote)
    assert _answer(store, sid, quote, source, "actual-id")
    rows = _rows(store, sid)
    position = 0 if change.endswith("target") else 1 if change.endswith("user") else 2
    if change.startswith("delete"):
        del rows[position]
    else:
        rows[position]["content"] = "replacement"
    assert store.replace(sid, "owner", rows)
    assistant = next(m for m in _rows(store, sid) if m.get("message_id") == "actual-id")
    assert assistant["content"] == ("replacement" if change.endswith("assistant") else "actual reply")
    assert "reply_to" not in assistant and "reply_user_ref" not in assistant


def test_storage_failure_rolls_back_real_reply_and_linkage(scoped, monkeypatch):
    store, sid, _, quote = scoped
    source = _source(store, sid, quote)
    before = _rows(store, sid)
    disk = Path(store.path).read_bytes()
    with monkeypatch.context() as fault:
        def fail():
            raise OSError("disk")
        fault.setattr(store, "_flush", fail)
        with pytest.raises(OSError):
            _answer(store, sid, quote, source, "same-id")
    assert _rows(store, sid) == before
    assert Path(store.path).read_bytes() == disk
    assert _answer(store, sid, quote, source, "same-id")
    reopened = SessionStore(store.path)
    assert _rows(reopened, sid)[-1]["reply_user_ref"] == source


def test_replay_reads_stream_buffer_without_creating_assistant_or_linkage(scoped):
    store, sid, _, quote = scoped
    source = _source(store, sid, quote)
    run = stream_runs.create_run("owner", sid)
    run.append(stream_events.start_frame(run.message_id, "model", user_message_ref=source))
    run.append(stream_events.content_frame("actual reply"))
    assert run.claim_message_save()
    assert _answer(store, sid, quote, source, run.message_id)
    run.append({**stream_events.done_frame("actual reply", run.message_id, "model"), "status": "completed"})
    run.finish("completed")
    before = _rows(store, sid)
    for _ in range(3):
        frames = list(stream_runs.sse_frames(run, 1))
        payloads = [json.loads(line[6:]) for frame in frames for line in frame.splitlines()
                    if line.startswith("data: ")]
        assert payloads[-1]["message_id"] == run.message_id
        assert not run.claim_message_save()
        assert _rows(store, sid) == before
    assert before[-1]["reply_user_ref"] == source
