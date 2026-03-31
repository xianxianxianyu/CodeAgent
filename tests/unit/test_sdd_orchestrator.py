from __future__ import annotations

import pytest

from orchestrator.core.artifact import ArtifactManager
from orchestrator.core.registry import CLIRegistry
from orchestrator.core.runner import ExecutionRunner
from orchestrator.core.router import StageRouter
from orchestrator.core.planner import TaskPlanner
from orchestrator.core.orchestrator import SDDOrchestrator
from orchestrator.schemas.sdd_state import SDDStage
from orchestrator.schemas.routing import RoutingConfig, StageRule
from orchestrator.adapters.cli_adapter import BaseAdapter


class MockAdapter(BaseAdapter):
    def __init__(self):
        self.calls = []
        self._call_index = 0

    def start_session(self, agent_config):
        return "mock-session"

    def send_prompt(self, session_id, prompt, context_files=None):
        self.calls.append(prompt)
        idx = self._call_index
        self._call_index += 1
        responses = [
            "# 项目上下文\n\nPython 项目",
            "# What 草案\n\n## 目标\n实现功能",
            "# What 汇总\n\n## 目标\nTodo API",
            "# How 草案\n\n## 技术选型\nFastAPI",
            "# How 汇总\n\n## 架构\nRESTful",
            '''```json
{"phases": [{"phase_id": "P01", "goal": "Setup", "tasks": ["T01"], "tasks_detail": [{"task_id": "T01", "phase_id": "P01", "goal": "Create app", "files": ["app.py"], "done_definition": ["Done"]}]}]}
```''',
            "已创建 app.py",
            "# 审阅\n\n质量良好",
            "# 收口\n\n已完成",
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


@pytest.fixture
def routing_config():
    return RoutingConfig(
        stage_rules={
            "S1_WHAT_DRAFT": StageRule(proposal_agents=["main", "secondary"], summarizer="main"),
            "S2_HOW_DRAFT": StageRule(proposal_agents=["main", "secondary"], summarizer="main"),
            "S5_PHASE_REVIEW": StageRule(reviewer_agents=["secondary"]),
        },
        task_routing={}
    )


@pytest.fixture
def router(registry, routing_config):
    return StageRouter(registry, routing_config)


@pytest.fixture
def mock_adapter():
    return MockAdapter()


@pytest.fixture
def runner(artifact_mgr, registry, mock_adapter):
    return ExecutionRunner(
        artifact_mgr=artifact_mgr,
        registry=registry,
        adapter_factory=lambda t: mock_adapter,
    )


@pytest.fixture
def planner(artifact_mgr, runner):
    return TaskPlanner(artifact_mgr, runner)


@pytest.fixture
def orchestrator(artifact_mgr, registry, runner, router, planner):
    return SDDOrchestrator(artifact_mgr, registry, runner, router, planner)


class TestStartSDD:
    def test_creates_run_and_advances_to_s0(self, orchestrator, artifact_mgr):
        run_id = orchestrator.start_sdd("Build Todo API", "/tmp/project")
        
        assert artifact_mgr.exists(run_id, "00_meta.json")
        assert artifact_mgr.exists(run_id, "00_context.md")
        
        meta = artifact_mgr.read_json(run_id, "00_meta.json")
        assert meta["mode"] == "sdd"
        assert meta["user_request"] == "Build Todo API"
        
        state = orchestrator.get_state(run_id)
        assert state.current_stage == SDDStage.S0_BASE_CONTEXT


class TestAdvance:
    def test_advance_from_s0_to_s1(self, orchestrator, artifact_mgr):
        run_id = orchestrator.start_sdd("Test", "/tmp")
        orchestrator.advance(run_id)
        
        assert artifact_mgr.exists(run_id, "10_what.md")
        state = orchestrator.get_state(run_id)
        assert state.current_stage == SDDStage.S1_WHAT_DRAFT

    def test_advance_done_raises(self, orchestrator, artifact_mgr):
        run_id = artifact_mgr.create_run("sdd", "test")
        artifact_mgr.update_status(run_id, "done")
        
        with pytest.raises(RuntimeError) as exc:
            orchestrator.advance(run_id)
        assert "already completed" in str(exc.value)


class TestInferStage:
    def test_infer_init(self, orchestrator, artifact_mgr):
        run_id = artifact_mgr.create_run("sdd", "test")
        stage = orchestrator._infer_stage(run_id)
        assert stage == SDDStage.INIT

    def test_infer_s0(self, orchestrator, artifact_mgr):
        run_id = artifact_mgr.create_run("sdd", "test")
        artifact_mgr.write_md(run_id, "00_context.md", "context")
        stage = orchestrator._infer_stage(run_id)
        assert stage == SDDStage.S0_BASE_CONTEXT

    def test_infer_done(self, orchestrator, artifact_mgr):
        run_id = artifact_mgr.create_run("sdd", "test")
        artifact_mgr.update_status(run_id, "done")
        stage = orchestrator._infer_stage(run_id)
        assert stage == SDDStage.DONE


class TestResume:
    def test_resume_from_s1(self, orchestrator, artifact_mgr):
        run_id = artifact_mgr.create_run("sdd", "test")
        artifact_mgr.write_md(run_id, "00_context.md", "ctx")
        artifact_mgr.write_md(run_id, "10_what.md", "what")
        
        state = orchestrator.resume(run_id)
        assert state.current_stage == SDDStage.S1_WHAT_DRAFT

    def test_resume_done_raises(self, orchestrator, artifact_mgr):
        run_id = artifact_mgr.create_run("sdd", "test")
        artifact_mgr.update_status(run_id, "done")
        
        with pytest.raises(RuntimeError):
            orchestrator.resume(run_id)
