"""Owner-only, bounded, read-only conversation search on ordinary chat text."""
from fastapi import FastAPI
from fastapi.testclient import TestClient

import pytest
from app.core.authz import current_principal, Principal
from app.session.session_router import SessionRoutes
from app.session import session_store
from app.session.session_store import SessionStore


@pytest.fixture
def store(tmp_path):
    return SessionStore(str(tmp_path / "sessions.json"))


def add(store, owner, title, text):
    sid = store.create("", owner)["session_id"]
    store.add_message(sid, owner, "user", title)
    store.add_message(sid, owner, "assistant", text)
    return sid


def test_search_ordinary_content_without_exposing_body_or_other_owner(store):
    matching = add(store, "a", "我的计划", "明天下午去图书馆 Reading")
    add(store, "b", "另一个账号", "图书馆 Reading")
    no_match = add(store, "a", "其他会话", "这个不相关")
    store.add_message(no_match, "a", "system", "图书馆 Reading")
    original = open(store.path, "rb").read()
    for query in ("图书馆", "READING"):
        response = store.search_summaries("a", query)
        assert response["complete"] is True
        assert [row["session_id"] for row in response["sessions"]] == [matching]
        assert set(response["sessions"][0]) == set(SessionStore.SUMMARY_FIELDS)
        assert "Reading" not in str(response)
    assert open(store.path, "rb").read() == original


def test_search_title_id_and_body_no_duplicates_ordered(store):
    first = add(store, "a", "计划项目", "项目细节")
    second = add(store, "a", "闲聊", "项目另一个")
    assert [row["session_id"] for row in store.search_summaries("a", "项目")["sessions"]] == [second, first]
    assert [row["session_id"] for row in store.search_summaries("a", first)["sessions"]] == [first]


def test_search_budget_marks_incomplete_not_empty_success(store, monkeypatch):
    add(store, "a", "旧会话", "关键词")
    add(store, "a", "新会话", "普通内容")
    monkeypatch.setattr(session_store, "SEARCH_MAX_SESSIONS", 1)
    assert store.search_summaries("a", "关键词") == {"sessions": [], "complete": False}
    monkeypatch.setattr(session_store, "SEARCH_MAX_SESSIONS", 100)
    monkeypatch.setattr(session_store, "SEARCH_MAX_CHARS", 2)
    assert store.search_summaries("a", "关键词")["complete"] is False


def test_search_result_cap_and_no_internal_metadata(store, monkeypatch):
    add(store, "a", "第一项", "共同关键词")
    newest = add(store, "a", "第二项", "共同关键词")
    monkeypatch.setattr(session_store, "SEARCH_MAX_RESULTS", 1)
    result = store.search_summaries("a", "共同关键词")
    assert result["complete"] is False
    assert [row["session_id"] for row in result["sessions"]] == [newest]


def test_search_http_contract(store):
    first = add(store, "a", "历史文档", "仅正文搜索")
    add(store, "b", "不可见", "仅正文搜索")
    app = FastAPI()
    app.include_router(SessionRoutes(lambda: store).router)
    app.dependency_overrides[current_principal] = lambda: Principal("a", "synthetic", "user")
    with TestClient(app) as client:
        before = open(store.path, "rb").read()
        res = client.post("/v1/session-search", json={"query": "正文"})
        assert res.status_code == 200
        assert res.headers["Cache-Control"] == "private, no-store"
        assert [row["session_id"] for row in res.json()["sessions"]] == [first]
        assert client.post("/v1/session-search", headers={"x-fenver-expected-owner": "b"}, json={"query": "正文"}).status_code == 409
        assert client.post("/v1/session-search", json={"query": "正文", "owner": "b"}).status_code == 422
        for bad in ("", "  ", "a" * 129):
            assert client.post("/v1/session-search", json={"query": bad}).status_code == 422
        assert client.get("/v1/session-search").status_code == 405
        assert open(store.path, "rb").read() == before


def test_search_mounted_real_auth(client, enforced, monkeypatch, store):
    from app import main
    monkeypatch.setattr(main, "sessions_store", store)
    alice = enforced("搜索甲")
    bob = enforced("搜索乙")
    alice_id = client.post("/v1/sessions", headers=alice).json()["session_id"]
    bob_id = client.post("/v1/sessions", headers=bob).json()["session_id"]
    for sid, headers in ((alice_id, alice), (bob_id, bob)):
        path = f"/v1/sessions/{sid}"
        rev = client.get(path, headers=headers).headers["X-Fenver-History-Revision"]
        assert client.put(path + "/messages", headers=headers, json={
            "base_revision": rev,
            "messages": [{"role": "user", "content": "标题"}, {"role": "assistant", "content": "关键词正文"}],
        }).status_code == 200
    res = client.post("/v1/session-search", headers=alice, json={"query": "关键词"})
    assert res.status_code == 200
    assert [row["session_id"] for row in res.json()["sessions"]] == [alice_id]
