"""流式输出模块 - 基于 Server-Sent Events (SSE)。

模型配置统一来自 app.core.providers，不再自带一份模型清单——此前
streaming 与 llm_client 各有一份 MODEL_CONFIG，改一处不生效；且未知模型会
静默回落到 deepseek-chat，造成"界面显示 GPT-4o、实际是 DeepSeek 在答"。

v0.29.0 起这里是"过程留痕"的引擎：thinking（模型在想）/tool_call（要去调哪个工具）/
tool_result（这一次成没成、多久、截没截）/search（搜到哪些网页）这些帧在同一条同步
生成器里产出。但对外仍然只有一个 `stream_chat`——把上面这些都吃掉的"只给正文文本"
薄过滤器。为什么这么分（而不是让端点直接抽干帧流）见下面 ambient sink 那段注释。
"""
import json
import threading
import time
from typing import Generator, List, Dict, Any, Optional

from app.core.model_usage import empty_usage, add_usage
from app.core.provider_continuity import resolve_call_provider, require_current_route
from app.core.providers import store, build_client, thinking_kwargs_for
from app.core import usage   # 账本：两条聊天路径共用一个口径，别各记一套
from app.core import stream_events as se
from app.core.guardrails import RoundGuard
from app.core.flow_diagnostics import flow_log
from app.core import approval
from app.core import calculator_display
from app.tools.executor import execute_tool_detailed, ToolOutcome
# 第三态在帧里的唯一记号（工单 #82）由 response.py 统一补齐：给模型的文本与给人的帧
# 共用同一份前缀，两个出口才不会各说各话。
from app.tools.response import ensure_pause_marker


class StreamCancelled(Exception):
    """用户按了"停止"（cancel 端点翻标志并尽力关连接）：生成线在此收口。

    与"读者断开"是两回事——v0.25 R3 起断线不再打断生产（续播靠这个前提），
    所以这个异常只有一个成因：显式取消。调用方（main.py 的生产线程）据此发
    cancelled 终帧而不是 error，账照已消费的部分结清，下一轮 create() 不发生。
    """


def _close_quietly(stream) -> None:
    """尽力关闭上游流：close 可能不存在（测试假流）、可能已关、可能层里报错。
    取消方不该因为"关连接"这一下再炸出第二个异常——标志位才是主判据。"""
    try:
        close = getattr(stream, "close", None)
        if callable(close):
            close()
    except Exception:
        pass


# ---------- 过程留痕的环境接收器（ambient sink） ----------
# 为什么用线程局部，而不是把 on_frame/trace_out 一层层透传进 stream_chat：
#   1. conftest 与好几条不可改的用例（test_event_loop_not_blocked、test_env_context、
#      test_today_context、test_chat_throttle、test_isolation、test_stream_api）都把
#      `streaming.stream_chat` 整个换成签名固定的桩，且要求"打桩不许比真身更能收"
#      （test_stream_tools 那条签名锁）。于是 stream_chat 的对外形状一个字都不能加。
#   2. 而端点这一头要把 thinking/tool_call/search 帧逐块 append 进 run 缓冲、
#      还要在最后把步收拢成 trace 落盘——这些非内容帧被 stream_chat 这个文本过滤器
#      吃掉了，得有另一条路交出去。
# 解法：端点（与生产线程同线程）在抽干之前 begin_trace()，引擎把非内容帧与步就地塞进
# 这根线程的 sink，流抽干后 collect_steps() 拿全程留痕。帧的上屏方式在 v0.29.2 换过一次：
# 以前端点吃 stream_chat 的文本、每吐一段正文才 drain_frames() 补发攒下的帧，于是模型
# "只想不说"的那几十秒里一个字节都不上屏——现在端点直接逐帧消费 stream_chat_events，
# 帧在产生的那一刻就进 run 缓冲；drain_frames() 仍留给确实只能吃文本的调用方，
# sink 里的帧改成"顺手攒着"，不再有人依赖它决定何时上屏。
# stream_chat 仍是 stream_chat_events 的薄过滤器，签名不变、桩不受影响；直连
# stream_chat_events 的调用方（含本模块新测试）可改用显式 trace_out。生产线程是每轮
# 一条独立线程，线程局部天然按 run 隔离，不串味。
_trace_local = threading.local()


class _TraceSink:
    __slots__ = ("frames", "steps")

    def __init__(self):
        self.frames: List[Dict[str, Any]] = []
        self.steps: List[Dict[str, Any]] = []


def begin_trace() -> None:
    """在当前（生产）线程开一份过程留痕接收器；与 end_trace 成对使用。"""
    _trace_local.sink = _TraceSink()


def _sink() -> Optional[_TraceSink]:
    return getattr(_trace_local, "sink", None)


def drain_frames() -> List[Dict[str, Any]]:
    """取走自上次以来累积的非内容帧并清空。

    返回的是引擎产出的帧 dict（thinking/tool_call/tool_result/search），顺序即产出
    顺序。端点把它们连同自己发的 content 帧一起 append 进 run 缓冲；这里只负责
    "把过滤器吃不掉的那部分交出去"。
    """
    s = _sink()
    if s is None or not s.frames:
        return []
    out = s.frames
    s.frames = []
    return out


def collect_steps() -> List[Dict[str, Any]]:
    """取走全程过程步（未压缩）：端点拿它去 se.compact_trace 后落盘。"""
    s = _sink()
    return list(s.steps) if s is not None else []


def end_trace() -> None:
    """关闭并清空当前线程的接收器：无论正常、取消还是异常都必须在 finally 里调到。"""
    _trace_local.sink = None


def _tool_label(name: str, args: Any) -> str:
    """服务端算一句短的中文一行文案（收起态标题）。

    为什么在服务端算、不在两个客户端各排一遍：客户端各写一份"看到工具名拼什么话"
    迟早漂移，而这条文案是过程面板的标题，必须跨端一致。搜什么、算什么各给一句人话，
    其余工具退回"调用 <name>"。真正的裁剪（封顶 TOOL_LABEL_MAX 字）在 stream_events。
    """
    if isinstance(args, dict):
        if name == "web_search":
            q = str(args.get("query", "")).strip()
            if q:
                return f"搜索「{q}」"
        if name == "calculator":
            expr = str(args.get("expression", "")).strip()
            if expr:
                return f"计算 {expr}"
    return f"调用 {name}"


def stream_chat(
    model: str,
    messages: List[Dict[str, Any]],
    provider_id: str = None,
    temperature: float = 0.7,
    max_tokens: int = 4096,
    tools: Optional[List[Dict]] = None,
    max_tool_turns: int = 5,
    user_id: str = None,
    cancel_event=None,
    on_upstream_start=None,
    before_round=None,
    thinking_index: int = None,
) -> Generator[str, None, None]:
    """流式生成 AI 回复的**文本**薄过滤器：只把正文 piece 透出去，其余帧吞掉。

    形状与改造前完全一致（同步生成器、逐块产出 str、参数不变），因此既有的
    `"".join(stream_chat(...))` 断言、conftest 的桩、以及所有以 stream_chat 为测试
    切面的端点用例照旧成立。真正干活的是 stream_chat_events——这里只是它的一个投影。

    非内容帧（thinking/tool_call/tool_result/search）与过程步不在这里透传：需要它们的
    调用方要么用 begin_trace()/collect_steps() 这对环境接口，要么直接抽干
    stream_chat_events 并传 trace_out。自 v0.29.2 起聊天端点走的是后一条：过程帧必须
    在产生的那一刻上屏，不能等正文把它攒出来。
    """
    for ev in stream_chat_events(
        model, messages, provider_id=provider_id, temperature=temperature,
        max_tokens=max_tokens, tools=tools, max_tool_turns=max_tool_turns,
        user_id=user_id, cancel_event=cancel_event,
        on_upstream_start=on_upstream_start, before_round=before_round,
        thinking_index=thinking_index,
    ):
        if ev["type"] == se.FRAME_CONTENT:
            yield ev["text"]


def stream_chat_events(
    model: str,
    messages: List[Dict[str, Any]],
    provider_id: str = None,
    temperature: float = 0.7,
    max_tokens: int = 4096,
    tools: Optional[List[Dict]] = None,
    max_tool_turns: int = 5,
    user_id: str = None,
    cancel_event=None,
    on_upstream_start=None,
    before_round=None,
    trace_out: Optional[List[Dict[str, Any]]] = None,
    usage_out: Optional[Dict[str, int]] = None,
    thinking_index: int = None,
    *, plain_replay_guard=None, plain_turn_observation=None,
) -> Generator[Dict[str, Any], None, None]:
    """唯一的流式引擎：产出**帧 dict**（类型一律来自 stream_events，绝不在这里手写字面量）。

    给调用方的承诺与 stream_chat 同一条，只是产出从 str 变成帧：
    - 必须是同步生成器而不是 async：`for chunk in stream` 走的是阻塞 socket，async
      生成器会被事件循环直接驱动，一个卡住的上游就冻住整个进程（连 /health 都不响应，
      Cloudflare 报 524）；同步生成器才会被 StreamingResponse 的 iterate_in_threadpool
      放进线程池。
    - 异常一律向上抛出：若在此转成文本 yield，调用方无法区分正常回答与故障，错误文本
      还会被写进会话历史。
    - tools 默认 None 而不是自动装配：要不要给工具由调用方决定（历史上流式这条一个
      tools 形参都没有，界面上工具等于不存在）。
    - cancel_event / on_upstream_start / before_round 三件套的语义、计费与检查点
      同 stream_chat（见各段内联注释），此处不再重述。
    - usage 在 finally 里结：半截消耗同样要记账，取消/故障也不例外。
    - `thinking_index` 是**档位序号**（Task 12B）：换算与"这条记录核实过没有"的判据都在
      `_prepare_chat`/`providers.thinking_request_index` 那一处，这里只把序号交给
      `providers.thinking_kwargs_for`（唯一的写者）。`None` ⇒ 一个字节都不带。

    过程留痕：非内容帧与步除了产出/回填 trace_out，还会就地塞进本线程的 ambient sink
    （若端点 begin_trace 过）。rich 只决定**发不发帧**：工单 #76a 起两支都走
    execute_tool_detailed 那一份实现（纯文本消费者只投影它的 .text），因为只读文本分不出
    "失败"和"停在断点问用户"，记账判据必须是结构化那一格。两条都真跑、都带 user_id，绝不双跑。
    """
    strict_plain_replay = plain_replay_guard is not None
    if strict_plain_replay and (not callable(plain_replay_guard) or tools is not None
            or thinking_index is not None or temperature != 0.7 or max_tokens != 4096):
        raise ValueError("invalid plain replacement admission")
    provider = resolve_call_provider(store, provider_id, legacy_model=model, user_id=user_id)
    # The opt-in replacement cannot silently retry a paid/indeterminate call.
    client = build_client(provider, max_retries=0) if strict_plain_replay else build_client(provider)

    sink = _sink()
    rich = (trace_out is not None) or (sink is not None)

    # 复制一份：工具轮次要往里追加 assistant/tool 消息，不能改调用方的列表
    msgs = list(messages)
    turns = max_tool_turns if tools else 1

    billed: Dict[str, int] = empty_usage()
    rounds = 0
    plain_attempted = False
    ok = True
    guard = RoundGuard()

    def _push_frame(frame: Dict[str, Any]) -> None:
        # 非内容帧另存一份进 ambient sink，只为让 stream_chat（文本过滤器）那条路还拿得到
        # 过程帧；端点不再从这里取帧决定上屏时机——它直接逐帧消费 stream_chat_events。
        # content 帧不进 sink（发文本的那条路自己就有正文）。
        if sink is not None and frame.get("type") != se.FRAME_CONTENT:
            sink.frames.append(frame)

    def _record_step(step: Dict[str, Any]) -> None:
        if trace_out is not None:
            trace_out.append(step)
        if sink is not None:
            sink.steps.append(step)

    try:
        for _ in range(turns):
            # 轮首先查再 create：取消之后不许再有新一轮付费调用。这一句是
            # "取消后账本增量 = 0"里被数学上保证的那一半。
            if cancel_event is not None and cancel_event.is_set():
                raise StreamCancelled()
            # R3b-1 的钱闸（检查点在此、判据在调用方）：第一个付费轮不查——用户刚
            # POST 过，首轮本就是被同意发起的，且读者的 attach 是端点返回之后的异步
            # 事件，拿首轮去等它是把协议竞态当产品前提。此后每一轮都要过闸门；闸门等待
            # 尊重 1→0 的宽限窗（不忙轮询，挂 cond）。封顶："已在飞行中的那一流完、
            # 结账，新的轮次为零"——不承诺断线即刻免费。
            if rounds > 0 and before_round is not None and not before_round():
                raise StreamCancelled()
            kwargs: Dict[str, Any] = {
                "model": provider["model"],
                "messages": msgs,
                "stream": True,
                "temperature": temperature,
                "max_tokens": max_tokens,
                # 没有这一行，流式响应里永远不会有 usage，账本只能记"不知道"。
                # 网关若因此回 4xx，它会以 failed 出现在账上——那正是这本账要看得见的事。
                "stream_options": {"include_usage": True},
            }
            if tools:
                # 空数组不传：有些兼容网关对 tools=[] 直接 400
                kwargs["tools"] = tools
                kwargs["tool_choice"] = "auto"
            # 思考参数只有一个写者（Task 12B B3 站点 1）。序号是 `_prepare_chat` 那一段
            # 唯一换算出来的，这里不重算、不另判：登记表只有 `none` 的那天，这一格恒为
            # 空字典，出网形状与本行存在之前逐字节相同。
            kwargs.update(thinking_kwargs_for(provider, thinking_index))

            require_current_route(store)
            if strict_plain_replay:
                plain_replay_guard(provider, msgs)
                if cancel_event is not None and cancel_event.is_set():
                    raise StreamCancelled()
                plain_attempted = True
            stream = client.chat.completions.create(**kwargs)
            # 把手里的连接交给要停它的人（交接失败不影响本轮内容，吞掉即可）；
            # create 与首块之间也可能正好被取消，交完句柄立刻查一次。
            if on_upstream_start is not None:
                try:
                    on_upstream_start(stream)
                except Exception:
                    pass
            if cancel_event is not None and cancel_event.is_set():
                _close_quietly(stream)
                raise StreamCancelled()

            text = ""
            plain_finished = False
            terminal_reason = None
            observed_plain = rounds == 0
            # 工具调用在流式里是按 index 分片回来的：id/name 通常只在第一片，
            # arguments 一串 JSON 被切成任意多片，所以必须按 index 累积再解析。
            calls: Dict[int, Dict[str, str]] = {}
            # 思考（reasoning_content）逐字来，一个字一帧会把连接刷爆；按"攒够字数"
            # 或"过了时间没发"两种触发合并成段发出。单轮累计封顶，超了就停止外发
            # （绝不为封顶去抛异常——那是把展示问题升级成故障）。
            think_buf = ""
            think_emitted = 0
            think_last_flush = time.monotonic()
            round_think: List[str] = []

            def flush_thinking() -> Generator[Dict[str, Any], None, None]:
                nonlocal think_buf, think_emitted, think_last_flush
                if not think_buf:
                    return
                room = se.THINKING_TOTAL_MAX - think_emitted
                if room <= 0:
                    think_buf = ""
                    return
                emit = think_buf[:room]
                think_buf = ""
                think_emitted += len(emit)
                think_last_flush = time.monotonic()
                round_think.append(emit)
                frame = se.thinking_frame(emit)
                _push_frame(frame)
                yield frame

            rounds += 1
            try:
                for chunk in stream:
                    # 逐块检查取消标志——诚实边界：这里的"立刻"是"下一个块到达
                    # 时立刻"；close() 常常（不保证）让读侧当场报错，那条路走下面
                    # 的 except 归类。
                    if cancel_event is not None and cancel_event.is_set():
                        _close_quietly(stream)
                        raise StreamCancelled()
                    # usage 通常在最后一个块里，而那个块的 choices 是空数组——
                    # 先读账再 continue，否则永远读不到。
                    u = getattr(chunk, "usage", None)
                    if u is not None:
                        add_usage(billed, u)
                        guard.record_tokens(getattr(u, "total_tokens", 0) or 0)
                    if not getattr(chunk, "choices", None):
                        continue
                    choice = chunk.choices[0]
                    if terminal_reason is not None or len(chunk.choices) != 1:
                        terminal_reason = "ambiguous"
                    else:
                        terminal_reason = getattr(choice, "finish_reason", None)
                    delta = getattr(choice, "delta", None)
                    if strict_plain_replay or plain_turn_observation is not None:
                        reason = getattr(choice, "finish_reason", None)
                        piece = getattr(delta, "content", None)
                        if (len(chunk.choices) != 1 or plain_finished
                                or reason not in (None, "stop")
                                or getattr(choice, "message", None) is not None
                                or getattr(delta, "role", None) not in (None, "assistant")
                                or (piece is not None and not isinstance(piece, str))
                                or any(getattr(delta, key, None) for key in
                                       ("tool_calls", "function_call", "reasoning_content", "refusal", "audio"))):
                            observed_plain = False
                            if strict_plain_replay:
                                raise ValueError("non-plain or incomplete replacement output")
                        if reason == "stop":
                            plain_finished = True
                    if delta is None:
                        continue
                    # 先收思考再收正文：思考帧排在它引出的正文之前，面板读起来才是
                    # "先想后说"。上游没有 reasoning_content 这颗属性时 getattr 回
                    # None，整段静默跳过（不是所有模型都回思考）。
                    rp = getattr(delta, "reasoning_content", None)
                    if rp and rich and think_emitted < se.THINKING_TOTAL_MAX:
                        think_buf += rp
                        # 两条触发都必须落在这段"只有思考、还没有正文"的代码里。
                        # 以前时间触发只写在下面的正文分支，于是模型只想不说的
                        # 那几十秒里一帧都不发：用户看到的正是"等半天，思考过程和
                        # 答案一起蹦出来"，而且在这段时间里没有判断依据去按停止。
                        if (len(think_buf) >= se.THINKING_FLUSH_CHARS
                                or (time.monotonic() - think_last_flush) >= se.THINKING_FLUSH_SECONDS):
                            yield from flush_thinking()
                    piece = getattr(delta, "content", None)
                    if piece:
                        # 正文来了，先把还没发完的思考按时间触发冲一次——但不冲
                        # 光：THINKING_FLUSH_SECONDS 只是"别让面板长时间没动静"的下限，
                        # 攒够字数那条已在上面即时冲过。
                        if think_buf and (time.monotonic() - think_last_flush) >= se.THINKING_FLUSH_SECONDS:
                            yield from flush_thinking()
                        text += piece
                        frame = se.content_frame(piece)
                        yield frame
                    for tc in (getattr(delta, "tool_calls", None) or []):
                        slot = calls.setdefault(getattr(tc, "index", 0) or 0,
                                                {"id": "", "name": "", "arguments": ""})
                        if getattr(tc, "id", None):
                            slot["id"] = tc.id
                        fn = getattr(tc, "function", None)
                        if fn is not None:
                            if getattr(fn, "name", None):
                                slot["name"] += fn.name
                            if getattr(fn, "arguments", None):
                                slot["arguments"] += fn.arguments
            except StreamCancelled:
                raise
            except BaseException:
                # 取消时 close 一条正在读的连接，在 read 侧多半炸出一个底层异常
                # （httpx 的 StreamClosed 之类）：标志位翻着的时候炸的，算取消，
                # 不算模型故障——账仍然在下面 finally 里结，但调用方发的是
                # cancelled 终帧，不是 error。
                if cancel_event is not None and cancel_event.is_set():
                    raise StreamCancelled() from None
                raise
            finally:
                # 正常读干、取消、异常三条路都过这一遍：连接不该靠 GC 收场。
                _close_quietly(stream)

            # 本轮读完：把残留的思考在工具帧之前冲光——顺序必须是"想完→再去调工具"，
            # 否则面板上会出现"先开始算、后面才补一句它刚才在想什么"。
            if rich:
                yield from flush_thinking()
                if round_think:
                    _record_step(se.step_thinking("".join(round_think)))

            # 自然读完但取消恰好在这之后到达：工具回灌前再查一次。跑工具本身
            # 不再花上游的钱，但回灌之后必进下一轮 create()——在这里掐死最干净。
            if cancel_event is not None and cancel_event.is_set():
                raise StreamCancelled()

            if strict_plain_replay:
                if calls or not plain_finished:
                    raise ValueError("plain replacement completion unconfirmed")
                return
            if not calls:
                if terminal_reason == "stop":
                    calculator_display.finish(text)
                if plain_turn_observation is not None and observed_plain and plain_finished:
                    plain_turn_observation["confirmed"] = True
                return

            msgs.append({
                "role": "assistant",
                "content": text or None,
                "tool_calls": [
                    {"id": slot["id"], "type": "function",
                     "function": {"name": slot["name"], "arguments": slot["arguments"]}}
                    for _, slot in sorted(calls.items())
                ],
            })

            for _, slot in sorted(calls.items()):
                call_id = slot["id"]
                name = slot["name"]
                calculator_display.candidate(name, terminal_reason == "tool_calls")
                raw_args = slot["arguments"]
                # 记录候选调用这一阶段，但参数只进入当前模型/授权界面的既有协议。
                # 真正开始执行则在护栏和审批都放行后单独记录。
                flow_log("stream", "tool_candidate", tool=name, round_no=rounds)

                # 先解析一份参数用于帧的展示：合法 JSON → 结构化 arguments（客户端按行
                # 渲染最好看）；不合法 → 原样 raw 串走 arguments_text，那一帧仍有用，
                # 因为"参数不是 JSON"本身就是接下来失败的原因。
                try:
                    parsed_args = json.loads(raw_args or "{}")
                    parsed_ok = True
                except json.JSONDecodeError:
                    parsed_args = raw_args
                    parsed_ok = False
                    flow_log("stream", "invalid_arguments", tool=name, round_no=rounds)
                label = _tool_label(name, parsed_args)

                # v0.31 护栏：执行前检查（重复检测 + 成本上限 + 失败退避）
                guard_blocked = guard.check(name, parsed_args if isinstance(parsed_args, dict) else {})
                if guard_blocked:
                    flow_log("stream", "tool_blocked", tool=name, round_no=rounds)
                    msgs.append({"role": "tool", "tool_call_id": call_id,
                                 "content": guard_blocked})
                    if rich:
                        rframe = se.tool_result_frame(call_id, name, False, guard_blocked,
                                                      elapsed_ms=0, truncated=False)
                        _push_frame(rframe)
                        yield rframe
                        _record_step(se.step_tool(call_id, name, label, False, guard_blocked,
                                                  elapsed_ms=0, truncated=False))
                    continue

                # 聊天审批入口同非流式；SSE 只对新的待审批票据发确认帧。
                gate = approval.prepare_chat_approval(
                    name, parsed_args if isinstance(parsed_args, dict) else {}, user_id)
                if gate is not None:
                    flow_log("stream", "approval_blocked", tool=name, round_no=rounds)
                    msgs.append({"role": "tool", "tool_call_id": call_id,
                                 "content": gate.message})
                    if rich:
                        approval_req = gate.request
                        if approval_req is not None:
                            approval_frame = {
                                "type": se.FRAME_APPROVAL_REQUEST,
                                "ticket_id": approval_req["ticket_id"],
                                "tool_name": name,
                                "plan_summary": approval_req["plan_summary"],
                                "expires_at": approval_req["expires_at"],
                            }
                            _push_frame(approval_frame)
                            yield approval_frame
                        rframe = se.tool_result_frame(call_id, name, False, gate.message,
                                                      elapsed_ms=0, truncated=False)
                        _push_frame(rframe)
                        yield rframe
                        _record_step(se.step_tool(call_id, name, label, False, gate.message,
                                                  elapsed_ms=0, truncated=False))
                    continue

                # 工具开始执行**之前**先把 tool_call 帧发出去：用户要看到"它现在要去
                # 算什么"，等算完再发就失去意义了。
                if rich:
                    frame = se.tool_call_frame(call_id, name, parsed_args, label)
                    _push_frame(frame)
                    yield frame

                if parsed_ok:
                    flow_log("stream", "tool_dispatch", tool=name, round_no=rounds)
                if rich:
                    outcome = _run_tool_detailed(name, raw_args, user_id=user_id)
                else:
                    outcome = _run_tool(name, raw_args, user_id=user_id)
                result = outcome.text   # 工单 #76a：两支同形，文本在这里投影
                # 护栏：记录结果（三态：成功 / 失败 / 挂起）——判据读 outcome.suspended
                guard.record_outcome(name, ok=bool(outcome.ok),
                                     suspended=bool(outcome.suspended))
                flow_log("stream", "tool_finished", tool=name, round_no=rounds,
                         outcome="suspended" if outcome.suspended else
                         "succeeded" if outcome.ok else "failed")
                # R2 工具输出预算闸：单轮累计超限时截断并告知
                already_trunc = bool(outcome.truncated)
                result, budget_trunc = guard.clip_output(str(result), already_trunc)
                is_truncated = already_trunc or budget_trunc
                msgs.append({"role": "tool", "tool_call_id": call_id,
                             "content": result})

                if rich:   # 两支都产出了 outcome（#76a），这里只判发不发帧
                    # ⭐ 工单 #82/#98 的结论（不是"待定"了）：第三态在既有帧里**只借
                    # summary 这一格**承载挂起那句原文；ok 仍是 outcome.ok（挂起时
                    # False，冒充成功会让面板画对勾），七键形状一格不动，也不许把
                    # task_id/游标/问题塞进帧里。卡片要的"在等谁、能不能续"读的是
                    # GET /v1/tasks/{id}：帧上根本没有任务身份，拿它推任务状态只能推出
                    # 一份随进程没的假真相（stream_runs 的缓冲同理）。
                    # 这一句是**保证**而非装饰：判据是 outcome.suspended，而挂起前缀
                    # 只是它在文本投影里的影子（response.to_string）。影子将来被别的层
                    # 改写时，帧这一侧仍按判据说同一句话；给模型的 content 不动（result）。
                    summary = ensure_pause_marker(result, outcome.suspended)
                    rframe = se.tool_result_frame(call_id, name, outcome.ok, summary,
                                                  elapsed_ms=outcome.elapsed_ms,
                                                  truncated=is_truncated)
                    _push_frame(rframe)
                    yield rframe
                    _record_step(se.step_tool(call_id, name, label, outcome.ok, summary,
                                              elapsed_ms=outcome.elapsed_ms,
                                              truncated=is_truncated))
                    art = outcome.artifacts
                    if isinstance(art, dict) and art.get("kind") == "web_search":
                        sframe = se.search_frame(call_id, art.get("query", ""),
                                                 art.get("results"), art.get("source"))
                        _push_frame(sframe)
                        yield sframe
                        _record_step(se.step_search(call_id, art.get("query", ""),
                                                    art.get("results"),
                                                    art.get("source")))


    except BaseException:
        ok = False
        raise
    finally:
        # v0.25 R3 起这条路上的"读者断开"不再终结生成（生产线程抽干为止），
        # 落到 failed 的成因改为取消与真故障。半截消耗同样要记账：那一半的 token
        # 是真花出去了，只记跑完的那一次会系统性低估，也永远看不见故障率。
        if usage_out is not None:
            usage_out.update(billed)
        # A strict guard may refuse before any upstream attempt. Never fabricate
        # a paid call; any attempt that did reach create remains counted once.
        if not strict_plain_replay or plain_attempted:
            usage.record_call(user_id=user_id or "unattributed",
                              provider_id=provider["id"],
                              paid_by=provider.get("paid_by") or "operator",
                              tool_rounds=max(0, rounds - 1), ok=ok, **billed)

def _run_tool(name: str, raw_arguments: str, user_id: str = None) -> ToolOutcome:
    """执行一个工具调用，产出 **ToolOutcome**（非富路径：调用方只取 `.text` 给模型）。

    工具炸了不能把整条 SSE 打断：那时用户看到的是半句话加一个断流，而模型永远
    不知道自己哪里没算成。把错误当作工具结果回灌，模型才能解释它。

    ⭐ 工单 #76a：这一支的形状从纯文本换成 ToolOutcome，实现与富路径共用同一个
    _run_tool_detailed —— 坏 JSON 与异常那两道兜底由它给全，文案与改动前逐字相同
    （"工具参数不是合法 JSON，没能执行：…" 与 "工具执行错误: …"），所以这里不抄第二份：
    两处各写一份兜底，迟早有一份偷偷改了措辞，而模型那边无声变卦。

    留这一层而不是在调用点直接写 detailed 那一条，为的是把"非富路径"这个意思留在名字
    里：它和 _run_tool_detailed 的差别只在调用方取哪几格（文本 vs 整包），不在执行本身。
    两个分支于是产出同一个形状，读数点只有一处，"停在断点"不必再由文本前缀猜；那条纯
    文本投影本身仍在执行器的 detailed 入口里（`ToolOutcome.text`），留给只要文本的调用方。
    """
    return _run_tool_detailed(name, raw_arguments, user_id=user_id)


def _run_tool_detailed(name: str, raw_arguments: str, user_id: str = None) -> ToolOutcome:
    """执行一个工具调用并取回**结构化元数据**（富路径：要发帧、要留痕时用）。

    与非富路径同一处单一实现（executor.execute_tool_detailed），一次执行同时给出
    给模型的文本与 ok/truncated/elapsed_ms/artifacts。任何异常、坏 JSON 都折成
    ok=False 的 ToolOutcome——绝不因为一次工具没跑成就把整条流打断。
    """
    try:
        args = json.loads(raw_arguments or "{}")
    except json.JSONDecodeError as e:
        return ToolOutcome(text=f"工具参数不是合法 JSON，没能执行：{e}",
                           ok=False, artifacts=None, truncated=False, elapsed_ms=0)
    try:
        return execute_tool_detailed(name, args, user_id=user_id)
    except Exception as e:  # 工具内部任何异常都只影响这一次调用
        return ToolOutcome(text=f"工具执行错误: {e}", ok=False,
                           artifacts=None, truncated=False, elapsed_ms=0)
