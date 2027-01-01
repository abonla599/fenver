"""FEI-43: Chromium reads real loopback task and chat routes, with no model."""
import json
import socket
import threading
import time
import uuid
from urllib.parse import urlsplit

import pytest
import uvicorn

from app import main
from app.agents import task_result_publication, task_store
from app.core.authz import SESSION_COOKIE
from app.session.session_store import SessionStore
from tests.test_task_result_publication import outbox
from tests.test_web_task_suggestion_browser import product_browser


@pytest.fixture
def delivery_origin(enforced, outbox, monkeypatch):
    sessions, _, _, _ = outbox
    monkeypatch.setattr(main, "sessions_store", sessions)
    # Use the real routes without starting periodic workers. The test drives
    # publication only after the browser has observed the pending receipt.
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        config = uvicorn.Config(main.app, host="127.0.0.1", port=port, lifespan="off",
                                log_config=None, proxy_headers=False, ws="none")
        server = uvicorn.Server(config)
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 10
            while thread.is_alive() and not server.started and time.monotonic() < deadline:
                time.sleep(0.02)
            assert server.started
            yield f"http://127.0.0.1:{port}"
        finally:
            server.should_exit = True
            thread.join(timeout=10)
            assert not thread.is_alive()


def test_browser_reads_durable_task_receipt(product_browser, delivery_origin, enforced, outbox):
    browser, expect = product_browser
    sessions, _, complete, root = outbox
    origin = delivery_origin
    owner, other = enforced("送达甲"), enforced("送达乙")
    with browser.new_context(service_workers="block") as ctx:
        assert ctx.request.get(origin + "/v1/auth/me", max_redirects=0).status == 401
        ctx.add_cookies([dict(name=SESSION_COOKIE, url=origin,
                              value=owner["Authorization"].removeprefix("Bearer "), httpOnly=True)])
        me = ctx.request.get(origin + "/v1/auth/me", max_redirects=0)
        assert me.status == 200
        uid = me.json()["user_id"]
        sid = sessions.create("fake-chat", uid)["session_id"]
        task = complete(user=uid, session=sid, final="合成回执专项结果")
        tid = task.task_id
        task_path, chat_path = f"/v1/tasks/{tid}", f"/v1/sessions/{sid}"
        task_store.restore()
        assert tid in task_result_publication.pending_ids()
        assert not SessionStore(str(root / "sessions.json")).get(sid, uid)["messages"]

        blocked, reads, errors = [], [], []

        def local_read(route):
            req = route.request
            url = urlsplit(req.url)
            if f"{url.scheme}://{url.netloc}" != origin or req.method != "GET":
                blocked.append((req.method, url.path))
                return route.abort()
            if url.path in ("/v1/tasks", task_path):
                reads.append(url.path)
            route.continue_()

        ctx.route("**/*", local_read)
        page = ctx.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.set_default_timeout(10000)
        # A returning user has a selected chat. Without it boot creates a
        # fresh session before the task center opens.
        identity = dict(userId=uid, lastSessionId=sid, providerId="fake-model")
        page.add_init_script(f"""
            localStorage.currentId = {json.dumps(uid)};
            localStorage.identities = JSON.stringify([{json.dumps(identity)}]);
        """)
        with page.expect_response(origin + chat_path) as initial:
            page.goto(origin + "/app/")
        assert initial.value.json()["messages"] == []
        with page.expect_response(origin + task_path) as first:
            page.locator("#navTask").click()
        assert first.value.json()["result_publication"] == dict(status="pending", message_ref=None)
        status = page.locator("#taskPublication")
        expect(status).to_have_text("结果待写入相关聊天，可先在这里查看。")
        expect(page.locator("#taskOutcome")).to_contain_text(task.final_answer)
        before = len(reads)
        with page.expect_response(origin + task_path, timeout=16000) as refreshed:
            assert task_result_publication.publish(tid, sessions) == "published"
        receipt = refreshed.value.json()["result_publication"]
        ref = SessionStore.task_result_ref(sid, uid, tid)
        assert uuid.UUID(ref).version == 5
        assert receipt == dict(status="published", message_ref=ref)
        expect(status).to_have_text("结果已写入相关聊天。")
        assert reads[before:] == ["/v1/tasks", task_path]
        page.wait_for_timeout(11000)
        assert reads[before:] == ["/v1/tasks", task_path]

        page.locator("#setBack").click()
        page.locator("#closeSettings").click()
        with page.expect_response(origin + chat_path) as history:
            page.locator("#sessionGroups .sb-item").first.click()
        bubble, = history.value.json()["messages"]
        assert bubble["message_ref"] == ref and bubble["task_result_id"] == tid
        assert bubble["content"] == task.final_answer
        expect(page.locator("#messages .msg.assistant")).to_have_count(1)
        expect(page.locator("#messages .msg.assistant")).to_contain_text(task.final_answer)
        assert not blocked and not errors

    with browser.new_context(service_workers="block") as second:
        second.add_cookies([dict(name=SESSION_COOKIE, url=origin,
                                 value=other["Authorization"].removeprefix("Bearer "), httpOnly=True)])
        foreign = second.request.get(origin + "/v1/auth/me", max_redirects=0)
        assert foreign.status == 200 and foreign.json()["user_id"] != uid
        for path in (task_path, chat_path):
            assert second.request.get(origin + path, max_redirects=0).status == 404

    task_store.restore()
    assert task_result_publication.detail(task_store.get_task(tid)) == receipt
    saved = SessionStore(str(root / "sessions.json")).get(sid, uid)
    assert saved["task_result_receipts"] == {tid: ref}
    row, = saved["messages"]
    assert row["message_ref"] == ref and row["content"] == task.final_answer


def test_browser_reads_owner_session_content_search(product_browser, delivery_origin, enforced, outbox, monkeypatch):
    """FEI-79: real drawer and loopback search route, synthetic accounts only."""
    from app.session import session_store

    browser, expect = product_browser
    sessions, _, _, root = outbox
    origin = delivery_origin
    owner, other = enforced("正文检索甲"), enforced("正文检索乙")
    keyword = "仅在正文的图书馆"
    common = "共享合成关键词"
    search_path = "/v1/session-search"

    def cookie(context, headers):
        context.add_cookies([dict(name=SESSION_COOKIE, url=origin,
                                 value=headers["Authorization"].removeprefix("Bearer "), httpOnly=True)])
        response = context.request.get(origin + "/v1/auth/me", max_redirects=0)
        assert response.status == 200
        return response.json()["user_id"]

    def add_chat(uid, title, body):
        sid = sessions.create("fake-model", uid)["session_id"]
        assert sessions.add_message(sid, uid, "user", title)
        assert sessions.add_message(sid, uid, "assistant", body)
        return sid

    with browser.new_context(service_workers="block", viewport={"width": 1440, "height": 900}) as ctx, \
            browser.new_context(service_workers="block") as second:
        uid, foreign_uid = cookie(ctx, owner), cookie(second, other)
        assert uid != foreign_uid
        initial = add_chat(uid, "初始会话", common)
        matched = add_chat(uid, "历史文档", keyword + common)
        foreign = add_chat(foreign_uid, "外国账户会话", keyword)
        before = (root / "sessions.json").read_bytes()
        blocked, errors, requests = [], [], []
        old_server = False

        def local_read(route):
            req = route.request
            url = urlsplit(req.url)
            if f"{url.scheme}://{url.netloc}" != origin:
                blocked.append((req.method, url.path))
                return route.abort()
            if req.method == "GET":
                return route.continue_()
            if req.method == "POST" and url.path == search_path:
                requests.append((req.post_data_json, req.headers.get("x-fenver-expected-owner")))
                if old_server:
                    return route.fulfill(status=404, json={"detail": "Not Found"})
                return route.continue_()
            blocked.append((req.method, url.path))
            return route.abort()

        ctx.route("**/*", local_read)
        page = ctx.new_page()
        page.set_default_timeout(10000)
        page.on("pageerror", lambda error: errors.append(str(error)))
        identity = dict(userId=uid, lastSessionId=initial, providerId="fake-model")
        page.add_init_script(f"""
            localStorage.currentId = {json.dumps(uid)};
            localStorage.identities = JSON.stringify([{json.dumps(identity)}]);
        """)
        with page.expect_response(origin + f"/v1/sessions/{initial}"):
            page.goto(origin + "/app/")
        drawer = page.locator("#sessionGroups")
        search = page.locator("#sessionSearch")
        expect(drawer.locator(".sb-item", has_text="历史文档")).to_be_visible()
        with page.expect_response(origin + search_path) as result:
            search.fill(keyword)
        assert result.value.status == 200
        assert "no-store" in result.value.headers["cache-control"]
        data = result.value.json()
        assert data["complete"] is True
        assert [row["session_id"] for row in data["sessions"]] == [matched]
        assert keyword not in json.dumps(data, ensure_ascii=False)
        expect(drawer.locator(".sb-item")).to_have_count(1)
        expect(drawer.locator(".sb-item", has_text="历史文档")).to_be_visible()
        expect(drawer).not_to_contain_text("外国账户会话")
        with page.expect_response(origin + f"/v1/sessions/{matched}"):
            drawer.locator(".sb-item", has_text="历史文档").locator("button.title").click()
        expect(page.locator("#messages .msg.assistant")).to_contain_text(keyword)

        # A bounded result is clear about incompleteness, rather than a false
        # no-match answer. Only the server-defined limited result is shown.
        monkeypatch.setattr(session_store, "SEARCH_MAX_RESULTS", 1)
        with page.expect_response(origin + search_path) as capped:
            search.fill(common)
        assert capped.value.json()["complete"] is False
        expect(drawer.get_by_role("status")).to_have_text("仅显示部分匹配结果")
        expect(drawer.locator(".sb-item")).to_have_count(1)

        # An older deployed backend cannot perform content search. The same
        # drawer remains usable for title matching, with a truthful status.
        old_server = True
        with page.expect_response(origin + search_path) as legacy:
            search.fill("初始会话")
        assert legacy.value.status == 404
        expect(drawer.get_by_role("status")).to_have_text("正文搜索暂不可用，仅显示标题匹配")
        expect(drawer.locator(".sb-item", has_text="初始会话")).to_be_visible()
        assert requests == [({"query": keyword}, uid), ({"query": common}, uid), ({"query": "初始会话"}, uid)]
        assert not blocked and not errors

        # Independent synthetic identity, same endpoint and search text.
        res = second.request.post(origin + search_path, data={"query": keyword},
                                  headers={"X-Fenver-Expected-Owner": foreign_uid, "X-CSRF": "1"}, max_redirects=0)
        assert res.status == 200
        assert [row["session_id"] for row in res.json()["sessions"]] == [foreign]
        assert (root / "sessions.json").read_bytes() == before


def test_browser_archives_and_restores_owner_session(product_browser, delivery_origin, enforced, outbox):
    """FEI-81: actual drawer, archive lifecycle and preserved draft on the isolated server."""
    browser, expect = product_browser
    sessions, _, _, root = outbox
    origin = delivery_origin
    archive_path = "/v1/session-archive"
    search_path = "/v1/session-search"
    owner, other = enforced("归档甲"), enforced("归档乙")

    def cookie(context, headers):
        context.add_cookies([dict(name=SESSION_COOKIE, url=origin,
                                 value=headers["Authorization"].removeprefix("Bearer "), httpOnly=True)])
        me = context.request.get(origin + "/v1/auth/me", max_redirects=0)
        assert me.status == 200
        return me.json()["user_id"]

    def add_chat(uid, title, body):
        sid = sessions.create("fake-model", uid)["session_id"]
        assert sessions.add_message(sid, uid, "user", title)
        assert sessions.add_message(sid, uid, "assistant", body)
        return sid

    with browser.new_context(service_workers="block", viewport={"width": 1440, "height": 900}) as ctx, \
            browser.new_context(service_workers="block") as second:
        uid, foreign_uid = cookie(ctx, owner), cookie(second, other)
        assert uid != foreign_uid
        keyword = "仅正文中的归档关键词"
        active = add_chat(uid, "归档目标会话", keyword)
        other_sid = add_chat(uid, "常用会话", "其他内容")
        foreign_sid = add_chat(foreign_uid, "其他账号归档记录", keyword)
        assert sessions.set_archived(foreign_sid, foreign_uid, True)
        previous = sessions.get(active, uid)
        blocked, errors, writes = [], [], []
        old_server = False

        def local_route(route):
            req = route.request
            url = urlsplit(req.url)
            if f"{url.scheme}://{url.netloc}" != origin:
                blocked.append((req.method, url.path))
                return route.abort()
            if req.method == "GET":
                if old_server and url.path == archive_path:
                    return route.fulfill(status=404, json={"detail": "Not Found"})
                return route.continue_()
            if (req.method, url.path) in {("PUT", archive_path), ("POST", search_path)}:
                writes.append((req.method, url.path, req.post_data_json, req.headers.get("x-fenver-expected-owner")))
                return route.continue_()
            blocked.append((req.method, url.path))
            return route.abort()

        ctx.route("**/*", local_route)
        page = ctx.new_page()
        page.set_default_timeout(10000)
        page.on("pageerror", lambda error: errors.append(str(error)))
        identity = dict(userId=uid, lastSessionId=active, providerId="fake-model")
        page.add_init_script(f"""
            localStorage.currentId = {json.dumps(uid)};
            localStorage.identities = JSON.stringify([{json.dumps(identity)}]);
        """)
        with page.expect_response(origin + archive_path) as loaded:
            page.goto(origin + "/app/")
        assert loaded.value.status == 200
        assert loaded.value.json() == {"archived_session_ids": []}
        assert "no-store" in loaded.value.headers["cache-control"]
        drawer = page.locator("#sessionGroups")
        row = drawer.locator(".sb-item", has_text="归档目标会话")
        toggle = page.locator("#sessionArchiveToggle")
        editor = page.locator("#input")
        expect(toggle).to_have_text("已归档 (0)")
        expect(page.locator("#messages .msg.assistant")).to_contain_text(keyword)
        expect(editor).to_be_editable()
        editor.fill("尚未发送的合成草稿")
        with page.expect_response(lambda res: res.url == origin + archive_path and res.request.method == "PUT") as mutation:
            row.get_by_role("button", name="归档会话", exact=True).click()
        assert mutation.value.status == 200
        assert mutation.value.json() == {"session_id": active, "archived": True}
        expect(row).to_have_count(0)
        expect(toggle).to_have_text("已归档 (1)")
        expect(editor).to_have_value("尚未发送的合成草稿")
        expect(page.locator("#messages .msg.assistant")).to_contain_text(keyword)
        assert sessions.archived_session_ids(uid) == [active]

        # Search crosses the archive boundary, and the current session remains open.
        search = page.locator("#sessionSearch")
        with page.expect_response(origin + search_path) as matches:
            search.fill(keyword)
        assert [r["session_id"] for r in matches.value.json()["sessions"]] == [active]
        expect(row.locator("button.title")).to_contain_text("已归档")
        search.fill("")
        expect(row).to_have_count(0)
        toggle.click()
        expect(row).to_be_visible()
        expect(drawer.locator(".sb-item", has_text="常用会话")).to_have_count(0)
        with page.expect_response(lambda res: res.url == origin + archive_path and res.request.method == "PUT") as restored:
            row.get_by_role("button", name="恢复会话", exact=True).click()
        assert restored.value.status == 200
        assert restored.value.json() == {"session_id": active, "archived": False}
        expect(row).to_have_count(0)
        expect(drawer).to_contain_text("还没有归档会话")
        toggle.click()
        expect(row).to_be_visible()
        expect(drawer.locator(".sb-item", has_text="常用会话")).to_be_visible()
        expect(editor).to_have_value("尚未发送的合成草稿")
        assert sessions.get(active, uid) == previous
        assert sessions.get(other_sid, uid) is not None

        foreign = second.request.get(origin + archive_path, headers={"X-Fenver-Expected-Owner": foreign_uid},
                                     max_redirects=0)
        assert foreign.status == 200
        assert foreign.json() == {"archived_session_ids": [foreign_sid]}
        assert not sessions.archived_session_ids(uid)

        # An older server must never make legacy conversations disappear.
        # End the modern page first. Its final drawer refresh may still be in
        # flight, and a reload listener could otherwise capture that old 200.
        page.close()
        old_server = True
        legacy_page = ctx.new_page()
        legacy_page.set_default_timeout(10000)
        legacy_page.on("pageerror", lambda error: errors.append(str(error)))
        legacy_page.add_init_script(f"""
            localStorage.currentId = {json.dumps(uid)};
            localStorage.identities = JSON.stringify([{json.dumps(identity)}]);
        """)
        with legacy_page.expect_response(origin + archive_path) as legacy:
            legacy_page.goto(origin + "/app/")
        assert legacy.value.status == 404
        drawer = legacy_page.locator("#sessionGroups")
        row = drawer.locator(".sb-item", has_text="归档目标会话")
        toggle = legacy_page.locator("#sessionArchiveToggle")
        expect(drawer.get_by_role("status")).to_have_text("归档状态暂不可用，显示全部会话")
        expect(toggle).to_be_hidden()
        expect(row).to_be_visible()
        expect(drawer.locator(".sb-item", has_text="常用会话")).to_be_visible()
        expect(drawer).not_to_contain_text("其他账号归档记录")
        assert writes == [
            ("PUT", archive_path, {"session_id": active, "archived": True}, uid),
            ("POST", search_path, {"query": keyword}, uid),
            ("PUT", archive_path, {"session_id": active, "archived": False}, uid),
        ]
        assert not blocked and not errors
    assert SessionStore(str(root / "sessions.json")).get(active, uid) == previous
