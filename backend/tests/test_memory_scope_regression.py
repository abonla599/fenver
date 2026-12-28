"""No-memory requests must never become durable automatic memory.

Synthetic exact classifier and pipeline body; this deliberately makes no model
call and does not load a user's Chroma store.
"""
import ast
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.memory import signals


@pytest.mark.parametrize("turn", [
    "不要记住这句话，我叫测试姓名",
    "别记录我的名字，我叫测试姓名",
    "不用记住，我喜欢测试茶",
    "不需要你记住，我叫测试姓名",
    "请不要再自动记住，我叫测试姓名",
    "别再把这个名字记住，我叫测试姓名",
    "别记，我叫测试姓名",
    "不要保存在记忆里，我喜欢测试茶",
    "请不要把我的名字记录下来，我叫测试姓名",
    "请从长期记忆中删除我叫测试姓名这条信息",
    "我不想让你记住我的名字，我叫测试姓名",
    "请勿保存到记忆：我叫测试姓名",
    "这段话不要存进长期记忆，我喜欢测试茶",
    "忘掉我叫测试姓名",
    "请忘记我叫测试姓名",
    "请删除有关我叫测试姓名的记忆",
    "记住我叫测试姓名。等等，这条不要记住。",
    "Please do not remember that I like test tea",
    "Don't remember that my name is a synthetic name",
    "Please forget that. call me Synthetic",
    "I do not want you to remember that I like test tea",
    "Please delete that memory. call me Synthetic",
    "Please don’t save this to memory; call me Synthetic",
])
def test_opt_out_or_forget_never_becomes_new_automatic_memory(turn):
    assert signals.classify(turn) is None


@pytest.mark.parametrize("turn,kind", [
    ("别忘记我叫测试姓名", "instruction"),
    ("不要忘记我叫测试姓名", "profile"),
    ("记住，我不喜欢记账", "instruction"),
    ("Don't save that file; call me Synthetic", "instruction"),
    ("Please remember that I dislike forgetting appointments", "instruction"),
    ("Don't forget that; call me Synthetic", "instruction"),
    ("I don't remember the result. call me Synthetic", "instruction"),
    ("我不记得这道题，我叫测试姓名", "profile"),
    ("我有个别的事。记住，以后回答都要短。谢谢", "instruction"),
])
def test_positive_memory_controls_and_ordinary_negation_still_work(turn, kind):
    assert signals.classify(turn).kind == kind


def _pipeline():
    path = Path(__file__).resolve().parents[1] / "app" / "pipeline.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    node = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "ChatPipeline")
    node.body = [n for n in node.body if isinstance(n, ast.FunctionDef) and n.name == "save_interaction"]
    assert len(node.body) == 1
    scope = {"signals": signals}
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), "exec"), scope)
    return scope["ChatPipeline"]()


def test_opt_out_stops_before_embedding_lookup_and_write():
    calls = []
    pipe = _pipeline()
    pipe.user_id = "synthetic-owner"
    pipe.memory = SimpleNamespace(
        search_memory=lambda *a, **k: calls.append(("search", a, k)) or [],
        add_memory=lambda *a, **k: calls.append(("add", a, k)),
    )
    pipe.save_interaction("请不要记住，我叫测试姓名")
    pipe.save_interaction("记住，我喜欢测试茶。最后，不要记住这些。")
    assert calls == []
    pipe.save_interaction("别忘记我叫测试姓名")
    assert [event[0] for event in calls] == ["search", "add"]
    assert calls[-1][1][:2] == ("synthetic-owner", "别忘记我叫测试姓名")
