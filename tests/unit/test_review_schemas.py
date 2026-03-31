import pytest

from orchestrator.schemas.review import ReviewIssue, ReviewResult
from orchestrator.schemas.closeout import AdoptedReview, DeferredIssue, CloseoutResult


class TestReviewSchemas:
    def test_review_issue_minimal(self):
        issue = ReviewIssue(issue="Missing error handling")
        assert issue.issue == "Missing error handling"
        assert issue.file == ""
        assert issue.suggestion == ""

    def test_review_issue_full(self):
        issue = ReviewIssue(
            issue="Type annotation missing",
            file="app.py",
            suggestion="Add return type hint"
        )
        assert issue.issue == "Type annotation missing"
        assert issue.file == "app.py"
        assert issue.suggestion == "Add return type hint"

    def test_review_result_minimal(self):
        result = ReviewResult(
            phase_id="P01",
            reviewer_cli="claude_code",
            summary="Review completed"
        )
        assert result.phase_id == "P01"
        assert result.reviewer_cli == "claude_code"
        assert result.summary == "Review completed"
        assert result.must_fix == []
        assert result.optional == []
        assert result.ask_user == []
        assert result.confidence == 0.5
        assert result.reviewed_files == []

    def test_review_result_full(self):
        result = ReviewResult(
            phase_id="P02",
            reviewer_cli="aider",
            summary="Found 2 issues",
            must_fix=[ReviewIssue(issue="Bug in logic", file="main.py")],
            optional=[ReviewIssue(issue="Could refactor", file="utils.py")],
            ask_user=["Should we add logging?"],
            confidence=0.8,
            reviewed_files=["main.py", "utils.py"]
        )
        assert len(result.must_fix) == 1
        assert len(result.optional) == 1
        assert len(result.ask_user) == 1
        assert result.confidence == 0.8

    def test_review_result_json_serialization(self):
        result = ReviewResult(
            phase_id="P01",
            reviewer_cli="claude_code",
            summary="Test",
            must_fix=[ReviewIssue(issue="Fix this", file="a.py")]
        )
        data = result.model_dump()
        assert data["phase_id"] == "P01"
        assert len(data["must_fix"]) == 1

        restored = ReviewResult(**data)
        assert restored.phase_id == "P01"
        assert len(restored.must_fix) == 1


class TestCloseoutSchemas:
    def test_adopted_review(self):
        adopted = AdoptedReview(
            phase="P01",
            issue="Missing tests",
            action="Added unit tests"
        )
        assert adopted.phase == "P01"
        assert adopted.issue == "Missing tests"
        assert adopted.action == "Added unit tests"

    def test_deferred_issue_default(self):
        deferred = DeferredIssue(
            phase="P02",
            issue="Performance optimization"
        )
        assert deferred.suggested_phase == "next_sprint"

    def test_deferred_issue_custom(self):
        deferred = DeferredIssue(
            phase="P02",
            issue="Refactoring",
            suggested_phase="P05"
        )
        assert deferred.suggested_phase == "P05"

    def test_closeout_result_minimal(self):
        result = CloseoutResult(
            run_id="run_123",
            completed_phases=["P01", "P02"],
            total_tasks=5,
            completed_tasks=5,
            summary="All tasks completed"
        )
        assert result.run_id == "run_123"
        assert len(result.completed_phases) == 2
        assert result.total_tasks == 5
        assert result.completed_tasks == 5
        assert result.overall_confidence == 0.5

    def test_closeout_result_full(self):
        result = CloseoutResult(
            run_id="run_456",
            completed_phases=["P01"],
            total_tasks=3,
            completed_tasks=2,
            summary="Mostly done",
            adopted_reviews=[AdoptedReview(phase="P01", issue="Bug", action="Fixed")],
            must_fix_remaining=[ReviewIssue(issue="Critical bug", file="core.py")],
            can_defer=[DeferredIssue(phase="P01", issue="Optimization")],
            ask_user=["Deploy now?"],
            next_actions=["Run integration tests"],
            overall_confidence=0.7
        )
        assert len(result.adopted_reviews) == 1
        assert len(result.must_fix_remaining) == 1
        assert len(result.can_defer) == 1
        assert len(result.ask_user) == 1
        assert len(result.next_actions) == 1
        assert result.overall_confidence == 0.7

    def test_closeout_result_json_serialization(self):
        result = CloseoutResult(
            run_id="run_789",
            completed_phases=["P01"],
            total_tasks=2,
            completed_tasks=2,
            summary="Done"
        )
        data = result.model_dump()
        assert data["run_id"] == "run_789"

        restored = CloseoutResult(**data)
        assert restored.run_id == "run_789"
        assert restored.completed_tasks == 2
