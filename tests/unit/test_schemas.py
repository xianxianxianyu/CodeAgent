from __future__ import annotations

import json
from datetime import datetime

import pytest
from pydantic import ValidationError

from orchestrator.schemas.agent import AgentConfig, AgentsConfig
from orchestrator.schemas.execution import ExecutionResult, VerifyResult
from orchestrator.schemas.meta import RunMeta, StatusTransition
from orchestrator.schemas.run_state import FixBugStage, RunState


class TestRunMeta:
    def test_create_basic(self):
        meta = RunMeta(
            run_id="2026-03-30-test",
            mode="fix_bug",
            project_root="/tmp/project",
            status="init",
        )
        assert meta.run_id == "2026-03-30-test"
        assert meta.mode == "fix_bug"
        assert meta.status == "init"
        assert meta.history == []

    def test_json_round_trip(self):
        meta = RunMeta(
            run_id="2026-03-30-test",
            mode="fix_bug",
            project_root="/tmp/project",
            status="init",
            history=[StatusTransition(from_state="INIT", to_state="BUG_UNDERSTAND", at=datetime.now())],
        )
        json_str = meta.model_dump_json()
        restored = RunMeta.model_validate_json(json_str)
        assert restored.run_id == meta.run_id
        assert len(restored.history) == 1
        assert restored.history[0].from_state == "INIT"

    def test_history_append_no_overwrite(self):
        meta = RunMeta(
            run_id="test",
            mode="fix_bug",
            project_root="/tmp",
            status="init",
        )
        meta.history.append(StatusTransition(from_state="INIT", to_state="BUG_UNDERSTAND", at=datetime.now()))
        meta.history.append(StatusTransition(from_state="BUG_UNDERSTAND", to_state="QUICK_PLAN", at=datetime.now()))
        assert len(meta.history) == 2

    def test_invalid_status(self):
        with pytest.raises(ValidationError):
            RunMeta(run_id="test", mode="fix_bug", project_root="/tmp", status="invalid")

    def test_invalid_mode(self):
        with pytest.raises(ValidationError):
            RunMeta(run_id="test", mode="unknown", project_root="/tmp", status="init")


class TestAgentConfig:
    def test_valid_acp_agent(self):
        agent = AgentConfig(
            id="claude_code",
            role="main",
            transport="acp",
            command="claude",
            args=["--acp"],
            strengths=["planning"],
            writable=True,
        )
        assert agent.id == "claude_code"
        assert agent.transport == "acp"

    def test_valid_cli_agent(self):
        agent = AgentConfig(
            id="test",
            role="secondary",
            transport="cli",
            command="echo",
        )
        assert agent.transport == "cli"

    def test_missing_id_fails(self):
        with pytest.raises(ValidationError):
            AgentConfig(role="main", transport="acp", command="claude")

    def test_missing_role_fails(self):
        with pytest.raises(ValidationError):
            AgentConfig(id="test", transport="acp", command="claude")

    def test_invalid_transport_fails(self):
        with pytest.raises(ValidationError):
            AgentConfig(id="test", role="main", transport="http", command="claude")

    def test_invalid_role_fails(self):
        with pytest.raises(ValidationError):
            AgentConfig(id="test", role="unknown", transport="acp", command="claude")

    def test_agents_config_multiple(self):
        config = AgentsConfig(
            agents=[
                AgentConfig(id="a", role="main", transport="cli", command="echo"),
                AgentConfig(id="b", role="secondary", transport="cli", command="cat"),
            ]
        )
        assert len(config.agents) == 2


class TestFixBugStage:
    def test_stage_values(self):
        assert FixBugStage.INIT == "INIT"
        assert FixBugStage.DONE == "DONE"

    def test_all_stages(self):
        stages = list(FixBugStage)
        assert len(stages) == 5


class TestRunState:
    def test_create(self):
        state = RunState(run_id="test", current_stage=FixBugStage.INIT)
        assert state.current_stage == FixBugStage.INIT
        assert state.artifacts == []


class TestExecutionResult:
    def test_success(self):
        result = ExecutionResult(
            task_id="t1",
            agent_id="claude",
            status="success",
            summary="Fixed the bug",
        )
        assert result.status == "success"
        assert result.error_message == ""

    def test_error_with_message(self):
        result = ExecutionResult(
            task_id="t1",
            agent_id="claude",
            status="error",
            error_message="Connection refused",
        )
        assert result.error_message == "Connection refused"

    def test_invalid_status(self):
        with pytest.raises(ValidationError):
            ExecutionResult(task_id="t1", agent_id="claude", status="unknown")

    def test_verify_result(self):
        vr = VerifyResult(command="pytest", status="passed", output="3 passed")
        assert vr.status == "passed"

    def test_json_round_trip(self):
        result = ExecutionResult(
            task_id="t1",
            agent_id="claude",
            status="success",
            changed_files=["a.py", "b.py"],
            summary="done",
        )
        json_str = result.model_dump_json()
        restored = ExecutionResult.model_validate_json(json_str)
        assert restored.changed_files == ["a.py", "b.py"]
