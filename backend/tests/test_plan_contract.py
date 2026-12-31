"""Deterministic plan parsing and ownership of one existing model call; no network."""
import ast
from pathlib import Path
from types import SimpleNamespace
import unittest

from app.agents.plan_contract import parse_plan_response, validate_plan


class PlanContractTests(unittest.TestCase):
    def test_valid_json_and_fenced_json(self):
        self.assertEqual(parse_plan_response('["  查资料 ", "整理结果"]'), ["查资料", "整理结果"])
        self.assertEqual(parse_plan_response('```json\n["写报告"]\n```'), ["写报告"])
        self.assertEqual(parse_plan_response('```\r\n["做计划"]\r\n```'), ["做计划"])

    def test_plain_text_compatible_without_stripping_real_digits(self):
        self.assertEqual(parse_plan_response("1. 整理数据\n2、填写报告"), ["整理数据", "填写报告"])
        self.assertEqual(parse_plan_response("- 2027年目标\n• 检查内容"), ["2027年目标", "检查内容"])
        self.assertEqual(parse_plan_response("准备报告"), ["准备报告"])

    def test_invalid_return_shapes_are_not_fallback_steps(self):
        for invalid in ('1. ["步骤1",]', '[]', '[{"unexpected":"fixture"}]', '["ok","",42]',
                        '["a","b","c","d","e","f"]', '{}', '"单个字符串"', 'null',
                        '["ok",]', '说明\n["步骤1",]', '```json\n["a",]\n```',
                        '```python\nx=1\n```', '```json\n["a"]', 5, None):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                parse_plan_response(invalid)

    def test_bounds_no_silent_truncation(self):
        for invalid in ('x' * 8193, '["' + 'x' * 1001 + '"]',
                        '["a\\nb"]', '["a\\u0000b"]', "1. \n2. ok",
                        "\n".join("步骤" + str(i) for i in range(6))):
            with self.subTest(invalid=invalid[:30]), self.assertRaises(ValueError):
                parse_plan_response(invalid)
        with self.assertRaises(ValueError):
            validate_plan(("a", "b"))

    def test_validation_returns_copy(self):
        original = ["  第一步 "]
        result = validate_plan(original)
        self.assertEqual(result, ["第一步"])
        self.assertEqual(original, ["  第一步 "])

    def test_actual_planner_calls_model_once_and_preserves_route(self):
        # Exact class body with synthetic response; importing the module would
        # require the model SDK. No real account, provider or model is accessed.
        source = Path(__file__).resolve().parents[1] / "app/agents/planner.py"
        tree = ast.parse(source.read_text())
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Planner")
        calls = []
        def run(response):
            def model(model, messages, **kwargs):
                calls.append((model, kwargs))
                return response
            namespace = {"get_llm_response": model, "parse_plan_response": parse_plan_response,
                         "task_progress": SimpleNamespace(before_model=lambda: None)}
            exec(compile(ast.Module(body=[cls], type_ignores=[]), str(source), "exec"), namespace)
            return namespace["Planner"]().plan("合成目标", "fixture-owner", "fixture-provider")
        self.assertEqual(run('["步骤"]'), ["步骤"])
        with self.assertRaises(ValueError):
            run('[]')
        self.assertEqual(calls, [(None, {"provider_id":"fixture-provider", "user_id":"fixture-owner"})] * 2)

    def test_both_orchestrator_plan_entries_validate_before_persistence(self):
        source = Path(__file__).resolve().parents[1] / "app/agents/orchestrator.py"
        tree = ast.parse(source.read_text())
        wrapped = [n for n in ast.walk(tree) if isinstance(n, ast.Call)
                   and isinstance(n.func, ast.Name) and n.func.id == "validate_plan"
                   and n.args and isinstance(n.args[0], ast.Call)
                   and isinstance(n.args[0].func, ast.Attribute)
                   and n.args[0].func.attr == "plan"]
        self.assertEqual(len(wrapped), 2)
