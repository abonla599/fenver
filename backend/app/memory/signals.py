"""哪些话值得长期记住：判据只写在这一个地方。

原来的形状是"每轮都存，存前 200 字"（`f"用户问: {前100}；AI答: {前100}"`）。向量库
因此堆满了一次性内容——"用户问：帮我把这句话改顺一点；AI答：当然可以，…"。两个代价
都很实在：真正该被想起来的（"我叫…""回答要短"）被这些噪声挤出 top_k；以及每一轮都
花一次嵌入钱，去存一条以后再也不会被召回的记录。

判据换成按信号存：一句话里出现「明确要求记住 / 纠正助手 / 自述稳定事实 / 报了进度」
这四类形状之一才进库。用正则而不是再调一次模型判"这句话值不值得记"——这一步在每轮
的必经之路上，为筛选用一次付费调用再加几百毫秒延迟，不值。

规则顺序就是语义：先命中的算。"不对，我是说这个学生"该判 correction 而不是 profile，
所以纠正排在自述前面。
"""

from typing import NamedTuple
import re

# kind：这条记忆是什么。scope：它会不会腐烂——progress 会，其余三条不会。
# 两个字段都写进 chroma 的 metadata，于是 /v1/memory/list 里当场看得见，将来
# 检索侧要"只取不腐烂的"或"按 kind 衰减"也不用回头改写入形状。
KINDS = ("instruction", "correction", "profile", "progress")


class Signal(NamedTuple):
    kind: str
    scope: str
    quote: str


SIGNALS: list[tuple[str, str, re.Pattern]] = [
    # 用户亲口下的指令。下一轮不记得就是失职。
    ("instruction", "durable", re.compile(
        r"(记住|记一下|记好|别忘了|别忘记|以后.{0,6}都|每次.{0,4}都|please remember|"
        r"remember that|call me|称呼我)", re.I)),
    # 纠正：这一类不记下来，同一个错每轮重犯。
    ("correction", "durable", re.compile(
        r"(不对|不是这样|说错|搞错|弄错|其实是|应该是|我说过|又忘了|别再|重申一遍|"
        r"wrong|I told you)", re.I)),
    # 自述的稳定事实：名字、身份、所在地、长期偏好。
    ("profile", "durable", re.compile(
        r"(我叫|我的名字|我名字|我是.{0,8}(学生|老师|工程师|程序员|大[一二三四五]|考研|备考)"
        r"|我在.{0,10}(上学|读大|工作|住|备考)|我(喜欢|不喜欢|讨厌|习惯|偏好|平时|一般)"
        r"|我的生日|请注意我)", re.I)),
    # 进度与计划：会腐烂，所以单独标成 time-bound。
    ("progress", "time-bound", re.compile(
        r"(今天(完成|做|学|背|写|刷|练)了?|明天(要|打算|得|想|准备)|这周|下周|周末"
        r"|我的计划|我的目标|还差|没(完成|做完|背)|进度)", re.I)),
]

# 明确的「不要记/忘掉」属于隐私控制，不是值得长期存储的事实。
# 先扫整轮：先说「记住」又改口，不能被前面的正向信号抢先写入。
# 只拦常见明确请求（宁可不自动存这一轮）。「别忘记/不要忘记」是正向指令，
# 「我不记得」是自述，均不应被这组否定形状误拦。
# 这里仅决定本轮自动新增，不删除已有记录，也不改变聊天历史或上下文检索。
_ZH_NEGATION = (
    r"(?:不要|别|不用|不必|无需|不需要|请勿|不准|不许|禁止|不想让你|不希望你)"
    r"\s*(?:你\s*)?(?:再\s*)?(?:自动\s*)?"
)
_ZH_CLAUSE_FRAGMENT = r"[^。！？!?；;\n\r]"
_ZH_MEMORY_WRITE = r"(?:保存|存|写|加|记录|录)"
_ZH_MEMORY_TARGET = r"(?:到|进|入|在|至)\s*(?:我的\s*)?(?:长期)?记忆"
_EN_NEGATION = (
    r"(?:^|[。！？!?；;.,，:：\n\r])\s*(?:please\s+)?"
    r"(?:(?:do\s+not|don['’]t|never)\s+"
    r"|I\s+(?:do\s+not|don['’]t)\s+want\s+you\s+to\s+)"
)
_NO_STORE = re.compile(
    _ZH_NEGATION + r"(?:"
    r"记住|记下来|记下|记录|记(?:这(?:些|条|段|句|个)|它|我叫|我的名字|我的姓名|(?=[，,。！？!?；;\s]|$))"
    r"|" + _ZH_MEMORY_WRITE + _ZH_CLAUSE_FRAGMENT + r"{0,80}?" + _ZH_MEMORY_TARGET
    + r"|(?:把|将)" + _ZH_CLAUSE_FRAGMENT + r"{1,80}?(?:记住|记录下来|记下来|"
    + _ZH_MEMORY_WRITE + r"\s*" + _ZH_MEMORY_TARGET + r")"
    r")"
    r"|" + _EN_NEGATION + r"(?:remember|memori[sz]e)\b"
    r"|\bI\s+(?:do\s+not|don['’]t)\s+want\s+you\s+to\s+(?:remember|memori[sz]e)\b"
    r"|" + _EN_NEGATION + r"(?:save|store|record|write|add)\s+"
    r"[^.!?;\n\r]{0,80}\bmemor(?:y|ies)\b",
    re.I,
)
# 裸「forget/忘记」后的普通疑问（如忘记密码怎么办）不是删除命令。
# 但明确对象、明确请求前缀和同轮改口的独立命令仍然保护。
_FORGET = re.compile(
    r"(?:^|[。！？!?；;.,，:：\n\r])\s*(?:请(?:你)?|帮我|请帮我)?\s*"
    r"(?:(?:忘掉|忘记)\s*(?:我|这|那|它|刚才|之前|全部|所有|有关|关于|"
    r"上面|前面|上述|上一轮|长期记忆|(?=[，,。！？!?；;\n\r]|$))"
    r"|(?:删除|删掉|清除|清空|擦除|移除)[^。！？!?；;\n\r]{0,80}记忆)"
    r"|(?:^|[。！？!?；;.,，:：\n\r])\s*(?:请(?:你)?|帮我|请帮我)\s*(?:忘掉|忘记)"
    r"|(?:^|[。！？!?；;.,，:：\n\r])\s*please\s+forget\b"
    r"|(?:^|[。！？!?；;.,，:：\n\r])\s*(?:please\s+)?"
    r"(?:forget\b(?:\s+(?:that|this|everything|all|it|my)\b|\s*(?=[.!?;\n\r]|$))"
    r"|(?:delete|remove|clear)\s+[^.!?;\n\r]{0,80}\bmemor(?:y|ies)\b)"
    r"|(?:^|[。！？!?；;.,，:：\n\r])\s*(?:请(?:你)?|帮我|请帮我)?\s*"
    r"从(?:长期)?记忆(?:里|中)?\s*(?:删除|删掉|清除|移除)",
    re.I,
)


# Explicit, current-turn retrieval opt-out is distinct from saving/deletion.
# Match commands, not arbitrary discussion of memory. Both persistent context
# sources are fenced: a derived preference can expose the same personal facts.
_READ_ZH_PREFIX = (
    r"(?:^|[。！？!?；;，,\n\r])\s*"
    r"(?:(?:本轮|这一轮|这次|本次|此次|当前轮次|当前这轮|这轮|本回合)\s*)?"
    r"(?:请\s*)?"
)
_READ_ZH_TARGET = (
    r"(?:(?:我的|用户的)?(?:长期记忆|历史记忆|以前的记忆|已保存的记忆|记忆库|"
    r"历史偏好|已保存的偏好|过去的偏好|过去偏好|偏好摘要)|我的记忆|"
    r"我(?:以前|之前|过去)(?:保存的|的)(?:长期)?记忆)"
)
_READ_ZH_VERB = r"(?:读取|使用|参考|检索|调用|查询|访问|调取|利用|动用|引入|注入|加载|依赖|基于|结合|遵循|依据|根据|用)"
_READ_ZH_NEG = r"(?:不要|别|不用|不必|无需|不需要|请勿|勿)\s*(?:你\s*)?(?:再\s*)?(?:自动\s*)?"
_NO_READ_ZH = re.compile(
    _READ_ZH_PREFIX + r"(?:"
    + _READ_ZH_NEG + _READ_ZH_VERB + r"\s*" + _READ_ZH_TARGET
    + r"|(?:忽略|跳过)\s*" + _READ_ZH_TARGET
    + r"|" + _READ_ZH_NEG + r"从\s*" + _READ_ZH_TARGET + r"(?:中|里)?\s*" + _READ_ZH_VERB
    + r"|" + _READ_ZH_NEG + r"(?:把|将)\s*" + _READ_ZH_TARGET + r"\s*(?:注入|引入|加载|加入|带入)"
    + r")"
)
_READ_EN_PREFIX = r"(?:^|[.,;!?\n\r])\s*(?:(?:for\s+this\s+turn|this\s+turn)\s+)?(?:please\s+)?"
_READ_EN_TARGET = (
    r"(?:(?:any\s+of\s+)?my\s+(?:(?:long[- ]term|stored|saved|historical|past)\s+)?memor(?:y|ies)"
    r"|(?:my\s+)?(?:long[- ]term|stored|saved|historical|past)\s+(?:memor(?:y|ies)|preferences?))\b"
)
_READ_EN_VERB = r"(?:use|read|consult|retrieve|access|look\s+up|reference|load|refer\s+to|apply)"
_NO_READ_EN = re.compile(
    _READ_EN_PREFIX + r"(?:"
    r"(?:(?:do\s+not|don['’]t|never)\s+|I\s+(?:do\s+not|don['’]t)\s+want\s+you\s+to\s+)"
    + _READ_EN_VERB + r"\s+(?:from\s+)?" + _READ_EN_TARGET
    + r"|(?:ignore|skip)\s+" + _READ_EN_TARGET
    + r"|(?:answer|respond)(?:\s+(?:this|me|the\s+question))?\s+without\s+(?:using|reading|consulting)\s+"
    + _READ_EN_TARGET + r")", re.I,
)


def skip_stored_context(text: str) -> bool:
    """Recognize explicit retrieval opt-out; not deletion, history or save-only intent.

    A deliberately bounded local rule, not a general semantic classifier or a
    durable privacy setting. No model/embedding call or stored data is needed.
    """
    return bool(text and (_NO_READ_ZH.search(text) or _NO_READ_EN.search(text)))


# A storage opt-out and deletion of an existing record are different actions.
# These narrow, standalone requests receive a local acknowledgement; complex
# requests remain ordinary conversation. Never infer a record id or perform
# a destructive action from text (including "all memories").
_NO_STORE_RECEIPT = (
    "本轮不自动新增长期记忆。没有删除任何已有长期记忆，也没有删除聊天记录。"
)
_FORGET_RECEIPT = (
    "本轮不自动新增长期记忆，没有删除任何已有长期记忆。"
    "聊天文字无法确认具体记忆记录；请在「设置 → 长期记忆」逐条选中确认删除。"
    "也没有删除聊天记录。"
)
_STANDALONE_FORGET = re.compile(
    r"^(?:请(?:你)?|帮我|请帮我)?\s*(?:"
    r"从(?:长期)?记忆(?:里|中)?\s*(?:删除|删掉|清除|移除).+|"
    r"(?:删除|删掉|清除|清空|擦除|移除).{0,80}记忆(?:记录|条目)?|"
    r"(?:忘掉|忘记)(?:我.{1,80}|这.{0,30}|那.{0,30}|全部记忆|所有记忆)"
    r")$|^(?:please\s+)?(?:forget (?:that|this|everything|my .{1,80})|"
    r"(?:delete|remove|clear) .{0,80}\bmemor(?:y|ies))$", re.I)
_STANDALONE_NO_STORE = re.compile(
    r"^(?:请(?:你)?)?\s*(?:不要|别|不用|不必|无需|不需要|请勿|不准|不许|禁止)"
    r"\s*(?:你\s*)?(?:再\s*)?(?:自动\s*)?(?:"
    r"记住|记下来|记下|记录|记(?:这(?:些|条|段|句|个)|它|我叫|$))"
    r".{0,80}$|^(?:please\s+)?(?:do\s+not|don['’]t|never)\s+"
    r"(?:remember|memori[sz]e)(?: .{1,80})?$"
    r"|^(?:请(?:你)?)?\s*" + _ZH_NEGATION + r"(?:"
    + _ZH_MEMORY_WRITE + _ZH_CLAUSE_FRAGMENT + r"{0,80}?" + _ZH_MEMORY_TARGET
    + r"|(?:把|将)" + _ZH_CLAUSE_FRAGMENT + r"{1,80}?" + _ZH_MEMORY_WRITE
    + r"\s*" + _ZH_MEMORY_TARGET + r")$"
    r"|^(?:please\s+)?(?:do\s+not|don['’]t|never)\s+"
    r"(?:save|store|record|write|add)\s+[^.!?;\n\r]{0,80}\bmemor(?:y|ies)$",
    re.I,
)


def memory_control_kind(text: str) -> str | None:
    """Only describes the existing automatic-write gate; never mutates memory."""
    if not isinstance(text, str):
        return None
    if _FORGET.search(text):
        return "forget"
    if _NO_STORE.search(text):
        return "no_store"
    return None


def memory_control_receipt(text: str) -> str | None:
    """Deterministic local receipt for an unambiguous standalone memory request.

    Keep the destructive path in the authenticated explicit-id memory API.
    Questions, quoted instructions and mixed requests do not enter this path.
    """
    kind = memory_control_kind(text)
    if not kind or skip_stored_context(text):
        # A compound retrieval opt-out must use the normal pipeline fence;
        # do not intercept it as a write-only or deletion-only receipt.
        return None
    value = text.strip().rstrip("。！!.")
    if (not value or len(value) > 140 or
            re.search(r"[。！？!?；;，,：:\n\r「」『』“”\"《》]", value) or
            re.search(r"怎么办|怎么|如何|吗$|然后|接着|并且|顺便|同时|并(?:回答|解释|告诉|帮我|生成|总结|翻译|分析)|\band\b|\bthen\b", value, re.I)):
        return None
    if kind == "forget" and _STANDALONE_FORGET.fullmatch(value):
        return _FORGET_RECEIPT
    if kind == "no_store" and _STANDALONE_NO_STORE.fullmatch(value):
        return _NO_STORE_RECEIPT
    return None


# Keep a truthful instruction for compound turns, where the user still needs
# the ordinary model answer. That is not a deterministic execution receipt.
def memory_control_context(text: str) -> str | None:
    kind = memory_control_kind(text)
    if (kind == "no_store" or memory_control_receipt(text) or
            (kind == "forget" and re.search(
                r"忘(?:掉|记)我|(?:删除|删掉|清空|清除|擦除|移除).{0,48}记忆|从(?:长期)?记忆|"
                r"\bforget (?:that|this|my )|\b(?:delete|remove|clear) .{0,48}\bmemor(?:y|ies)\b",
                text, re.I))):
        return ("本轮的记忆写入控制仅关闭自动新增长期记忆；聊天不能执行或确认"
                "已有记忆删除，不得声称已经删除、清空或永久忘记。若用户要求删除，"
                "请说明仍未删除并指引设置中的长期记忆逐条确认；普通问答继续回答。"
                "这也不是删除会话历史的操作。")
    return None


_SENTENCE_SPLIT = re.compile(r"[。！？!?；;\n\r]+")
_NOTHING_BUT_NOISE = re.compile(
    r"[\s。．.，,、：:；;！!？?…·—~_\-「」『』“”\"‘’'()（）【】\[\]《》<>]+"
)


def classify(text: str) -> Signal | None:
    """这句话值不值得记。值得就返回 (kind, scope, 原文里的那一句)，否则 None。"""
    if not text or not text.strip():
        return None
    if memory_control_kind(text):
        return None
    for sentence in _SENTENCE_SPLIT.split(text):
        sentence = sentence.strip()
        if not sentence:
            continue
        for kind, scope, pattern in SIGNALS:
            if pattern.search(sentence):
                return Signal(kind=kind, scope=scope, quote=sentence)
    return None


def normalize(content: str) -> str:
    """比"是不是同一句"用的形状：去掉空白与中英标点，统一大小写。

    标点与空格不该让"我叫本人"和"我叫本人。"变成两条记忆——那正是重复入库的
    最常见来源（用户连着强调同一件事）。
    """
    return _NOTHING_BUT_NOISE.sub("", content).lower()


def is_repeat(quote: str, stored_docs: list[str]) -> bool:
    """库里已经有一模一样的一句就别再存。

    刻意**不**做语义相似度判重：嵌入后端可能是全零伪嵌入（本机没装 sentence-transformers
    且没配 key 时的降级路径），那时任意两条的距离都是 0，语义判重会把"什么都不再存"
    伪装成"去重生效"——静默停功能是本仓最难查的那类故障，不去踩。
    """
    target = normalize(quote)
    return bool(target) and any(normalize(doc) == target for doc in stored_docs)
