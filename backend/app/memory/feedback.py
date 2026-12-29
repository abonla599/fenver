"""Ordinary chat can explain memory management, never certify a deletion."""
import re

from app.core import stream_events as se
from app.memory import signals

_PRONOUN = re.compile(
    r"(?:请|帮我|请帮我)?\s*(?:把|将)?(?:它|[那这]条(?:记录)?)(?:删掉?|删除|移除)了?"
    r"|(?:请|帮我|请帮我)?\s*(?:删除|删掉|移除)(?:它|[那这]条(?:记录)?)了?"
    r"|(?:please\s+)?(?:delete|remove) (?:it|that one)", re.I)
_MANAGEMENT = re.compile(
    r"(?:管理|查看|删除|清理|移除|清空|删掉).{0,16}记忆|长期记忆.{0,12}(?:管理|删除|清理)"
    r"|\b(?:manage|delete|remove|review)\b.{0,32}\bmemor(?:y|ies)\b", re.I)
_CLARIFY = ("你指的是哪条长期记忆？本次没有删除任何记录。"
            "请在「设置 → 长期记忆」逐条选中确认删除。")


def for_turn(text, session_id, owner, store):
    """Return a local reply or mark model prose for scoped correction."""
    receipt = signals.memory_control_receipt(text)
    if receipt is not None:
        return receipt, False
    first, *rest = re.split(r"[。！!.,，；;\n]", text.strip().rstrip("。！!."), maxsplit=1)
    if session_id and _PRONOUN.fullmatch(first.strip()):
        # Use only the owner's stored last exchange, never request-supplied history.
        rows = (store.get(session_id, owner=owner) or {}).get("messages", [])
        if len(rows) >= 2:
            user, answer = rows[-2:]
            if (user.get("role") == "user" and answer.get("role") == "assistant"
                    and not user.get("reply_to") and not answer.get("reply_to")
                    and "[附件]" not in user["content"]
                    and _MANAGEMENT.search(user["content"])):
                return (None, True) if rest else (_CLARIFY, False)
    return None, bool(signals.memory_control_context(text))


# Match common affirmative clauses, not arbitrary model hallucinations. Keep the
# other clauses of a mixed answer, including text following a comma or newline.
_CLAIM = re.compile(
    r"(?:已(?:经)?|成功)(?:[帮为替][你您])?(?:成功)?(?:永久)?"
    r"(?:从(?:长期)?记忆[里中]?)?(?:删除|删掉|删了|清除|清空|移除|忘掉|忘记)"
    r"|(?:已(?:经)?|成功)(?:将|把).{1,40}?(?:删除|删掉|清除|移除)"
    r"|(?:删除|清除|清空|移除)(?:成功|完毕|完成)"
    r"|(?:删除|删掉|清除|清空|移除)了.{0,24}记忆"
    r"|\b(?:I(?:['’]ve| have)?|has been|have been|successfully)\s+(?:deleted|removed|cleared|forgotten)\b",
    re.I)
_BOUNDARY = re.compile(r"(?<=[，,。！？!?；;：:.\n\r])")


# All possible claim starts, including the subject of "我已删除". Emit
# unrelated prefixes immediately, even if the provider pauses mid-sentence.
_LEAD = re.compile(r"[我已成删清移ihs]", re.I)


def correct(text):
    return "".join(f["text"] for f in corrected_frames([se.content_frame(text)]))


def corrected_frames(frames):
    """Check the same clauses for sync and SSE. Never flush a pending
    fragment on cancellation or upstream failure, or invent a terminal.
    """
    pending = []
    for frame in frames:
        if frame.get("type") != se.FRAME_CONTENT:
            yield frame
            continue
        parts = _BOUNDARY.split(frame.get("text") or "")
        for i, part in enumerate(parts):
            if not part:
                continue
            if not pending:
                lead = _LEAD.search(part)
                if not lead:
                    yield se.content_frame(part)
                    continue
                if lead.start():
                    yield se.content_frame(part[:lead.start()])
                part = part[lead.start():]
            pending.append(part)
            if i < len(parts) - 1:
                yield se.content_frame(_checked("".join(pending)))
                pending.clear()
    if pending:
        yield se.content_frame(_checked("".join(pending)))


def _checked(clause):
    return "本次没有删除任何长期记忆。" if _CLAIM.search(clause) else clause
