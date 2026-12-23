"""持久化工具断点的形状与信任判据。

与任务状态机、占位锁、付费回调、工具调度隔开。这里只读游标或构造新 dict；
调用者仍负责锁内复核、工具实际执行后消费断点及原子写盘。执行器的可续
判据作为依赖传入，避免复制 registry / JSON 往返检查。
"""
from __future__ import annotations

from typing import Any, Callable, Dict, Optional, Tuple, TYPE_CHECKING

if TYPE_CHECKING:
    from .task_store import Task


# ⭐ v0.35 A3：工具挂起时写进 A1 那份 `Task.resume_cursor` 的游标**种类标记**。
# 为什么要有这个键：`resume_cursor` 是一张自由 dict（A1 刻意如此，见 task_store.py 里
# `wait_for_user` 的注释——"要往里加键不该每加一个就回来改 to_dict"），所以读侧必须
# 能认出"这一张是工具断点"还是别的什么，认不出就什么都不接（fail-closed）。
TOOL_SUSPENSION_KIND = "tool_suspension"


def suspension_cursor(suspension: Dict[str, Any], subtask_index: int) -> Dict[str, Any]:
    """把执行器那包断点折成一份游标 dict。键在这里定死，`task_store` 一个字不动。

    `question` 不在这里写：`Task.wait_for_user()` 会用问题兜住那一格，而 GET
    `/v1/tasks/{id}` 的读侧（A1 已交付）认的就是 `resume_cursor["question"]`。
    `arguments` 存的是**服务端这次调用真正用的那一份**，续跑时照原样交回同一个工具——
    与审批那条同一条纪律：不重新采纳任何客户端事后回传的东西，免得"批准的是 A、
    执行的是 B"。
    """
    return {
        "kind": TOOL_SUSPENSION_KIND,
        "tool_name": suspension.get("tool_name"),
        "arguments": suspension.get("arguments") or {},
        "resume_state": suspension.get("resume_state"),
        "subtask_index": subtask_index,
    }


def tool_suspension(task: Task) -> Optional[Dict[str, Any]]:
    """这条任务的游标是不是一次**工具断点**。认不出的一律回 None（= 不当断点接）。

    逐条判据都朝"宁可什么都不接"那一侧：形状不对就回到 A1 既有那条"按子任务续跑"，
    绝不拿半个游标去调工具——一次没有断点的续跑等于从头再跑，那是这一版要省掉的
    那一笔钱，而且没人会知道它又跑了一遍。
    """
    cursor = getattr(task, "resume_cursor", None)
    if not isinstance(cursor, dict) or cursor.get("kind") != TOOL_SUSPENSION_KIND:
        return None
    tool_name = str(cursor.get("tool_name") or "").strip()
    arguments = cursor.get("arguments")
    state = cursor.get("resume_state")
    if not tool_name or not isinstance(arguments, dict) or not isinstance(state, dict):
        return None
    return {"tool_name": tool_name, "arguments": arguments, "resume_state": state,
            "question": str(cursor.get("question") or "")}


# ⭐⭐ 工单 #33：一条 `failed` 记录还带不带**可信**的工具断点。
#
# 缺陷原文：编排器先认领（`_claim_execution`）、这一趟可能抛，而 `_record_failure` 写
# `FAILED` 时 `set_status` **刻意留着**那份游标（它是"上次停在哪儿"的证据，撕了它只会让
# 下一个接手的人更瞎）。留下来的状态就是 `failed` + `kind=="tool_suspension"`，而改动前
# 的 FAILED 分支（`task.error = error_msg` + `set_status(FAILED)` 两行裸写）
# **一眼都不看游标**就进通用续跑——
# `can_resume=False` 只是个标签、不是一道闸，于是已经付过钱的第 1~3 步（查店、加购、
# 发验证码）再烧一遍，验证码再发一遍。审查员量到的就是那两行：`SPENT before=1 after=2`。
#
# 这里的判据与 `waiting_user` 那一族**同向**（宁可什么都不接）：判不出 = 不接 = 一句
# 机器可读的实话 + 要求一次刻意的重新开始。为什么"拒"是对的方向而"重跑"是错的：重跑
# 花的是用户的真钱，而且没人会知道它又跑了一遍；拒只是这一趟办不成，盘上一格未动。
#
# 编排器传入 `app/tools/executor.py` 的 **同一份** `_can_resume` 判据（声明过
# suspends + 断点带得过重启），不在这里抄第二份。registry 那一眼只为把"哪一半没过"
# 说清楚（拒的理由要答得出为什么），判决本身仍然出自 `_can_resume`。


def trusted_failed_breakpoint(
    task: Task, *,
    read_suspension: Callable[[Task], Optional[Dict[str, Any]]],
    can_resume: Callable[[str, Any], bool],
    get_tool: Callable[[str], Optional[Dict[str, Any]]],
) -> Tuple[Optional[Dict[str, Any]], str]:
    """这份游标能不能当"接着上一步的花钱买的断点"来续。返回 (断点 | None, 代码)。

    代码取值（`resumable` 之外一律**什么都不许跑**）：
    - `no_breakpoint`         失败发生在任何断点存在之前（连游标都没有）；
    - `wrong_kind`            有游标，但不是工具断点（A1 那张 dict 是自由的，别的用途
                              的键不能顶着一枚"看起来还能接"的断点骗走一次付费续跑）；
    - `consumed_breakpoint`   这一枚断点**已经接回去过**了（见 `_consume_breakpoint`）：
                              工具真的收到过答案，再递一次就是把同一个外部副作用落两遍；
    - `stale_subtask_index`   游标记的那一步与 `current_subtask` 不是同一步：断点说的
                              位置已经不代表这条任务的现在，按它续跑就是猜；
    - `unreadable_state`      形状读不出工具名/参数/断点，或断点带不过一次重启；
    - `tool_not_suspendable`  这条工具现在没在注册表里声明 `suspends` ——答案递不进去，
                              许诺"能接"就是撒谎（与 `_can_resume` 那一份同源）。
    """
    cursor = getattr(task, "resume_cursor", None)
    if not isinstance(cursor, dict) or not cursor:
        return None, "no_breakpoint"
    if cursor.get("kind") != TOOL_SUSPENSION_KIND:
        return None, "wrong_kind"
    if cursor.get("consumed"):
        return None, "consumed_breakpoint"
    if cursor.get("subtask_index") != task.current_subtask:
        return None, "stale_subtask_index"
    suspension = read_suspension(task)
    if suspension is None:
        return None, "unreadable_state"
    if not can_resume(suspension["tool_name"], suspension["resume_state"]):
        declared = bool((get_tool(suspension["tool_name"]) or {})
                        .get("suspends"))
        return None, ("tool_not_suspendable" if not declared else "unreadable_state")
    return suspension, "resumable"


def consumed_cursor(task: Task) -> Optional[Dict[str, Any]]:
    """构造已消费游标；不能消费时返回 None，不修改 Task 或游标原件。

    这不是执行/消费授权。Orchestrator 仍须在 tool_ran 为真且持有原锁时
    才调用并原子保存，不能用于自行决定何时吃掉答案。
    """
    cursor = getattr(task, "resume_cursor", None)
    if not isinstance(cursor, dict) or cursor.get("consumed"):
        return None
    if cursor.get("kind") != TOOL_SUSPENSION_KIND:
        return None
    return {**cursor, "consumed": True}
