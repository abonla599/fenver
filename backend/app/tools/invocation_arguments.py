"""模型参数与服务端调用者身份的绑定，不涉及工具执行或授权。

四条 Agent/聊天执行路径都由 executor._dispatch 调用同一份参数预备逻辑。
本模块只做纯字典投影；调用者仍负责非对象参数、审批、续跑验证、频控、
日志、tool_ran 以及真正派发的顺序。准备好的参数绝不代表授权。
"""
from typing import NamedTuple, Optional


class PreparedToolArguments(NamedTuple):
    kwargs: Optional[dict]
    dropped: list
    missing_owner: bool


def prepare_model_arguments(arguments: dict, info: dict, user_id: str) -> PreparedToolArguments:
    """只准 schema 内字段进函数，并绑定需要真实身份的工具。

    Schema 允许模型看到的参数不是凭据：即使模型给出了 user_id，标记
    needs_user 的工具也必须由服务端的调用者身份覆盖。缺身份时明确给
    调度者失败信号，不能把模型给的名字当成授权。
    """
    props = (info.get("parameters") or {}).get("properties") or {}
    kwargs = {key: value for key, value in arguments.items() if key in props}
    dropped = [key for key in arguments if key not in props]
    if info.get("needs_user"):
        if not (user_id or "").strip():
            return PreparedToolArguments(None, dropped, True)
        kwargs["user_id"] = user_id
    return PreparedToolArguments(kwargs, dropped, False)
