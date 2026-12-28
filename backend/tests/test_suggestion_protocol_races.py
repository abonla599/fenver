"""Mixed Android/Web protocol races with real auth, temporary history and a model spy."""
import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from app import main
from app.core import llm_client
from tests.test_chat_suggestions import post, scenario, turn, uid  # noqa: F401
from tests.test_suggestion_context_scope import add_event
from tests.test_web_contextual_suggestions_p1 import make_turn, run_node


def mixed_requests(client, auth, owner, body):
    # SessionApi.followUpSuggestions includes local_hour but no revision.
    legacy = dict(session_id=body["session_id"], message_ref=body["message_ref"], local_hour=9)
    body = {**body, "local_hour": 9}
    strict = {**auth, "X-Fenver-Expected-Owner": owner}
    with ThreadPoolExecutor(max_workers=2) as pool:
        requests = [pool.submit(post, client, headers, **payload)
                    for headers, payload in [(auth, legacy), (strict, body)]]
        return [request.result(timeout=15) for request in requests]


@pytest.mark.parametrize("change", ["delete", "append", "task", "automation", "unchanged"])
def test_mixed_requests_during_resolution(client, enforced, scenario, monkeypatch, change):
    store, calls, usage, _ = scenario
    auth = enforced("混合协议测试")
    owner = uid(client, auth)
    body = make_turn(store, owner)
    sid = body["session_id"]

    def mutate():
        if change == "delete":
            assert store.delete(sid, owner)
        elif change == "append":
            assert store.add_message(sid, owner, "user", "新的一轮")
        elif change != "unchanged":
            add_event(store, sid, owner, change)

    # Both requests have admitted the very same answer before the write.
    barrier = Barrier(2, action=mutate, timeout=10)
    resolve = main.provider_store.resolve

    def paused(*args, **kwargs):
        provider = resolve(*args, **kwargs)
        if not args and not kwargs.get("provider_id"):
            barrier.wait()
        return provider

    with monkeypatch.context() as patch:
        patch.setattr(main.provider_store, "resolve", paused)
        responses = mixed_requests(client, auth, owner, body)
    assert all(response.status_code == 200 for response in responses)
    if change == "unchanged":
        assert any(response.json()["source"] == "model" for response in responses)
        assert len(calls) == len(usage) == 1
        return
    assert all(response.json() == {"source": "none", "suggestions": []} for response in responses)
    assert not calls and not usage
    # A rejected hint must not spend the owner's cooldown in a different session.
    fresh, ref = turn(store, owner, "普通旧版问题")
    assert post(client, auth, session_id=fresh, message_ref=ref).json()["source"] == "model"
    assert len(calls) == len(usage) == 1


@pytest.mark.parametrize("strict", [False, True])
def test_notice_during_second_model_resolution(client, enforced, scenario, monkeypatch, strict):
    store, calls, usage, _ = scenario
    auth = enforced("会话通知测试")
    owner = uid(client, auth)
    body = make_turn(store, owner)
    if strict:
        auth = {**auth, "X-Fenver-Expected-Owner": owner}
    else:
        body.pop("base_revision")
    resolve = llm_client.resolve_call_provider
    injected = []

    def changed(*args, **kwargs):
        provider = resolve(*args, **kwargs)
        injected.append(add_event(store, body["session_id"], owner, "automation"))
        return provider

    monkeypatch.setattr(llm_client, "resolve_call_provider", changed)
    assert post(client, auth, **body).json() == {"source": "none", "suggestions": []}
    assert len(injected) == 1
    assert not calls and not usage


def test_same_owner_session_switch_cancels_late_hint(tmp_path):
    run_node(tmp_path, r"""
    turn();syncSuggestionPreference();toggle.checked=true;changeSuggestionPreference(toggle);
    recordCompletedSuggestionTurn(composerScope(),"m","question");
    assert.equal(requests.length,1);
    const stale=box.children[0];
    scope={...scope,sid:"second",epoch:2};turn("m2","answer2","question2");
    renderSuggestions(false);
    recordCompletedSuggestionTurn(composerScope(),"m2","question2");
    assert(requests[0].signal.aborted);assert.equal(requests.length,2);
    assert.equal(requests[1].body.session_id,"second");
    resolvers[1]({source:"model",suggestions:["新会话的问题？"]});await tick();
    resolvers[0]({source:"model",suggestions:["旧会话的问题？"]});await tick();
    assert.deepEqual(box.children.map(x=>x.textContent),["新会话的问题？"]);
    stale.onclick();assert.equal(input.value,"");
    """)


def test_web_wire_revision_changes_without_text_change(client, enforced, scenario, tmp_path):
    store, calls, usage, _ = scenario
    auth = enforced("历史版本切换")
    owner = uid(client, auth)
    body = make_turn(store, owner)
    sid, ref = body["session_id"], body["message_ref"]
    wire = tmp_path / "request.json"
    run_node(tmp_path, f"""
    scope={{...scope,owner:{json.dumps(owner)},sid:{json.dumps(sid)}}};
    turn("m",{json.dumps(ref)});revision={json.dumps(body["base_revision"])};
    syncSuggestionPreference();toggle.checked=true;changeSuggestionPreference(toggle);
    recordCompletedSuggestionTurn(composerScope(),"m","question");
    assert.equal(requests.length,1);
    require("node:fs").writeFileSync({json.dumps(str(wire))},JSON.stringify(requests[0]));
    """)
    request = json.loads(wire.read_text())
    assert request["owner"] == owner
    headers = {**auth, "X-Fenver-Expected-Owner": request["owner"]}
    assert store.set_reaction(sid, owner, ref, "👍")
    assert store.history_revision(sid, store.get(sid, owner)) != body["base_revision"]
    assert post(client, headers, **request["body"]).json() == {"source": "none", "suggestions": []}
    assert not calls and not usage
    # A legacy reader of the same still-completed answer may use its current text.
    assert post(client, auth, session_id=sid, message_ref=ref, local_hour=9).json()["source"] == "model"
    assert len(calls) == len(usage) == 1
    assert post(client, headers, **request["body"]).json() == {"source": "none", "suggestions": []}
    assert len(calls) == len(usage) == 1
