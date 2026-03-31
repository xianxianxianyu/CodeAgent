from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from orchestrator.adapters.cli_adapter import BaseAdapter, CLIAdapter
from orchestrator.core.artifact import ArtifactManager
from orchestrator.core.registry import CLIRegistry
from orchestrator.core.runner import ExecutionRunner
from orchestrator.schemas.agent import AgentConfig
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


@pytest.fixture
def runner(artifact_mgr, registry):
    return ExecutionRunner(
        artifact_mgr=artifact_mgr,
        registry=registry,
        adapter_factory=lambda t: CLIAdapter(),
        project_root=".",
    )


class MockAdapter(BaseAdapter):
    """用于测试的 mock adapter。"""

    def __init__(self, response: str = "mock response"):
        self.response = response
        self._started = False
        self._prompt_received = None

    def start_session(self, agent_config):
        self._started = True
        return "mock-session-1"

    def send_prompt(self, session_id, prompt, context_files=None):
        self._prompt_received = prompt
        return self.response

    def end_session(self, session_id):
        self._started = False

    def health_check(self, agent_config):
        return True


class FailingAdapter(BaseAdapter):
    """模拟执行失败的 adapter。"""

    def start_session(self, agent_config):
        return "fail-session"

    def send_prompt(self, session_id, prompt, context_files=None):
        raise RuntimeError("Agent crashed")

    def end_session(self, session_id):
        pass

    def health_check(self, agent_config):
        return False


class TimeoutAdapter(BaseAdapter):
    """模拟超时的 adapter。"""

    def start_session(self, agent_config):
        return "timeout-session"

    def send_prompt(self, session_id, prompt, context_files=None):
        raise TimeoutError("timed out")

    def end_session(self, session_id):
        pass

    def health_check(self, agent_config):
        return True


class TestRunTaskSuccess:
    def test_returns_success_result(self, artifact_mgr, registry):
        run_id = artifact_mgr.create_run("fix_bug", "test-task")
        mock_adapter = MockAdapter(response="Fixed the null pointer")
        runner = ExecutionRunner(
            artifact_mgr=artifact_mgr,
            registry=registry,
            adapter_factory=lambda t: mock_adapter,
        )
        result = runner.run_task(
            run_id=run_id,
            task_id="t1",
            agent_id="claude_code",
            prompt="fix the bug",
        )
        assert result.status == "success"
        assert result.task_id == "t1"
        assert result.agent_id == "claude_code"
        assert "Fixed the null pointer" in result.summary
        assert result.duration_seconds >= 0

    def test_run_task_does_not_auto_write_30_do_md(self, artifact_mgr, registry):
        """run_task 不再自动写 30_do.md，由 orchestrator 负责写入。"""
        run_id = artifact_mgr.create_run("fix_bug", "test-write")
        mock_adapter = MockAdapter(response="Done")
        runner = ExecutionRunner(
            artifact_mgr=artifact_mgr,
            registry=registry,
            adapter_factory=lambda t: mock_adapter,
        )
        result = runner.run_task(run_id, "t1", "claude_code", "do it")
        assert result.status == "success"
        assert result.task_id == "t1"
        # runner 不再自动写 30_do.md
        assert not artifact_mgr.exists(run_id, "30_do.md")

    def test_context_files_appended_to_prompt(self, artifact_mgr, registry):
        run_id = artifact_mgr.create_run("fix_bug", "test-ctx")
        artifact_mgr.write_md(run_id, "10_bug.md", "NullPointerException at line 42")
        artifact_mgr.write_md(run_id, "20_plan.md", "Add null check")

        mock_adapter = MockAdapter()
        runner = ExecutionRunner(
            artifact_mgr=artifact_mgr,
            registry=registry,
            adapter_factory=lambda t: mock_adapter,
        )
        runner.run_task(
            run_id,
            "t1",
            "claude_code",
            "apply the fix",
            context_files=["10_bug.md", "20_plan.md"],
        )
        # 验证 prompt 中包含了 context 文件内容
        assert "NullPointerException" in mock_adapter._prompt_received
        assert "Add null check" in mock_adapter._prompt_received
        assert "apply the fix" in mock_adapter._prompt_received


class TestRunTaskError:
    def test_agent_error_returns_error_status(self, artifact_mgr, registry):
        run_id = artifact_mgr.create_run("fix_bug", "test-err")
        runner = ExecutionRunner(
            artifact_mgr=artifact_mgr,
            registry=registry,
            adapter_factory=lambda t: FailingAdapter(),
        )
        result = runner.run_task(run_id, "t1", "claude_code", "do it")
        assert result.status == "error"
        assert "Agent crashed" in result.error_message

    def test_unknown_agent_returns_error(self, artifact_mgr, registry):
        run_id = artifact_mgr.create_run("fix_bug", "test-no-agent")
        runner = ExecutionRunner(
            artifact_mgr=artifact_mgr,
            registry=registry,
            adapter_factory=lambda t: MockAdapter(),
        )
        result = runner.run_task(run_id, "t1", "unknown_agent", "do it")
        assert result.status == "error"
        assert "not found" in result.error_message


class TestRunTaskTimeout:
    def test_timeout_returns_timeout_status(self, artifact_mgr, registry):
        run_id = artifact_mgr.create_run("fix_bug", "test-timeout")
        runner = ExecutionRunner(
            artifact_mgr=artifact_mgr,
            registry=registry,
            adapter_factory=lambda t: TimeoutAdapter(),
        )
        result = runner.run_task(run_id, "t1", "claude_code", "do it", timeout=60)
        assert result.status == "timeout"
        assert "60" in result.summary


class TestGitSnapshot:
    def test_non_git_repo_returns_empty(self, artifact_mgr, registry, tmp_path):
        runner = ExecutionRunner(
            artifact_mgr=artifact_mgr,
            registry=registry,
            adapter_factory=lambda t: MockAdapter(),
            project_root=str(tmp_path / "nonexistent"),
        )
        snapshot = runner._take_git_snapshot()
        assert snapshot == ""

    def test_collect_changed_files_non_git(self, artifact_mgr, registry, tmp_path):
        runner = ExecutionRunner(
            artifact_mgr=artifact_mgr,
            registry=registry,
            adapter_factory=lambda t: MockAdapter(),
            project_root=str(tmp_path / "nonexistent"),
        )
        files = runner._collect_changed_files("")
        assert files == []

    @patch("orchestrator.core.runner.subprocess.run")
    def test_git_diff_returns_files(self, mock_run, artifact_mgr, registry):
        mock_run.return_value = MagicMock(
            stdout="src/main.py\nsrc/utils.py\n", returncode=0
        )
        runner = ExecutionRunner(
            artifact_mgr=artifact_mgr,
            registry=registry,
            adapter_factory=lambda t: MockAdapter(),
        )
        files = runner._collect_changed_files("")
        assert files == ["src/main.py", "src/utils.py"]

    @patch("orchestrator.core.runner.subprocess.run")
    def test_git_diff_empty(self, mock_run, artifact_mgr, registry):
        mock_run.return_value = MagicMock(stdout="", returncode=0)
        runner = ExecutionRunner(
            artifact_mgr=artifact_mgr,
            registry=registry,
            adapter_factory=lambda t: MockAdapter(),
        )
        files = runner._collect_changed_files("")
        assert files == []


class TestBuildPromptWithContext:
    def test_no_context_returns_prompt(self, artifact_mgr, registry):
        run_id = artifact_mgr.create_run("fix_bug", "test-no-ctx")
        runner = ExecutionRunner(
            artifact_mgr=artifact_mgr,
            registry=registry,
            adapter_factory=lambda t: MockAdapter(),
        )
        result = runner._build_prompt_with_context("hello", run_id, None)
        assert result == "hello"

    def test_missing_context_file_handled(self, artifact_mgr, registry):
        run_id = artifact_mgr.create_run("fix_bug", "test-miss-ctx")
        runner = ExecutionRunner(
            artifact_mgr=artifact_mgr,
            registry=registry,
            adapter_factory=lambda t: MockAdapter(),
        )
        result = runner._build_prompt_with_context(
            "fix it", run_id, ["nonexistent.md"]
        )
        assert "不存在" in result
        assert "fix it" in result


class TestWriteExecutionRecord:
    def test_success_record(self, artifact_mgr, registry):
        run_id = artifact_mgr.create_run("fix_bug", "test-record")
        runner = ExecutionRunner(
            artifact_mgr=artifact_mgr,
            registry=registry,
            adapter_factory=lambda t: MockAdapter(),
        )
        result = ExecutionResult(
            task_id="t1",
            agent_id="claude",
            status="success",
            summary="Fixed",
            changed_files=["a.py", "b.py"],
            duration_seconds=1.5,
        )
        runner._write_execution_record(run_id, result)
        content = artifact_mgr.read(run_id, "30_do.md")
        assert "status: success" in content
        assert "- a.py" in content
        assert "- b.py" in content
        assert "1.5s" in content

    def test_error_record(self, artifact_mgr, registry):
        run_id = artifact_mgr.create_run("fix_bug", "test-err-rec")
        runner = ExecutionRunner(
            artifact_mgr=artifact_mgr,
            registry=registry,
            adapter_factory=lambda t: MockAdapter(),
        )
        result = ExecutionResult(
            task_id="t2",
            agent_id="claude",
            status="error",
            error_message="Connection refused",
        )
        runner._write_execution_record(run_id, result)
        content = artifact_mgr.read(run_id, "30_do.md")
        assert "status: error" in content
        assert "Connection refused" in content
        assert "(none)" in content


class TestEndToEndWithCat:
    """用 cat 命令模拟 agent 的端到端测试。"""

    def test_cli_adapter_cat_roundtrip(self, artifact_mgr, registry, tmp_path):
        run_id = artifact_mgr.create_run("fix_bug", "e2e-cat")
        runner = ExecutionRunner(
            artifact_mgr=artifact_mgr,
            registry=registry,
            adapter_factory=lambda t: CLIAdapter(),
        )
        # 用 codex_cli (secondary, transport=acp) 会启动进程
        # 改用 registry 中不存在的 cli agent，手动注入
        cli_agent = AgentConfig(
            id="cat_agent", role="secondary", transport="cli", command="cat"
        )
        registry._agents["cat_agent"] = cli_agent

        result = runner.run_task(
            run_id, "e2e-1", "cat_agent", "ECHO_TEST_123"
        )
        assert result.status == "success"
        assert "ECHO_TEST_123" in result.summary
        # runner 不再自动写 30_do.md（由 orchestrator 负责）
