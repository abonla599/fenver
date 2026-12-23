"""上游模型用量投影：一个字段口径，适用于流式/非流式/智能体。

只读上游对象的 usage 属性，不估算、不补造 total_tokens、不选 provider、
不写账本、不更新护栏。调用方仍掌握归属、支付方、累积周期、取消检查、
护栏触发与 finally 记账时机。推理和缓存 token 单列，不重复加进总数。
"""


TOKEN_FIELDS = (
    "prompt_tokens", "completion_tokens", "total_tokens",
    "reasoning_tokens", "cached_tokens",
)


def empty_usage() -> dict:
    """每次调用/每轮会话有自己的新累计表，绝不跨用户复用。"""
    return dict.fromkeys(TOKEN_FIELDS, 0)


def _usage_items(upstream_usage):
    """保持旧读数顺序，并逐项更新；异常时已读数的前序字段仍可结账。

    缺值/None 沿用原口径的零；不解析其他 SDK 字段或转换类型。
    每一项按需读取，而非先取齐再写回，避免后面字段异常抹掉前面的已知用量。
    """
    yield "prompt_tokens", getattr(upstream_usage, "prompt_tokens", 0) or 0
    yield "completion_tokens", getattr(upstream_usage, "completion_tokens", 0) or 0
    yield "total_tokens", getattr(upstream_usage, "total_tokens", 0) or 0
    details = getattr(upstream_usage, "completion_tokens_details", None)
    yield "reasoning_tokens", (getattr(details, "reasoning_tokens", 0) or 0) if details else 0
    details = getattr(upstream_usage, "prompt_tokens_details", None)
    yield "cached_tokens", (getattr(details, "cached_tokens", 0) or 0) if details else 0


def add_usage(billed: dict, upstream_usage) -> None:
    """累积一轮收到的回执，保持流式多块及多轮模型调用的既有语义。"""
    if upstream_usage is not None:
        for key, value in _usage_items(upstream_usage):
            billed[key] += value


def set_usage(billed: dict, upstream_usage) -> None:
    """非流式单次调用的直接赋值；保留旧接口不做累加或类型转换的语义。"""
    if upstream_usage is not None:
        billed.update(_usage_items(upstream_usage))
