from __future__ import annotations

import json
import subprocess
from io import BytesIO
from unittest.mock import MagicMock, patch

import pytest

from orchestrator.adapters import create_adapter
from orchestrator.adapters.acp_adapter import ACPAdapter
from orchestrator.adapters.cli_adapter import CLIAdapter
from orchestrator.schemas.agent import AgentConfig


def _cli_agent(**overrides) -> AgentConfig:
    defaults = dict(id="test", role="main", transport="cli", command="echo")
    defaults.update(overrides)
    return AgentConfig(**defaults)


def _acp_agent(**overrides) -> AgentConfig:
    defaults = dict(id="acp_test", role="main", transport="acp", command="mock-acp")
    defaults.update(overrides)
    return AgentConfig(**defaults)


# ── CLIAdapter ──────────────────────────────────────────────────


class TestCLIAdapterStartSession:
    def test_returns_session_id(self):
        adapter = CLIAdapter()
        sid = adapter.start_session(_cli_agent())
        assert sid.startswith("cli-test-")

    def test_stores_session(self):
        adapter = CLIAdapter()
        sid = adapter.start_session(_cli_agent())
        assert sid in adapter._sessions


class TestCLIAdapterSendPrompt:
    def test_cat_roundtrip(self):
        """用 cat 做端到端测试：stdin 管道传入，cat 原样输出。"""
        adapter = CLIAdapter()
        sid = adapter.start_session(_cli_agent(command="cat"))
        response = adapter.send_prompt(sid, "hello world")
        assert "hello world" in response

    def test_unknown_session_raises(self):
        adapter = CLIAdapter()
        with pytest.raises(KeyError, match="not-found"):
            adapter.send_prompt("not-found", "test")

    def test_context_files_appended(self, tmp_path):
        f = tmp_path / "code.py"
        f.write_text("print('hi')", encoding="utf-8")
        adapter = CLIAdapter()
        config = _cli_agent(command="cat")
        sid = adapter.start_session(config)
        response = adapter.send_prompt(sid, "PROMPT", context_files=[str(f)])
        assert "print('hi')" in response
        assert "PROMPT" in response


class TestCLIAdapterEndSession:
    def test_end_removes_session(self):
        adapter = CLIAdapter()
        sid = adapter.start_session(_cli_agent())
        adapter.end_session(sid)
        assert sid not in adapter._sessions

    def test_end_nonexistent_no_error(self):
        adapter = CLIAdapter()
        adapter.end_session("nope")  # should not raise


class TestCLIAdapterHealthCheck:
    def test_existing_command(self):
        adapter = CLIAdapter()
        assert adapter.health_check(_cli_agent(command="echo")) is True

    def test_nonexistent_command(self):
        adapter = CLIAdapter()
        assert (
            adapter.health_check(_cli_agent(command="definitely_not_a_command_xyz"))
            is False
        )


class TestCLIAdapterTimeout:
    def test_timeout_raises(self):
        adapter = CLIAdapter()
        config = _cli_agent(command="sleep")
        sid = adapter.start_session(config)
        with patch("orchestrator.adapters.cli_adapter.subprocess.run") as mock_run:
            mock_run.side_effect = subprocess.TimeoutExpired(cmd="sleep", timeout=300)
            with pytest.raises(TimeoutError, match="timed out"):
                adapter.send_prompt(sid, "test")


# ── ACPAdapter (mock) ──────────────────────────────────────────


def _mock_process(
    responses: list[dict] | None = None, events: list[dict] | None = None
) -> MagicMock:
    """创建一个模拟 ACP 子进程。"""
    proc = MagicMock()
    proc.stdin = MagicMock()
    proc.stdout = MagicMock()
    proc.returncode = 0
    proc.wait.return_value = 0
    proc.kill.return_value = None

    # 默认响应
    if responses is None:
        responses = [
            {"jsonrpc": "2.0", "id": 1, "result": {"capabilities": {}}},
            {
                "jsonrpc": "2.0",
                "id": 2,
                "result": {"sessionId": "ses-123"},
            },
        ]

    if events is None:
        events = []

    all_lines = [json.dumps(r).encode("utf-8") for r in responses + events]

    line_iter = iter(all_lines)
    proc.stdout.readline.side_effect = lambda: next(line_iter, b"")

    return proc


class TestACPAdapterStartSession:
    @patch("orchestrator.adapters.acp_adapter.subprocess.Popen")
    def test_start_returns_session_id(self, mock_popen):
        proc = _mock_process()
        mock_popen.return_value = proc
        adapter = ACPAdapter()
        sid = adapter.start_session(_acp_agent())
        assert sid == "ses-123"

    @patch("orchestrator.adapters.acp_adapter.subprocess.Popen")
    def test_stores_process_and_mapping(self, mock_popen):
        proc = _mock_process()
        mock_popen.return_value = proc
        adapter = ACPAdapter()
        sid = adapter.start_session(_acp_agent())
        assert "ses-123" in adapter._session_map
        assert len(adapter._processes) == 1


class TestACPAdapterSendPrompt:
    @patch("orchestrator.adapters.acp_adapter.subprocess.Popen")
    def test_send_and_collect_response(self, mock_popen):
        proc = _mock_process()
        mock_popen.return_value = proc

        prompt_response = {
            "jsonrpc": "2.0",
            "id": 3,
            "result": {"status": "success"},
        }
        proc.stdout.readline.side_effect = [
            json.dumps({"jsonrpc": "2.0", "id": 1, "result": {}}).encode(),
            json.dumps({"jsonrpc": "2.0", "id": 2, "result": {"sessionId": "s1"}}).encode(),
            # prompt 阶段的 events
            json.dumps({
                "method": "sessionUpdate",
                "params": {"update": {"type": "agent_message_chunk", "text": "Hello "}},
            }).encode(),
            json.dumps({
                "method": "sessionUpdate",
                "params": {"update": {"type": "agent_message_chunk", "text": "World"}},
            }).encode(),
            json.dumps(prompt_response).encode(),
        ]

        adapter = ACPAdapter()
        adapter.start_session(_acp_agent())
        result = adapter.send_prompt("s1", "test prompt")
        assert result == "Hello World"

    def test_unknown_session_raises(self):
        adapter = ACPAdapter()
        with pytest.raises(KeyError, match="Session not found"):
            adapter.send_prompt("nope", "test")


class TestACPAdapterEndSession:
    @patch("orchestrator.adapters.acp_adapter.subprocess.Popen")
    def test_end_closes_process(self, mock_popen):
        proc = _mock_process()
        mock_popen.return_value = proc
        adapter = ACPAdapter()
        sid = adapter.start_session(_acp_agent())
        adapter.end_session(sid)
        proc.stdin.close.assert_called()
        assert sid not in adapter._session_map

    def test_end_nonexistent_no_error(self):
        adapter = ACPAdapter()
        adapter.end_session("nope")  # should not raise


class TestACPAdapterHealthCheck:
    @patch("orchestrator.adapters.acp_adapter.subprocess.Popen")
    def test_healthy(self, mock_popen):
        proc = _mock_process()
        mock_popen.return_value = proc
        adapter = ACPAdapter()
        assert adapter.health_check(_acp_agent()) is True

    @patch("orchestrator.adapters.acp_adapter.subprocess.Popen")
    def test_unhealthy(self, mock_popen):
        mock_popen.side_effect = FileNotFoundError("no such command")
        adapter = ACPAdapter()
        assert adapter.health_check(_acp_agent()) is False


class TestACPAdapterConnectionError:
    @patch("orchestrator.adapters.acp_adapter.subprocess.Popen")
    def test_process_dies_during_prompt(self, mock_popen):
        proc = _mock_process()
        mock_popen.return_value = proc
        proc.stdout.readline.side_effect = [
            json.dumps({"jsonrpc": "2.0", "id": 1, "result": {}}).encode(),
            json.dumps({"jsonrpc": "2.0", "id": 2, "result": {"sessionId": "s1"}}).encode(),
            b"",  # process dies
        ]
        adapter = ACPAdapter()
        adapter.start_session(_acp_agent())
        with pytest.raises(ConnectionError, match="closed stdout"):
            adapter.send_prompt("s1", "test")


# ── Factory ─────────────────────────────────────────────────────


class TestCreateAdapter:
    def test_cli(self):
        adapter = create_adapter("cli")
        assert isinstance(adapter, CLIAdapter)

    def test_acp(self):
        adapter = create_adapter("acp")
        assert isinstance(adapter, ACPAdapter)

    def test_unknown_raises(self):
        with pytest.raises(ValueError, match="Unknown transport"):
            create_adapter("http")


# ── Extra coverage ──────────────────────────────────────────────


class TestCLIAdapterExtra:
    def test_command_failure_raises(self):
        adapter = CLIAdapter()
        config = _cli_agent(command="false")
        sid = adapter.start_session(config)
        with pytest.raises(RuntimeError, match="failed"):
            adapter.send_prompt(sid, "test")

    def test_context_file_not_found(self, tmp_path):
        adapter = CLIAdapter()
        config = _cli_agent(command="cat")
        sid = adapter.start_session(config)
        response = adapter.send_prompt(
            sid, "PROMPT", context_files=[str(tmp_path / "missing.py")]
        )
        assert "not found" in response
        assert "PROMPT" in response


class TestACPAdapterExtra:
    @patch("orchestrator.adapters.acp_adapter.subprocess.Popen")
    def test_no_session_id_generates_one(self, mock_popen):
        proc = _mock_process()
        mock_popen.return_value = proc
        # 响应中不含 sessionId
        proc.stdout.readline.side_effect = [
            json.dumps({"jsonrpc": "2.0", "id": 1, "result": {}}).encode(),
            json.dumps({"jsonrpc": "2.0", "id": 2, "result": {}}).encode(),
        ]
        adapter = ACPAdapter()
        sid = adapter.start_session(_acp_agent())
        assert sid.startswith("acp-")

    @patch("orchestrator.adapters.acp_adapter.subprocess.Popen")
    def test_env_passed_to_process(self, mock_popen):
        proc = _mock_process()
        mock_popen.return_value = proc
        config = _acp_agent(env={"FOO": "bar"})
        adapter = ACPAdapter()
        adapter.start_session(config)
        call_kwargs = mock_popen.call_args
        assert call_kwargs[1].get("env") is not None or "env" in call_kwargs.kwargs

    @patch("orchestrator.adapters.acp_adapter.subprocess.Popen")
    def test_end_session_kills_on_timeout(self, mock_popen):
        proc = _mock_process()
        proc.wait.side_effect = subprocess.TimeoutExpired(cmd="test", timeout=5)
        mock_popen.return_value = proc
        adapter = ACPAdapter()
        # 手动注入 process 和 session
        adapter._processes["agent-test"] = proc
        adapter._session_map["s1"] = "test"
        adapter.end_session("s1")
        proc.kill.assert_called()

    @patch("orchestrator.adapters.acp_adapter.subprocess.Popen")
    def test_context_files_in_prompt(self, mock_popen, tmp_path):
        f = tmp_path / "code.py"
        f.write_text("x = 1", encoding="utf-8")
        proc = _mock_process()
        mock_popen.return_value = proc
        proc.stdout.readline.side_effect = [
            json.dumps({"jsonrpc": "2.0", "id": 1, "result": {}}).encode(),
            json.dumps({"jsonrpc": "2.0", "id": 2, "result": {"sessionId": "s1"}}).encode(),
            json.dumps({
                "method": "sessionUpdate",
                "params": {"update": {"type": "agent_message_chunk", "text": "ok"}},
            }).encode(),
            json.dumps({"jsonrpc": "2.0", "id": 3, "result": {"status": "success"}}).encode(),
        ]
        adapter = ACPAdapter()
        adapter.start_session(_acp_agent())
        result = adapter.send_prompt("s1", "do it", context_files=[str(f)])
        assert result == "ok"
        # 验证 stdin 收到了包含文件内容的 prompt
        write_calls = proc.stdin.write.call_args_list
        written = "".join(c[0][0].decode("utf-8") for c in write_calls)
        assert "x = 1" in written
