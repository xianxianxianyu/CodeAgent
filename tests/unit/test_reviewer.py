import pytest

from orchestrator.core.artifact import ArtifactManager
from orchestrator.core.reviewer import PhaseReviewer
from orchestrator.core.runner import ExecutionRunner
from orchestrator.core.registry import CLIRegistry
from orchestrator.schemas.execution import ExecutionResult
from orchestrator.schemas.review import ReviewResult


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
    def __init__(self, response: str):
        self.response = response
        self.calls = []

    def run_task(self, run_id, task_id, agent_id, prompt):
        self.calls.append((run_id, task_id, agent_id, prompt))
        return ExecutionResult(
            task_id=task_id,
            agent_id=agent_id,
            status="success",
            summary=self.response
        )


class TestPhaseReviewer:
    def test_review_phase_basic(self, artifact_mgr):
        run_id = artifact_mgr.create_run("sdd", "test_project")
        artifact_mgr.write_md(run_id, "phases/P01_exec.md", "Task completed successfully")

        mock_response = """### summary
Phase looks good

### must_fix

### optional

### ask_user

### confidence
0.8
"""
        runner = MockRunner(mock_response)
        reviewer = PhaseReviewer(artifact_mgr, runner)

        result = reviewer.review_phase(run_id, "P01", "claude_code")

        assert result.phase_id == "P01"
        assert result.reviewer_cli == "claude_code"
        assert "Phase looks good" in result.summary
        assert result.confidence == 0.8
        assert len(runner.calls) == 1

    def test_review_phase_with_issues(self, artifact_mgr):
        run_id = artifact_mgr.create_run("sdd", "test_project")
        artifact_mgr.write_md(run_id, "phases/P01_exec.md", "Completed")

        mock_response = """### summary
Found some issues

### must_fix
- issue: Missing error handling
  file: app.py
  suggestion: Add try-catch

### optional
- issue: Could refactor
  file: utils.py

### ask_user
- Should we add logging?

### confidence
0.6
"""
        runner = MockRunner(mock_response)
        reviewer = PhaseReviewer(artifact_mgr, runner)

        result = reviewer.review_phase(run_id, "P01", "aider")

        assert len(result.must_fix) == 1
        assert result.must_fix[0].issue == "Missing error handling"
        assert result.must_fix[0].file == "app.py"
        assert result.must_fix[0].suggestion == "Add try-catch"

        assert len(result.optional) == 1
        assert result.optional[0].issue == "Could refactor"

        assert len(result.ask_user) == 1
        assert result.confidence == 0.6

    def test_review_writes_artifacts(self, artifact_mgr):
        run_id = artifact_mgr.create_run("sdd", "test_project")
        artifact_mgr.write_md(run_id, "phases/P01_exec.md", "Done")

        mock_response = """### summary
Review done

### confidence
0.7
"""
        runner = MockRunner(mock_response)
        reviewer = PhaseReviewer(artifact_mgr, runner)

        reviewer.review_phase(run_id, "P01", "claude_code")

        assert artifact_mgr.exists(run_id, "reviews/P01_secondary_review.json")
        assert artifact_mgr.exists(run_id, "reviews/P01_secondary_review.md")

    def test_parse_review_malformed(self, artifact_mgr):
        runner = MockRunner("")
        reviewer = PhaseReviewer(artifact_mgr, runner)

        result = reviewer.parse_review("random text", "P01", "claude_code")

        assert result.phase_id == "P01"
        assert result.summary == "Review completed"
        assert result.confidence == 0.5
        assert len(result.must_fix) == 0

    def test_parse_review_invalid_confidence(self, artifact_mgr):
        runner = MockRunner("")
        reviewer = PhaseReviewer(artifact_mgr, runner)

        response = """### summary
Test

### confidence
invalid
"""
        result = reviewer.parse_review(response, "P01", "claude_code")
        assert result.confidence == 0.5

    def test_build_review_context_with_tasks(self, artifact_mgr):
        run_id = artifact_mgr.create_run("sdd", "test_project")
        artifact_mgr.write_md(run_id, "phases/P01_exec.md", "Executed")
        artifact_mgr.write_json(run_id, "30_phase_plan.json", {
            "phases": [
                {
                    "phase_id": "P01",
                    "tasks": ["T01", "T02"]
                }
            ]
        })
        artifact_mgr.write_json(run_id, "tasks/T01.json", {"goal": "Implement feature"})

        runner = MockRunner("test")
        reviewer = PhaseReviewer(artifact_mgr, runner)

        context = reviewer._build_review_context(run_id, "P01")

        assert "P01" in context
        assert "T01: Implement feature" in context

    def test_review_phase_missing_exec_record(self, artifact_mgr):
        run_id = artifact_mgr.create_run("sdd", "test_project")

        runner = MockRunner("### summary\nOK\n### confidence\n0.5")
        reviewer = PhaseReviewer(artifact_mgr, runner)

        result = reviewer.review_phase(run_id, "P01", "claude_code")

        assert result.phase_id == "P01"
        assert result.confidence == 0.5
