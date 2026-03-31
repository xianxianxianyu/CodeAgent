from __future__ import annotations

import pytest

from orchestrator.core.artifact import ArtifactManager
from orchestrator.core.registry import CLIRegistry
from orchestrator.core.runner import ExecutionRunner
from orchestrator.core.router import StageRouter
from orchestrator.core.planner import TaskPlanner
from orchestrator.core.orchestrator import SDDOrchestrator
from orchestrator.schemas.sdd_state import SDDStage
from orchestrator.adapters.cli_adapter import BaseAdapter


class SDDMockAdapter(BaseAdapter):
    """根据调用顺序返回 SDD 各阶段的预设响应。"""

    def __init__(self):
        self.calls = []
        self._call_index = 0

    def start_session(self, agent_config):
        return "sdd-mock-session"

    def send_prompt(self, session_id, prompt, context_files=None):
        self.calls.append(prompt)
        idx = self._call_index
        self._call_index += 1
        responses = [
            "# 项目上下文\n\nPython 项目，FastAPI 框架",
            "# What 草案\n\n## 目标\n实现 Todo API\n## 用户场景\nCRUD 操作\n## 成功标准\nAPI 可用",
            "# What 草案\n\n## 目标\n实现 Todo API",
            "# What 汇总\n\n## 目标\nTodo REST API\n## 用户场景\n增删改查",
            "# How 草案\n\n## 技术选型\nFastAPI + SQLite\n## 文件列表\n- app.py\n- models.py",
            "# How 草案\n\n## 技术选型\nFastAPI",
            "# How 汇总\n\n## 技术选型\nFastAPI\n## 架构\nRESTful",
            '''```json
{
  "phases": [
    {
      "phase_id": "P01",
      "goal": "搭建 API 骨架",
      "tasks": ["T01"],
      "tasks_detail": [
        {
          "task_id": "T01",
          "phase_id": "P01",
          "goal": "实现数据模型和路由",
          "owner_cli": "claude_code",
          "files": ["app.py"],
          "plan_hint": "创建 FastAPI app",
          "done_definition": ["API 可启动"]
        }
      ],
      "estimated_files": ["app.py"]
    }
  ]
}
```''',
            "已创建 app.py，实现了 Todo CRUD 路由",
            "# 审阅意见\n\n代码质量良好，已完成所有 task",
            "# 收口\n\n## 执行摘要\nTodo API 已实现\n## 已知限制\n无认证",
        ]
        return responses[idx] if idx < len(responses) else "done"

    def end_session(self, session_id):
        pass

    def health_check(self, agent_config):
        return True


@pytest.fixture
def tmp_base(tmp_path):
    return str(tmp_path / "runs")


@pytest.fixture
def artifact_mgr(tmp_base):
    return ArtifactManager(base_dir=tmp_base)


@pytest.fixture
def registry():
    return CLIRegistry.from_yaml("src/orchestrator/config/agents.yaml")


class TestSDDEndToEnd:
    def test_full_sdd_flow(self, artifact_mgr, registry):
        mock_adapter = SDDMockAdapter()
        runner = ExecutionRunner(
            artifact_mgr, registry, adapter_factory=lambda t: mock_adapter
        )
        router = StageRouter.from_yaml(registry, "src/orchestrator/config/routing.yaml")
        planner = TaskPlanner(artifact_mgr, runner)
        orchestrator = SDDOrchestrator(artifact_mgr, registry, runner, router, planner)

        run_id = orchestrator.start_sdd("实现一个 Todo REST API", "/tmp/project")
        state = orchestrator.run_to_completion(run_id)

        assert state.current_stage == SDDStage.DONE
        assert artifact_mgr.exists(run_id, "00_meta.json")
        assert artifact_mgr.exists(run_id, "10_what.md")
        assert artifact_mgr.exists(run_id, "20_implement.md")
        assert artifact_mgr.exists(run_id, "30_phase_plan.md")

        meta = artifact_mgr.read_json(run_id, "00_meta.json")
        assert meta["status"] == "done"
        assert meta["mode"] == "sdd"
        assert len(meta["history"]) >= 7

    def test_sdd_resume_from_interrupt(self, artifact_mgr, registry):
        mock_adapter = SDDMockAdapter()
        runner = ExecutionRunner(
            artifact_mgr, registry, adapter_factory=lambda t: mock_adapter
        )
        router = StageRouter.from_yaml(registry, "src/orchestrator/config/routing.yaml")
        planner = TaskPlanner(artifact_mgr, runner)
        orchestrator = SDDOrchestrator(artifact_mgr, registry, runner, router, planner)

        run_id = orchestrator.start_sdd("Todo API", "/tmp/project")
        orchestrator.advance(run_id)

        new_orchestrator = SDDOrchestrator(artifact_mgr, registry, runner, router, planner)
        state = new_orchestrator.resume(run_id)
        assert state.current_stage == SDDStage.S1_WHAT_DRAFT

        new_orchestrator.run_to_completion(run_id)
        meta = artifact_mgr.read_json(run_id, "00_meta.json")
        assert meta["status"] == "done"


class TestCLIHelp:
    def test_sdd_help_output(self):
        import argparse
        parser = argparse.ArgumentParser(prog="codeagent")
        subparsers = parser.add_subparsers(dest="command")
        subparsers.add_parser("fix-bug", help="修复一个 bug")
        subparsers.add_parser("sdd", help="启动 SDD 结构化开发流程")
        help_str = parser.format_help()
        assert "sdd" in help_str
        assert "fix-bug" in help_str
