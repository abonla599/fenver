"""2026-10-01 安全批次的判据：一次请求能占多少、被挡时说什么、盘上留什么权限。

这些锁分三组，对应三个当时真实存在的洞：

1. **体积**（413 与各字段的 max_length）。限流管的是"多少次"，管不到"一次多大"；
   此前 `summarize=true` 的记忆接口会把整段请求体原样送进一次上游 chat 调用，
   也就是按调用方的字数扣服务方的钱。
2. **花钱的入口都要记账**。`/v1/chat` 有账本，`/v1/memory/*` 里没有一条有，
   而 add/search/update 同样出网、同样计费——绕开唯一闸门的那条路就是这里。
3. **失败时说什么**。503 的 detail 直接拼了底层异常原话，上游那句
   `Error code: 401 - ... sk-xxx` 就顺着响应体回到调用方手里。

外加两条不碰请求形状的：可变 JSON 在 POSIX 上 0600 落盘，Windows 上权限位不生效、
按 NTFS ACL 继承判定（SYSTEM / Administrators / 属主，不含 BUILTIN\\Users），
两个安卓壳都关掉备份导出。
"""
import json
import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

from app.core import auth_router as ar
from app.core import schedule
from app.main import MAX_CHAT_MESSAGES, MAX_MESSAGE_CHARS, MAX_SESSION_MESSAGES
from app.memory import memory_router as mr

REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def clean_chat_ledger():
    """本文件按定义就要反复打同一 IP + 同一身份的账本，前后各清一次免得互相串。"""
    ar._CHATS.clear()
    yield
    ar._CHATS.clear()


# ---------- 1. 体积：JSON 总体积闸门 ----------

def test_an_oversized_json_body_is_refused_before_parsing(client):
    """老实声明了 Content-Length 的超大 JSON，413 掉，不进解析、不鉴权、不记账。"""
    body = json.dumps({"content": "x" * (3 * 1024 * 1024)}).encode()
    res = client.post("/v1/memory/add", content=body,
                      headers={"Content-Type": "application/json"})
    assert res.status_code == 413, res.text


def test_a_normal_json_body_still_gets_through(client):
    res = client.post("/v1/memory/add", json={"content": "普通长度的一条记忆", "summarize": False})
    assert res.status_code == 200, res.text


def test_the_size_gate_leaves_multipart_alone(client, tmp_path):
    """附件走 multipart，有自己的 MAX_UPLOAD_BYTES；在这儿一并卡住会把上传打死。"""
    res = client.post("/v1/uploads", files={"file": ("a.txt", "你好".encode("utf-8"), "text/plain")})
    assert res.status_code in (200, 201), res.text


# ---------- 1b. 体积：各字段的封顶 ----------

def test_chat_rejects_a_history_beyond_the_message_cap(client):
    msgs = [{"role": "user", "content": "m"} for _ in range(MAX_CHAT_MESSAGES + 1)]
    res = client.post("/v1/chat", json={"messages": msgs})
    assert res.status_code == 422, res.text


def test_chat_rejects_an_oversized_single_message(client):
    res = client.post("/v1/chat",
                      json={"messages": [{"role": "user", "content": "x" * (MAX_MESSAGE_CHARS + 1)}]})
    assert res.status_code == 422, res.text


def test_chat_still_accepts_a_multimodal_message_under_the_text_cap(client, monkeypatch):
    """图里的 base64 不计入 32000 字：否则发一张图就"一句话都没说"被判超长。"""
    import app.pipeline as pipeline_mod
    monkeypatch.setattr(pipeline_mod.ChatPipeline, "_call_model_with_tool_loop",
                        lambda *a, **kw: "ok")
    parts = [{"type": "text", "text": "hi"},
             {"type": "image_url", "image_url": {"url": "data:image/png;base64," + ("A" * 50_000)}}]
    res = client.post("/v1/chat", json={"messages": [{"role": "user", "content": parts}]})
    assert res.status_code == 200, res.text


@pytest.mark.parametrize("path,payload,over,bounds", [
    ("/v1/memory/add", {"content": "x", "summarize": False},
     {"content": "x" * (mr.MAX_MEMORY_CONTENT_CHARS + 1)}, ("content",)),
    ("/v1/memory/search", {"query": "x"},
     {"query": "x" * (mr.MAX_MEMORY_QUERY_CHARS + 1)}, ("query",)),
    ("/v1/memory/delete", {"memory_ids": ["a"]},
     {"memory_ids": ["a"] * (mr.MAX_MEMORY_IDS + 1)}, ("memory_ids",)),
])
def test_memory_fields_are_bounded(client, path, payload, over, bounds):
    assert client.request("DELETE" if path.endswith("delete") else "POST",
                          path, json=payload).status_code == 200
    res = client.request("DELETE" if path.endswith("delete") else "POST", path, json=over)
    assert res.status_code == 422, f"{path} 的 {bounds} 没有上限"


def test_update_content_is_bounded_but_a_weight_only_edit_is_not(client):
    mem = client.post("/v1/memory/add", json={"content": "原文", "summarize": False}).json()["memory_id"]
    ok = client.put("/v1/memory/update", json={"memory_id": mem, "new_weight": 2.0})
    assert ok.status_code == 200, ok.text
    over = client.put("/v1/memory/update",
                      json={"memory_id": mem, "new_content": "x" * (mr.MAX_MEMORY_CONTENT_CHARS + 1)})
    assert over.status_code == 422, over.text


# ---------- 1c. 三个此前没有上限的请求体 ----------
# 这三个字段都会落进"解析—校验—（可能）上游调用"这条路，而模型层原先是敞口的：
# goal 直接进规划调用，messages 落整份 JSON，items 落 schedule.json。上限放在
# Pydantic 层是"请求还没进端点就挡住"，存储层再各判一次是纵深防御。

def test_orchestrate_goal_length_is_capped(client, monkeypatch):
    import app.main as main_module
    # 不真叫编排器：这一条判的是长度闸门，不是任务能不能跑完。
    monkeypatch.setattr(main_module.orchestrator, "run",
                        lambda **kwargs: {"task_id": "t", "status": "completed"})
    over = client.post("/v1/agent/orchestrate",
                       json={"goal": "x" * (MAX_MESSAGE_CHARS + 1)})
    assert over.status_code == 422, over.text
    at_cap = client.post("/v1/agent/orchestrate", json={"goal": "x" * MAX_MESSAGE_CHARS})
    # 只写 `!= 422` 会把 500 一并放行——这条本该证明"闸门没误伤边界"，却会让一次
    # 内部崩溃替它签字；成功码必须写死。
    assert at_cap.status_code == 200, f"恰好 {MAX_MESSAGE_CHARS} 字没被放行：{at_cap.text}"


def test_session_replacement_accepts_the_history_cap_and_refuses_one_more(client):
    """整份回写的上限是 500，不是单次聊天的 50：长会话每次发消息都整份回写。"""
    sid = client.post("/v1/sessions").json()["session_id"]
    messages = [{"role": "user", "content": "m"} for _ in range(MAX_SESSION_MESSAGES)]
    at_cap = client.put(f"/v1/sessions/{sid}/messages", json={"messages": messages,
        "base_revision": client.get(f"/v1/sessions/{sid}").headers["X-Fenver-History-Revision"]})
    assert at_cap.status_code == 200, at_cap.text
    assert at_cap.json()["count"] == MAX_SESSION_MESSAGES
    over = client.put(f"/v1/sessions/{sid}/messages",
                      json={"messages": messages + [{"role": "user", "content": "m"}]})
    assert over.status_code == 422, over.text


def test_a_store_level_session_limit_maps_to_422_not_404(client, monkeypatch):
    """Pydantic 拒掉的是模型层；存储层再判一次时，路由必须回 422 而不是当 404。

    把 replace 换成直接抛 SessionLimitError：这条钉的是 `replace_session_messages`
    的 except 分支。若被误写成"返回 False"，这里会拿到 404，与"会话不存在"混成
    一句——客户端只会反复重试一份永远存不下的历史。
    """
    from app.session.session_store import SessionLimitError
    import app.main as main_module

    def boom(*args, **kwargs):
        raise SessionLimitError("messages 最多 500 条，现在 501 条")

    monkeypatch.setattr(main_module.sessions_store, "replace", boom)
    sid = client.post("/v1/sessions").json()["session_id"]
    res = client.put(f"/v1/sessions/{sid}/messages",
                     json={"messages": [{"role": "user", "content": "m"}],
                           "base_revision": client.get(f"/v1/sessions/{sid}").headers["X-Fenver-History-Revision"]})
    assert res.status_code == 422, res.text


def test_schedule_items_are_capped_at_the_daily_limit(client, isolated_schedule):
    items = [{"text": f"第 {i} 条"} for i in range(schedule.MAX_ITEMS_PER_DAY)]
    ok = client.put("/v1/schedule", json={"items": items})
    assert ok.status_code == 200, ok.text
    over = client.put("/v1/schedule", json={"items": items + [{"text": "多一条"}]})
    assert over.status_code == 422, over.text


def test_the_session_store_itself_refuses_an_oversized_replacement(tmp_path):
    """绕过 HTTP 直调存储层：模型层被改宽的那天，这一道仍然拦得住。"""
    from app.session.session_store import SessionLimitError, SessionStore

    store = SessionStore(path=str(tmp_path / "sessions.json"))
    sid = store.create("m", owner="o")["session_id"]
    messages = [{"role": "user", "content": "m"} for _ in range(MAX_SESSION_MESSAGES)]
    assert store.replace(sid, "o", messages) is True
    assert len(store.get(sid, owner="o")["messages"]) == MAX_SESSION_MESSAGES

    with pytest.raises(SessionLimitError):
        store.replace(sid, "o", messages + [{"role": "user", "content": "m"}])
    # 被拒的那一次不许留下半份：原有 500 条原样还在。
    assert len(store.get(sid, owner="o")["messages"]) == MAX_SESSION_MESSAGES
    assert issubclass(SessionLimitError, ValueError)


# ---------- 2. 花钱的入口都要记账 ----------

@pytest.mark.parametrize("method,path,payload", [
    ("post", "/v1/memory/add", {"content": "记忆", "summarize": True}),
    ("post", "/v1/memory/search", {"query": "记忆", "top_k": 5}),
    ("put", "/v1/memory/update", {"memory_id": "whatever", "new_content": "改一下"}),
])
def test_paid_memory_endpoints_share_the_chat_ledger(client, method, path, payload, monkeypatch):
    """这三个都会朝上游伸一次手，就必须和 /v1/chat 用同一本账。

    断言里同时钉住"被挡的那一次没花钱"：把 store 的入口换成 spy，第 21 次不许再
    触到它——先判断、再记账、才干活，顺序反了这本账就只是记账。
    """
    touched = []
    monkeypatch.setattr(mr.FakeMemoryStore, "add",
                        lambda self, *a, **kw: touched.append("add") or "id-1")
    monkeypatch.setattr(mr.FakeMemoryStore, "search",
                        lambda self, *a, **kw: touched.append("search") or [])
    monkeypatch.setattr(mr.FakeMemoryStore, "update",
                        lambda self, *a, **kw: touched.append("update") or True)

    for _ in range(ar.MAX_CHAT_CALLS_PER_WINDOW):
        res = getattr(client, method)(path, json=payload)
        assert res.status_code == 200, res.text
    before = len(touched)
    blocked = getattr(client, method)(path, json=payload)
    assert blocked.status_code == 429, blocked.text
    assert "Retry-After" in blocked.headers
    assert len(touched) == before, "被挡之后还是去叫了上游：这一下是真花钱的"


def test_free_memory_endpoints_are_not_billed_against_chat(client):
    """只碰本地 chroma 的端点不该占对话额度，也不该被对话额度牵连。

    做法是先把账用 /add 打满（第 21 次确实 429，证明账是活的），再看只读/只改本地
    的那三条——它们必须照常 200。反过来写（给它们也加限流）会让"删掉自己的一条记忆"
    跟着别人的聊天频率一起被挡，那是把守卫装错地方换来的假安全感。
    """
    mem = client.post("/v1/memory/add", json={"content": "待删", "summarize": False}).json()["memory_id"]
    for _ in range(ar.MAX_CHAT_CALLS_PER_WINDOW):
        client.post("/v1/memory/add", json={"content": "x", "summarize": False})
    assert client.post("/v1/memory/add", json={"content": "x", "summarize": False}).status_code == 429
    assert client.get("/v1/memory/list").status_code == 200
    assert client.request("DELETE", "/v1/memory/delete",
                          json={"memory_ids": [mem]}).status_code == 200
    assert client.post("/v1/memory/decay?decay_factor=0.9").status_code == 200


# ---------- 3. 失败时说什么 ----------

def test_a_startup_failure_does_not_echo_the_raw_exception(client, monkeypatch):
    """503 要说"记忆服务不可用"，但不要把初始化异常原话搬到响应体里。"""
    monkeypatch.setattr(mr, "memory_manager", None)
    monkeypatch.setattr(mr, "memory_init_error",
                        "Error code: 401 - incorrect api key provided: sk-abcdefghijklmnop")
    res = client.post("/v1/memory/add", json={"content": "x", "summarize": False})
    assert res.status_code == 503
    detail = res.json()["detail"]
    assert "sk-abcdefghijklmnop" not in detail, detail
    assert "记忆服务不可用" in detail, "脱敏不许把'出了什么事'一起抹掉"


def test_a_storage_failure_detail_is_scrubbed_and_short(client, monkeypatch):
    seen = {}

    class BrokenStore:
        def get_user_memories(self, *a, **kw):
            raise RuntimeError("Bearer sk-abcdefghijklmnop rejected at https://x")

    monkeypatch.setattr(mr, "memory_manager", BrokenStore())
    real = mr.scrub_secrets

    def spy(text):
        seen["called"] = True
        return real(text)

    monkeypatch.setattr(mr, "scrub_secrets", spy)
    res = client.get("/v1/memory/list")
    assert res.status_code == 503
    assert seen.get("called"), "底层异常没走脱敏就直接进了响应体"
    assert "sk-abcdefghijklmnop" not in res.json()["detail"]
    assert len(res.json()["detail"]) < 300


# ---------- 4. 盘上留什么权限 ----------

def _icacls_text(path: str) -> str:
    """取 icacls 的原文。Windows 上没有别的可判对象：POSIX 模式位实测恒是 0666。"""
    proc = subprocess.run(["icacls", str(path)], capture_output=True,
                          text=True, errors="replace")
    assert proc.returncode == 0, f"icacls 读不了 {path}：{proc.stderr or proc.stdout}"
    return proc.stdout


def _acl_is_owner_only(acl_text: str) -> bool:
    """SYSTEM / Administrators / 属主在，BUILTIN\\Users 与 Everyone 都不在。

    属主那一格在 `data/` 下显示成 `机器名\\用户`，在 pytest 的 mkdtemp 目录下显示成
    `OWNER RIGHTS`（同一个"所有者"概念的另一种呈现），两种都算属主在。用名字而不是
    SID 是因为 icacls 的清单不带 SID；这套判据写在英文安全组名的 Windows 上，它的
    牙齿由负对照（给副本加 *S-1-5-32-545:R 后必须变红）当场证明。
    """
    text = acl_text.lower()
    owner = (os.environ.get("USERNAME") or "").strip().lower()
    owner_present = "owner rights:" in text or (
        bool(owner) and f"\\{owner}:" in text)
    return (
        "nt authority\\system:" in text
        and "builtin\\administrators:" in text
        and owner_present
        and "builtin\\users:" not in text
        and "everyone:" not in text
    )


def _assert_users_grant_turns_it_red(path: str, tmp_path: Path) -> None:
    """负对照：同一判据在副本多一条 BUILTIN\\Users:(R) 之后必须变红。

    只加 ACL、不改内容：若判据其实只认"文件存在/是 JSON"，这里会仍然是绿的，
    那它就挡不住"同机任何账号可读"这件事。
    """
    copy = str(tmp_path / (Path(path).name + ".users-granted"))
    shutil.copy2(path, copy)
    before = _icacls_text(copy)
    assert _acl_is_owner_only(before), (
        "负对照的前置不成立：副本在加 BUILTIN\\Users 之前就不满足判据。\n" + before)
    proc = subprocess.run(
        ["icacls", copy, "/grant", "*S-1-5-32-545:R"],
        capture_output=True, text=True, errors="replace")
    assert proc.returncode == 0, (
        f"icacls 给副本加 BUILTIN\\Users 失败：{proc.stderr or proc.stdout}")
    granted = _icacls_text(copy)
    assert "builtin\\users:" in granted.lower(), (
        "icacls 说成功，但副本的 ACL 里没有 BUILTIN\\Users：\n" + granted)
    assert not _acl_is_owner_only(granted), (
        "负对照失效：副本多了 BUILTIN\\Users:(R)，判据仍然是绿的。\n" + granted)


def test_mutable_json_lands_read_only_by_owner(tmp_path):
    """providers.json 里是明文密钥、users.json 里是口令摘要：0644 等于交给同机任何账号。

    POSIX 判 0600。Windows 上 os.chmod 不映射 ACL（实测仍是 0666），真正生效的是
    NTFS ACL 继承（SYSTEM / Administrators / 属主，不含 BUILTIN\\Users），所以这一支
    改判 ACL；负对照给副本加一条 BUILTIN\\Users:(R)，同一判据必须变红。
    """
    from app.core.atomic_write import write_json_atomic
    path = str(tmp_path / "providers.json")
    write_json_atomic(path, {"api_key": "sk-secret"})
    if os.name == "nt":
        acl = _icacls_text(path)
        assert _acl_is_owner_only(acl), (
            "Windows 上落盘文件对非属主可读（或缺少 SYSTEM/Administrators/属主）：\n"
            + acl)
        _assert_users_grant_turns_it_red(path, tmp_path)
        return
    mode = stat.S_IMODE(os.stat(path).st_mode)
    assert mode == 0o600, oct(mode)


def test_the_temporary_file_is_not_world_readable_either(tmp_path):
    """只 chmod 最终文件会留一个窗口：.tmp 那几百毫秒正是 0644。

    Windows 上 os.replace 之后那个路径就没了，所以在 spy 里趁 tmp 还在取 icacls
    原文，判据与上一条相同；负对照同样给旁路副本加 BUILTIN\\Users:(R)。
    """
    from app.core.atomic_write import write_json_atomic
    captured = {}
    real_replace = os.replace

    def spy(src, dst):
        if os.name == "nt":
            captured["acl"] = _icacls_text(src)
        else:
            captured["mode"] = stat.S_IMODE(os.stat(src).st_mode)
        return real_replace(src, dst)
    os.replace = spy
    target = str(tmp_path / "usage.json")
    try:
        write_json_atomic(target, {"a": 1})
    finally:
        os.replace = real_replace
    if os.name == "nt":
        assert _acl_is_owner_only(captured["acl"]), (
            "Windows 上 replace 前的 .tmp 对非属主可读（或缺少 SYSTEM/"
            "Administrators/属主）：\n" + captured["acl"])
        _assert_users_grant_turns_it_red(target, tmp_path)
        return
    assert captured["mode"] == 0o600, oct(captured["mode"])


# ---------- 5. 每个安卓模块都不许被备份导出 ----------

MANIFESTS = sorted(REPO_ROOT.glob("android*/app/src/main/AndroidManifest.xml"))


def test_the_backup_lock_actually_scans_a_manifest():
    """正对照必须是一条独立的锁：parametrize 拿到空列表时 pytest 记的是 **skip**，不是 fail。

    2026-10-08 变异验证实测：把上面的 glob 改成 `androidZZZ*/...`，整条
    test_no_shell_leaves_backup_enabled 变成 "1 skipped" 而不是红——空参数集压根不产生
    用例，写在函数体里的那句 `assert MANIFESTS` 永远轮不到执行。"守住了"和"什么都没扫到"
    在同一份报告里长得一模一样，正是这条锁要防的事，所以判据放在用例之外。
    """
    assert MANIFESTS, "一个 AndroidManifest.xml 都没扫到：上面那条备份锁已经不在守任何东西"
    names = sorted(p.relative_to(REPO_ROOT).parts[0] for p in MANIFESTS)
    assert "android-native" in names, f"上线模块没被这条锁扫到：{names}"


@pytest.mark.parametrize("manifest", MANIFESTS)
def test_no_shell_leaves_backup_enabled(manifest):
    """allowBackup 默认 true：一次 `adb backup` 或云备份就能把会话 Cookie 与令牌捞走。

    判据从仓库里现数模块（glob 到几个钉几个），不写死名单：2026-10-08 WebView 壳退役
    之后名单少了一个，写死的清单要么指着不存在的文件红（看起来像环境问题），要么被人
    顺手删掉整条；现数的方式两头都不占，而且新增模块自动被覆盖。
    空扫的代价由上面那条正对照负责，这里只判每一份清单本身。
    """
    assert manifest.exists(), manifest
    assert 'android:allowBackup="false"' in manifest.read_text(encoding="utf-8")


def test_the_image_does_not_run_as_root():
    dockerfile = (REPO_ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "\nUSER " in dockerfile, "容器默认 root：任意写就够到宿主机"
    assert "USER root" not in dockerfile
