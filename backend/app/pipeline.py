import json
import uuid
from typing import List, Dict, Any

# 导入路径统一用 app. 前缀：裸模块名（memory.*、tools.*）只在以脚本方式
# 启动 backend/app/main.py 时恰好可用，打包后会 ImportError，并被上层的
# try/except 静默吞掉，导致记忆与工具能力在 EXE 里悄悄失效。
from app.core.model_usage import empty_usage, add_usage
from app.core.provider_continuity import resolve_call_provider, require_current_route
from app.core.providers import store, build_client, thinking_kwargs_for
from app.core import usage   # 账本：与流式那一条同一个口径，别各记一套
from app.core import schedule   # "今天"的口径：见 _today_line
from app.core.buildinfo import build_version   # 本部署是哪个版本：见 _env_line
# 复用 memory_router 已选定的后端单例：本模块此前自行 new 了第二个 MemoryManager，
# 导致同进程两个 ChromaDB 客户端开同一个库，且测试时会绕过假存储写进真实记忆库。
from app.memory import memory_router as memory_backend
from app.memory import signals
from app.preference_analyzer import read_preference
from app.tools.registry import get_available_tools_schema
from app.tools.executor import execute_tool_detailed
from app.core import calculator_display
from app.core import stream_events as se
from app.core.guardrails import RoundGuard
from app.core.flow_diagnostics import flow_log
from app.core import approval
from app.tools.builtin_tools import *


def _tool_label(name: str, args) -> str:
    """工具过程步的一句短中文标题（收起态文案）。

    与 core/streaming.py 里那份是同一个口径：搜什么/算什么各给一句人话，其余退回
    "调用 <name>"。这里刻意不复用 streaming 的私有函数（跨模块引私有 helper 会在
    那模块被 reload 时留一份旧引用），逻辑小而纯、两处不会各自漂移。真正的封顶
    （TOOL_LABEL_MAX）在 stream_events 的构造里做。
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


def _today_line() -> str:
    """给模型的那句「今天是 2026-09-22 周二。」

    为什么要有：模型此前从来收不到服务端日期，于是它既不知道"今天"是哪天，也无从
    把"明年""下周三"换算成具体日子、更不知道该不该为此去搜——2026-09-22 那次
    「2027 年研究生简章搜不到、今天几号却答得出来」就是这个洞。`schedule.py`
    的 `render_for_model` 里那句"它从提示词里拿不到今天几号"说的正是本函数之前的事。

    口径：走 `schedule.today()`，不在这里另起一份 `datetime.now()`——那是这个仓库
    里"今天"的既有权威（提醒功能与它同一份，都以服务端本地日期为准），两份定义迟早
    会在跨零点时给出两个不同的"今天"。星期名同样复用 schedule 那一张表：两处各写一份
    周一到周日，改一处就会给模型两个不同的说法。
    """
    day = schedule.today()
    return f"今天是 {day} {schedule.weekday_of(day)}。"


def _env_line() -> str:
    """告诉模型它运行在什么环境里、这套部署是哪个版本。

    为什么要有：与 _today_line 同一类洞——模型此前收不到任何关于"自己是谁、住在
    哪"的事实，被问到「这个软件版本号多少」「你知道自己在哪个应用里吗」只能凭
    训练语料猜或答不知道。版本号唯一来源是构建戳 version.txt（app.core.buildinfo），
    这里绝不自造第二个事实来源；取不到就如实说"未登记"，宁缺毋假。
    """
    ver = build_version()
    shown = ver if ver else "未登记（构建时未带版本戳）"
    return (f"你运行在「Fenver」应用内，对话由它的后端服务转发；当前服务端版本：{shown}。"
            "被问到这个应用本身、它运行在哪个软件里或它的版本号时，以此为准。")


class ChatPipeline:
    def __init__(self, user_id: str):
        # user_id 必填、不给默认值：默认成 "default_user" 就是本机管理员，漏传的
        # 调用点会静默把对话记到管理员名下、并以他的身份检索与写记忆——和本计划
        # 对 owner 禁默认值完全同一形状的洞。宁可直接 TypeError。
        self.user_id = user_id
        # 测试/CI 下为 None（走内存假存储），此时跳过记忆注入与自动保存
        self.memory = memory_backend.memory_manager
        # 每个请求新建一个 pipeline，所以这一行天然是"按当下的可用性重算"：
        # 探测值是模块级缓存，代价只是一次布尔读，不会每次都去连 socket。
        self.tools_schema = get_available_tools_schema()

    @staticmethod
    def text_of(content) -> str:
        """取消息里的纯文本。带图片附件时 content 是多模态数组。"""
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            return " ".join(
                part.get("text", "") for part in content
                if isinstance(part, dict) and part.get("type") == "text"
            )
        return "" if content is None else str(content)

    def process(self, model: str, messages: List[Dict], provider_id: str = None,
                thinking_index: int = None, user_input_override: str = None) -> Dict[str, Any]:
        """
        主处理流程：
        1. 从 messages 提取用户最新输入
        2. 检索记忆注入上下文
        3. 调用 LLM，可能产生工具调用（简单循环处理工具调用）
        4. 自动保存新记忆
        5. 返回回复和消息ID
        """
        # 1. 提取最新用户输入
        user_input = ""
        for msg in reversed(messages):
            if msg.get("role") == "user":
                user_input = self.text_of(msg.get("content"))
                break
        if user_input_override is not None:
            user_input = user_input_override
        if not user_input:
            return {"reply": "请提供输入内容", "message_id": None}

        # 2. 注入记忆与用户偏好上下文
        enriched_messages, used_memory_ids = self.inject_context(messages, user_input)

        # 3. 调用模型（带工具循环）：顺手收一份过程留痕（哪些工具跑了、搜到哪些网页），
        #    非流式这条路没有逐块思考可展，但工具与搜索这两类步一样值得让人回看。
        trace: List[Dict[str, Any]] = []
        final_reply = self._call_model_with_tool_loop(model, enriched_messages,
                                                      provider_id=provider_id,
                                                      trace_out=trace,
                                                      thinking_index=thinking_index)

        # 4. 按信号自动保存记忆（多数轮次什么都不存，那是设计意图）
        self.save_interaction(user_input)

        msg_id = str(uuid.uuid4())
        return {"reply": final_reply, "message_id": msg_id,
                "used_memory_ids": used_memory_ids, "trace": trace}

    def inject_context(self, messages: List[Dict], query: str):
        """注入今天日期、记忆与该用户自己的偏好摘要（非流式与流式共用）。

        返回 (消息列表, 本次用到的记忆 id 列表)——后者用于反馈闭环，
        否则无法知道该给哪些记忆加权。
        """
        # Context is request-local: do not attach retrieved personalization to
        # the caller's raw history (including an explicitly supplied persona).
        # Copy the list and message mappings, not large immutable media payloads.
        messages = [dict(message) for message in messages]
        used_ids = []
        self._stored_context_opted_out = signals.skip_stored_context(query)

        # 时间锚点排在最前，且走 _append_system：前端带着 persona 来时那条就是
        # messages[0]，这里既不许插出第二条 system，也不许把人家那段盖掉或挪到它前面。
        # 少这一句的代价线上付过一次：没有"今天"当锚点，"2027 年简章"这种问题模型
        # 既换算不出年份，也无从判断该不该去搜。
        self._append_system(messages, _today_line())
        # 环境锚点紧跟日期：它和记忆/偏好一样是"附加说明"，不许挤掉日期那句的
        # 首位（test_today_context 锁的就是首段必须是"今天是 …"）。
        self._append_system(messages, _env_line())
        memory_note = signals.memory_control_context(query)
        if memory_note:
            self._append_system(messages, memory_note)

        # 此轮用户明确拒绝持久个性化检索：在任何存储/嵌入调用之前截断，
        # 保留会话历史、显式 persona 与环境锚点；不代表删除已有记录。
        if self._stored_context_opted_out:
            self._append_system(
                messages, "本轮未自动检索或注入长期记忆和历史偏好；也不会自动新增记忆。"
                "未删除已有记忆，也不改变当前会话历史或显式角色设定。")
            return messages, used_ids

        try:
            if self.memory is not None:
                memories = self.memory.search_memory(self.user_id, query, top_k=3)
                if memories:
                    lines = []
                    for doc, _, meta in memories:
                        mid = (meta or {}).get("memory_id")
                        if mid:
                            used_ids.append(mid)
                        lines.append(f"- {doc}")
                    self._append_system(
                        messages, "以下是用户相关的历史信息（可能有用）：\n" + "\n".join(lines))
        except Exception as e:
            print(f"记忆检索失败（不影响主流程，{type(e).__name__}）")

        try:
            # 读的是**这个调用者自己**那份偏好摘要。偏好原先是一份全站共享的
            # preference.txt，任何一个人点 👎 都会改写所有人下一轮的语气；
            # 现在按人分账（见 preference_analyzer.preference_path）。
            preference = read_preference(self.user_id)
            if preference:
                self._append_system(
                    messages, "根据用户历史反馈得到的偏好，请遵循：\n" + preference)
        except Exception as e:
            print(f"偏好读取失败（不影响主流程，{type(e).__name__}）")

        return messages, used_ids

    @staticmethod
    def _append_system(messages: List[Dict], text: str) -> None:
        """追加到已有 system 消息（前端可能已带角色设定），没有则新建。"""
        if messages and messages[0].get("role") == "system":
            messages[0]["content"] += "\n\n" + text
        else:
            messages.insert(0, {"role": "system", "content": text})

    def _call_model_with_tool_loop(self, model: str, messages: List[Dict], max_turns=5,
                                   provider_id: str = None,
                                   trace_out: List[Dict[str, Any]] = None,
                                   thinking_index: int = None) -> str:
        """支持工具调用的对话循环，类似 ReAct 的简化版。

        配置缺失或调用失败一律抛异常：把故障当回复文本返回，会让错误写进会话
        历史，并被上层当作模型输出继续加工。

        trace_out 只决定**发不发帧**，不决定执行形状：工单 #76a 起两支都走
        execute_tool_detailed（一次执行同时拿回文本与 ok/truncated/elapsed/artifacts/
        suspended），下游只取 .text。老写法里"没给 trace 就退回纯文本投影"那一支读不出
        "停在断点问用户"这一格，会把挂起记成一次失败退避；两支都把服务端算出的 user_id
        递到工具底层、各自只跑一次，绝不双跑。默认 None 保证既有直连调用方行为逐字不变。
        """
        provider = resolve_call_provider(store, provider_id, legacy_model=model,
                                         user_id=self.user_id)
        client = build_client(provider)
        rich = trace_out is not None
        billed = empty_usage()
        rounds = 0
        ok = True
        guard = RoundGuard()
        try:

            # 复制消息列表，避免修改原始数据
            msgs = list(messages)

            for turn in range(max_turns):
                kwargs = {"model": provider["model"], "messages": msgs}
                if self.tools_schema:
                    # 空数组不传：有些兼容网关对 tools=[] 直接 400。流式那条
                    # (core/streaming.py) 一直是对的，两侧此前不一致——
                    # 症状是"界面配得上、非流式接口 400"，只在工具全被禁用时出现。
                    kwargs["tools"] = self.tools_schema
                    kwargs["tool_choice"] = "auto"
                # 思考参数只有一个写者（Task 12B B3 站点 2）：序号由 `_prepare_chat` 唯一
                # 换算，这里不重算；登记表只有 `none` 的那天这一格恒为空字典。
                kwargs.update(thinking_kwargs_for(provider, thinking_index))
                require_current_route(store)
                response = client.chat.completions.create(**kwargs)
                rounds += 1
                u = getattr(response, "usage", None)
                if u is not None:
                    add_usage(billed, u)
                    guard.record_tokens(getattr(u, "total_tokens", 0) or 0)
                msg = response.choices[0].message

                if msg.tool_calls:
                    # 执行工具，并将结果追加回消息
                    msgs.append(msg.model_dump())
                    for tool_call in msg.tool_calls:
                        name = tool_call.function.name
                        calculator_display.candidate(name, len(response.choices) == 1 and
                            getattr(response.choices[0], "finish_reason", None) == "tool_calls")
                        # 模型吐出残缺 JSON 参数很常见，这不该炸掉整轮对话：解析
                        # 错误按"工具结果"回填，让模型自己重试或换路——原来这行在
                        # 内层 try 之外，一次坏参数 = /v1/chat 502，本轮全丢。
                        try:
                            args = json.loads(tool_call.function.arguments)
                        except (ValueError, TypeError) as e:
                            flow_log("pipeline", "invalid_arguments", tool=name, round_no=turn + 1)
                            msgs.append({
                                "role": "tool",
                                "tool_call_id": tool_call.id,
                                "content": f"工具参数解析失败（不是合法 JSON）: {e}",
                            })
                            continue
                        # v0.31 护栏：执行前检查（重复检测 + 成本上限 + 失败退避）
                        blocked = guard.check(name, args)
                        if blocked:
                            flow_log("pipeline", "tool_blocked", tool=name, round_no=turn + 1)
                            msgs.append({
                                "role": "tool",
                                "tool_call_id": tool_call.id,
                                "content": blocked,
                            })
                            if rich:
                                trace_out.append(se.step_tool(
                                    tool_call.id, name, _tool_label(name, args),
                                    False, blocked, elapsed_ms=0, truncated=False))
                            continue
                        # 聊天审批口径与流式相同，非流式只回填消息与 trace。
                        gate = approval.prepare_chat_approval(name, args, self.user_id)
                        if gate is not None:
                            flow_log("pipeline", "approval_blocked", tool=name, round_no=turn + 1)
                            msgs.append({
                                "role": "tool",
                                "tool_call_id": tool_call.id,
                                "content": gate.message,
                            })
                            if rich:
                                trace_out.append(se.step_tool(
                                    tool_call.id, name, _tool_label(name, args),
                                    False, gate.message, elapsed_ms=0, truncated=False))
                            continue
                        flow_log("pipeline", "tool_dispatch", tool=name, round_no=turn + 1)
                        label = _tool_label(name, args)
                        # 工单 #76a：两支都产出 ToolOutcome —— 记账判据只许读结构化那一格
                        # （outcome.suspended，执行器在 `ToolOutcome` 上统一赋值的那一格）。
                        # 非富那支不再退回
                        # 纯文本投影，否则"停在断点问用户"在这一条路上又被读成一次失败。
                        outcome = execute_tool_detailed(name, args, user_id=self.user_id)
                        result = outcome.text
                        # 护栏：记录结果（三态：成功 / 失败 / 挂起，挂起不进退避算术）
                        guard.record_outcome(name, ok=bool(outcome.ok),
                                             suspended=bool(outcome.suspended))
                        flow_log("pipeline", "tool_finished", tool=name, round_no=turn + 1,
                                 outcome="suspended" if outcome.suspended else
                                 "succeeded" if outcome.ok else "failed")
                        # R2 工具输出预算闸：单轮累计超限时截断并告知
                        already_trunc = bool(outcome.truncated)
                        result, budget_trunc = guard.clip_output(str(result), already_trunc)
                        is_truncated = already_trunc or budget_trunc
                        # 将工具结果作为 tool 消息添加
                        msgs.append({
                            "role": "tool",
                            "tool_call_id": tool_call.id,
                            "content": result
                        })
                        if rich:
                            # 工单 #80 / #82：与流式那一支同构 —— 挂起时这里往 trace 步里报的
                            # 也是 `ok:false`；第三态只借 summary 里的挂起前缀表达（取自
                            # response.to_string；改取值，不造帧、不加键），卡片状态读 GET /v1/tasks/{id}，不读这一格。
                            trace_out.append(se.step_tool(tool_call.id, name, label,
                                                          outcome.ok, result,
                                                          elapsed_ms=outcome.elapsed_ms,
                                                          truncated=is_truncated))
                            art = outcome.artifacts
                            if isinstance(art, dict) and art.get("kind") == "web_search":
                                trace_out.append(se.step_search(tool_call.id,
                                                                art.get("query", ""),
                                                                art.get("results"),
                                                                art.get("source")))
                else:
                    # 无工具调用，返回文本
                    if len(response.choices) == 1 and getattr(response.choices[0], "finish_reason", None) == "stop":
                        calculator_display.finish(msg.content)
                    return msg.content or "（模型未返回内容）"
            return "已达到最大循环次数，任务可能未完成。"
        except BaseException:
            ok = False
            raise
        finally:
            # 与流式那一条同一个口径：记账用上游回传的数，上游没回就记 0 并留
            # unknown_usage；这一路抛出去异常也要落一行 failed，否则"只对一半人"的
            # 账比没账更坏——它会让人以为失败是免费的。
            usage.record_call(user_id=self.user_id or "unattributed",
                              provider_id=provider["id"],
                              paid_by=provider.get("paid_by") or "operator",
                              tool_rounds=max(0, rounds - 1), ok=ok, **billed)

    def save_interaction(self, user_input: str):
        """按信号存记忆：只有这句话值得长期记住，才进库。

        判据在 `app/memory/signals.py` 那一个地方。AI 的回答不再进摘要——那是模型
        说过的话，不是关于这个人的事实；会话历史里本来就有全文，把它截 100 字塞进
        向量库只制造检索噪声。
        """
        # 自动保存的去重本身也会检索已有记忆，故明确拒绝读取时不自动新增。
        if (self.memory is None or getattr(self, "_stored_context_opted_out", False)
                or signals.skip_stored_context(user_input)):
            return
        signal = signals.classify(user_input)
        if signal is None:
            return
        try:
            hits = self.memory.search_memory(self.user_id, signal.quote, top_k=3)
            if signals.is_repeat(signal.quote, [doc for doc, _, _ in hits]):
                return
            self.memory.add_memory(self.user_id, signal.quote,
                                   metadata={"kind": signal.kind, "scope": signal.scope})
        except Exception as e:
            print(f"记忆保存失败（{type(e).__name__}）")