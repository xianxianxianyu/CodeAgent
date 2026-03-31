import pytest

from orchestrator.core.artifact import ArtifactManager
from orchestrator.core.parallel import TaskDependencyAnalyzer, ParallelTaskExecutor
from orchestrator.core.runner import ExecutionRunner
from orchestrator.core.registry import CLIRegistry
from orchestrator.schemas.execution import ExecutionResult


@pytest.fixture
def tmp_base(tmp_path):
    return str(tmp_path / "runs")


@pytest.fixture
def artifact_mgr(tmp_base):
    return ArtifactManager(base_dir=tmp_base)


@pytest.fixture
def registry():
    return CLIRegistry.from_yaml("src/orchestrator/config/agents.yaml")


class MockRunner:
    def __init__(self):
        self.calls = []

    def run_task(self, run_id, task_id, agent_id, prompt):
        self.calls.append((run_id, task_id, agent_id))
        return ExecutionResult(
            task_id=task_id,
            agent_id=agent_id,
            status="success",
            summary=f"Task {task_id} completed"
        )


class TestTaskDependencyAnalyzer:
    def test_analyze_phase_tasks_basic(self, artifact_mgr):
        run_id = artifact_mgr.create_run("sdd", "test")
        artifact_mgr.write_json(run_id, "30_phase_plan.json", {
            "phases": [
                {
                    "phase_id": "P01",
                    "tasks_detail": [
                        {"task_id": "T01", "files": ["app.py"]},
                        {"task_id": "T02", "files": ["utils.py"]}
                    ]
                }
            ]
        })

        analyzer = TaskDependencyAnalyzer(artifact_mgr)
        result = analyzer.analyze_phase_tasks(run_id, "P01")

        assert len(result["parallel_groups"]) > 0

    def test_analyze_phase_tasks_file_conflict(self, artifact_mgr):
        run_id = artifact_mgr.create_run("sdd", "test")
        artifact_mgr.write_json(run_id, "30_phase_plan.json", {
            "phases": [
                {
                    "phase_id": "P01",
                    "tasks_detail": [
                        {"task_id": "T01", "files": ["app.py"]},
                        {"task_id": "T02", "files": ["app.py"]}
                    ]
                }
            ]
        })

        analyzer = TaskDependencyAnalyzer(artifact_mgr)
        result = analyzer.analyze_phase_tasks(run_id, "P01")

        assert len(result["parallel_groups"]) == 2

    def test_analyze_phase_tasks_no_plan(self, artifact_mgr):
        run_id = artifact_mgr.create_run("sdd", "test")

        analyzer = TaskDependencyAnalyzer(artifact_mgr)
        result = analyzer.analyze_phase_tasks(run_id, "P01")

        assert result["parallel_groups"] == []


class TestParallelTaskExecutor:
    def test_execute_task_group(self, artifact_mgr):
        runner = MockRunner()
        executor = ParallelTaskExecutor(runner, max_workers=2)

        run_id = artifact_mgr.create_run("sdd", "test")
        task_ids = ["T01", "T02"]
        agent_assignments = {"T01": "claude_code", "T02": "aider"}

        results = executor.execute_task_group(
            run_id,
            task_ids,
            agent_assignments,
            lambda tid: f"Do {tid}"
        )

        assert len(results) == 2
        assert "T01" in results
        assert "T02" in results
        assert len(runner.calls) == 2
