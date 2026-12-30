"""FEI-31. Real product DOM, isolated synthetic HTTP and SSE, no live backend."""
import json
import mimetypes
import os
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

STATIC = Path(__file__).resolve().parents[1] / "app/web/static"
ORIGIN = "https://fei31.invalid"
SID = "11111111-1111-4111-8111-111111111111"
OTHER = "22222222-2222-4222-8222-222222222222"
PID = "33333333-3333-4333-8333-333333333333"
AID = "44444444-4444-5444-8444-444444444444"
MID = "55555555-5555-4555-8555-555555555555"
REF = "66666666-6666-4666-8666-666666666666"
CONFIRM = f"/v1/automations/proposals/{PID}/confirm"
NOW = "2026-12-28T00:00:00+00:00"
PROMPT = "怎么安排合成练习？"
ANSWER = "先整理测试计划。"
FOLLOW = "分成哪几个练习阶段？"


class Fixture:
    def __init__(self):
        self.writes = []
        self.errors = []
        self.sessions = {
            sid: dict(session_id=sid, title=title, model="fake", created_at=NOW, messages=[])
            for sid, title in [(SID, "练习甲"), (OTHER, "练习乙")]
        }
        self.proposal = None
        self.tasks = {}

    def history(self):
        self.sessions[SID]["messages"] = [
            dict(role="user", content=PROMPT, message_ref=REF, created_at=NOW),
            dict(role="assistant", content=ANSWER, message_ref=MID, message_id=MID, created_at=NOW),
        ]

    def route(self, route):
        req = route.request
        url = urlsplit(req.url)
        path = url.path
        if f"{url.scheme}://{url.netloc}" != ORIGIN:
            self.errors.append(req.url)
            return route.abort()
        if req.method == "GET" and path.startswith("/app/"):
            file = (STATIC / (path[5:] or "index.html")).resolve()
            if file.is_relative_to(STATIC) and file.is_file():
                body = file.read_bytes()
                if file.name in ("index.html", "sw.js"):
                    body = body.replace(b"__ASSET_TOKEN__", b"fixture")
                return route.fulfill(body=body, content_type=mimetypes.guess_type(file)[0])
        if req.method != "GET":
            self.writes.append((req.method, path, req.post_data_json))
            if req.method != "POST":
                return route.abort()
            if path == "/v1/chat/stream":
                self.history()
                frames = [dict(type="start", message_id=MID, user_message_ref=REF),
                          dict(type="content", text=ANSWER),
                          dict(type="done", status="completed", full_text=ANSWER, message_id=MID)]
                return route.fulfill(content_type="text/event-stream",
                                     body="".join(f"data: {json.dumps(f)}\n\n" for f in frames))
            if path == "/v1/chat/suggestions":
                return route.fulfill(json={"source": "model", "suggestions": [FOLLOW]})
            if path == CONFIRM and self.proposal:
                allow = req.post_data_json["decision"] == "allow"
                result = dict(proposal_id=PID, status="confirmed" if allow else "rejected",
                              automation_id=AID if allow else None)
                self.proposal.update(result)
                return route.fulfill(status=202, json=dict(result, replayed=False))
            if path == f"/v1/tasks/{AID}/followups":
                return route.abort("connectionreset")
            if path == "/v1/tasks/sample/resume":
                allow = req.post_data_json["approval_decision"] == "allow"
                task = self.tasks["sample"]
                task.update(status="completed" if allow else "cancelled", approval=None)
                return route.fulfill(json=task)
            return route.fulfill(status=404, json={})
        if path == "/v1/auth/me":
            return route.fulfill(json=dict(username="合成", user_id="fixture", role="user"))
        if path == "/v1/models":
            return route.fulfill(json={"default": "fake", "models": [
                dict(id="fake", name="模拟", shared=True, usable=True, max_context_k=64)]})
        if path == "/v1/sessions":
            return route.fulfill(json={"sessions": list(self.sessions.values())})
        for sid, session in self.sessions.items():
            if path == f"/v1/sessions/{sid}":
                return route.fulfill(json=session, headers={
                    "X-Fenver-History-Revision": ("b" if session["messages"] else "a") * 64})
        if path == "/v1/automations/proposals":
            show = self.proposal and parse_qs(url.query).get("session_id") == [SID]
            return route.fulfill(headers={"Cache-Control": "no-store"}, json={"proposals": [self.proposal] if show else []})
        if path == "/v1/automations":
            return route.fulfill(headers={"Cache-Control": "no-store"}, json={"automations": []})
        if path == "/v1/tasks":
            return route.fulfill(json={"tasks": list(self.tasks.values())})
        for key, task in self.tasks.items():
            if path == f"/v1/tasks/{key}":
                return route.fulfill(json=task)
        return route.fulfill(status=404, json={})


@pytest.fixture(scope="module")
def product_browser():
    required = os.getenv("FENVER_REQUIRE_WEB_BROWSER") == "1"
    try:
        import playwright.sync_api as pw
    except ImportError:
        if required:
            raise
        pytest.skip("Playwright missing")
    with pw.sync_playwright() as p:
        exe = os.getenv("FENVER_QA_CHROMIUM_EXECUTABLE") or p.chromium.executable_path
        if not Path(exe).is_file() and not required:
            pytest.skip("Chromium missing")
        browser = p.chromium.launch(executable_path=exe)
        try:
            yield browser, pw.expect
        finally:
            browser.close()


@pytest.fixture
def ui(product_browser, request):
    browser, expect = product_browser
    app = Fixture()
    identity = dict(userId="fixture", lastSessionId=OTHER, provider="fake")
    storage = {"cookies": [], "origins": [{"origin": ORIGIN, "localStorage": [
        {"name": "identities", "value": json.dumps([identity])},
        {"name": "currentId", "value": "fixture"},
    ]}]}
    ctx = browser.new_context(service_workers="block", storage_state=storage,
                              viewport=dict(width=1440, height=900), **getattr(request, "param", {}))
    ctx.route("**/*", app.route)
    page = ctx.new_page()
    page.set_default_timeout(15000)
    page.on("pageerror", lambda error: app.errors.append(str(error)))
    try:
        yield app, page, expect
    finally:
        ctx.close()
    assert not app.errors


def open_chat(page):
    page.goto(ORIGIN + "/app/", wait_until="domcontentloaded")
    change_chat(page, "练习甲")


def change_chat(page, name):
    page.locator("#sessionGroups .sb-item", has_text=name).click()
    page.locator("#sessionGroups .sb-item.active", has_text=name).wait_for()


@pytest.mark.parametrize("choice", ["allow", "reject", "expired", "stale"])
def test_reminder_card_reopen(ui, choice):
    app, page, expect = ui
    app.history()
    app.proposal = dict(kind="reminder", title="练习提醒", text="整理笔记",
                        due_at="2035-01-01T00:05:00Z", recurrence="once", timezone="UTC",
                        notification_enabled=True, max_runs=1, session_id=SID, proposal_id=PID,
                        assistant_message_id=MID, status="expired" if choice == "expired" else "pending",
                        automation_id=None, expires_at="2035-01-01T00:04:00Z")
    open_chat(page)
    messages = page.locator("#messages")
    accept = messages.get_by_role("button", name="确认创建")
    reject = messages.get_by_role("button", name="拒绝", exact=True)
    expected = []
    terminal = "已过期"
    if choice != "expired":
        expect(accept).to_be_visible()
        if choice == "stale":
            app.proposal["status"] = "expired"
            accept.click()
            expect(messages).to_contain_text("确认结果未核对")
        else:
            (accept if choice == "allow" else reject).click()
            terminal = "已确认创建" if choice == "allow" else "已拒绝"
            expected.append(("POST", CONFIRM, dict(expected_user_id="fixture", session_id=SID, decision=choice)))
            expect(messages).to_contain_text(terminal)
    else:
        expect(messages).to_contain_text(terminal)
    expect(accept).to_be_hidden()
    expect(reject).to_be_hidden()
    change_chat(page, "练习乙")
    expect(messages).not_to_contain_text("练习提醒")
    change_chat(page, "练习甲")
    expect(messages).to_contain_text(terminal)
    expect(accept).to_be_hidden()
    expect(reject).to_be_hidden()
    page.reload()
    expect(messages).to_contain_text(terminal)
    expect(accept).to_be_hidden()
    expect(reject).to_be_hidden()
    assert app.writes == expected


def test_model_followup_fills_only_and_restores_draft(ui):
    app, page, expect = ui
    open_chat(page)
    page.locator("#whoRow").click()
    page.locator("#followUpModelEnabled").check()
    page.locator("#closeSettings").click()
    composer = page.locator("#input")
    composer.fill(PROMPT)
    page.locator("#sendBtn").click()
    suggestion = page.locator("#suggestions").get_by_text(FOLLOW, exact=True)
    expect(suggestion).to_be_visible()
    expect(page.locator(".msg.assistant time")).to_have_attribute("datetime", NOW)
    expect(composer).to_be_focused()
    suggestion.click()
    expect(composer).to_have_value(FOLLOW)
    expect(composer).to_be_focused()
    change_chat(page, "练习乙")
    expect(composer).to_have_value("")
    change_chat(page, "练习甲")
    expect(page.locator("#messages")).to_contain_text(ANSWER)
    expect(composer).to_have_value(FOLLOW)
    expect(page.locator("#messages")).not_to_contain_text(FOLLOW)
    assert [(m, path) for m, path, _ in app.writes] == [
        ("POST", "/v1/chat/stream"), ("POST", "/v1/chat/suggestions")]
    assert app.writes[0][2]["session_id"] == SID
    assert app.writes[1][2]["message_ref"] == MID


def test_unconfirmed_task_followup_preserves_chat_through_completion(ui):
    app, page, expect = ui
    app.history()
    app.sessions[SID]["messages"][0]["source_provider_id"] = "fake"
    steering = dict(session_id=SID, provider_id="fake", attempt_id=PID,
                    accepts_input=True, followups=[])
    task = dict(task_id=AID, user_id="fixture", goal="练习任务", background=True,
                status="running", stop_requested=False, steering=steering)
    app.tasks[AID] = task
    open_chat(page)
    draft = "这段草稿留给普通对话"
    composer = page.locator("#input")
    messages = page.locator("#messages")
    expect(messages).to_contain_text(ANSWER)
    composer.fill(draft)

    def return_to_chat():
        page.locator("#setBack").click()
        page.locator("#closeSettings").click()
        expect(composer).to_be_visible()
        expect(composer).to_have_value(draft)
        expect(messages.locator(".msg")).to_have_count(2)
        expect(messages.locator(".msg.user")).to_contain_text(PROMPT)
        expect(messages.locator(".msg.assistant")).to_contain_text(ANSWER)

    page.locator("#navTask").click()
    page.locator("#taskFollowupLoad").click()
    page.locator("#taskFollowupSelect").select_option(REF)
    expect(page.locator("#taskFollowupPreview")).to_have_text(PROMPT)
    page.locator("#taskFollowupSend").click()
    notice = page.locator("#taskFollowupNotice")
    expect(notice).to_contain_text("尚未确认。只核对")
    return_to_chat()
    page.locator("#navTask").click()
    expect(notice).to_be_visible()
    expect(notice).to_contain_text("不要重复发送")
    expect(page.locator("#taskFollowupSend")).to_be_hidden()

    (write,) = app.writes
    request_id = write[2]["request_id"]
    assert request_id
    assert write == ("POST", f"/v1/tasks/{AID}/followups", dict(
        request_id=request_id, session_id=SID, expected_user_id="fixture",
        expected_provider_id="fake", expected_attempt_id=PID, message_ref=REF,
        association="explicit"))
    steering.update(accepts_input=False, followups=[
        dict(request_id=request_id, message_ref=REF, status="included", replayed=False)])
    task.update(status="completed", final_answer="合成练习结果",
                result_publication=dict(status="pending", message_ref=None))
    page.locator("#taskRefresh").click()
    expect(notice).to_contain_text("已纳入一次模型输入")
    expect(page.locator("#taskSummary")).to_have_text("办完了")
    expect(page.locator("#taskPublication")).to_have_text("结果待写入相关聊天，可先在这里查看。")
    return_to_chat()
    assert app.writes == [write]


def test_completed_task_pending_delivery_refreshes_readonly_and_stops(ui):
    """FEI-43: actual product DOM, isolated HTTP fixture, no real account or model."""
    app, page, expect = ui
    app.history()
    # Mirror SessionStore.task_result_ref without importing backend dependencies.
    import uuid
    publication_ref = str(uuid.uuid5(uuid.NAMESPACE_URL, json.dumps(
        ["fenver-task-result", "fixture", SID, AID], ensure_ascii=False)))
    task = dict(task_id=AID, user_id="fixture", goal="合成送达测试", background=True,
                status="completed", final_answer="合成任务结果",
                steering=dict(session_id=SID, provider_id="fake", attempt_id=PID,
                              accepts_input=False, followups=[]),
                result_publication=dict(status="pending", message_ref=None))
    app.tasks[AID] = task
    reads = []
    lists = []

    def capture(req):
        if req.method == "GET" and urlsplit(req.url).path == "/v1/tasks":
            lists.append(req.url)
        if req.method == "GET" and urlsplit(req.url).path == f"/v1/tasks/{AID}":
            reads.append(req.url)

    page.on("request", capture)
    open_chat(page)
    page.locator("#navTask").click()
    expect(page.locator("#taskSummary")).to_have_text("办完了")
    pending = "结果待写入相关聊天，可先在这里查看。"
    expect(page.locator("#taskPublication")).to_have_text(pending)
    expect(page.locator("#taskOutcome")).to_contain_text("合成任务结果")

    # Only the synthetic service changes its result; the browser must discover
    # it through its own 10-second read-only polling, not a manual refresh.
    before = len(reads)
    app.sessions[SID]["messages"].append(dict(role="assistant", content=task["final_answer"],
        message_ref=publication_ref, message_id=publication_ref, task_result_id=AID, created_at=NOW))
    task["result_publication"] = dict(status="published", message_ref=publication_ref)
    expect(page.locator("#taskPublication")).to_have_text(
        "结果已写入相关聊天。", timeout=16000)
    assert len(reads) > before
    stopped = len(reads)
    stopped_lists = len(lists)
    page.wait_for_timeout(11000)
    assert len(lists) == stopped_lists, "task list polling must also stop"
    assert len(reads) == stopped, "published receipt must stop detail polling"

    # Start a different synthetic pending state via the normal manual refresh,
    # then leave the task page. No background refresh may continue.
    app.sessions[SID]["messages"].pop()
    task["result_publication"] = dict(status="pending", message_ref=None)
    page.locator("#taskRefresh").click()
    expect(page.locator("#taskPublication")).to_have_text(pending)
    page.locator("#setBack").click()
    page.locator("#closeSettings").click()
    expect(page.locator("#input")).to_be_visible()
    stopped = len(reads)
    stopped_lists = len(lists)
    page.wait_for_timeout(11000)
    assert len(lists) == stopped_lists, "task list polling must also stop"
    assert len(reads) == stopped, "leaving the task page must stop detail polling"
    assert app.writes == []
    assert app.errors == []


@pytest.mark.parametrize("choice", ["allow", "reject"])
def test_task_center_decision_expired_and_timeout(ui, choice):
    app, page, expect = ui
    task = dict(task_id="sample", user_id="fixture", goal="练习任务", background=True,
                status="waiting_user", waiting_since=NOW,
                approval=dict(pending=True, plan_summary="整理合成笔记", expires_at=2051222400))
    app.tasks = {
        "sample": task,
        "closed": dict(task, task_id="closed", goal="失效练习", approval=dict(pending=False)),
        "timeout": dict(task, task_id="timeout", goal="超时练习", status="cancelled",
                        approval=None, end_reason="cancelled_by_timeout"),
    }
    open_chat(page)
    page.locator("#navTask").click()
    summary = page.locator("#taskSummary")
    expect(summary).to_have_text("等待授权")
    allow, reject = page.locator("#taskAllow"), page.locator("#taskReject")
    if choice == "allow":
        with page.expect_event("dialog") as dialog:
            page.once("dialog", lambda d: d.accept())
            allow.click()
        assert "整理合成笔记" in dialog.value.message
    else:
        reject.click()
    terminal = "办完了" if choice == "allow" else "已停止"
    expect(summary).to_have_text(terminal)
    page.locator("#taskList").get_by_text("失效练习").click()
    expect(summary).to_have_text("授权已失效")
    expect(allow).to_be_disabled()
    expect(reject).to_be_disabled()
    page.locator("#taskList").get_by_text("超时练习").click()
    expect(summary).to_have_text("已停止 · 等回复等得太久")
    page.locator("#taskList").get_by_text("练习任务").click()
    expect(summary).to_have_text(terminal)
    expect(page.locator("#taskApproval")).to_be_hidden()
    assert app.writes == [("POST", "/v1/tasks/sample/resume",
                           dict(expected_waiting_since=NOW, approval_decision=choice))]


@pytest.mark.parametrize("ui", [dict(timezone_id="Asia/Shanghai")], indirect=True)
def test_message_time(ui):
    app, page, expect = ui
    app.history()
    rows = app.sessions[SID]["messages"]
    rows[0]["created_at"] = "2026-12-31T16:01:02.123456+00:00"
    rows.extend([dict(role="user", content="旧消息", message_ref=PID),
                 dict(role="assistant", content="无引用", created_at=NOW),
                 dict(role="user", content="错误日期", message_ref=AID, created_at="2026-02-30T00:00:00+00:00")])
    open_chat(page)
    user = page.locator(".msg.user").first
    stamp = user.locator("time")
    expect(page.locator(".msg time")).to_have_count(2)
    expect(stamp).to_be_hidden()
    before = user.bounding_box()
    user.hover()
    expect(stamp).to_be_visible()
    expect(stamp).to_have_text("2027-01-01 00:01:02")
    assert user.bounding_box() == before
    page.mouse.move(0, 0)
    expect(stamp).to_be_hidden()
    user.focus()
    page.keyboard.press("Tab")
    answer = page.locator(".msg.assistant").first
    expect(answer).to_be_focused()
    expect(answer.locator("time")).to_be_visible()
    page.keyboard.press("Shift+F10")
    expect(answer.locator(".msg-tools button").first).to_be_focused()
    page.keyboard.press("Escape")
    expect(answer).to_be_focused()
    assert not app.writes


@pytest.mark.parametrize("ui", [dict(has_touch=True, is_mobile=True)], indirect=True)
def test_touch_message_time(ui):
    app, page, expect = ui
    app.history()
    open_chat(page)
    page.set_viewport_size(dict(width=360, height=740))
    user = page.locator(".msg.user")
    user.tap()
    expect(user.locator("time")).to_be_hidden()
    touch = page.context.new_cdp_session(page)
    box = user.bounding_box()
    point = dict(x=box["x"] + 4, y=box["y"] + 8)
    touch.send("Input.dispatchTouchEvent", dict(type="touchStart", touchPoints=[point]))
    expect(user.locator(".msg-tools")).to_be_visible()
    expect(user.locator("time")).to_be_visible()
    touch.send("Input.dispatchTouchEvent", dict(type="touchEnd", touchPoints=[]))
    assert page.locator("#messages").evaluate("el => el.scrollWidth <= el.clientWidth")
    assert not app.writes


@pytest.mark.parametrize("width,font", [(320, 12), (360, 20)])
def test_assistant_time_long_model(ui, width, font):
    app, page, expect = ui
    app.history()
    model = "SyntheticReasoningExtendedContextModel20261228"
    app.sessions[SID]["messages"][1]["model"] = model
    open_chat(page)
    page.set_viewport_size(dict(width=width, height=740))
    page.add_style_tag(content=f".app .msg.assistant .msg-role {{ font-size: {font}px }}")
    answer = page.locator(".msg.assistant")
    role = answer.locator(".msg-role")
    stamp = role.locator("time")
    expect(role).to_contain_text("助手 · " + model)
    expect(stamp).to_be_hidden()
    before = answer.bounding_box()
    answer.hover()
    expect(stamp).to_be_visible()
    assert answer.bounding_box() == before
    assert role.evaluate("""el => {
        const range = document.createRange();
        range.selectNodeContents(el.firstChild);
        const box = el.getBoundingClientRect();
        const time = el.querySelector('time').getBoundingClientRect();
        return time.left >= box.left && time.right <= box.right &&
            [...range.getClientRects()].every(r => r.left >= box.left && r.right <= box.right &&
                (r.bottom <= time.top || r.right <= time.left || r.top >= time.bottom));
    }""")
    assert page.locator("#messages").evaluate("el => el.scrollWidth <= el.clientWidth")
    assert not app.writes


@pytest.mark.parametrize("ui", [dict(timezone_id="America/Los_Angeles")], indirect=True)
def test_reminder_detail_plan_timezone(ui):
    app, page, expect = ui
    app.history()
    plan = dict(kind="reminder", title="练习提醒", text="整理笔记", recurrence="monthly",
                timezone="Asia/Shanghai", due_at="2032-01-30T16:05:00Z", max_runs=4,
                notification_enabled=True, session_id=SID, automation_id=AID)
    app.proposal = dict(plan, proposal_id=PID, assistant_message_id=MID, status="confirmed",
                        expires_at="2032-01-30T16:04:00Z")
    detail = dict(plan, status="active", next_run_at="2032-02-28T16:05:00Z")
    page.route(f"{ORIGIN}/v1/automations/{AID}", lambda route: route.fulfill(
        headers={"Cache-Control": "no-store"}, json=detail)
        if route.request.method == "GET" else route.fallback())
    open_chat(page)
    assert page.evaluate("Intl.DateTimeFormat().resolvedOptions().timeZone") == "America/Los_Angeles"
    card = page.locator("#messages .scheduled-chat-card")
    first = "首轮：2032-01-31 00:05:00 GMT+08:00（Asia/Shanghai）"
    expect(card.get_by_text(first, exact=True)).to_be_visible()
    card.get_by_role("button", name="查看定时任务").click()
    expect(card.get_by_text("下次运行：2032-02-29 00:05:00 GMT+08:00（Asia/Shanghai）", exact=True)).to_be_visible()
    expect(card.get_by_text(first, exact=True)).to_be_visible()
    assert not app.writes


@pytest.mark.parametrize("width",[390,1440])
def test_personal_usage_owner_bound_readout_and_legacy_refusal(ui,width):
    """Actual profile page under synthetic HTTP, not a billing or real-account test."""
    app,page,expect=ui
    open_chat(page)
    page.set_viewport_size({"width":width,"height":900})
    reads=[]
    scenario={"legacy":False}
    malicious="<img src=x onerror=alert(1)>"
    def personal(route):
        request=route.request
        assert request.method=="GET"
        assert request.headers["x-fenver-expected-owner"]=="fixture"
        day=parse_qs(urlsplit(request.url).query).get("day",["2026-12-31"])[0]
        reads.append(day)
        count=0 if day=="2026-12-30" else 1
        row=dict(provider={"id":"p","name":malicious},paid_by="operator",
                 calls=count,total_tokens=8*count,unknown_usage=count,tokens_are_floor=bool(count),
                 ok=count,failed=0,prompt_tokens=6*count,completion_tokens=2*count)
        headers={"Cache-Control":"no-store"}
        if not scenario["legacy"]:
            headers["X-Fenver-Usage-Owner"]="fixture"
        route.fulfill(headers=headers,json={"day":day,"days":["2026-12-30","2026-12-31"],
            "rows":[row] if count else [],"totals":{k:row[k] for k in
                ("calls","total_tokens","unknown_usage","tokens_are_floor",
                 "ok","failed","prompt_tokens","completion_tokens")}})
    page.route("**/v1/me/usage*",personal)
    page.locator("#topAvatarBtn" if width <= 860 else "#whoRow").click()
    expect(page.locator("#rowPersonalUsage")).to_be_visible()
    page.locator("#rowPersonalUsage").click()
    expect(page.locator("#personalUsageTokens")).to_have_text("至少 8")
    expect(page.locator("#personalUsageStatus")).to_contain_text("下限")
    expect(page.locator("#personalUsageRows")).to_contain_text(malicious)
    expect(page.locator("#personalUsageRows")).to_contain_text("最近一次")
    expect(page.locator("#personalUsageOutcomes")).to_have_text("成功 1 / 失败 0")
    expect(page.locator("#personalUsageTokenDetails")).to_have_text("至少 6 / 至少 2")
    assert page.locator("#personalUsageRows img").count()==0
    assert page.locator("#panePersonalUsage").evaluate("(e)=>e.scrollWidth<=e.clientWidth+1")
    page.locator("#personalUsageDay").select_option("2026-12-30")
    expect(page.locator("#personalUsageTokens")).to_have_text("0")
    expect(page.locator("#personalUsageOutcomes")).to_have_text("成功 0 / 失败 0")
    expect(page.locator("#personalUsageTokenDetails")).to_have_text("0 / 0")
    expect(page.locator("#personalUsageStatus")).to_contain_text("没有记录")
    scenario["legacy"]=True
    page.locator("#personalUsageRefresh").click()
    expect(page.locator("#personalUsageStatus")).to_contain_text("暂时无法核对")
    expect(page.locator("#personalUsageTokens")).to_have_text("—")
    assert page.locator("#personalUsageRows").inner_text()==""
    page.locator("#setBack").click()
    expect(page.locator("#rowPersonalUsage")).to_be_visible()
    assert reads==["2026-12-31","2026-12-30","2026-12-30"]
    assert app.writes==[]
