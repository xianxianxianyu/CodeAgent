# Task 3：Task Planner

## 主体

实现 `src/orchestrator/core/planner.py` — S3 阶段的执行器。读取 `what.md` + `implement.md`，通过主 CLI 生成 phase plan 和 task 文件。

## 依赖

- M1 Task 2（ArtifactManager）
- M1 Task 5（ExecutionRunner）
- M2 Task 0（PhasePlan, PhaseDef, TaskDef schemas）
- M2 Task 1（ArtifactManager SDD 扩展：ensure_tasks_dir）

## 任务

### 3.1 实现 `TaskPlanner` 类

```python
import json
import re
from orchestrator.core.artifact import ArtifactManager
from orchestrator.core.runner import ExecutionRunner
from orchestrator.schemas.task_def import PhasePlan, PhaseDef, TaskDef


class TaskPlanner:
    def __init__(self, artifact_mgr: ArtifactManager, runner: ExecutionRunner):
        self._artifact = artifact_mgr
        self._runner = runner

    def build_phase_plan(self, run_id: str, main_cli: str) -> dict:
        """
        让主 CLI 根据 what + implement 拆分 phase。
        返回解析后的 phase_plan dict。
        """
        # 1. 读取工件
        what_content = self._artifact.read(run_id, "10_what.md")
        implement_content = self._artifact.read(run_id, "20_implement.md")

        # 2. 构造 prompt
        prompt = self._build_planning_prompt(what_content, implement_content)

        # 3. 调用主 CLI
        result = self._runner.run_task(
            run_id, "planning", main_cli, prompt
        )

        # 4. 解析响应
        phase_plan = self.parse_plan_response(result.summary)

        # 5. 写入工件
        self._artifact.write_json(run_id, "30_phase_plan.json", phase_plan)
        self._artifact.write_md(
            run_id, "30_phase_plan.md",
            self._format_phase_plan_md(phase_plan)
        )

        # 6. 为每个 task 写文件
        self._artifact.ensure_tasks_dir(run_id)
        for phase in phase_plan.get("phases", []):
            for task_dict in phase.get("tasks_detail", []):
                task_id = task_dict["task_id"]
                self._artifact.write_json(
                    run_id, f"tasks/{task_id}.json", task_dict
                )
                self._artifact.write_md(
                    run_id, f"tasks/{task_id}.md",
                    self._format_task_md(task_dict)
                )

        return phase_plan

    def parse_plan_response(self, response_text: str) -> dict:
        """
        将主 CLI 输出解析为结构化 phase_plan。
        尝试从响应中提取 JSON（支持 ```json 代码块包裹）。
        解析失败时抛出 ValueError。
        """
        # 尝试提取 JSON 块
        json_str = self._extract_json(response_text)
        if json_str is None:
            raise ValueError("无法从响应中提取 JSON 格式的 phase plan")

        try:
            data = json.loads(json_str)
        except json.JSONDecodeError as e:
            raise ValueError(f"JSON 解析失败: {e}")

        # 用 Pydantic 校验
        validated = self._validate_plan(data)
        return validated

    def _extract_json(self, text: str) -> str | None:
        """从文本中提取 JSON，支持 ```json 代码块。"""
        # 尝试 ```json ... ``` 格式
        match = re.search(r"```json\s*\n(.*?)\n```", text, re.DOTALL)
        if match:
            return match.group(1)

        # 尝试 ``` ... ``` 格式
        match = re.search(r"```\s*\n(.*?)\n```", text, re.DOTALL)
        if match:
            return match.group(1)

        # 尝试直接是 JSON（以 { 开头）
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
```

## 方向

- Planner 只负责 S3 阶段的 task 拆分，不做执行
- JSON 解析容错：支持 ```json 包裹、裸 JSON、解析失败报错
- 每个 task 同时写 `.json`（机器可读）和 `.md`（人可读）
- PhasePlan 和 TaskDef 用 Pydantic 校验，确保结构正确
- 空需求或简单需求也能生成至少 1 phase + 1 task

## 参考开源项目

| 项目 | 参考点 | 文件 |
|------|--------|------|
| Spec Kit | Task 模板系统 | `templates/tasks-template.md` — task 格式定义 |
| Spec Kit | 4 级模板优先级 | `src/specify_cli/presets.py` — PresetResolver |
| Cline | Deep Planning 4 步 | `src/core/prompts/commands/deep-planning/variants/generic.ts` |

## 验收条件

- [ ] `build_phase_plan` 输入 run_id + main_cli，输出 phase_plan dict
- [ ] 自动写入 `30_phase_plan.json` + `30_phase_plan.md`
- [ ] 自动写入 `tasks/T01.json` + `tasks/T01.md`（每个 task 一对）
- [ ] `parse_plan_response` 正确解析 ```json 包裹的响应
- [ ] `parse_plan_response` 正确解析裸 JSON 响应
- [ ] `parse_plan_response` 解析失败时抛出 ValueError
- [ ] 每个 task 有 task_id、goal、owner_cli、files、done_definition
- [ ] Pydantic 校验确保 phase_plan 结构正确
- [ ] 单元测试覆盖率 > 90%，测试文件：`tests/unit/test_planner.py`
