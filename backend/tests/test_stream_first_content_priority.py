"""Normal fresh start reaches the first visible chunk without an extra coalesce wait."""
import json
import threading

import pytest

from app.core import stream_runs


@pytest.fixture(autouse=True)
def clean():
    stream_runs.clear_all_for_tests()
    yield
    stream_runs.clear_all_for_tests()


def _parse(chunk):
    return next(json.loads(line[6:]) for line in chunk.splitlines() if line.startswith("data: "))


@pytest.mark.parametrize("already_buffered", (False, True))
def test_first_visible_content_has_no_extra_coalesce_wait(monkeypatch, already_buffered):
    monkeypatch.setattr(stream_runs, "COALESCE_SECONDS", .2)
    run = stream_runs.create_run(user_id="synthetic")
    run.append({"type": "start", "message_id": "m", "model": "synthetic"})
    if already_buffered:
        run.append({"type": "content", "text": "首"})
    waited = []
    original_wait = run.cond.wait

    def record_wait(timeout=None):
        waited.append(timeout)
        return original_wait(timeout)

    monkeypatch.setattr(run.cond, "wait", record_wait)
    gen = stream_runs.sse_frames(run, 0)
    try:
        assert _parse(next(gen))["type"] == "start"
        if not already_buffered:
            run.append({"type": "content", "text": "首"})
        first = _parse(next(gen))
        assert first["type"] == "content" and first["text"] == "首" and first["seq"] == 2
        # Actual Condition.wait is inspected instead of a fragile wall-clock
        # threshold on a loaded host. Baseline calls wait(.2) here.
        assert waited == []
    finally:
        run.append({"type": "done", "full_text": "首"})
        run.finish("completed")
        gen.close()
    assert not run.has_reader()


def test_later_content_keeps_coalescing_and_resume_cursor_is_unchanged(monkeypatch):
    monkeypatch.setattr(stream_runs, "COALESCE_SECONDS", .2)
    run = stream_runs.create_run(user_id="synthetic")
    run.append({"type": "start", "message_id": "m", "model": "synthetic"})
    run.append({"type": "content", "text": "首"})
    gen = stream_runs.sse_frames(run, 0)
    assert _parse(next(gen))["type"] == "start"
    assert _parse(next(gen))["text"] == "首"
    waited = threading.Event()
    original_wait = run.cond.wait

    def record_wait(timeout=None):
        if timeout == .2:
            waited.set()
        return original_wait(timeout)

    monkeypatch.setattr(run.cond, "wait", record_wait)
    run.append({"type": "content", "text": "后"})

    def late():
        assert waited.wait(3)
        run.append({"type": "content", "text": "文"})

    producer = threading.Thread(target=late)
    producer.start()
    try:
        second = _parse(next(gen))
        assert waited.is_set()
        assert second["text"] == "后文" and second["seq"] == 4
    finally:
        producer.join(3)
        gen.close()
    run.append({"type": "content", "text": "尾"})
    run.append({"type": "done", "full_text": "首后文尾"})
    run.finish("completed")
    resumed = [_parse(frame) for frame in stream_runs.sse_frames(run, second["seq"])]
    assert [p["type"] for p in resumed] == ["content", "done"]
    assert resumed[0]["text"] == "尾" and resumed[0]["seq"] == 5
    assert resumed[-1]["full_text"] == "首后文尾"
