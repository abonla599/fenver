"""
ReAct (Reasoning + Acting) 智能体模块
实现思考-行动-观察循环，支持工具调用和多轮推理

v0.31：工具调用已全面走原生 tool_calls（与 pipeline.py / streaming.py 同一口径）。
旧版从正文解析 JSON 的文本协议路径已删除（_extract_tool_calls），防复活契约锁在
tests/test_v031_r4_text_protocol_removed.py。
"""
import time
import json
from typing import List, Dict, Any, Optional

from app.core.model_usage import empty_usage, add_usage
from app.core.provider_continuity import resolve_call_provider, require_current_route
from app.core.providers import store, build_client, scrub_secrets, thinking_kwargs_for
from app.core import usage
from app.core.guardrails import RoundGuard
from app.core.flow_diagnostics import flow_log
from app.tools.executor import execute_tool_detailed
from app.tools.registry import get_available_tools_schema


class ReActAgent:
    """
    ReAct智能体
    核心流程：
    1. Thought（思考）：分析当前状态，决定下一步行动
    2. Action（行动）：调用工具或给出最终答案
    3. Observation（观察）：获取工具执行结果
    4. 重复以上步骤直到得出最终答案或达到最大轮次
    """

    def __init__(
        self,
        model: str = None,
        max_turns: int = 10,
        # 默认关；调试也只记录固定阶段、次数、状态及安全操作标签，不输出任务原文。
        verbose: bool = False
    ):
        """
        初始化ReAct智能体
        Args:
            model: provider id（或旧式模型名）；留空 = 用setDefault的那份配置。
            max_turns: 最大思考-行动轮次
            verbose: 是否打印最小化运行阶段日志
        """
        self.model = model
        self.max_turns = max_turns
        self.verbose = verbose
        self.tools_schema = get_available_tools_schema()

    def run(
        self,
        task: str,
        context: Optional[List[Dict[str, str]]] = None,
        max_duration: int = 120,
        user_id: str = None,
        provider_id: str = None,
        thinking_index: int = None
    ) -> str:
        """
        执行任务的主方法
        Args:
            task: 任务描述
            context: 可选的上下文消息列表
            max_duration: 最大执行时间（秒），默认120秒
            user_id: 这次运行属于谁。needs_user 类工具（读日程/读记忆）由执行器
                用这个值覆盖模型给的参数；不传的话这些工具只能落在 default_user 上。
                它同时是账本上那一人（v0.25 R1：/v1/agent/run 对登录用户开放）
            provider_id: 发起人解析出的模型服务；None 时按他的默认与池子走
            thinking_index: 思考**档位序号**（Task 12B B3 站点 4；加在参数表末尾并带默认值，
                既有那三个位置参数调用者一个都不许改写法）。换算与"这条记录核实过没有"的
                判据都在请求侧那一处，这里只把序号交给唯一的写者 `thinking_kwargs_for`；
                None 与今天（登记表里只有 `none`）都得到空字典。`/v1/agent/run` 今天还没有
                档位这一格（客户端接线是 Task 13），所以线上这条路恒为 None。
        Returns:
            最终答案字符串
        """
        provider = resolve_call_provider(store, provider_id, legacy_model=self.model,
                                         user_id=user_id)
        client = build_client(provider)

        # --- 超时控制 ---
        start_time = time.time()

        # v0.31 护栏：单轮工具护栏。原先这条路径完全没有护栏，于是 max_turns（默认 10）
        # 高于 MAX_TOOL_ROUNDS（5）时，一次请求能连拉 10 轮容器、烧 10 次真钱，
        # 而且没有任何重复检测与失败退避。护栏实例必须是**每次 run 一个**：
        # 跨请求复用会把不同用户/不同问题的计数混在一起。
        guard = RoundGuard()

        # --- 初始化消息列表 ---
        messages = []

        # 系统提示词
        system_prompt = self._build_system_prompt()
        messages.append({"role": "system", "content": system_prompt})

        # 添加上下文（如果有）
        if context:
            messages.extend(context)

        # 添加用户任务
        messages.append({"role": "user", "content": task})

        if self.verbose:
            flow_log("react", "started", limit=self.max_turns, duration=max_duration)

        # --- 记账状态（与 pipeline/streaming 同口径） ---
        billed = empty_usage()
        tool_rounds = 0
        ok = True

        try:
            # --- ReAct 主循环 ---
            for turn in range(self.max_turns):
                # ========== 超时检查 ==========
                elapsed_time = time.time() - start_time
                if elapsed_time > max_duration:
                    timeout_msg = f"任务执行超时（已执行{elapsed_time:.1f}秒，超过{max_duration}秒限制）。以下是目前已获得的部分结果。"
                    if self.verbose:
                        flow_log("react", "time_limit", round_no=turn + 1, duration=max_duration)

                    try:
                        summary = self._force_summarize(client, provider, messages, task, billed=billed)
                        return f"{timeout_msg}\n\n{summary}"
                    except:
                        ok = False
                        return timeout_msg

                if self.verbose:
                    flow_log("react", "round", round_no=turn + 1, limit=self.max_turns)

                # --- 1. 调用LLM获取响应（原生 tool_calls） ---
                try:
                    kwargs: Dict[str, Any] = {
                        "model": provider["model"],
                        "messages": messages,
                        "temperature": 0.7,
                    }
                    if self.tools_schema:
                        kwargs["tools"] = self.tools_schema
                        kwargs["tool_choice"] = "auto"
                    # 思考参数只有一个写者（Task 12B B3 站点 4）。只有工具循环里这一次
                    # 叫模型吃档位；超时兜底那次 `_force_summarize` 是另一件事，不许拿
                    # 用户的档位去改它的输出（判据见 test_v0391_thinking_mapping.py §13）。
                    kwargs.update(thinking_kwargs_for(provider, thinking_index))
                    require_current_route(store)
                    response = client.chat.completions.create(**kwargs)
                    # 记账：与 pipeline/streaming 同口径，取上游回传的 usage
                    u = getattr(response, "usage", None)
                    if u is not None:
                        add_usage(billed, u)
                        # 与两条聊天路径一致：回执也须进入本轮工具预算，达到上限
                        # 后 guard.check 拦住下一次工具，不抹去已发生的计费或结果。
                        guard.record_tokens(getattr(u, "total_tokens", 0) or 0)
                    msg = response.choices[0].message
                except Exception as e:
                    ok = False
                    # 这句话会原样进 /v1/agent/run 的响应体：上游把 Authorization
                    # 打印回来不是假设，出口先过 scrub_secrets（约束：错误文案不裸走）。
                    error_msg = f"调用LLM出错: {scrub_secrets(str(e))}"
                    if self.verbose:
                        flow_log("react", "model_error", round_no=turn + 1, error=e)
                    return error_msg

                # --- 2. 检查原生 tool_calls ---
                if msg.tool_calls:
                    tool_rounds += 1
                    # 把助手消息（含 tool_calls）追加进历史
                    msgs_dump = msg.model_dump() if hasattr(msg, "model_dump") else {
                        "role": "assistant", "content": msg.content,
                        "tool_calls": [{"id": tc.id, "type": "function",
                                        "function": {"name": tc.function.name,
                                                     "arguments": tc.function.arguments}}
                                       for tc in msg.tool_calls],
                    }
                    messages.append(msgs_dump)

                    for call_idx, tc in enumerate(msg.tool_calls):
                        tool_name = tc.function.name
                        try:
                            tool_args = json.loads(tc.function.arguments)
                        except (ValueError, TypeError) as e:
                            if self.verbose:
                                flow_log("react", "invalid_arguments", tool=tool_name, round_no=turn + 1)
                            messages.append({
                                "role": "tool",
                                "tool_call_id": tc.id,
                                "content": f"工具参数解析失败（不是合法 JSON）: {e}",
                            })
                            continue

                        if self.verbose:
                            flow_log("react", "tool_candidate", tool=tool_name, round_no=turn + 1)

                        # v0.31 护栏：执行前检查（成本上限 + 重复检测 + 失败退避）。
                        # 与两条聊天路径同一口径，接在同一个 RoundGuard 上。
                        guard_blocked = guard.check(
                            tool_name, tool_args if isinstance(tool_args, dict) else {})
                        if guard_blocked:
                            if self.verbose:
                                flow_log("react", "tool_blocked", tool=tool_name, round_no=turn + 1)
                            messages.append({
                                "role": "tool",
                                "tool_call_id": tc.id,
                                "content": guard_blocked,
                            })
                            continue

                        try:
                            # 注意这里**不传 granted_ticket**：审批闸门在执行器里，
                            # 没带票据的 execute_code 会被执行器直接拒掉。ReAct 这条路
                            # 是同步跑完就返回的，装不下"等用户点确认"这个交互，
                            # 所以这里如实告诉模型改用聊天路径，而不是替用户批准。
                            if self.verbose:
                                flow_log("react", "tool_dispatch", tool=tool_name, round_no=turn + 1)
                            outcome = execute_tool_detailed(tool_name, tool_args, user_id=user_id)
                            tool_result = outcome.text   # #76a：给模型的文本仍取 .text 那一格
                            # #76b：成败与挂起都读结构化那两格（outcome.ok / outcome.suspended，
                            # 即 `ToolOutcome` 的同名字段），不再猜文本 ✓；今天等价靠 executor
                            # 两处承重：`_settle_suspension` 的出口判定、`clip_for_model` 的保头截断。
                            guard.record_outcome(tool_name, ok=bool(outcome.ok), suspended=bool(outcome.suspended))
                            if self.verbose:
                                flow_log("react", "tool_finished", tool=tool_name, round_no=turn + 1,
                                         outcome="suspended" if outcome.suspended else
                                         "succeeded" if outcome.ok else "failed")
                        except Exception as e:
                            tool_result = f"工具执行错误: {str(e)}"
                            guard.record_outcome(tool_name, False)
                            if self.verbose:
                                flow_log("react", "tool_error", tool=tool_name, round_no=turn + 1, error=e)

                        # 单轮累计输出预算闸（与 executor 的 per-call 4000 互补）。
                        tool_result, _ = guard.clip_output(str(tool_result))
                        messages.append({
                            "role": "tool",
                            "tool_call_id": tc.id,
                            "content": str(tool_result)
                        })
                else:
                    # --- 没有工具调用，视为最终答案 ---
                    if self.verbose:
                        flow_log("react", "final_answer", round_no=turn + 1)
                    return msg.content or "（模型未返回内容）"

            # --- 达到最大轮次，强制总结 ---
            if self.verbose:
                flow_log("react", "round_limit", limit=self.max_turns)

            try:
                return self._force_summarize(client, provider, messages, task, billed=billed)
            except:
                ok = False
                return "抱歉，任务执行达到最大轮次限制，未能得出完整结论。"
        except BaseException:
            ok = False
            raise
        finally:
            # 与 pipeline/streaming 同口径：记账用上游回传的数，抛出去的异常也要落一行
            usage.record_call(user_id=(user_id or "").strip() or "unattributed",
                              provider_id=provider["id"],
                              paid_by=provider.get("paid_by") or "operator",
                              tool_rounds=tool_rounds, ok=ok, **billed)

    def _build_system_prompt(self) -> str:
        """构建系统提示词"""
        tool_descriptions = []
        for tool in self.tools_schema:
            tool_descriptions.append(f"- {tool['function']['name']}: {tool['function']['description']}")

        tools_text = "\n".join(tool_descriptions) if tool_descriptions else "无可用工具"

        return f"""你是一个智能助手，能够使用工具来完成复杂任务。

可用工具：
{tools_text}

工作流程：
1. 分析用户的任务，思考需要使用哪些工具
2. 调用相应的工具获取信息或执行操作
3. 根据工具返回的结果，决定下一步行动
4. 当你认为已经收集到足够的信息时，直接给出最终答案

注意事项：
- 每次只调用必要的工具，不要过度调用
- 如果工具返回错误，尝试其他方法或向用户说明
- 最终答案应该清晰、完整，直接回答用户的问题
- 如果任务无法完成，诚实告知用户原因
"""

    def _force_summarize(self, client, provider, messages: List[Dict], task: str,
                         *, billed: Optional[Dict[str, Any]] = None) -> str:
        """强制总结当前对话"""
        summary_prompt = f"请基于以上对话历史，对任务「{task}」给出你目前能得出的最佳答案。即使信息不完整，也请尽量提供有价值的内容。"

        summarize_messages = messages.copy()
        summarize_messages.append({"role": "user", "content": summary_prompt})

        require_current_route(store)
        response = client.chat.completions.create(
            model=provider["model"],
            messages=summarize_messages,
            temperature=0.5,
        )
        if billed is not None:
            add_usage(billed, getattr(response, "usage", None))
        return response.choices[0].message.content or ""
