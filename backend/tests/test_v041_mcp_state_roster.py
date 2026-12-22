"""MCP 生命周期状态契约：后端声明、运行期名册及管理台字典不得各自漂移。

前端标签是本地化显示，不在服务端 API 添加字段；后端仍决定真实状态。
AST 读取后端状态常量的声明而不是再手抄一份预期名单，且与运行期名册双向比较，
避免漏登记的新状态被两个只读同一名册的锁共同漏过。Node 执行真正的 UI 状态渲染
片段，复核标签和未知状态降级（包括对象原型属性名）。未运行真实 MCP 子进程。
"""
import ast
import json
from pathlib import Path
import re
import shutil
import subprocess

import pytest

from app.core import mcp_stdio

ROOT = Path(__file__).resolve().parents[2]
SUPERVISOR = ROOT / "backend/app/core/mcp_stdio.py"
ADMIN = ROOT / "backend/app/web/admin/admin.js"


def _declared_states(source: str) -> set[str]:
    """只认模块级 STATE_* 单一字符串赋值；未知形状显式报红。"""
    names = {}
    for stmt in ast.parse(source).body:
        if isinstance(stmt, ast.Assign):
            targets = stmt.targets
        elif isinstance(stmt, ast.AnnAssign):
            targets = [stmt.target]
        else:
            continue
        for target in targets:
            if not isinstance(target, ast.Name) or not target.id.startswith("STATE_"):
                continue
            assert isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str)
            assert target.id not in names, f"重复的状态常量：{target.id}"
            assert stmt.value.value and stmt.value.value not in names.values(), (
                f"重复/空白状态值：{stmt.value.value!r}")
            names[target.id] = stmt.value.value
    assert names, "未读到 MCP 状态声明，不能将空名单当作通过"
    return set(names.values())


def _ui_fragment(source: str) -> tuple[str, set[str]]:
    mapping = re.search(r"^  const MCP_STATE = \{([\s\S]*?)\n  \};", source, re.M)
    tag = re.search(r"^  function mcpStateTag\(state\) \{[\s\S]*?\n  \}", source, re.M)
    assert mapping and tag, "MCP 状态映射形状已变，请显式更新判据"
    pairs = re.findall(r'^\s+([a-z_][a-z0-9_]*): ("[^"\r\n]+"),\s*$', mapping.group(1), re.M)
    remainder = re.sub(r'^\s+([a-z_][a-z0-9_]*): ("[^"\r\n]+"),\s*$', '', mapping.group(1), flags=re.M)
    assert not remainder.strip(), f"未解析的 MCP 状态字典项：{remainder}"
    keys = {key for key, _ in pairs}
    assert keys and len(keys) == len(pairs), "MCP 字典为空或有重复键"
    return mapping.group(0) + "\n" + tag.group(0), keys


def _assert_same_states(source: str, actual_states, ui_source: str):
    declared = _declared_states(source)
    _, client_keys = _ui_fragment(ui_source)
    assert declared == set(actual_states), (
        f"运行期名册缺失：{declared - set(actual_states)}；多余：{set(actual_states) - declared}")
    assert declared == client_keys, (
        f"管理台标签缺失：{declared - client_keys}；多余：{client_keys - declared}")


def test_mcp_state_roster_is_source_derived_and_bidirectional():
    _assert_same_states(
        SUPERVISOR.read_text(encoding="utf-8"),
        mcp_stdio.STATES,
        ADMIN.read_text(encoding="utf-8"),
    )


def test_roster_lock_rejects_an_added_backend_state_and_a_missing_ui_entry():
    source = SUPERVISOR.read_text(encoding="utf-8")
    client = ADMIN.read_text(encoding="utf-8")
    states = mcp_stdio.STATES
    # 新常量未登记，或新常量已登记但 UI 没更新：两种漂移都得能报红。
    changed = source + '\nSTATE_NEW_SAMPLE = "new_sample"\n'
    with pytest.raises(AssertionError, match="运行期名册缺失"):
        _assert_same_states(changed, states, client)
    with pytest.raises(AssertionError, match="管理台标签缺失"):
        _assert_same_states(changed, states | {"new_sample"}, client)
    # 由实际字典中的一个成员派生变异而非抄第二份完整名单。
    first = sorted(states)[0]
    missing, n = re.subn(rf'^    {re.escape(first)}: "[^"\r\n]+",\r?\n',
                         '', client, count=1, flags=re.M)
    assert n == 1
    with pytest.raises(AssertionError, match="管理台标签缺失"):
        _assert_same_states(source, states, missing)
    extra, n = re.subn(r"(const MCP_STATE = \{)", r'\1\n    new_sample: "新状态",',
                       client, count=1)
    assert n == 1
    with pytest.raises(AssertionError, match="管理台标签.*多余"):
        _assert_same_states(source, states, extra)


def test_mcp_state_tag_renders_every_backend_state_and_unknown_names_safely():
    node = shutil.which("node")
    if not node:
        pytest.skip("未安装 Node，状态名单静态等价检查仍会运行")
    fragment, _ = _ui_fragment(ADMIN.read_text(encoding="utf-8"))
    unknown = ["future_state", "__proto__", "constructor", "toString", "hasOwnProperty"]
    states = sorted(mcp_stdio.STATES)
    script = fragment + """
function cell(tag, text, cls) {return {tag, text, cls};}
const states = JSON.parse(process.argv[1]);
const unknown = JSON.parse(process.argv[2]);
const result = {
  known: states.map(s => [s, MCP_STATE[s], mcpStateTag(s)]),
  unknown: unknown.map(s => [s, mcpStateTag(s)]),
};
console.log(JSON.stringify(result));
"""
    result = subprocess.run(
        [node, "-e", script, json.dumps(states), json.dumps(unknown)],
        capture_output=True, text=True, timeout=15, check=True,
    )
    payload = json.loads(result.stdout)
    for state, label, rendered in payload["known"]:
        assert isinstance(label, str) and label and label != state
        assert rendered == {"tag": "span", "text": label,
                            "cls": "tag warn" if state in {
                                "crashed", "circuit_open", "config_error",
                            } else "tag"}
    for state, rendered in payload["unknown"]:
        assert rendered == {"tag": "span", "text": state, "cls": "tag"}
