import pytest

from orchestrator.core.artifact import ArtifactManager
from orchestrator.core.synthesizer import CloseoutSynthesizer
from orchestrator.schemas.execution import ExecutionResult
from orchestrator.schemas.review import ReviewResult, ReviewIssue


@pytest.fixture
def tmp_base(tmp_path):
    return str(tmp_path / "runs")


@pytest.fixture
def artifact_mgr(tmp_base):
    return ArtifactManager(base_dir=tmp_base)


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


class TestCloseoutSynthesizer:
    def test_synthesize_basic(self, artifact_mgr):
        run_id = artifact_mgr.create_run("sdd", "test_project")
        artifact_mgr.write_json(run_id, "00_meta.json", {"user_request": "Build API"})
        artifact_mgr.write_md(run_id, "phases/P01_exec.md", "Phase 1 completed")

        mock_response = """## 总结：
API implementation completed successfully.
"""
        runner = MockRunner(mock_response)
        synthesizer = CloseoutSynthesizer(artifact_mgr, runner)

        result = synthesizer.synthesize(run_id, "claude_code")

        assert result.run_id == run_id
        assert len(result.completed_phases) == 1
        assert "API implementation" in result.summary
        assert len(runner.calls) == 1

    def test_synthesize_with_reviews(self, artifact_mgr):
        run_id = artifact_mgr.create_run("sdd", "test_project")
        artifact_mgr.write_json(run_id, "00_meta.json", {"user_request": "Build API"})
        artifact_mgr.write_md(run_id, "phases/P01_exec.md", "Done")

        review = ReviewResult(
            phase_id="P01",
            reviewer_cli="aider",
            summary="Good",
            must_fix=[ReviewIssue(issue="Fix bug", file="app.py")],
            confidence=0.8
        )
        artifact_mgr.write_json(run_id, "reviews/P01_secondary_review.json", review.model_dump())

        runner = MockRunner("## 总结：\nCompleted")
        synthesizer = CloseoutSynthesizer(artifact_mgr, runner)

        result = synthesizer.synthesize(run_id, "claude_code")

        assert result.overall_confidence == 0.8

    def test_collect_exec_records(self, artifact_mgr):
        run_id = artifact_mgr.create_run("sdd", "test_project")
        artifact_mgr.write_md(run_id, "phases/P01_exec.md", "Phase 1")
        artifact_mgr.write_md(run_id, "phases/P02_exec.md", "Phase 2")

        runner = MockRunner("")
        synthesizer = CloseoutSynthesizer(artifact_mgr, runner)

        records = synthesizer._collect_exec_records(run_id)

        assert len(records) == 2
        assert records[0]["phase_id"] in ["P01", "P02"]

    def test_collect_reviews(self, artifact_mgr):
        run_id = artifact_mgr.create_run("sdd", "test_project")

        review1 = ReviewResult(phase_id="P01", reviewer_cli="claude", summary="OK")
        artifact_mgr.write_json(run_id, "reviews/P01_secondary_review.json", review1.model_dump())

        runner = MockRunner("")
        synthesizer = CloseoutSynthesizer(artifact_mgr, runner)

        reviews = synthesizer._collect_reviews(run_id)

        assert len(reviews) == 1
        assert reviews[0].phase_id == "P01"

    def test_classify_issues(self, artifact_mgr):
        runner = MockRunner("")
        synthesizer = CloseoutSynthesizer(artifact_mgr, runner)

        reviews = [
            ReviewResult(
                phase_id="P01",
                reviewer_cli="claude",
                summary="OK",
                must_fix=[ReviewIssue(issue="Bug 1")],
                optional=[ReviewIssue(issue="Refactor")],
                ask_user=["Deploy?"]
            ),
            ReviewResult(
                phase_id="P02",
                reviewer_cli="aider",
                summary="OK",
                must_fix=[ReviewIssue(issue="Bug 2")],
                ask_user=["Deploy?"]
            )
        ]

        classified = synthesizer._classify_issues(reviews)

        assert len(classified["must_fix"]) == 2
        assert len(classified["optional"]) == 1
        assert len(classified["ask_user"]) == 1

    def test_synthesize_writes_artifacts(self, artifact_mgr):
        run_id = artifact_mgr.create_run("sdd", "test_project")
        artifact_mgr.write_json(run_id, "00_meta.json", {"user_request": "Test"})

        runner = MockRunner("## 总结：\nDone")
        synthesizer = CloseoutSynthesizer(artifact_mgr, runner)

        synthesizer.synthesize(run_id, "claude_code")

        assert artifact_mgr.exists(run_id, "90_closeout.json")
        assert artifact_mgr.exists(run_id, "90_closeout.md")

    def test_parse_closeout_no_summary(self, artifact_mgr):
        run_id = artifact_mgr.create_run("sdd", "test_project")

        runner = MockRunner("")
        synthesizer = CloseoutSynthesizer(artifact_mgr, runner)

        result = synthesizer.parse_closeout("random text", run_id, [], [])

        assert result.summary == "Closeout completed"
        assert result.overall_confidence == 0.5

    def test_calculate_overall_confidence(self, artifact_mgr):
        runner = MockRunner("")
        synthesizer = CloseoutSynthesizer(artifact_mgr, runner)

        reviews = [
            ReviewResult(phase_id="P01", reviewer_cli="c", summary="OK", confidence=0.8),
            ReviewResult(phase_id="P02", reviewer_cli="c", summary="OK", confidence=0.6)
        ]

        confidence = synthesizer._calculate_overall_confidence(reviews)
        assert confidence == 0.7
