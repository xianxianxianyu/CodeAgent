from __future__ import annotations

import json
import re

from orchestrator.core.artifact import ArtifactManager
from orchestrator.core.runner import ExecutionRunner
from orchestrator.schemas.task_def import PhasePlan


class TaskPlanner:
    def __init__(self, artifact_mgr: ArtifactManager, runner: ExecutionRunner):
        self._artifact = artifact_mgr
        self._runner = runner

    def build_phase_plan(self, run_id: str, main_cli: str) -> dict:
        """让主 CLI 根据 what + implement 拆分 phase。"""
        what_content = self._artifact.read(run_id, "10_what.md")
        implement_content = self._artifact.read(run_id, "20_implement.md")

        prompt = self._build_planning_prompt(what_content, implement_content)
        result = self._runner.run_task(run_id, "planning", main_cli, prompt)

        phase_plan = self.parse_plan_response(result.summary)

        self._artifact.write_json(run_id, "30_phase_plan.json", phase_plan)
        self._artifact.write_md(
            run_id, "30_phase_plan.md", self._format_phase_plan_md(phase_plan)
        )

        self._artifact.ensure_tasks_dir(run_id)
        for phase in phase_plan.get("phases", []):
            for task_dict in phase.get("tasks_detail", []):
                task_id = task_dict["task_id"]
                self._artifact.write_json(run_id, f"tasks/{task_id}.json", task_dict)
                self._artifact.write_md(
                    run_id, f"tasks/{task_id}.md", self._format_task_md(task_dict)
                )

        return phase_plan

    def parse_plan_response(self, response_text: str) -> dict:
        """将主 CLI 输出解析为结构化 phase_plan。"""
        json_str = self._extract_json(response_text)
        if json_str is None:
            raise ValueError("无法从响应中提取 JSON 格式的 phase plan")

        try:
            data = json.loads(json_str)
        except json.JSONDecodeError as e:
            raise ValueError(f"JSON 解析失败: {e}")

        return self._validate_plan(data)

    def _extract_json(self, text: str) -> str | None:
        """从文本中提取 JSON。"""
        match = re.search(r"```json\s*\n(.*?)\n```", text, re.DOTALL)
        if match:
            return match.group(1)

        match = re.search(r"```\s*\n(.*?)\n```", text, re.DOTALL)
        if match:
            return match.group(1)

        stripped = text.strip()
        if stripped.startswith("{"):
            return stripped

        return None

    def _validate_plan(self, data: dict) -> dict:
        """用 Pydantic 校验并标准化 phase_plan。"""
        plan = PhasePlan(**data)
        return plan.model_dump()

    def _build_planning_prompt(self, what: str, implement: str) -> str:
        return f"""你是一个 task planner。阅读以下需求文档和实现方案，将工作拆分为 phases 和 tasks。

## 需求 (what.md)
{what}

## 实现方案 (implement.md)
{implement}

## 输出格式
输出一个 JSON 对象，严格按以下格式：

```json
{{
  "phases": [
    {{
      "phase_id": "P01",
      "goal": "phase 目标（可独立验证）",
      "tasks": ["T01", "T02"],
      "tasks_detail": [
        {{
          "task_id": "T01",
          "phase_id": "P01",
          "goal": "task 目标",
          "owner_cli": "claude_code",
          "files": ["path/to/file1.py"],
          "dependencies": [],
          "plan_hint": "执行提示",
          "verify": ["pytest tests/"],
          "done_definition": ["条件1", "条件2"]
        }}
      ],
      "estimated_files": ["path/to/file1.py"],
      "dependencies": []
    }}
  ]
}}
```

规则：
- 每个 phase 的 goal 可独立验证
- 每个 task 的 files 不超过 5 个
- 每个 task 都有明确的 done_definition
- 每个 phase 包含 tasks_detail（完整 task 定义）
"""

    def _format_phase_plan_md(self, plan: dict) -> str:
        """将 phase_plan 格式化为 markdown。"""
        lines = ["# Phase Plan\n"]
        for phase in plan.get("phases", []):
            lines.append(f"## {phase['phase_id']}: {phase['goal']}")
            lines.append(f"Tasks: {', '.join(phase.get('tasks', []))}")
            if phase.get("dependencies"):
                lines.append(f"Dependencies: {', '.join(phase['dependencies'])}")
            lines.append("")
        return "\n".join(lines)

    def _format_task_md(self, task: dict) -> str:
        """将单个 task 格式化为 markdown。"""
        lines = [
            f"# {task['task_id']}: {task['goal']}\n",
            f"**Phase**: {task.get('phase_id', '')}",
            f"**Owner**: {task.get('owner_cli', 'claude_code')}",
            f"**Files**: {', '.join(task.get('files', []))}",
            "",
            "## Plan",
            task.get("plan_hint", ""),
            "",
            "## Done Definition",
        ]
        for d in task.get("done_definition", []):
            lines.append(f"- [ ] {d}")
        return "\n".join(lines)
