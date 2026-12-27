"""续播只取未读后缀，裁剪后仍按实际首序号判断缺口。"""
import json

from app.core import stream_runs


def _payload(chunk):
    return json.loads(chunk.partition("data: ")[2])


def test_tail_read_skips_acknowledged_history():
    class CountedEvent(dict):
        reads = 0

        def __getitem__(self, key):
            CountedEvent.reads += 1
            return super().__getitem__(key)

    run = stream_runs.StreamRun("r", "u", None, "m")
    for _ in range(stream_runs.MAX_EVENTS_PER_RUN + 20):
        run.append({"type": "content", "text": "x"})
    run.events[:] = [CountedEvent(e) for e in run.events]
    run.append({"type": "done"})
    run.finish("completed")
    CountedEvent.reads = 0
    frames = list(stream_runs.sse_frames(run, run.last_seq - 1))
    assert [_payload(frame) for frame in frames] == [
        {"type": "done", "seq": run.last_seq, "run_id": "r"}
    ]
    # 允许查首尾边界，但不能在锁内逐个读取已确认的历史事件。
    assert CountedEvent.reads <= 4


def test_slow_reader_gap_and_exact_boundary_replay(monkeypatch):
    monkeypatch.setattr(stream_runs, "MAX_CHARS_PER_RUN", 2)
    run = stream_runs.StreamRun("r", "u", None, "m")
    run.append({"type": "start"})
    slow = stream_runs.sse_frames(run)
    assert _payload(next(slow))["seq"] == 1
    for char in "abc":
        run.append({"type": "content", "text": char})
    run.append({"type": "done"})
    run.finish("completed")
    assert not stream_runs.resumable(run, 1)
    assert stream_runs.resumable(run, 2)
    replay = stream_runs.sse_frames(run, 2)
    assert _payload(next(replay)) == {
        "type": "content", "text": "bc", "seq": 4, "run_id": "r"
    }
    gap, end = map(_payload, slow)
    assert gap["type"] == end["status"] == "cannot_resume"
    assert end["type"] == "done" and "seq" not in end
    assert run.has_reader()
    assert [_payload(frame)["seq"] for frame in replay] == [5]
    assert not run.has_reader()
