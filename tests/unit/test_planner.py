from __future__ import annotations

import json

import pytest

from orchestrator.core.artifact import ArtifactManager
from orchestrator.core.runner import ExecutionRunner
from orchestrator.core.planner import TaskPlanner
from orchestrator.core.registry import CLIRegistry
from orchestrator.adapters.cli_adapter import BaseAdapter
from orchestrator.schemas.execution import ExecutionResult


class MockAdapter(BaseAdapter):
    def __init__(self, response: str = "mock"):
        self.response = response

    def start_session(self, agent_config):
        return "mock-session"

    def send_prompt(self, session_id, prompt, context_files=None):
        return self.response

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
def runner(artifact_mgr, registry):
    return ExecutionRunner(
        artifact_mgr=artifact_mgr,
        registry=registry,
        adapter_factory=lambda t: MockAdapter(),
    )


@pytest.fixture
def planner(artifact_mgr, runner):
    return TaskPlanner(artifact_mgr, runner)


class TestExtractJson:
    def test_extract_json_block(self, planner):
        text = """Here is the plan:
```json
{"phases": []}
```
"""
        result = planner._extract_json(text)
        assert result == '{"phases": []}'

    def test_extract_plain_code_block(self, planner):
        text = """```
{"phases": []}
```"""
        result = planner._extract_json(text)
        assert result == '{"phases": []}'

    def test_extract_bare_json(self, planner):
        text = '{"phases": []}'
        result = planner._extract_json(text)
        assert result == '{"phases": []}'

    def test_no_json_returns_none(self, planner):
        text = "No JSON here"
        result = planner._extract_json(text)
        assert result is None


class TestParsePlanResponse:
    def test_parse_valid_json(self, planner):
        response = """```json
{
  "phases": [
    {
      "phase_id": "P01",
      "goal": "test",
      "tasks": ["T01"]
    }
  ]
}
```"""
        result = planner.parse_plan_response(response)
        assert len(result["phases"]) == 1
        assert result["phases"][0]["phase_id"] == "P01"

    def test_parse_invalid_json_raises(self, planner):
        response = "```json\n{invalid}\n```"
        with pytest.raises(ValueError) as exc:
            planner.parse_plan_response(response)
        assert "JSON 解析失败" in str(exc.value)

    def test_no_json_raises(self, planner):
        response = "No JSON here"
        with pytest.raises(ValueError) as exc:
            planner.parse_plan_response(response)
        assert "无法从响应中提取" in str(exc.value)


class TestBuildPhasePlan:
    def test_creates_phase_plan_files(self, artifact_mgr, registry, planner):
        run_id = artifact_mgr.create_run("sdd", "test-plan")
        artifact_mgr.write_md(run_id, "10_what.md", "Build a Todo API")
        artifact_mgr.write_md(run_id, "20_implement.md", "Use FastAPI")

        mock_response = """```json
{
  "phases": [
    {
      "phase_id": "P01",
      "goal": "Setup API",
      "tasks": ["T01"],
      "tasks_detail": [
        {
          "task_id": "T01",
          "phase_id": "P01",
          "goal": "Create app.py",
          "owner_cli": "claude_code",
          "files": ["app.py"],
          "done_definition": ["API starts"]
        }
      ]
    }
  ]
}
```"""
        mock_adapter = MockAdapter(response=mock_response)
        runner = ExecutionRunner(
            artifact_mgr=artifact_mgr,
            registry=registry,
            adapter_factory=lambda t: mock_adapter,
        )
        planner = TaskPlanner(artifact_mgr, runner)

        result = planner.build_phase_plan(run_id, "claude_code")

        assert artifact_mgr.exists(run_id, "30_phase_plan.json")
        assert artifact_mgr.exists(run_id, "30_phase_plan.md")
        assert artifact_mgr.exists(run_id, "tasks/T01.json")
        assert artifact_mgr.exists(run_id, "tasks/T01.md")

        plan_data = artifact_mgr.read_json(run_id, "30_phase_plan.json")
        assert len(plan_data["phases"]) == 1
        assert plan_data["phases"][0]["phase_id"] == "P01"

    def test_task_files_have_correct_structure(self, artifact_mgr, registry):
        run_id = artifact_mgr.create_run("sdd", "test-task-struct")
        artifact_mgr.write_md(run_id, "10_what.md", "Test")
        artifact_mgr.write_md(run_id, "20_implement.md", "Test")

        mock_response = """```json
{
  "phases": [
    {
      "phase_id": "P01",
      "goal": "Test phase",
      "tasks": ["T01"],
      "tasks_detail": [
        {
          "task_id": "T01",
          "phase_id": "P01",
          "goal": "Test task",
          "files": ["test.py"],
          "done_definition": ["Done"]
        }
      ]
    }
  ]
}
```"""
        mock_adapter = MockAdapter(response=mock_response)
        runner = ExecutionRunner(
            artifact_mgr=artifact_mgr,
            registry=registry,
            adapter_factory=lambda t: mock_adapter,
        )
        planner = TaskPlanner(artifact_mgr, runner)

        planner.build_phase_plan(run_id, "claude_code")

        task_data = artifact_mgr.read_json(run_id, "tasks/T01.json")
        assert task_data["task_id"] == "T01"
        assert task_data["phase_id"] == "P01"
        assert task_data["goal"] == "Test task"
        assert "files" in task_data
        assert "done_definition" in task_data
