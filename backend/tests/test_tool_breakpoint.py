"""Tool breakpoint protocol: pure shape/trust decisions before claim or dispatch."""

import json
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.agents.tool_breakpoint import (
    TOOL_SUSPENSION_KIND,
    consumed_cursor,
    suspension_cursor,
    tool_suspension,
    trusted_failed_breakpoint,
)


def _cursor(**fields):
    return {
        "kind": TOOL_SUSPENSION_KIND,
        "tool_name": "ask_address",
        "arguments": {"order": "server-side-id"},
        "resume_state": {"step": 1},
        "subtask_index": 2,
        "question": "继续吗？",
        **fields,
    }


def _task(cursor):
    return SimpleNamespace(resume_cursor=cursor, current_subtask=2)


def test_persisted_cursor_preserves_server_arguments_and_task_store_question():
    suspension = {
        "tool_name": " ask_address ",
        "arguments": {"order": "server-side-id", "quantity": 3},
        "resume_state": {"step": 1, "details": ["a", "b"]},
        "prompt": "继续吗？",
        "can_resume": True,
        "user_answer": "not a saved field",
    }
    original = deepcopy(suspension)
    cursor = suspension_cursor(suspension, 2)
    assert cursor == {
        "kind": TOOL_SUSPENSION_KIND,
        "tool_name": " ask_address ",
        "arguments": suspension["arguments"],
        "resume_state": suspension["resume_state"],
        "subtask_index": 2,
    }
    # Task.wait_for_user, not the tool result serializer, owns the question.
    restored = json.loads(json.dumps({**cursor, "question": "继续吗？"}))
    assert tool_suspension(_task(restored)) == {
        "tool_name": "ask_address",
        "arguments": suspension["arguments"],
        "resume_state": suspension["resume_state"],
        "question": "继续吗？",
    }
    assert suspension == original


def test_empty_arguments_and_empty_state_are_kept_and_question_defaults_empty():
    cursor = suspension_cursor({"tool_name": "ask_address", "resume_state": {}}, 2)
    assert tool_suspension(_task(cursor)) == {
        "tool_name": "ask_address", "arguments": {}, "resume_state": {},
        "question": "",
    }


@pytest.mark.parametrize("cursor, expected", [
    (None, "no_breakpoint"),
    ({}, "no_breakpoint"),
    ([], "no_breakpoint"),
    (_cursor(kind="another_kind", consumed=True), "wrong_kind"),
    (_cursor(consumed=True, subtask_index=9), "consumed_breakpoint"),
    (_cursor(subtask_index=99, tool_name=" "), "stale_subtask_index"),
    (_cursor(tool_name=" "), "unreadable_state"),
    (_cursor(arguments="bad"), "unreadable_state"),
    (_cursor(resume_state=None), "unreadable_state"),
])
def test_invalid_breakpoint_refused_before_registry_or_resume_gate(cursor, expected):
    task = _task(cursor)
    before = deepcopy(task.resume_cursor)
    can_resume = Mock(side_effect=AssertionError("must not call resume gate"))
    get_tool = Mock(side_effect=AssertionError("must not consult registry"))
    assert trusted_failed_breakpoint(
        task, read_suspension=tool_suspension,
        can_resume=can_resume, get_tool=get_tool,
    ) == (None, expected)
    can_resume.assert_not_called()
    get_tool.assert_not_called()
    assert task.resume_cursor == before


@pytest.mark.parametrize("tool_info, expected", [
    (None, "tool_not_suspendable"),
    ({}, "tool_not_suspendable"),
    ({"suspends": False}, "tool_not_suspendable"),
    ({"suspends": True}, "unreadable_state"),
])
def test_failed_gate_uses_registry_only_for_reason_and_never_overrides_denial(tool_info, expected):
    cursor = _cursor()
    can_resume = Mock(return_value=False)
    get_tool = Mock(return_value=tool_info)
    assert trusted_failed_breakpoint(
        _task(cursor), read_suspension=tool_suspension,
        can_resume=can_resume, get_tool=get_tool,
    ) == (None, expected)
    can_resume.assert_called_once_with(cursor["tool_name"], cursor["resume_state"])
    get_tool.assert_called_once_with(cursor["tool_name"])


def test_success_requires_same_executor_gate_and_returns_only_server_breakpoint():
    task = _task(_cursor(resume_state={}))
    can_resume = Mock(return_value=True)
    get_tool = Mock(side_effect=AssertionError("successful gate already checked eligibility"))
    assert trusted_failed_breakpoint(
        task, read_suspension=tool_suspension,
        can_resume=can_resume, get_tool=get_tool,
    ) == (tool_suspension(task), "resumable")
    can_resume.assert_called_once_with("ask_address", {})
    get_tool.assert_not_called()


@pytest.mark.parametrize("cursor", [None, [], {}, _cursor(kind="other"), _cursor(consumed=True)])
def test_consumed_cursor_does_not_consume_non_breakpoints_or_already_consumed_ones(cursor):
    task = _task(cursor)
    before = deepcopy(task.resume_cursor)
    assert consumed_cursor(task) is None
    assert task.resume_cursor == before


def test_consumed_cursor_constructs_new_value_without_writing_and_blocks_second_read():
    original = _cursor()
    task = _task(original)
    new = consumed_cursor(task)
    assert new == {**original, "consumed": True}
    assert new is not original
    assert task.resume_cursor is original
    assert "consumed" not in original
    task.resume_cursor = new
    assert consumed_cursor(task) is None
    gate = Mock(side_effect=AssertionError("consumed cursor must not reach gate"))
    assert trusted_failed_breakpoint(
        task, read_suspension=tool_suspension, can_resume=gate, get_tool=gate,
    ) == (None, "consumed_breakpoint")
    gate.assert_not_called()
