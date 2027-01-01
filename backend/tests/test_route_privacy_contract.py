"""每条真实 /v1 路由应有明确的数据可见性类别。

注册表闭合是评审门槛，不是对端点业务逻辑的静态安全证明。角色守卫另外核对；
真实属主、陌生人、管理员和已知例外由下面的哨兵测试及各领域行为测试兜住。
"""
from collections import Counter

import pytest
from fastapi import FastAPI

from app.core import authz, stream_events as se, stream_runs
from app.main import app
from tests.test_route_auth_contract import _route_guards, _v1_routes


# 每条方法/路径单独登记；不能把整个 /v1/admin 或 /v1/memory 前缀当免责。
# 这些类别记录现有行为，不等同于认可长期产品策略，也不能据此扩张读写权限。
PRIVACY_CLASSES = {
    "owner_private": """
POST /v1/chat
POST /v1/chat/summarize
POST /v1/chat/suggestions
POST /v1/approval/confirm
GET /v1/approval/{ticket_id}
POST /v1/sessions
GET /v1/sessions
POST /v1/session-search
GET /v1/session-archive
PUT /v1/session-archive
GET /v1/sessions/{session_id}
DELETE /v1/sessions/{session_id}
PUT /v1/sessions/{session_id}/messages
PUT /v1/sessions/{session_id}/messages/{message_ref}/reaction
POST /v1/sessions/{session_id}/export-ticket
GET /v1/schedule
PUT /v1/schedule
POST /v1/automations/proposals
GET /v1/automations/proposals
POST /v1/automations/proposals/{proposal_id}/confirm
GET /v1/automations
GET /v1/automations/capabilities
GET /v1/automations/{automation_id}
POST /v1/automations/{automation_id}/state
POST /v1/automations/{automation_id}/edit
POST /v1/uploads
GET /v1/uploads/{upload_id}/file
DELETE /v1/uploads/{upload_id}
POST /v1/feedback
POST /v1/feedback/scoped
POST /v1/agent/run
POST /v1/agent/orchestrate
POST /v1/tasks
POST /v1/tasks/{task_id}/resume
POST /v1/tasks/{task_id}/followups
POST /v1/memory/add
POST /v1/memory/search
DELETE /v1/memory/delete
PUT /v1/memory/update
GET /v1/memory/list
GET /v1/me/providers
POST /v1/me/providers
PUT /v1/me/providers/{provider_id}
DELETE /v1/me/providers/{provider_id}
POST /v1/me/providers/default
POST /v1/me/providers/{provider_id}/test
POST /v1/me/providers/test
GET /v1/me/usage
GET /v1/auth/avatar
PUT /v1/auth/avatar
GET /v1/auth/avatar/image
PUT /v1/auth/avatar/image
POST /v1/device/context
GET /v1/device/context
POST /v1/device/context/provider-binding
DELETE /v1/device/context
""",
    # 管理员也只可修改自己的记忆权重。
    "admin_owner_private": """
POST /v1/memory/decay
""",
    # 历史特例：任务运维视图保留目标、问题、结果；游标内部仅属主可见；
    # 非属主管理员可取消/移除任务，不可回答/授权。续播管理员可看正文，不可看留痕。
    "admin_task_stream_exception": """
POST /v1/chat/stream
POST /v1/chat/stream/{run_id}/cancel
GET /v1/tasks/{task_id}
GET /v1/tasks
POST /v1/tasks/{task_id}/cancel
DELETE /v1/tasks/{task_id}
""",
    # 用户主动向管理员提交的反馈，不是一般附件或会话读取权。
    "user_to_admin_submission": """
POST /v1/user-feedback
""",
    "admin_submitted_feedback": """
GET /v1/admin/user-feedback
GET /v1/admin/user-feedback/export.csv
POST /v1/admin/user-feedback/{fb_id}/read
DELETE /v1/admin/user-feedback/{fb_id}
GET /v1/admin/user-feedback/{fb_id}/image/{index}
""",
    # 运行维护信息：统计、帐号与审计，不能借新路由返回私人会话/记忆原文。
    "admin_operations": """
GET /v1/memory/stats
GET /v1/admin/usage
GET /v1/admin/search-usage
GET /v1/admin/users
POST /v1/admin/users
POST /v1/admin/users/{user_id}/disable
POST /v1/admin/users/{user_id}/enable
POST /v1/admin/users/{user_id}/reset-password
POST /v1/admin/users/{user_id}/rotate-token
DELETE /v1/admin/users/{user_id}
GET /v1/admin/audit
GET /v1/admin/security/summary
GET /v1/admin/security/events
""",
    # 站点级配置与凭据管理，不是用户私有模型池。
    "admin_config": """
GET /v1/providers
POST /v1/providers
PUT /v1/providers/{provider_id}
DELETE /v1/providers/{provider_id}
POST /v1/providers/{provider_id}/default
POST /v1/providers/{provider_id}/test
POST /v1/providers/test
GET /v1/search-keys
PUT /v1/search-keys/{source}
DELETE /v1/search-keys/{source}
POST /v1/admin/config
GET /v1/admin/mcp/stdio
PUT /v1/admin/mcp/stdio/servers/{server_id}
DELETE /v1/admin/mcp/stdio/servers/{server_id}
PUT /v1/admin/mcp/stdio/settings
""",
    "self_account_or_catalog": """
POST /v1/auth/renew
POST /v1/auth/admin-reauth
POST /v1/auth/change-password
GET /v1/auth/me
POST /v1/auth/adopt
POST /v1/auth/logout
GET /v1/models
GET /v1/config
POST /v1/search/source
""",
    "public_bootstrap_or_release": """
POST /v1/auth/register
POST /v1/auth/login
POST /v1/auth/reset
POST /v1/auth/reauth
GET /v1/release/latest
GET /v1/update/info
""",
    # 以一次性票据为凭据：只允许兑换已签发给属主的会话，不能凭 session_id 下载。
    "export_capability": """
GET /v1/exports/{ticket_id}
""",
}
ADMIN_CLASSES = {"admin_owner_private", "admin_submitted_feedback", "admin_operations",
                 "admin_config"}
AUTH_CLASSES = {"owner_private", "admin_task_stream_exception", "user_to_admin_submission",
                "self_account_or_catalog"}
PUBLIC_CLASSES = {"public_bootstrap_or_release", "export_capability"}


def _inventory(app_obj):
    pairs = []
    for route in _v1_routes(app_obj):
        methods = getattr(route, "methods", None)
        for method in ({"WS"} if methods is None else methods - {"HEAD", "OPTIONS"}):
            pairs.append((f"{method} {route.path}", route))
    return pairs


def _registered_classes():
    entries = [(key.strip(), group) for group, text in PRIVACY_CLASSES.items()
               for key in text.strip().splitlines()]
    counts = Counter(key for key, _ in entries)
    assert all(count == 1 for count in counts.values()), counts
    return dict(entries)


def _unclassified(app_obj):
    return {key for key, _ in _inventory(app_obj)} - _registered_classes().keys()


def test_live_route_privacy_inventory_is_exact():
    """新路径、同路径新增方法、隐藏在新前缀的路由均不能静默进来。"""
    classes = _registered_classes()
    live = _inventory(app)
    counts = Counter(key for key, _ in live)
    assert all(count == 1 for count in counts.values()), counts
    assert not _unclassified(app), f"未分类的新路由：{sorted(_unclassified(app))}"
    assert not classes.keys() - counts.keys(), (
        f"已失效的分类条目：{sorted(classes.keys() - counts.keys())}")
    assert ADMIN_CLASSES | AUTH_CLASSES | PUBLIC_CLASSES == PRIVACY_CLASSES.keys()
    for key, route in live:
        group = classes[key]
        guards = _route_guards(route)
        if group in ADMIN_CLASSES:
            assert authz.require_admin in guards, (key, group)
        elif group in AUTH_CLASSES:
            assert authz.current_principal in guards, (key, group)
        else:
            assert route.path in authz.PUBLIC_PATHS or route.path in authz.PUBLIC_ROUTE_TEMPLATES, key


def test_new_methods_and_routes_are_rejected_even_with_identity_guard():
    probe = FastAPI()

    @probe.get("/v1/memory/list")
    def existing(principal=authz.CurrentPrincipal):
        pass

    @probe.post("/v1/memory/list")
    def new_method(principal=authz.CurrentPrincipal):
        pass

    @probe.get("/v1/admin/new-data-dump")
    def new_route(principal=authz.RequireAdmin):
        pass

    @probe.websocket("/v1/private/live")
    async def new_socket(ws, principal=authz.CurrentPrincipal):
        pass

    assert _unclassified(probe) == {
        "POST /v1/memory/list", "GET /v1/admin/new-data-dump", "WS /v1/private/live"}


BOOT = {"Authorization": "Bearer boot-token"}


def test_private_record_sentinels_are_invisible_to_other_user_and_admin(client, enforced, monkeypatch):
    """同一真实 ASGI app：管理员身份并不自动成为会话、附件和记忆的属主。"""
    from app.memory import memory_router as mr
    owner, other = enforced("隐私属主"), enforced("隐私旁人")
    secrets = {"session": "privacy-session-2913", "upload": "privacy-upload-2913",
               "memory": "privacy-memory-2913"}
    # 隔离假的记忆库；真 ChromaDB 的同一归属矩阵已有 test_isolation.py 用例。
    monkeypatch.setattr(mr, "fake_store", mr.FakeMemoryStore())
    sid = client.post("/v1/sessions", headers=owner).json()["session_id"]
    memory_id = None
    upload_id = None
    try:
        assert client.put(f"/v1/sessions/{sid}/messages", headers=owner,
                          json={"messages": [{"role": "user", "content": secrets["session"]}],
                                "base_revision": client.get(f"/v1/sessions/{sid}", headers=owner).headers["X-Fenver-History-Revision"]}).status_code == 200
        up = client.post("/v1/uploads", headers=owner,
                         files={"file": ("secret.txt", secrets["upload"].encode(), "text/plain")})
        assert up.status_code == 200, up.text
        upload_id = up.json()["id"]
        mem = client.post("/v1/memory/add", headers=owner,
                          json={"content": secrets["memory"], "summarize": False})
        assert mem.status_code == 200, mem.text
        memory_id = mem.json()["memory_id"]
        for path, sentinel in ((f"/v1/sessions/{sid}", secrets["session"]),
                               (f"/v1/uploads/{upload_id}/file", secrets["upload"])):
            mine = client.get(path, headers=owner)
            assert mine.status_code == 200 and sentinel in mine.text
            for headers in (other, BOOT):
                foreign = client.get(path, headers=headers)
                assert foreign.status_code == 404 and sentinel not in foreign.text
        assert secrets["memory"] in client.get("/v1/memory/list", headers=owner).text
        # The new read-only search is private even to an authenticated administrator.
        # Only summaries are returned; a user's private keyword never becomes another
        # account's match. Keep the existing explicit route guard inventory closed.
        search = {"query": secrets["session"]}
        mine = client.post("/v1/session-search", headers=owner, json=search)
        assert mine.status_code == 200 and mine.headers["Cache-Control"] == "private, no-store"
        assert [row["session_id"] for row in mine.json()["sessions"]] == [sid]
        for headers in (other, BOOT):
            foreign = client.post("/v1/session-search", headers=headers, json=search)
            assert foreign.status_code == 200
            assert sid not in foreign.text and secrets["session"] not in foreign.text
        for headers in (other, BOOT):
            for path in ("/v1/sessions", "/v1/memory/list"):
                result = client.get(path, headers=headers)
                assert result.status_code == 200
                assert sid not in result.text and all(v not in result.text for v in secrets.values())
            export = client.post(f"/v1/sessions/{sid}/export-ticket", headers=headers)
            assert export.status_code == 404 and secrets["session"] not in export.text
        aggregate = client.get("/v1/memory/stats", headers=BOOT)
        assert aggregate.status_code == 200 and secrets["memory"] not in aggregate.text
    finally:
        if memory_id:
            client.request("DELETE", "/v1/memory/delete", headers=owner,
                           json={"memory_ids": [memory_id]})
        if upload_id:
            client.delete(f"/v1/uploads/{upload_id}", headers=owner)
        client.delete(f"/v1/sessions/{sid}", headers=owner)


def test_task_and_stream_admin_projection_remains_explicit(client, enforced, monkeypatch, tmp_path):
    from app.agents import task_store as ts
    owner, other = enforced("任务属主"), enforced("任务旁人")
    uid = client.get("/v1/auth/me", headers=owner).json()["user_id"]
    monkeypatch.setenv("TASKS_DB_PATH", str(tmp_path / "tasks.json"))
    old_tasks = dict(ts.task_store)
    ts.restore()
    task = ts.Task(goal="shared-task-goal-281", subtasks=["查询"], user_id=uid)
    ts.task_store[task.task_id] = task
    task.set_status(ts.TaskStatus.RUNNING)
    task.wait_for_user("shared-question-281", {"arguments": {"secret": "private-task-281"}})
    run = stream_runs.create_run(user_id=uid, session_id="isolated")
    run.append(se.start_frame(run.message_id, "fake"))
    run.append(se.thinking_frame("private-trace-281"))
    run.append(se.content_frame("shared-stream-answer-281"))
    run.append(se.done_frame("shared-stream-answer-281", run.message_id, "fake"))
    run.finish("completed")
    try:
        path = f"/v1/tasks/{task.task_id}"
        mine = client.get(path, headers=owner)
        assert mine.status_code == 200 and "private-task-281" in mine.text
        assert client.get(path, headers=other).status_code == 404
        admin = client.get(path, headers=BOOT)
        assert admin.status_code == 200
        assert admin.json()["resume_cursor"] == {"question": "shared-question-281"}
        assert "private-task-281" not in admin.text and "shared-task-goal-281" in admin.text
        # The operational exception permits viewing the public projection, never answering.
        denied = client.post(path + "/resume", headers=BOOT, json={
            "expected_waiting_since": task.waiting_since, "user_answer": "unauthorized"})
        assert denied.status_code == 404
        def replay(headers):
            return client.post("/v1/chat/stream", headers={
                **headers, "Last-Event-ID": f"{run.run_id}:0"},
                json={"messages": [{"role": "user", "content": "unused"}]})
        mine = replay(owner)
        assert mine.status_code == 200 and "private-trace-281" in mine.text
        assert replay(other).status_code == 410
        admin = replay(BOOT)
        assert admin.status_code == 200 and "shared-stream-answer-281" in admin.text
        assert "private-trace-281" not in admin.text
    finally:
        with stream_runs._lock:
            stream_runs._runs.pop(run.run_id, None)
        ts.task_store.clear()
        # Restore only memory; the fixture's old disk remains untouched.
        for key, value in old_tasks.items():
            dict.__setitem__(ts.task_store, key, value)


def test_explicit_feedback_submission_is_admin_visible_not_other_uploads(
        client, enforced, monkeypatch, tmp_path):
    from app import user_feedback_storage
    monkeypatch.setattr(user_feedback_storage, "USER_FEEDBACK_FILE",
                        str(tmp_path / "feedback.json"))
    owner, other = enforced("反馈属主"), enforced("反馈旁人")
    sent = client.post("/v1/user-feedback", headers=owner,
                       json={"text": "submitted-feedback-281"})
    assert sent.status_code == 200, sent.text
    denied = client.get("/v1/admin/user-feedback", headers=other)
    assert denied.status_code == 403 and "submitted-feedback-281" not in denied.text
    admin = client.get("/v1/admin/user-feedback", headers=BOOT)
    assert admin.status_code == 200 and "submitted-feedback-281" in admin.text
