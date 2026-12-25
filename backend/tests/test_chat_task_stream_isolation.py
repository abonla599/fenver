"""Task and native SSE lifecycle integration, with synthetic provider only."""
import json
import threading
from concurrent.futures import ThreadPoolExecutor

from app import main, task_center
from tests.test_task_center import charges, create, isolated, owner, read


def test_sse_turns_and_background_task_keep_independent_lifecycles(
        client, owner, enforced, monkeypatch, isolated, charges):
    """Exercise the native client's actual SSE entry point alongside a real
    task worker. Only the upstream model is synthetic; admission, streaming,
    cancellation, replay, session history and the task's durable state are real.
    """
    from app.core import stream_events, stream_runs, streaming

    worker_entered, finish_worker = threading.Event(), threading.Event()
    held = {name: (threading.Event(), threading.Event())
            for name in ("held-first", "held-second")}
    calls = []
    step_calls = []

    monkeypatch.setattr(main.orchestrator.planner, "plan", lambda *a, **kw: ["work"])

    def step(name, **kw):
        step_calls.append(name)
        worker_entered.set()
        assert finish_worker.wait(30), "background task did not get its release"
        return "task-only"

    def fake_events(model, messages, *, user_id=None, cancel_event=None, **kwargs):
        # A synthetic provider, no upstream I/O. Preserve actual run/owner scope.
        prompt = messages[-1]["content"]
        calls.append((user_id, prompt))
        yield stream_events.content_frame("reply:" + prompt)
        if prompt in held:
            entered, release = held[prompt]
            entered.set()
            assert release.wait(30), "stream did not get its release"
            if cancel_event.is_set():
                raise streaming.StreamCancelled()

    monkeypatch.setattr(main.orchestrator.executor, "execute_task", step)
    monkeypatch.setattr("app.agents.orchestrator.get_llm_response", lambda **kw: "task-only")
    monkeypatch.setattr(streaming, "stream_chat_events", fake_events)
    other = enforced("独立流式会话乙")

    def new_session(headers):
        response = client.post("/v1/sessions?model=fake-model", headers=headers)
        assert response.status_code == 200, response.text
        return response.json()["session_id"]

    sid_a, sid_b, sid_other = new_session(owner), new_session(owner), new_session(other)

    def stream(sid, prompt, headers=owner):
        response = client.post("/v1/chat/stream", headers=headers, json={
            "session_id": sid, "provider": "fake-model",
            "messages": [{"role": "user", "content": prompt}]})
        assert response.status_code == 200, response.text
        frames = [json.loads(line[6:]) for line in response.text.splitlines()
                  if line.startswith("data: ")]
        assert frames and frames[-1]["type"] == "done", frames
        assert len({f["run_id"] for f in frames}) == 1
        return frames

    def active_run(sid):
        # TestClient buffers the streaming response until it closes. Resolve the
        # exact run ID from the real registry after the provider enters its barrier.
        with stream_runs._lock:
            matches = [run for run in stream_runs._runs.values()
                       if run.session_id == sid and not run.finished]
        assert len(matches) == 1
        return matches[0]

    def history(sid, headers=owner):
        response = client.get(f"/v1/sessions/{sid}", headers=headers)
        assert response.status_code == 200
        return response.json()["messages"]

    tid = create(client, owner)
    with ThreadPoolExecutor(max_workers=2) as io:
        try:
            assert worker_entered.wait(5)
            first = io.submit(stream, sid_a, "held-first")
            assert held["held-first"][0].wait(5)
            first_run = active_run(sid_a)

            # Another conversation completes without releasing the running chat
            # or background worker. A second account's session also stays private.
            completed = stream(sid_b, "ordinary")
            outsider = stream(sid_other, "outsider", other)
            assert completed[-1]["status"] == outsider[-1]["status"] == "completed"
            assert read(client, owner, tid)["status"] == "running"
            assert not finish_worker.is_set() and not first_run.finished
            assert client.get(f"/v1/sessions/{sid_other}", headers=owner).status_code == 404
            assert client.get(f"/v1/tasks/{tid}", headers=other).status_code == 404

            # Reconnect the completed chat by cursor: it must replay only, not
            # admit an additional run or append another conversation row.
            cursor = completed[0]["seq"]
            resume = client.post("/v1/chat/stream", headers={
                **owner, "Last-Event-ID": f'{completed[0]["run_id"]}:{cursor}'},
                json={"messages": []})
            assert resume.status_code == 200
            assert [m["content"] for m in history(sid_b)] == ["ordinary", "reply:ordinary"]
            assert sum(p == "ordinary" for _, p in calls) == 1

            # Another owner cannot stop either lane. The owner can stop this
            # chat precisely, without stopping their separate background task.
            cancel_chat = f"/v1/chat/stream/{first_run.run_id}/cancel"
            assert client.post(cancel_chat, headers=other).status_code == 404
            assert client.post(f"/v1/tasks/{tid}/cancel", headers=other).status_code == 404
            assert not first_run.cancel_event.is_set()
            assert client.post(cancel_chat, headers=owner).json()["status"] == "cancelled"
            held["held-first"][1].set()
            first_done = first.result(timeout=10)
            assert first_done[-1]["status"] == "cancelled"
            assert first_done[-1]["message_id"] == first_run.message_id
            assert read(client, owner, tid)["status"] == "running"
            assert [m["content"] for m in history(sid_a)] == ["held-first", "reply:held-first"]

            # Reverse direction: stopping that worker does not abort a chat
            # already in flight, or prevent its canonical reply from persisting.
            second = io.submit(stream, sid_b, "held-second")
            assert held["held-second"][0].wait(5)
            second_run = active_run(sid_b)
            assert client.post(f"/v1/tasks/{tid}/cancel", headers=owner).json()["status"] == "stopping"
            assert read(client, owner, tid)["stop_requested"]
            assert not second_run.cancel_event.is_set()
            finish_worker.set()
            task_center.pool.shutdown()
            assert read(client, owner, tid)["status"] == "cancelled"
            held["held-second"][1].set()
            assert second.result(timeout=10)[-1]["status"] == "completed"
        finally:
            finish_worker.set()
            for _, release in held.values():
                release.set()
            task_center.pool.shutdown()

    assert step_calls == ["work"]
    assert [p for _, p in calls] == ["held-first", "ordinary", "outsider", "held-second"]
    assert len({u for u, p in calls if p != "outsider"}) == 1
    assert next(u for u, p in calls if p == "outsider") != calls[0][0]
    assert [m["content"] for m in history(sid_b)] == [
        "ordinary", "reply:ordinary", "held-second", "reply:held-second"]
    assert [m["content"] for m in history(sid_other, other)] == ["outsider", "reply:outsider"]
    # One task admission and four new SSE turns. Cursor replay and
    # cancellation are not paid admissions.
    assert charges == [calls[0][0], *(u for u, _ in calls)]
    assert json.loads(isolated.read_text("utf-8"))["tasks"][tid]["status"] == "cancelled"
