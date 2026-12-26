"""规划者智能体 - 分解复杂目标为子任务"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))  # backend 目录

from app.core.llm_client import get_llm_response
from app.core import task_progress
import json

class Planner:
    def __init__(self, model: str = None):
        # model 留空 = 走 setDefault 的 provider（口径同 ReActAgent）：
        # get_llm_response 把 None 当"没有旧式模型名"交给 resolve 兜底。
        self.model = model

    def plan(self, goal: str, user_id: str = None, provider_id: str = None) -> list:
        """把目标拆成子任务。user_id/provider_id 往下传给统一出口：
        计划这一步也是真金白银的调用，必须走发起人的池子并记账（v0.25 R1）。"""
        prompt = f"""你是一个任务规划专家。请将以下复杂目标分解为 3-5 个清晰的子任务步骤，每步一句话。

目标: {goal}

严格用 JSON 数组格式回复，如: ["步骤1描述", "步骤2描述"]
不要添加任何额外文字，只输出 JSON 数组。"""

        task_progress.before_model()
        response = get_llm_response(self.model, [
            {"role": "system", "content": "你只输出 JSON 数组，无任何其他内容。"},
            {"role": "user", "content": prompt}
        ], provider_id=provider_id, user_id=user_id)

        # 解析 JSON
        try:
            clean = response.strip()
            if clean.startswith("```"):
                lines = clean.split("\n")
                clean = "\n".join(lines[1:-1])
            plan = json.loads(clean)
            if isinstance(plan, list) and len(plan) > 0:
                return plan
        except:
            pass

        # 降级：按行拆分
        lines = []
        for line in response.splitlines():
            stripped = line.strip("-* 1234567890.、 ")
            if stripped and len(stripped) > 2:
                lines.append(stripped)
        return lines[:5]