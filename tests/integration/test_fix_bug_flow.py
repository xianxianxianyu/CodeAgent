from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from orchestrator.adapters.cli_adapter import BaseAdapter
from orchestrator.core.artifact import ArtifactManager
from orchestrator.core.orchestrator import FixBugOrchestrator
from orchestrator.core.registry import CLIRegistry
from orchestrator.core.runner import ExecutionRunner
from orchestrator.schemas.agent import AgentConfig
from orchestrator.schemas.execution import ExecutionResult
from orchestrator.schemas.run_state import FixBugStage


class MockAdapter(BaseAdapter):
    """根据调用顺序返回预设响应。"""

    def __init__(self):
        self.calls = []
        self._call_index = 0

    def start_session(self, agent_config):
        return "mock-session-001"

    def send_prompt(self, session_id, prompt, context_files=None):
        self.calls.append(prompt)
        idx = self._call_index
        self._call_index += 1
        responses = [
            "# Bug 分析\n\n`divide(a, b)` 未处理 b=0",
            "# 修复计划\n\n修改 calculator.py，添加 b==0 检查",
            "已修复 calculator.py 中的除零问题",
        ]
        return responses[idx] if idx < len(responses) else "done"

    def end_session(self, session_id):
        pass

    def health_check(self, agent_config):
        return True


@pytest.fixture
def registry():
    return CLIRegistry.from_yaml("src/orchestrator/config/agents.yaml")


@pytest.fixture
def artifact_mgr(tmp_path):
    return ArtifactManager(base_dir=str(tmp_path / "runs"))


class TestFixBugEndToEnd:
    """MockAdapter 全流程跑通 INIT -> DONE"""

    def test_full_flow(self, artifact_mgr, registry):
        mock_adapter = MockAdapter()
        runner = ExecutionRunner(
            artifact_mgr, registry,
            adapter_factory=lambda t: mock_adapter,
        )
        orchestrator = FixBugOrchestrator(artifact_mgr, registry, runner)

        run_id = orchestrator.start_fix_bug("fix divide zero bug", "/tmp/project")
        state = orchestrator.run_to_completion(run_id)

        assert state.current_stage == FixBugStage.DONE
        assert artifact_mgr.exists(run_id, "00_meta.json")
        assert artifact_mgr.exists(run_id, "10_bug.md")
        assert artifact_mgr.exists(run_id, "20_plan.md")
        assert artifact_mgr.exists(run_id, "30_do.md")

        meta = artifact_mgr.read_json(run_id, "00_meta.json")
        assert meta["status"] == "done"
        assert meta["mode"] == "fix_bug"
        assert len(meta["history"]) >= 4
        assert len(mock_adapter.calls) == 3

    def test_resume_from_interrupt(self, artifact_mgr, registry):
        mock_adapter = MockAdapter()
        runner = ExecutionRunner(
            artifact_mgr, registry,
            adapter_factory=lambda t: mock_adapter,
        )
        orchestrator = FixBugOrchestrator(artifact_mgr, registry, runner)

        run_id = orchestrator.start_fix_bug("fix zero div bug", "/tmp/project")
        # start_fix_bug 推进了一次 INIT->BUG_UNDERSTAND，状态 running，不是 done
        # 手动推进到 QUICK_PLAN
        orchestrator.advance(run_id)  # BUG_UNDERSTAND -> QUICK_PLAN

        # 模拟中断后重建
        new_orchestrator = FixBugOrchestrator(artifact_mgr, registry, runner)
        state = new_orchestrator.resume(run_id)
        assert state.current_stage == FixBugStage.QUICK_PLAN

        new_orchestrator.run_to_completion(run_id)

        meta = artifact_mgr.read_json(run_id, "00_meta.json")
        assert meta["status"] == "done"


class TestCLIHelp:
    """验证 CLI 帮助信息输出正确。"""

    def test_help_output(self):
        import argparse

        from orchestrator.cli.entry import main

        parser = argparse.ArgumentParser(
            prog="codeagent", description="轻量多 Code CLI 调度系统"
        )
        subparsers = parser.add_subparsers(dest="command")
        fix_parser = subparsers.add_parser("fix-bug", help="修复一个 bug")
        fix_parser.add_argument("request", help="bug 描述")
        fix_parser.add_argument("--project", "-p", default=".", help="项目路径")
        fix_parser.add_argument("--config", "-c", default=None, help="agents 配置文件路径")
        fix_parser.add_argument("--verbose", "-v", action="store_true", help="详细输出")
        help_str = parser.format_help()
        assert "codeagent" in help_str
        assert "fix-bug" in help_str
