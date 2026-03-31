import pytest

from orchestrator.core.artifact import ArtifactManager
from orchestrator.core.runner import ExecutionRunner
from orchestrator.core.registry import CLIRegistry


@pytest.fixture
def tmp_base(tmp_path):
    return str(tmp_path / "runs")


@pytest.fixture
def artifact_mgr(tmp_base):
    return ArtifactManager(base_dir=tmp_base)


@pytest.fixture
def registry():
    return CLIRegistry.from_yaml("src/orchestrator/config/agents.yaml")


def mock_adapter_factory(transport):
    from orchestrator.adapters.cli_adapter import BaseAdapter

    class MockAdapter(BaseAdapter):
        def start_session(self, agent_config):
            return "mock-session"

        def send_prompt(self, session_id, prompt, context_files=None):
            return "Mock response"

        def end_session(self, session_id):
            pass

        def health_check(self, agent_config):
            return True

    return MockAdapter()


class TestRunnerEnhanced:
    def test_run_verify_success(self, artifact_mgr, registry, tmp_path):
        runner = ExecutionRunner(artifact_mgr, registry, mock_adapter_factory, str(tmp_path))
        run_id = artifact_mgr.create_run("sdd", "test")

        result = runner.run_verify(run_id, "echo test")

        assert result.status == "passed"
        assert result.command == "echo test"
        assert result.duration_seconds > 0

    def test_run_verify_failure(self, artifact_mgr, registry, tmp_path):
        runner = ExecutionRunner(artifact_mgr, registry, mock_adapter_factory, str(tmp_path))
        run_id = artifact_mgr.create_run("sdd", "test")

        result = runner.run_verify(run_id, "exit 1")

        assert result.status == "failed"
        assert result.command == "exit 1"

    def test_run_verify_timeout(self, artifact_mgr, registry, tmp_path):
        runner = ExecutionRunner(artifact_mgr, registry, mock_adapter_factory, str(tmp_path))
        run_id = artifact_mgr.create_run("sdd", "test")

        result = runner.run_verify(run_id, "sleep 10", timeout=1)

        assert result.status == "failed"
        assert "Timeout" in result.output

    def test_capture_git_diff(self, artifact_mgr, registry, tmp_path):
        runner = ExecutionRunner(artifact_mgr, registry, mock_adapter_factory, str(tmp_path))
        run_id = artifact_mgr.create_run("sdd", "test")

        diff = runner.capture_git_diff(run_id, "before")

        assert isinstance(diff, str)
