"""Cross-lane acceptance with real routes, SSE engine, task worker and disk.

The upstream assistant is deterministic synthetic data. We prove distinct
admission/receipt/commit lifecycles, explicit contextual delivery and
independent ordinary messages; no semantic inference from ordinary text.
"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
import threading

from app import main, task_center
from app.agents import orchestrator, task_agent, task_store
from app.core import stream_runs
from app.session.session_store import SessionStore
from app.tools import availability
from tests.test_streaming_events import _chunk, real_engine
from tests.test_task_center import charges, create, isolated, owner, read
from tests.test_task_followups import _body, _session, sessions


def test_same_session_task_and_two_real_sse_turns_interleave_without_duplicate(
        client, owner, enforced, isolated, sessions, charges, real_engine, monkeypatch):
    # All example data, synthetic upstream, no tool invocation.
    # Disable unrelated lazy network reachability probes, not the chat pipeline.
    monkeypatch.setattr(availability, "_ensure_probe_running", lambda: None)
    related = "补充报告：应包含每月样本数"
    unrelated = "独立问题：请给我一个午餐点子"
    task_draft = "报告初稿"
    task_final = "报告最终汇总：含每月样本数"
    ordinary_reply = "补充要求已收到"
    lunch_reply = "午餐建议：番茄鸡蛋面"

    task_entered, release_task, lunch_entered, release_lunch = (
        threading.Event() for _ in range(4))
    worker_calls, summary_calls, tool_calls = [], [], []
    monkeypatch.setattr(main.orchestrator.planner, "plan", lambda *a, **kw: ["写报告"])

    def task_response(model, messages, **kwargs):
        worker_calls.append(deepcopy(messages))
        if len(worker_calls) == 1:
            task_entered.set()
            assert release_task.wait(30), "old task was not released"
            return task_draft
        assert len(worker_calls) == 2
        return "报告内容：每月样本数"

    def summary(**kwargs):
        summary_calls.append(deepcopy(kwargs["messages"]))
        return task_final

    def no_tool(*args, **kwargs):
        tool_calls.append((args, kwargs))
        raise AssertionError("acceptance may not invoke tools")

    monkeypatch.setattr(task_agent, "get_llm_response", task_response)
    monkeypatch.setattr(orchestrator, "get_llm_response", summary)
    monkeypatch.setattr(task_agent, "execute_tool_detailed", no_tool)

    def held_lunch_chunks():
        # Real streaming engine yields one chunk while the old task is blocked.
        # Keep this SDK iterator alive until the old task actually publishes.
        yield _chunk(content=lunch_reply[:5])
        lunch_entered.set()
        assert release_lunch.wait(30), "lunch stream was not released"
        yield _chunk(content=lunch_reply[5:])

    sdk = real_engine([[_chunk(content=ordinary_reply)], held_lunch_chunks()])
    sid = _session(client, owner)
    uid = client.get("/v1/auth/me", headers=owner).json()["user_id"]
    other = enforced("连续对话隔离乙")

    def frames(response):
        assert response.status_code == 200, response.text
        out = [json.loads(line[6:]) for line in response.text.splitlines()
               if line.startswith("data: ")]
        assert out[0]["type"] == "start" and out[-1]["type"] == "done"
        assert out[-1]["status"] == "completed"
        assert out[0]["message_id"] == out[-1]["message_id"]
        assert len({item["run_id"] for item in out}) == 1
        return out

    def ask(text, provider):
        return frames(client.post("/v1/chat/stream", headers=owner, json={
            "session_id": sid, "provider": provider,
            "messages": [{"role": "user", "content": text}],
        }))

    def history(headers=owner):
        response = client.get("/v1/sessions/" + sid, headers=headers)
        assert response.status_code == 200
        return response.json()["messages"]

    tid = create(client, owner, session_id=sid, expected_user_id=uid)
    followup_path = f"/v1/tasks/{tid}/followups"
    with ThreadPoolExecutor(max_workers=1) as io:
        try:
            assert task_entered.wait(10)
            old = read(client, owner, tid)
            assert old["status"] == "running"
            old_attempt = old["steering"]["attempt_id"]
            provider = old["steering"]["provider_id"]

            related_frames = ask(related, provider)
            related_start = related_frames[0]
            related_key = _body(old, related_start["user_message_ref"])
            # The user explicitly selected the original task; the real
            # receipt is the only source of its follow-up message.
            assert client.post(followup_path, headers=owner, json=related_key).status_code == 202
            assert read(client, owner, tid)["status"] == "running"
            assert len(worker_calls) == 1 and not release_task.is_set()
            assert [r["content"] for r in history()] == [related, ordinary_reply]

            lunch = io.submit(ask, unrelated, provider)
            assert lunch_entered.wait(10)
            assert not lunch.done() and not release_lunch.is_set()
            assert len(worker_calls) == 1
            # ASGI TestClient buffers SSE body till EOF. Read the genuine
            # server-buffered start frame to mimic the native onStart latch,
            # not a manufactured user receipt, while this stream is in flight.
            with stream_runs._lock:
                active = [run for run in stream_runs._runs.values()
                          if run.session_id == sid and run.user_id == uid and not run.finished]
            assert len(active) == 1
            lunch_run = active[0]
            with lunch_run.cond:
                lunch_start = next(deepcopy(e["payload"]) for e in lunch_run.events
                                   if e["payload"]["type"] == "start")
            assert lunch_start["user_message_ref"] != related_start["user_message_ref"]
            assert lunch_start["run_id"] != related_start["run_id"]
            unrelated_key = _body(old, lunch_start["user_message_ref"], association="auto")

            # An old client's automatic POST must not leak the unrelated
            # ordinary message into the old task, even if exactly one is running.
            assert client.post(followup_path, headers=other, json=unrelated_key).status_code == 404
            assert client.get("/v1/sessions/" + sid, headers=other).status_code == 404
            assert client.post(followup_path, headers=owner, json=unrelated_key).status_code == 409
            assert client.post(followup_path, headers=owner, json=unrelated_key).status_code == 409
            assert [f["status"] for f in read(client, owner, tid)["steering"]["followups"]] == [
                "recorded"]
            assert not lunch_run.cancel_event.is_set()

            # Task actually finishes and publishes while the new chat remains
            # in flight. This proves canonical history has an asynchronous result
            # between user and assistant of the ordinary SSE; no shared cancel.
            release_task.set()
            task_center.pool.shutdown()
            complete = read(client, owner, tid)
            assert complete["status"] == "completed"
            assert complete["steering"]["attempt_id"] == old_attempt
            assert [f["status"] for f in complete["steering"]["followups"]] == ["included"]
            assert complete["result_publication"]["status"] == "published"
            assert not lunch.done() and not lunch_run.finished and not lunch_run.cancel_event.is_set()
            assert [row["content"] for row in history()] == [
                related, ordinary_reply, unrelated, task_final]

            release_lunch.set()
            lunch_frames = lunch.result(timeout=15)
            assert lunch_frames[0] == lunch_start
            assert lunch_frames[-1]["message_id"] == lunch_run.message_id
        finally:
            release_task.set()
            release_lunch.set()
            task_center.pool.shutdown()

    assert len(worker_calls) == 2 and len(summary_calls) == 1
    assert not tool_calls
    # Task relevance is a prompt contract, 'included' means delivered to the
    # model. The fake result above is not evidence of real-model judgement.
    first_input, second_input = (json.dumps(m, ensure_ascii=False) for m in worker_calls)
    assert related not in first_input and unrelated not in first_input
    assert task_draft in second_input and related in second_input and unrelated not in second_input
    assert "仅采纳与原任务相关的补充要求；无关消息请忽略" in second_input
    assert "不得重做已经完成的外部操作" in second_input
    assert related in json.dumps(summary_calls, ensure_ascii=False)
    assert unrelated not in json.dumps(summary_calls, ensure_ascii=False)

    canonical = history()
    assert [r["content"] for r in canonical] == [
        related, ordinary_reply, unrelated, task_final, lunch_reply]
    refs = [r["message_ref"] for r in canonical]
    assert len(set(refs)) == 5
    assert refs[0] == related_start["user_message_ref"]
    assert refs[2] == lunch_start["user_message_ref"]
    assert canonical[1]["message_id"] == related_frames[-1]["message_id"]
    assert canonical[4]["message_id"] == lunch_frames[-1]["message_id"]
    assert canonical[3]["task_result_id"] == tid
    assert canonical[3]["message_ref"] == complete["result_publication"]["message_ref"]

    # Replay either actual SSE stream by server cursor; the fake SDK counts
    # every real create() invocation. No new paid admission, no duplicate rows.
    for start in (related_start, lunch_start):
        response = client.post("/v1/chat/stream", headers={
            **owner, "Last-Event-ID": f'{start["run_id"]}:{start["seq"]}'},
            json={"messages": []})
        assert response.status_code == 200, response.text
        assert start["run_id"] in response.text
    assert len(sdk.calls) == 2
    assert charges == [uid, uid, uid]
    assert history() == canonical
    task_store.restore()
    reopened = SessionStore(sessions.path)
    persisted = reopened.public(reopened.get(sid, uid))["messages"]
    assert persisted == canonical
    assert read(client, owner, tid)["steering"] == complete["steering"]
