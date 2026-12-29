"""跨属主续播不许把审批请求帧一起带出去（补 v0.29.1 那道边界漏掉的那一种帧）。

形状是怎么漏的：这一帧不是 stream_events 的构造器造的，是 streaming.py 里手写的字面量。
`PRIVATE_TRACE_FRAME_TYPES` 按类型名逐条命中，而这个名字从来没被登记过——于是它在
admin 跨属主补帧时逐字节透出，而 `plan_summary` 是用户那句话的衍生物。
"不是匿名可取"要说清楚：能取到它的是持有 admin 令牌的人，被背弃的承诺是"连管理端也看不见"。

判据都是"整串输出里一次都不出现"，不写上下界（v0.29.1 那份用 `>=`/`<=` 的形状正是它
没抓住这一帧的原因：断言只数了已经登记的那几种）：
① 出口减法：这一帧整条不吐，连它的 `id:` 行都不留，序号因此留空档；
② admin 跨属主真打一次端点：响应体里搜不到类型名、票据号、计划摘要里的私有串，
   正文照旧完整——收回的是"顺手看见别人的计划"，不是接上别人 run 这个能力；
③ 同一轮由发起者本人续播：这一帧必须在，且内容与属主视图一致——少了这条，"收窄"会
   一路收成功能消失，审批卡片从此不再出现；
④ 结构锁：注册帧要先声明立场；豁免名单钉死到具体名字；手写帧字面量的扫描面是
   `backend/app/` 下所有 *.py，并且**不按已知帧名筛**（按帧名筛正是这一帧当初隐形的原因）。

回退必红自查：
- 把 FRAME_APPROVAL_REQUEST 从 PRIVATE_TRACE_FRAME_TYPES 摘掉 → ①② 同时红；
- 把 sse_frames 的属主路径也接上 scrub → ③ 红；
- 把构造处改回手写字面量 → test_approval_frame_is_registered_by_constant… 红；
- 动线上形状（键序、增键、删键、类型名）→ test_approval_frame_wire_bytes… 红：它读的是
  stream_chat_events 在审批分支上真造出来的那一帧，不是这份文件手抄的字典；
- 只改手抄夹具的键集/键序、不动基准 → 同一把里的对齐钉红（两份手抄必须同键同序，值故意不同）；
  对齐钉的键序是从基准那串**解析**出来的，不是从整串字节正则反解的——所以基准里某个裸槽的值
  改成带结构的串时，红的是逐字节那枚（报"线上字节变了"），不是这把报"键集分叉"；
- 把"取真身"那一段换成手抄一个字典 → 真跑那几枚判据红（假 LLM 的份数没被抽干、流里没有
  tool_result 与 content）；
- 把取真身函数的 `return built[0]` 换成按夹具键序重排的 dict（值仍来自引擎真帧）→ 真跑、逐字节、
  键序三枚会同时全绿，只有 `test_the_input_port_pin_bites_a_fixture_reordered_dict` 与
  `test_the_byte_assertion_stays_byte_typed_and_stays_first` 里的进料口那一格红（#127）；
- 把逐字节那枚的比较改成"解析后相等"（`json.loads(引擎帧) == json.loads(frozen)`，含
  `from json import loads as _loads` / `_loads = json.loads` 的别名写法）、把它整枚摘掉、
  或把它挪到键序那枚后面 → `test_the_byte_assertion_stays_byte_typed_and_stays_first` 红。
  这一枚读的是**本文件的源码**而不是两份手抄互相咬合的结果：前一种走法在行为侧是全绿的（线上
  键序真的变了，而解析相等看不出键序），所以牙得钉在写法上；坐标按 AST 角色认，
  rename-all 带不走（`test_the_coordinates_are_rename_proof_and_the_loads_alias_still_reds`）；
- 往 NON_CLIENT_FRAMES 里加名字（哪怕同时补进隐私名单）→ 名单钉子红；
- 豁免登记里留一条空理由 → 结构锁红（机器只判非空，判不了理由对不对）。
"""
import ast
import importlib
import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core import approval, authz, stream_events as se, stream_runs, streaming
from app.core.authz import Principal
from app.main import app

BOOT = {"Authorization": "Bearer boot-token"}
VICTIM = "u_victim_approval"
TICKET = "tk-0123456789abcdef"
# 计划摘要里刻意混一个 ASCII 片段：帧走 ensure_ascii，纯中文串在线上会变成 \u 转义，
# 拿它当"整串里不许出现"的判据会恒真（这正是这一类锁最容易空转的地方）。
PLAN_SUMMARY = "删除 last-month-recordings 目录里的 3 个文件"
PLAN_MARK = "last-month-recordings"
BACKEND = Path(__file__).resolve().parents[1]

# 喂 run 缓冲用的夹具帧，形状照构造处写；它**不是**线上字节的基准——基准由下面那把
# 从引擎里取真身的锁判（抄一份字典当基准，正是键序与增删键能一路绿过去的方式）。
# 键集与键序由 test_approval_frame_wire_bytes_and_client_whitelists_unchanged 里那条判据对齐
# 到基准；两边的值故意不同，别拿这一份当基准的取值底稿。
APPROVAL_FRAME = {
    "type": se.FRAME_APPROVAL_REQUEST,
    "ticket_id": TICKET,
    "tool_name": "delete_files",
    "plan_summary": PLAN_SUMMARY,
    "expires_at": 1730000000.0,
}


def _a_run_with_approval(owner: str = VICTIM):
    run = stream_runs.create_run(user_id=owner, session_id="s_approval")
    run.append(se.start_frame(run.message_id, "probe-model"))
    run.append(se.content_frame("正文第一句"))
    run.append(dict(APPROVAL_FRAME))
    run.append(se.tool_result_frame("call_1", "delete_files", False, "〔审批待确认〕", 0))
    run.append(se.content_frame("，正文第二句"))
    run.append(se.done_frame("正文第一句，正文第二句", run.message_id, "probe-model"))
    run.finish("completed")
    return run


def _drain(frames):
    gen = iter(frames)
    out = []
    try:
        out.extend(gen)
    finally:
        gen.close()
    return out


def _types(chunks):
    out = []
    for chunk in chunks:
        _, sep, rest = chunk.partition("data: ")
        if sep:
            out.append(json.loads(rest.partition("\n\n")[0]).get("type"))
    return out


def _seq(chunk):
    return int(chunk.partition("\n")[0].rsplit(":", 1)[1])


def _payload(chunk):
    return json.loads(chunk.partition("data: ")[2].partition("\n\n")[0])


# ------------------------------------------------------------------ ① 出口的减法 --

def test_scrub_drops_the_approval_frame_whole_including_its_id_line():
    run = _a_run_with_approval()
    owner_frames = _drain(stream_runs.sse_frames(run, 0))
    scrubbed = _drain(stream_runs.scrub_private_trace(stream_runs.sse_frames(run, 0)))

    approval_seq = next(_seq(c) for c in owner_frames if '"approval_request"' in c)
    body = "".join(scrubbed)
    assert '"approval_request"' not in body, "审批帧仍然整条透出：跨属主能看见别人的计划"
    assert se.FRAME_APPROVAL_REQUEST not in _types(scrubbed), _types(scrubbed)
    assert approval_seq not in [_seq(c) for c in scrubbed if c.startswith("id: ")], \
        "帧被摘掉了却漏了它的 id: 行：这一帧的游标还留在补帧里"
    assert TICKET not in body and PLAN_MARK not in body, body
    for chunk in owner_frames:
        if '"approval_request"' not in chunk and '"tool_result"' not in chunk:
            assert chunk in scrubbed, "非隐私帧被重写过：形状不该变"


def test_approval_frame_is_registered_by_constant_not_by_hand_written_literal():
    """构造处不许再手写类型名字面量：这一帧之所以漏，正是因为没人登记过它。"""
    source = (BACKEND / "app" / "core" / "streaming.py").read_text(encoding="utf-8")
    assert "se.FRAME_APPROVAL_REQUEST" in source, "构造处回退成手写字面量了"
    assert '"type": "approval_request"' not in source, "手写字面量仍在：名单外的帧就是裸帧"


# ------------------------------------------------------------------ ② admin 跨属主 --

def test_admin_cross_owner_replay_hides_the_approval_frame(client):
    run = _a_run_with_approval()
    r = client.post("/v1/chat/stream", headers={**BOOT, "Last-Event-ID": f"{run.run_id}:0"},
                    json={"messages": [{"role": "user", "content": "不该被调用"}]})
    assert r.status_code == 200, r.text[:200]
    assert "approval_request" not in r.text, "admin 接上别人的 run 又看见审批卡片了"
    assert TICKET not in r.text and PLAN_MARK not in r.text, r.text[:400]
    done = next(_payload(l) for l in r.text.splitlines()
                if l.startswith("data: ") and '"type": "done"' in l)
    assert done["full_text"] == "正文第一句，正文第二句", done


# ------------------------------------------------------------------ ③ 发起者本人照旧 --

def test_originating_owner_still_receives_the_approval_frame(client):
    run = _a_run_with_approval(owner="u_owner_approval")
    app.dependency_overrides[authz.current_principal] = \
        lambda: Principal("u_owner_approval", "属主本人", "user")
    try:
        r = client.post("/v1/chat/stream", headers={"Last-Event-ID": f"{run.run_id}:0"},
                        json={"messages": [{"role": "user", "content": "不该被调用"}]})
    finally:
        app.dependency_overrides.pop(authz.current_principal, None)
    assert r.status_code == 200, r.text[:200]
    assert "approval_request" in r.text, "属主也收不到审批帧了：确认卡片被一起修没了"
    assert TICKET in r.text and PLAN_MARK in r.text, r.text[:400]


# ------------------------------------------------------------------ 线上字节没动 --

_APPROVAL_TOOL = "execute_code"   # 注册表里唯一标了 requires_approval 的工具（直通的不算）
_WIRE_USER = "u_wire_probe"       # 引擎那一轮的属主：熔断判据与 stream_chat_events 用同一个名字
_TICKET_FIXTURE = {"ticket_id": TICKET, "tool_name": _APPROVAL_TOOL, "plan_summary": PLAN_SUMMARY,
                   "created_at": 1730000000.0, "expires_at": 1730000000.0, "user_id": "u_wire"}


def _delta(content=None, tool_calls=None):
    piece = SimpleNamespace(content=content, reasoning_content=None, tool_calls=tool_calls)
    return SimpleNamespace(choices=[SimpleNamespace(delta=piece, finish_reason=None)], usage=None)


def _tool_call(call_id, name, arguments):
    return SimpleNamespace(index=0, id=call_id,
                           function=SimpleNamespace(name=name, arguments=arguments))


class _RoundStream:
    def __init__(self, chunks):
        self._chunks = chunks

    def __iter__(self):
        return iter(self._chunks)

    def close(self):
        pass


class _FakeLLM:
    """一轮一份假 chunk 列表；引擎要的只是 chat.completions.create(**kwargs)。"""

    def __init__(self, rounds):
        self.rounds = list(rounds)
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **_kwargs):
        return _RoundStream(self.rounds.pop(0) if self.rounds else [])


def _frame_the_engine_itself_builds(monkeypatch):
    """真跑一轮带审批的 stream_chat_events，取回**产品代码自己写出来**的那一帧。

    先 reload：autouse 的 `_stub_llm_calls` 把 `stream_chat_events` 换成了假身，真引擎要从
    模块里换回来（先例见 test_streaming_events.py 的 real_engine）。票据工厂也给桩——要钉的
    是 streaming.py 写出那颗字典的手，ticket_id 与 TTL 的取值不是它；给成常量才谈得上"逐字节
    相同"，顺带不落盘、不碰 `_tickets`。审批分支本身走真判据（needs_approval / is_round_fused
    两条都在下面各钉了一枚前置断言，判不过就没有"真身"可读）。

    "真跑"这一句靠下面那几枚判据撑：假 LLM 手里的 chunk 份数被抽干（引擎走到了轮次边界）、
    审批帧之外还有 tool_result 与 content（引擎把这一轮走完了）、带 ticket_id 的帧只有一枚。
    把这里整段换成手抄一个字典，这几枚里总有一枚红——光数 ticket_id 那一枚是拦不住造假的。
    """
    monkeypatch.setattr(approval, "create_approval_request",
                        lambda name, args, user_id: dict(_TICKET_FIXTURE))
    assert approval.needs_approval(_APPROVAL_TOOL), \
        "%s 不再需要审批：审批分支走不到，这一帧就没有真身可读了" % _APPROVAL_TOOL
    assert not approval.is_round_fused(_WIRE_USER, _APPROVAL_TOOL), \
        "%s 对 %s 已被本轮熔断：走的是不再重试那条分支，审批帧根本不会被造出来" % (_APPROVAL_TOOL, _WIRE_USER)
    rounds = [[_delta(tool_calls=[_tool_call("c_1", _APPROVAL_TOOL, '{"code": "print(1)"}')])],
              [_delta(content="已停在确认卡片前")]]
    llm = _FakeLLM(rounds)
    importlib.reload(streaming)
    monkeypatch.setattr(streaming, "build_client", lambda provider: llm)
    frames = list(streaming.stream_chat_events(
        "fake-chat", [{"role": "user", "content": "跑一段代码"}], provider_id="fake-model",
        user_id=_WIRE_USER,
        tools=[{"type": "function", "function": {"name": _APPROVAL_TOOL,
                                                 "parameters": {"properties": {}}}}],
        trace_out=[]))
    importlib.reload(streaming)          # 把模块还给下一个用例
    seq = [f.get("type") for f in frames]
    assert not llm.rounds, "假 LLM 手里还剩 %d 份没被取走：引擎没走到轮次边界，读回来的不是跑完一轮的帧（%s）" % (
        len(llm.rounds), seq)
    assert se.FRAME_TOOL_RESULT in seq and se.FRAME_CONTENT in seq, (
        "整条流里只有审批帧 = 手抄一个字典就能给出的形状，不是引擎跑完一轮的形状：%s" % seq)
    built = [f for f in frames if "ticket_id" in f]
    assert len(built) == 1, "审批分支该造且只造一帧，实际 %d 帧：%s" % (
        len(built), [f.get("type") for f in frames])
    return built[0]


def _frozen_approval_wire() -> str:
    """改动前这一帧在线上长什么样：**唯一一份手抄字节面**（含键序与冒号后的空格）。

    抬到模块级只为一件事：逐字节那枚的**进料口反例**也要用同一份基准，不能再抄第三份。
    json.dumps 按插入顺序出字节，键序变了就是字节变了。两格裸 `%s`（TICKET / _APPROVAL_TOOL）
    不换写法是刻意的：换成 json.dumps(值) 今天出的字节一模一样（两个值都不含要转义的字符），
    对键序锁一分检测力都不加，动的却是这份"改前在线上长什么样"的手抄基准本身。它唯一可疑的走法
    （值里塞进要转义的字符）归逐字节那枚管——引擎侧转义、基准侧不转义，两边当场分叉，报的就是
    "线上字节变了"。
    """
    return ('{"type": "approval_request", "ticket_id": "%s", "tool_name": "%s", '
            '"plan_summary": %s, "expires_at": 1730000000.0}'
            % (TICKET, _APPROVAL_TOOL, json.dumps(PLAN_SUMMARY)))


def test_approval_frame_wire_bytes_and_client_whitelists_unchanged(monkeypatch):
    """换常量不许改一个比特：两个客户端早就各自认这个名字，改字节就是让老包解析崩。

    这份文件里有**两处**手抄的审批帧，分工要分清：`APPROVAL_FRAME` 喂 run 缓冲（上面的
    `_a_run_with_approval`），frozen 是"改之前这一帧在线上长什么样"的字节基准。两份的**键集与
    键序**由下面那枚钉子对齐，**值故意不同**——夹具走的是删文件那条工具名，基准读的是引擎在
    `execute_code` 审批分支上真造出来的那一帧；拿夹具的字典当 frozen 的取值底稿会把 tool_name
    一起漂掉。基准喂给它的必须是引擎真造的帧，否则这份副本改不改都和线上无关（进料口由
    `test_the_byte_assertion_observes_the_raw_engine_frame` 钉住）。对齐那枚读的
    是基准那串**解析**出来的键序（`json.loads`），不拿正则去整串反解；frozen 本身仍是手抄的
    字节面，不从夹具反推——两份手抄合成一份，键序漂移就没人逮了。
    """
    assert se.FRAME_APPROVAL_REQUEST == "approval_request"
    frozen = _frozen_approval_wire()
    # 逐字节这关**必须排在键序前面**：过了这关，frozen 就是引擎真帧的字节、必然解析得动，
    # 键序锁才只可能因"键真的变了"而红。
    assert se.sse_data(_frame_the_engine_itself_builds(monkeypatch)) == "data: " + frozen + "\n\n", (
        "这一帧的线上字节变了：基准与引擎真造出来的那一帧不再逐字节相同（改键序、增删键、"
        "改类型名都会落在这里，老客户端按位置解析就会崩）")
    # 键序从**解析结果**里取，不从整串字节上正则反解：正则会把裸槽里带的 `", "kk": ` 当成键，
    # 于是"两份手抄谁都没改键、只是某个值改了"能报成键集分叉——尺子被被判的对象喂了假键。
    # 反过来也不许滑成自证：键序读的是 frozen 这串**手写字节面**，`APPROVAL_FRAME` 一个字符
    # 都没参与拼它；把 frozen 改成从夹具字典 dumps 出来，两份手抄就合成一份，键序漂移再没人逮。
    # 解析这一路自己也有一格看不见，别把它读成"比正则强所以随便用"：基准里同一把键手抄两遍时
    # `json.loads` 静默去重，抄几遍在解析结果里都只剩一遍 ⇒ 键集与键序都对得上，这一格只由排在
    # 它前面、比整串字节的逐字节那枚兜着。退回整串正则反解确实逮得到重复键，但假键能被喂进尺子
    # （上面那行的理由原样成立），所以既不换写法也不动这两段的顺序——那两样由
    # `test_the_byte_assertion_stays_byte_typed_and_stays_first` 钉成机器判据。
    baseline_keys = tuple(json.loads(frozen))
    assert tuple(APPROVAL_FRAME) == baseline_keys, (
        "两份手抄的审批帧键集/键序分叉了：夹具 %s vs 基准 %s——键序变了就是线上字节变了"
        % (tuple(APPROVAL_FRAME), baseline_keys))
    js = (BACKEND / "app" / "web" / "static" / "api.js").read_text(encoding="utf-8")
    kt = (BACKEND.parent / "android-native" / "app" / "src" / "main" / "java"
          / "xyz" / "fenever" / "assistant" / "nativeapp" / "Api.kt").read_text(encoding="utf-8")
    assert '"approval_request"' in js, "网页侧不再认这一帧：老客户端会解析不到"
    assert '"approval_request" ->' in kt, "原生侧不再认这一帧：同上"


# ------------------------------------------------ 逐字节那枚的牙（读自己的源码）--

_WIRE_LOCK_FUNC = "test_approval_frame_wire_bytes_and_client_whitelists_unchanged"
_WIRE_HELPER = "_frame_the_engine_itself_builds"


def _wire_lock_node(source=None):
    """从本文件源码里重读那把基准锁的函数节点：判据要看"这份文件怎么写"，不是运行时对象。"""
    tree = ast.parse(source if source is not None
                     else Path(__file__).resolve().read_text(encoding="utf-8"))
    found = [n for n in tree.body
             if isinstance(n, ast.FunctionDef) and n.name == _WIRE_LOCK_FUNC]
    assert len(found) == 1, "基准锁不再是一个恰好一处的模块级函数：_WIRE_LOCK_FUNC 的坐标得跟着改"
    return found[0]


def _call_name(node):
    """调用节点最末一段被调的名字（`se.sse_data` → `sse_data`）；不是调用/读不出回 None。"""
    if not isinstance(node, ast.Call):
        return None
    func = node.func
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return None


def _byte_asserts(node):
    """**按结构**找逐字节那枚：比较左侧是 `*.sse_data(...)` 调用。

    从前靠源码子串 `_BYTE_ASSERT_MARK` 定位。那类坐标会被 rename-all 一起带走（同名标识符连同
    字符串里的一份一起改），于是"坐标还在、但指的东西已经换了"不报红。结构定位只认角色
    （左边必须是成串函数），改名改不动它；函数本身被改名则由 `_WIRE_LOCK_FUNC` 那条红。
    """
    out = []
    for n in ast.walk(node):
        if not isinstance(n, ast.Assert) or not isinstance(n.test, ast.Compare):
            continue
        if _call_name(n.test.left) == "sse_data":
            out.append(n)
    return out


def _key_order_asserts(node):
    """**按结构**找键序那枚：比较的一侧是 `tuple(...)` 调用，另一侧是某个名字。"""
    out = []
    for n in ast.walk(node):
        if not isinstance(n, ast.Assert) or not isinstance(n.test, ast.Compare):
            continue
        sides = [n.test.left] + list(n.test.comparators)
        has_tuple = any(_call_name(s) == "tuple" and len(s.args) == 1 for s in sides)
        has_name = any(isinstance(s, ast.Name) for s in sides)
        if has_tuple and has_name:
            out.append(n)
    return out


def _parse_bindings(tree):
    """这份源码里哪些名字指向 `json.loads`：返回 (json 模块别名集合, loads 别名集合)。

    #127 的 `_loads` 降级：把 `json.loads` 换成 `from json import loads as _loads` 之后，旧判据
    只认 `Attribute(value=Name('json'), attr='loads')`，于是"解析后相等"的降级变成静默绿。
    这里把 `import json as _json`、`from json import loads [as _loads]`、`_loads = json.loads`
    （含 `_json.loads` 那一支）都收进集合；判据按名字身份认，不按字面拼法认。
    """
    json_modules = {"json"}
    loads_names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "json":
                    json_modules.add(alias.asname or "json")
        elif isinstance(node, ast.ImportFrom) and node.module == "json":
            for alias in node.names:
                if alias.name == "loads":
                    loads_names.add(alias.asname or "loads")
    changed = True
    while changed:                      # 别名可以链式赋值，收到不动点
        changed = False
        for node in ast.walk(tree):
            if not isinstance(node, ast.Assign):
                continue
            value = node.value
            if not (isinstance(value, ast.Attribute) and value.attr == "loads"
                    and isinstance(value.value, ast.Name)
                    and value.value.id in json_modules):
                continue
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id not in loads_names:
                    loads_names.add(target.id)
                    changed = True
    return json_modules, loads_names


def _parse_calls(node, bindings):
    """子树里指向 `json.loads`（含别名）的解析调用。"""
    json_modules, loads_names = bindings
    out = []
    for n in ast.walk(node):
        if not isinstance(n, ast.Call):
            continue
        func = n.func
        if isinstance(func, ast.Name) and func.id in loads_names:
            out.append(n)
        elif isinstance(func, ast.Attribute) and func.attr == "loads" \
                and isinstance(func.value, ast.Name) and func.value.id in json_modules:
            out.append(n)
    return out


def _byte_assertion_problems(node, bindings):
    """逐字节那枚必须满足的写法；返回问题清单（空 = 合格）。"""
    problems = []
    test = node.test
    if not isinstance(test, ast.Compare) or len(test.ops) != 1 \
            or not isinstance(test.ops[0], ast.Eq):
        return ["不是单条 == 比较（读到 %s）" % ast.unparse(test)]
    left, right = test.left, test.comparators[0]
    if _call_name(left) != "sse_data":
        problems.append("比较左侧不是 `sse_data(...)`（读到 %s）" % ast.unparse(left))
    elif len(left.args) != 1 or _call_name(left.args[0]) != _WIRE_HELPER:
        problems.append(
            "左侧不是 `sse_data(%s(...))`：进料口被换掉了——产品侧键序不再进比较" % _WIRE_HELPER)
    if any(isinstance(n, ast.Call) for n in ast.walk(right)):
        problems.append("比较右侧出现调用（读到 %s）：基准不再是手抄的字节串" % ast.unparse(right))
    wrapped = _parse_calls(test, bindings)
    if wrapped:
        problems.append(
            "比较里出现解析调用（%s）：字节相等被降级成解析后相等，键序与转义都不再进比较"
            % ", ".join(sorted({ast.unparse(c) for c in wrapped})))
    return problems


def _key_order_problems(fn, node, bindings):
    """键序那枚必须满足的写法：tuple(名字) == 名字，且后者由解析调用取键序。"""
    test = node.test
    if not isinstance(test, ast.Compare) or len(test.ops) != 1 \
            or not isinstance(test.ops[0], ast.Eq):
        return ["键序那枚不是单条 == 比较"]
    sides = [test.left] + list(test.comparators)
    tuple_side = next((s for s in sides if _call_name(s) == "tuple" and len(s.args) == 1), None)
    name_side = next((s for s in sides if isinstance(s, ast.Name)), None)
    if tuple_side is None or name_side is None:
        return ["键序那枚不是 `tuple(…) == 名字`（读到 %s）" % ast.unparse(test)]
    assigns = [n for n in ast.walk(fn) if isinstance(n, ast.Assign)
               and any(isinstance(t, ast.Name) and t.id == name_side.id for t in n.targets)]
    if len(assigns) != 1:
        return ["键序基准名 %r 在函数里不是恰好一处赋值（读到 %d 处）"
                % (name_side.id, len(assigns))]
    if not _parse_calls(assigns[0].value, bindings):
        return ["键序基准不是从解析调用取来的（读到 %s）：假键会重新被喂进尺子"
                % ast.unparse(assigns[0].value)]
    return []


def _input_port_problems(source):
    """取真身函数必须把**引擎原样产出的那一帧**交出来；返回问题清单（空 = 合格）。

    #127 的进料口：行为判据全部基于"帧是真的"这个前提，而前提本身没有锁。把
    `return built[0]` 换成 `return {k: built[0][k] for k in APPROVAL_FRAME}`（值仍来自引擎真帧），
    真跑那几枚一条条照绿、逐字节与键序也照绿——被换掉的只是"产品侧键序"这个被测对象。这里按
    AST 钉死进料口：恰好一条 return，且返回的是 `built[0]`；`built` 必须是从 `frames` 里筛出来的
    列表推导；`frames` 必须是 `stream_chat_events(...)` 的产出（允许外面套一层 `list(...)`）；
    return 里不许出现 `frozen` / `APPROVAL_FRAME` / 解析调用。
    """
    tree = ast.parse(source)
    fns = [n for n in tree.body
           if isinstance(n, ast.FunctionDef) and n.name == _WIRE_HELPER]
    if len(fns) != 1:
        return ["取真身函数不再是模块级恰好一处（读到 %d 处）：进料口没有可判的对象" % len(fns)]
    fn = fns[0]
    returns = [n for n in ast.walk(fn) if isinstance(n, ast.Return)]
    if len(returns) != 1:
        return ["取真身函数有 %d 条 return：只能有一条，且必须原样交出引擎那一帧" % len(returns)]
    value = returns[0].value
    if not (isinstance(value, ast.Subscript) and isinstance(value.value, ast.Name)
            and value.value.id == "built"
            and isinstance(value.slice, ast.Constant) and value.slice.value == 0):
        return ["返回的不是 `built[0]` 本身（读到 %s）：按夹具键序重排过的 dict 会让产品侧键序"
                "永远不进比较" % ast.unparse(value)]
    if any(isinstance(n, ast.Name) and n.id in ("frozen", "APPROVAL_FRAME")
           for n in ast.walk(value)):
        return ["返回表达式里引用了 frozen / APPROVAL_FRAME：进料口是手抄基准，不是引擎"]
    built = [n for n in ast.walk(fn) if isinstance(n, ast.Assign)
             and any(isinstance(t, ast.Name) and t.id == "built" for t in n.targets)]
    if len(built) != 1 or not isinstance(built[0].value, ast.ListComp):
        return ["`built` 不是一条列表推导：从帧流里选帧的那一步变了"]
    generators = built[0].value.generators
    if len(generators) != 1 or not isinstance(generators[0].iter, ast.Name) \
            or generators[0].iter.id != "frames":
        return ["`built` 不是从 `frames` 里筛出来的：被测对象不再是引擎的帧流"]
    frames = [n for n in ast.walk(fn) if isinstance(n, ast.Assign)
              and any(isinstance(t, ast.Name) and t.id == "frames" for t in n.targets)]
    if len(frames) != 1:
        return ["`frames` 在取真身函数里不是恰好一处赋值（读到 %d 处）" % len(frames)]
    source_of_frames = frames[0].value
    call = source_of_frames
    if _call_name(call) == "list" and call.args:
        call = call.args[0]
    if _call_name(call) != "stream_chat_events":
        return ["`frames` 不是 `stream_chat_events(...)` 的产出（读到 %s）：取真身绕开了引擎"
                % ast.unparse(source_of_frames)]
    return []


def test_the_byte_assertion_stays_byte_typed_and_stays_first():
    """逐字节那枚的牙挂在**写法、顺序与进料口**上——这三样本来都没有锁管。

    行为侧拦不住这一种走法：把 `se.sse_data(引擎帧) == "data: " + frozen + "\\n\\n"` 换成
    `json.loads(引擎帧) == json.loads(frozen)`（看着更稳健，因为值相等还在），再挪一挪构造处的
    键序——两份手抄解析完照样相等，这一把里每条行为断言全绿，而线上字节真的变了（老客户端按
    位置解析就崩）。#127 又补了进料口那一格：把取真身函数的 `return built[0]` 换成按夹具键序
    重排的 dict，值仍来自引擎真帧 ⇒ 真跑判据、逐字节、键序**同时全绿**，而产品侧键序根本没进
    比较。所以这一枚不比对两份手抄，它读 `Path(__file__)` 的源码，钉四件事：

    ① 两枚都还在（各自恰好一条 Assert 命中**结构**坐标）——整枚摘掉、合并成一条、挪进 helper
       都在这里红；坐标按 AST 角色认，不按标识符子串认（rename-all 带不走它）；
    ② 逐字节那枚的行号**早于**键序那枚：键序那枚读的是解析结果，而解析对"基准里同一把键抄两遍"
       是静默去重，抄几遍都只剩一遍 ⇒ 兜住这一格的只有先跑、且比整串字节的逐字节那枚；
    ③ 逐字节那枚的比较对象是字符串，且解析调用按**名字身份**认（`_loads = json.loads` 这类别名
       降级也逮得住——旧判据只认 `json.loads` 这个字面形状）；
    ④ 进料口是 `built[0]`，`built` 来自 `frames`、`frames` 来自 `stream_chat_events(...)`——
       取真身函数不许把引擎帧重排/重建成另一个 dict。

    对照组是键序那一半本身：它**必须**从解析调用取键序（那正是它不会被假键喂进尺子的原因）。
    所以 ③ 的"不许解析"只查逐字节这一枚，不许顺手推广到整把锁。
    """
    source = Path(__file__).resolve().read_text(encoding="utf-8")
    fn = _wire_lock_node(source)
    tree = ast.parse(source)
    bindings = _parse_bindings(tree)
    byte_hits = _byte_asserts(fn)
    key_hits = _key_order_asserts(fn)
    assert len(byte_hits) == 1 and len(key_hits) == 1, (
        "基准锁里这两枚的命中数不是各一枚（逐字节 %d、键序 %d）：结构坐标漂了或整枚没了，"
        "先把它们改回各一条" % (len(byte_hits), len(key_hits)))
    byte_assert, key_assert = byte_hits[0], key_hits[0]
    assert byte_assert.lineno < key_assert.lineno, (
        "逐字节那枚跑到键序那枚后面了：键序读的是解析结果，基准里同一把键抄两遍会被解析静默去重，"
        "只有先跑且比整串的逐字节那枚逮得住——顺序也是牙的一部分，别重排这两段")
    problems = _byte_assertion_problems(byte_assert, bindings)
    assert not problems, (
        "逐字节那枚（第 %s 行）的写法被降级了：%s —— 原始断言是 %s"
        % (byte_assert.lineno, "；".join(problems), ast.unparse(byte_assert.test)))
    problems = _key_order_problems(fn, key_assert, bindings)
    assert not problems, (
        "键序那枚（第 %s 行）的对照组不成立：%s——两枚的分工得重写"
        % (key_assert.lineno, "；".join(problems)))
    problems = _input_port_problems(source)
    assert not problems, (
        "取真身函数的进料口被改了：%s。真跑那几枚会一条条照绿，而产品侧键序从此不进比较"
        % "；".join(problems))


def test_the_input_port_pin_bites_a_fixture_reordered_dict():
    """反例（#127）：`return built[0]` 换成按夹具键序重排的 dict，进料口判据必须当场点名。

    先把"为什么三枚钉同时全绿"当场演一遍：同一帧的键序变了，`sse_data` 的字节就变；按夹具键序
    重排回去之后，逐字节那枚比的是夹具顺序、键序那枚读的是夹具顺序——产品侧键序一次都没进比较。
    行为侧也一样：值全来自引擎真帧，假 LLM 份数、tool_result/content、ticket_id 计数都照旧成立。
    所以这里只判进料口：改后的源码必须被判据点名，未改的必须干净。
    """
    source = Path(__file__).resolve().read_text(encoding="utf-8")
    helper = next(n for n in ast.parse(source).body
                  if isinstance(n, ast.FunctionDef) and n.name == _WIRE_HELPER)
    return_node = next(n for n in ast.walk(helper) if isinstance(n, ast.Return))
    lines = source.splitlines(keepends=True)
    at = return_node.lineno - 1
    assert lines[at].strip() == "return built[0]", (
        "取真身函数的返回行不是 `return built[0]`（读到 %r）：反例的替换目标变了，先核源码"
        % lines[at])
    mutated_lines = list(lines)
    mutated_lines[at] = lines[at].replace(
        "return built[0]", "return {k: built[0][k] for k in APPROVAL_FRAME}")
    mutated = "".join(mutated_lines)
    assert mutated != source and "return built[0]" not in mutated_lines[at]
    problems = _input_port_problems(mutated)
    assert problems, (
        "按夹具键序重排的 dict 没有被进料口判据点名：产品侧键序仍然不进比较，三枚钉同时全绿")
    assert "built[0]" in problems[0], problems
    assert _input_port_problems(source) == [], (
        "未改的源码被进料口判据判红：判据指错了对象，上面那枚反例不算证据")

    # 同一帧：产品侧键序变了字节就变；按夹具键序重排回去后与基准逐字节相同。
    frozen = _frozen_approval_wire()
    product = json.loads(frozen)
    product = {"expires_at": product.pop("expires_at"), **product}
    assert se.sse_data(product) != "data: " + frozen + "\n\n", (
        "用例本身没造出键序漂移：这一步作废")
    assert se.sse_data({k: product[k] for k in APPROVAL_FRAME}) == "data: " + frozen + "\n\n", (
        "按夹具键序重排后不再与基准相同：这份反例演的不是那条缴械路径")


def test_the_coordinates_are_rename_proof_and_the_loads_alias_still_reds():
    """反例（#127）：rename-all 带得走旧坐标，带不走结构坐标；`_loads` 别名降级仍要红。

    合成一份"改过名"的基准锁：`APPROVAL_FRAME`→`WIRE_FIXTURE`、`baseline_keys`→`base_keys`、
    `frozen`→`WIRE_BYTES`。旧坐标是源码子串（`tuple(APPROVAL_FRAME) == baseline_keys`），
    rename-all 若把它一起改写，坐标就跟着改动走、不报红；结构定位只认 `sse_data(...)` 与
    `tuple(...) == 名字` 这两个角色，改名后照样各命中一条。随后把左边换成 `_loads(...)`（别名
    来自 `from json import loads as _loads` 与 `_loads = json.loads` 两种写法），写法判据必须
    把"解析后相等"点出来。
    """
    faithful = (
        'from json import loads as _loads\n'
        'def test_wire(monkeypatch):\n'
        '    WIRE_FIXTURE = {"type": "approval_request"}\n'
        '    WIRE_BYTES = "{}"\n'
        '    assert se.sse_data(_frame_the_engine_itself_builds(monkeypatch)) == '
        '"data: " + WIRE_BYTES + "\\n\\n", "bytes"\n'
        '    base_keys = tuple(_loads(WIRE_BYTES))\n'
        '    assert tuple(WIRE_FIXTURE) == base_keys, "keys"\n'
    )
    tree = ast.parse(faithful)
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef))
    bindings = _parse_bindings(tree)
    byte_hits, key_hits = _byte_asserts(fn), _key_order_asserts(fn)
    assert len(byte_hits) == 1 and len(key_hits) == 1, (
        "改名后的两枚没有被结构坐标各命中一条：坐标还在依赖标识符子串")
    assert "tuple(APPROVAL_FRAME) == baseline_keys" not in ast.unparse(fn), (
        "合成源码没起到改名的作用")
    assert not _byte_assertion_problems(byte_hits[0], bindings), (
        "改名后的忠实写法被写法判据误杀：坐标与判据有一边在认名字")
    assert not _key_order_problems(fn, key_hits[0], bindings), (
        "改名后的键序对照组不成立：别名解析没有跟着名字身份走")

    for alias_decl in ("from json import loads as _loads\n", ""):
        downgraded = faithful.replace(
            "se.sse_data(_frame_the_engine_itself_builds(monkeypatch))",
            "_loads(_frame_the_engine_itself_builds(monkeypatch))")
        if alias_decl:
            downgraded = alias_decl + downgraded
        elif "_loads = json.loads\n" not in downgraded:
            downgraded = "_loads = json.loads\n" + downgraded
        dtree = ast.parse(downgraded)
        dfn = next(n for n in dtree.body if isinstance(n, ast.FunctionDef))
        dbindings = _parse_bindings(dtree)
        byte_assert = next(n for n in ast.walk(dfn)
                           if isinstance(n, ast.Assert))
        problems = _byte_assertion_problems(byte_assert, dbindings)
        assert problems, "别名 `_loads` 降级没有被写法判据点名：解析后相等会静默绿"
        assert any("解析" in p or "sse_data" in p for p in problems), problems


# ------------------------------------------------------------------ ④ 结构锁 --

# 手写 `"type": "…"` 的既成事实与它们的立场，键是 (相对 backend/app/ 的路径, 类型名)——换
# 个模块再手打同一个名字照样红。新增一条必须同时写清为什么忍；位置空了就删掉那行。
_SCHEMA_SHAPE_KEYS = {("tools/builtin_tools.py", "string"), ("tools/builtin_tools.py", "object"),
                      ("tools/registry.py", "function"), ("core/streaming.py", "function"),
                      ("agents/react_agent.py", "function"), ("core/uploads.py", "text"),
                      ("core/uploads.py", "image_url")}
# 思考配方表的档位取值 `extra_body.thinking.type`：这两个字面量是**出网**请求体里的字段值
# （我们把 payload 递给上游 provider），不是流上的一帧，永远到不了客户端，所以没有隐私立场
# 可表。与 _SCHEMA_SHAPE_KEYS 同族（都发给上游），仍单列一组：那一组钉 JSON Schema 的类型名，
# 这一组钉思考档位的开关取值，两类各自增减，并成一组只会让过期的一半拖着另一半。
_THINKING_BODY_VALUES = {("core/thinking_profiles.py", "enabled"),
                         ("core/thinking_profiles.py", "disabled")}
_GUARD_INTERNAL_EVENTS = ("cost_cap_rounds", "cost_cap_tokens", "output_budget_exhausted",
                          "output_truncated", "duplicate", "suspend", "fail_backoff")

DECLARED_HAND_WRITTEN = {
    ("core/stream_runs.py", "cannot_resume"):
        "连接级帧，不占缓冲序号，只带 run_id 与固定话术；它不是终止帧——R3b-3 要求其后必须"
        "再补一帧 done（stream_runs.py 的 cannot_resume 分支自己就 yield 了那条 done）",
    ("main.py", "cancelled"):
        "带的是本轮正文，与 done 同一立场（跨属主本来就看得见回答本身）",
    ("main.py", "text"):
        "_with_reply_context 给上游 provider 的多模态 user content 文本分片，引用摘要只进入"
        "当前属主的模型请求，不是 stream_runs 缓冲帧或客户端 SSE 帧",
    **{k: "给上游 provider 的 schema / 消息分片，不是流上的帧"
       for k in _SCHEMA_SHAPE_KEYS},
    **{k: "思考配方的档位取值 extra_body.thinking.type，随请求体递给上游 provider，"
          "不在给客户端的流上，字段值本身也不带任何用户内容"
       for k in _THINKING_BODY_VALUES},
    ("session/session_store.py", "Text"):
        "普通回答计算器结果的只读展示 schema，只有会话属主的显式协商历史 GET 才投影；"
        "不进入流缓冲、SSE、过程留痕或客户端历史回写，不是新增帧类型",
    ("core/mcp_stdio.py", "object"):
        "MCP 工具 inputSchema 与内部占位条目的 JSON Schema 类型字面量，"
        "只进工具注册表，不是流上的帧",
    ("core/mcp_stdio_bridge.py", "object"):
        "桥接层给注册表补的 inputSchema 类型字面量，不是流上的帧",
    ("tools/device_context_tool.py", "object"):
        "v0.40 移动端感知只读工具的 inputSchema 类型字面量（无参数：properties 为空），"
        "只进工具注册表，不上流；这条工具真正的出口是 ToolResponse，由 pipeline 现有的"
        "工具结果通道送回，不是新帧类型",
    **{("tools/scheduled_action_tools.py", n):
       "定时任务受控提议工具的 parameters JSON Schema 类型字面量，只进入模型工具注册；"
       "真实提议按属主及会话存储，由专用鉴权 API 读取，不是客户端 SSE 帧"
       for n in ("object", "string", "boolean", "integer")},
    **{("core/guardrails.py", n): "RoundGuard 的内部事件记录（护栏的账），进程内读，不上流"
       for n in _GUARD_INTERNAL_EVENTS},
}


def test_the_exemption_roster_is_pinned_to_the_name_that_earned_it():
    """钉的是等式而不是 subset：NON_CLIENT_FRAMES 里只许有 FRAME_APPROVAL_REQUEST 这一个名字。

    为什么 subset 判据不够：那条只问"豁免的有没有进隐私名单"，于是**同时**往两张表里加一个
    名字它就沉默了——"用豁免跳过两个客户端各多一条分发臂"变成零成本。跳过的代价要说准：那样
    一帧永远到不了该看它的人手里（客户端没有分发臂），是一个**功能缺口**；不是隐私漏口——这一
    层只会多剥一帧，不会把别人的内容送出去。要加名字就在这儿一起登记，并答清谁该看见它。
    """
    assert set(se.NON_CLIENT_FRAMES) == {se.FRAME_APPROVAL_REQUEST}, (
        "豁免名单动了：%s。除了补进隐私名单，还要说清这一帧谁该看见、两个客户端为什么不用改。"
        % sorted(se.NON_CLIENT_FRAMES))


def test_every_frame_type_on_the_stream_declares_a_privacy_posture():
    """任何出现在流上的类型名都必须二选一：客户端注册帧，或隐私名单。

    漏了任何一格都不是"少删一帧"，而是跨属主逐字节透出，所以这里判的是**有没有立场**，
    不是立场对不对（对不对由上面三组行为断言判）。

    手写那一半的扫描面是 `backend/app/` 下所有 *.py，且**不按已知帧名筛**：契约那边那份
    整仓扫描器（test_process_trace_contract.py 的 `_frame_type_literals_in`）拿
    `value in FRAME_NAMES` 当筛子，全新的名字对它天然隐形——这一帧当初就是这么漏的。
    判据只认 `"type": "<字面量>"` 这一种形状：变量拼出来的类型名它看不见，那一半没有机器
    判据（别说成"整个 app/ 都审过了"）。

    豁免登记的**理由**这里只判非空：机器判得了"这一行有没有写字"，判不了"写的那句对不对"，
    后一半归独立审查。别把它读成"登记过了就审过了"。
    """
    registered = {v for k, v in vars(se).items() if k.startswith("FRAME_")}
    declared = set(se.CLIENT_FRAMES) | set(stream_runs.PRIVATE_TRACE_FRAME_TYPES)
    naked = registered - declared
    assert not naked, "这些注册帧既不在 CLIENT_FRAMES 也不在隐私名单：%s" % sorted(naked)
    # 豁免名单不能当后门用：不在两端的帧更不该跨属主送出去
    assert set(se.NON_CLIENT_FRAMES) <= set(stream_runs.PRIVATE_TRACE_FRAME_TYPES), \
        "NON_CLIENT_FRAMES 里有帧没进隐私名单：豁免变成了漏帧的通道"
    # 登记的代价是那句话：空串也算登记过，所以这里判非空（多条豁免共用同一句是合法的，
    # 一组同族键本来就同一个理由，别改成"互不相同"）
    blank = sorted(k for k, v in DECLARED_HAND_WRITTEN.items() if not str(v).strip())
    assert not blank, "豁免登记里这些位置的理由是空的：%s——登记一行必须写清为什么忍" % blank

    app_root = BACKEND / "app"
    handwritten = set()
    for path in sorted(app_root.rglob("*.py")):
        rel = path.relative_to(app_root).as_posix()
        for found in re.findall(r'"type":\s*"([^"]+)"', path.read_text(encoding="utf-8")):
            handwritten.add((rel, found))
    undeclared = sorted((rel, t) for rel, t in handwritten
                        if t not in declared and (rel, t) not in DECLARED_HAND_WRITTEN)
    assert not undeclared, (
        "%s 里手写的类型名 %s 没有任何立场：带用户内容的帧必须在引入它的那一笔里进 "
        "PRIVATE_TRACE_FRAME_TYPES；不是帧的就在 DECLARED_HAND_WRITTEN 登记一行并写清为什么忍"
        % (undeclared[0][0] if undeclared else "?", sorted(t for _, t in undeclared)))
    stale = sorted(set(DECLARED_HAND_WRITTEN) - handwritten)
    assert not stale, ("豁免登记里这些位置已经没有手打的类型名了：%s——删掉对应那行，"
                       "清单只该越还越少" % stale)


def test_approval_frame_is_deliberately_not_a_client_frame():
    """不注册进 CLIENT_FRAMES 是刻意的，不是遗漏：注册即要求两个客户端各多一条分发臂。

    「发起者本人要看」与「跨属主不许看」都不取决于在不在 CLIENT_FRAMES——真要注册就连
    api.js 的 if 链与 Api.kt 的 when 臂一起改，别只动这一行（改一半会被
    test_process_trace_contract.py 的逐臂判据当场拦下）。走豁免登记也得进
    NON_CLIENT_FRAMES，而那张表由上面那条结构锁钉成"必须在隐私名单里"。

    这也解释了为什么这一帧能漏过去这么久：契约那边的字面量扫描器只认 CLIENT_FRAMES 里的
    名字（`_frame_type_literals_in` 拿 `value in FRAME_NAMES` 当筛子），不在清单上的帧名
    对它天然隐形。
    """
    assert se.FRAME_APPROVAL_REQUEST not in se.CLIENT_FRAMES
    assert se.FRAME_APPROVAL_REQUEST in se.NON_CLIENT_FRAMES
    assert se.FRAME_APPROVAL_REQUEST in stream_runs.PRIVATE_TRACE_FRAME_TYPES


@pytest.fixture(autouse=True)
def _clean_runs():
    stream_runs.clear_all_for_tests()
    yield
    stream_runs.clear_all_for_tests()
