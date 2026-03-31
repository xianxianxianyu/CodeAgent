from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from orchestrator.core.artifact import ArtifactManager
from orchestrator.core.orchestrator import FixBugOrchestrator
from orchestrator.core.registry import CLIRegistry
from orchestrator.core.runner import ExecutionRunner
from orchestrator.schemas.execution import ExecutionResult
from orchestrator.schemas.run_state import FixBugStage, RunState


@pytest.fixture
def tmp_base(tmp_path):
    return str(tmp_path / "runs")


@pytest.fixture
def artifact_mgr(tmp_base):
    return ArtifactManager(base_dir=tmp_base)


@pytest.fixture
def registry():
    return CLIRegistry.from_yaml("src/orchestrator/config/agents.yaml")


def _make_runner(response: str = "mock response"):
    """创建 mock runner，每次 run_task 返回固定响应。"""
    runner = MagicMock(spec=ExecutionRunner)
    runner.run_task.return_value = ExecutionResult(
        task_id="t1",
        agent_id="claude_code",
        status="success",
        summary=response,
        duration_seconds=0.01,
    )
    return runner


@pytest.fixture
def orch(artifact_mgr, registry):
    runner = _make_runner("Bug analysis result")
    return FixBugOrchestrator(artifact_mgr, registry, runner)


class TestStartFixBug:
    def test_creates_run_and_advances(self, orch, artifact_mgr):
        run_id = orch.start_fix_bug("NullPointerException in login")
        assert run_id
        assert artifact_mgr.exists(run_id, "10_bug.md")
        assert artifact_mgr.exists(run_id, "00_meta.json")

    def test_meta_updated(self, orch, artifact_mgr):
        run_id = orch.start_fix_bug("test bug", project_root="/tmp/proj")
        meta = artifact_mgr.read_json(run_id, "00_meta.json")
        assert meta["main_cli"] == "claude_code"
        assert meta["project_root"] == "/tmp/proj"
        assert meta["user_request"] == "test bug"

    def test_history_has_transitions(self, orch, artifact_mgr):
        run_id = orch.start_fix_bug("test bug")
        meta = artifact_mgr.read_json(run_id, "00_meta.json")
        # create_run 加 INIT，start_fix_bug 推进 BUG_UNDERSTAND
        assert len(meta["history"]) >= 2


class TestAdvance:
    def test_bug_understand_to_quick_plan(self, artifact_mgr, registry):
        runner = _make_runner("Plan: fix null check")
        orch = FixBugOrchestrator(artifact_mgr, registry, runner)
        run_id = orch.start_fix_bug("test bug")
        next_stage = orch.advance(run_id)
        assert next_stage == "QUICK_PLAN"
        assert artifact_mgr.exists(run_id, "20_plan.md")

    def test_quick_plan_to_do(self, artifact_mgr, registry):
        runner = _make_runner("Fixed the bug")
        orch = FixBugOrchestrator(artifact_mgr, registry, runner)
        run_id = orch.start_fix_bug("test bug")
        orch.advance(run_id)  # -> QUICK_PLAN
        next_stage = orch.advance(run_id)  # -> DO
        assert next_stage == "DO"
        assert artifact_mgr.exists(run_id, "30_do.md")

    def test_do_to_done(self, artifact_mgr, registry):
        runner = _make_runner("Fixed")
        orch = FixBugOrchestrator(artifact_mgr, registry, runner)
        run_id = orch.start_fix_bug("test bug")
        orch.advance(run_id)  # -> QUICK_PLAN
        orch.advance(run_id)  # -> DO
        next_stage = orch.advance(run_id)  # -> DONE
        assert next_stage == "DONE"

    def test_advance_on_done_raises(self, artifact_mgr, registry):
        runner = _make_runner("Done")
        orch = FixBugOrchestrator(artifact_mgr, registry, runner)
        run_id = orch.start_fix_bug("test bug")
        orch.advance(run_id)
        orch.advance(run_id)
        orch.advance(run_id)  # -> DONE
        with pytest.raises(RuntimeError, match="already completed"):
            orch.advance(run_id)

    def test_history_grows_each_advance(self, artifact_mgr, registry):
        runner = _make_runner("ok")
        orch = FixBugOrchestrator(artifact_mgr, registry, runner)
        run_id = orch.start_fix_bug("test bug")
        initial_len = len(artifact_mgr.read_json(run_id, "00_meta.json")["history"])
        orch.advance(run_id)  # QUICK_PLAN
        after1 = len(artifact_mgr.read_json(run_id, "00_meta.json")["history"])
        assert after1 == initial_len + 1
        orch.advance(run_id)  # DO
        after2 = len(artifact_mgr.read_json(run_id, "00_meta.json")["history"])
        assert after2 == initial_len + 2

    def test_final_status_done(self, artifact_mgr, registry):
        runner = _make_runner("ok")
        orch = FixBugOrchestrator(artifact_mgr, registry, runner)
        run_id = orch.start_fix_bug("test bug")
        orch.advance(run_id)
        orch.advance(run_id)
        orch.advance(run_id)  # -> DONE
        meta = artifact_mgr.read_json(run_id, "00_meta.json")
        assert meta["status"] == "done"


class TestRunToCompletion:
    def test_runs_all_stages(self, artifact_mgr, registry):
        runner = _make_runner("ok")
        orch = FixBugOrchestrator(artifact_mgr, registry, runner)
        run_id = orch.start_fix_bug("test bug")
        state = orch.run_to_completion(run_id)
        assert state.current_stage == FixBugStage.DONE
        meta = artifact_mgr.read_json(run_id, "00_meta.json")
        assert meta["status"] == "done"

    def test_max_iterations_raises(self, artifact_mgr, registry):
        runner = _make_runner("ok")
        orch = FixBugOrchestrator(artifact_mgr, registry, runner)
        run_id = orch.start_fix_bug("test bug")
        # mock _infer_stage 使其永远返回 INIT（不推进）
        original_infer = orch._infer_stage
        call_count = 0

        def stuck_infer(rid):
            nonlocal call_count
            call_count += 1
            return FixBugStage.INIT

        orch._infer_stage = stuck_infer
        with pytest.raises(RuntimeError, match="最大循环次数"):
            orch.run_to_completion(run_id)


class TestResume:
    def test_resume_from_interrupted(self, artifact_mgr, registry):
        runner = _make_runner("ok")
        orch = FixBugOrchestrator(artifact_mgr, registry, runner)
        run_id = orch.start_fix_bug("test bug")
        state = orch.resume(run_id)
        assert state.current_stage == FixBugStage.BUG_UNDERSTAND
        assert state.run_id == run_id

    def test_resume_done_raises(self, artifact_mgr, registry):
        runner = _make_runner("ok")
        orch = FixBugOrchestrator(artifact_mgr, registry, runner)
        run_id = orch.start_fix_bug("test bug")
        orch.run_to_completion(run_id)
        with pytest.raises(RuntimeError, match="already completed"):
            orch.resume(run_id)


class TestGetState:
    def test_init_state(self, artifact_mgr, registry):
        runner = _make_runner("ok")
        orch = FixBugOrchestrator(artifact_mgr, registry, runner)
        run_id = artifact_mgr.create_run("fix_bug", "test")
        state = orch.get_state(run_id)
        assert state.current_stage == FixBugStage.INIT

    def test_done_state(self, artifact_mgr, registry):
        runner = _make_runner("ok")
        orch = FixBugOrchestrator(artifact_mgr, registry, runner)
        run_id = orch.start_fix_bug("test bug")
        orch.run_to_completion(run_id)
        state = orch.get_state(run_id)
        assert state.current_stage == FixBugStage.DONE


class TestErrorHandling:
    def test_advance_failure_sets_error(self, artifact_mgr, registry):
        runner = MagicMock(spec=ExecutionRunner)
        runner.run_task.return_value = ExecutionResult(
            task_id="t1",
            agent_id="claude_code",
            status="success",
            summary="first ok",
        )
        orch = FixBugOrchestrator(artifact_mgr, registry, runner)
        run_id = orch.start_fix_bug("test bug")

        # 让后续 advance 失败
        runner.run_task.side_effect = RuntimeError("CLI crashed")
        with pytest.raises(RuntimeError, match="CLI crashed"):
            orch.advance(run_id)

        meta = artifact_mgr.read_json(run_id, "00_meta.json")
        assert meta["status"] == "error"
        assert artifact_mgr.exists(run_id, "error.md")

    def test_existing_artifacts_preserved_on_error(self, artifact_mgr, registry):
        runner = _make_runner("bug found")
        orch = FixBugOrchestrator(artifact_mgr, registry, runner)
        run_id = orch.start_fix_bug("test bug")
        assert artifact_mgr.exists(run_id, "10_bug.md")

        runner.run_task.side_effect = RuntimeError("fail")
        with pytest.raises(RuntimeError):
            orch.advance(run_id)

        # 之前的工件还在
        assert artifact_mgr.exists(run_id, "10_bug.md")


class TestArtifactsWritten:
    def test_10_bug_md_written(self, artifact_mgr, registry):
        runner = _make_runner("Root cause: null pointer at line 42")
        orch = FixBugOrchestrator(artifact_mgr, registry, runner)
        run_id = orch.start_fix_bug("npe bug")
        content = artifact_mgr.read(run_id, "10_bug.md")
        assert "Root cause" in content

    def test_20_plan_md_written(self, artifact_mgr, registry):
        runner = _make_runner("Plan: add null check")
        orch = FixBugOrchestrator(artifact_mgr, registry, runner)
        run_id = orch.start_fix_bug("npe bug")
        orch.advance(run_id)  # -> QUICK_PLAN
        content = artifact_mgr.read(run_id, "20_plan.md")
        assert "Plan" in content

    def test_30_do_md_written(self, artifact_mgr, registry):
        runner = _make_runner("Fixed: added null check")
        orch = FixBugOrchestrator(artifact_mgr, registry, runner)
        run_id = orch.start_fix_bug("npe bug")
        orch.advance(run_id)  # -> QUICK_PLAN
        orch.advance(run_id)  # -> DO
        content = artifact_mgr.read(run_id, "30_do.md")
        assert "null check" in content
