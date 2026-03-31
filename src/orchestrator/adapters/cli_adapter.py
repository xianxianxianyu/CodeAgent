from __future__ import annotations

import subprocess
import uuid
from abc import ABC, abstractmethod

from orchestrator.schemas.agent import AgentConfig


class BaseAdapter(ABC):
    """通信适配器基类。"""

    @abstractmethod
    def start_session(self, agent_config: AgentConfig) -> str:
        """启动会话，返回 session_id。"""

    @abstractmethod
    def send_prompt(
        self,
        session_id: str,
        prompt: str,
        context_files: list[str] | None = None,
    ) -> str:
        """发送 prompt，返回响应文本。"""

    @abstractmethod
    def end_session(self, session_id: str) -> None:
        """关闭会话。"""

    @abstractmethod
    def health_check(self, agent_config: AgentConfig) -> bool:
        """检查 agent 是否可用。"""


class CLIAdapter(BaseAdapter):
    """
    直接命令行调用模式（fallback）。
    通过 subprocess 调用 agent，捕获 stdout。
    """

    def __init__(self):
        self._sessions: dict[str, AgentConfig] = {}

    def start_session(self, agent_config: AgentConfig) -> str:
        session_id = f"cli-{agent_config.id}-{uuid.uuid4().hex[:8]}"
        self._sessions[session_id] = agent_config
        return session_id

    def send_prompt(
        self,
        session_id: str,
        prompt: str,
        context_files: list[str] | None = None,
    ) -> str:
        config = self._sessions.get(session_id)
        if config is None:
            raise KeyError(f"Session not found: {session_id}")

        full_prompt = self._build_prompt(prompt, context_files)
        cmd = [config.command] + config.args

        try:
            result = subprocess.run(
                cmd,
                input=full_prompt,
                capture_output=True,
                text=True,
                timeout=300,
            )
        except subprocess.TimeoutExpired:
            raise TimeoutError(
                f"CLI command timed out after 300s: {config.command}"
            )

        if result.returncode != 0:
            raise RuntimeError(
                f"CLI command failed (exit {result.returncode}): {result.stderr.strip()}"
            )
        return result.stdout

    def end_session(self, session_id: str) -> None:
        self._sessions.pop(session_id, None)

    def health_check(self, agent_config: AgentConfig) -> bool:
        for flag in ("--version", "--help"):
            try:
                subprocess.run(
                    [agent_config.command, flag],
                    capture_output=True,
                    timeout=10,
                )
                return True
            except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
                continue
        return False

    def _build_prompt(
        self, prompt: str, context_files: list[str] | None
    ) -> str:
        if not context_files:
            return prompt
        parts = []
        for path in context_files:
            try:
                content = open(path, encoding="utf-8").read()
                parts.append(f"--- File: {path} ---\n{content}")
            except FileNotFoundError:
                parts.append(f"--- File: {path} --- (not found)")
        return "\n\n".join(parts) + "\n\n" + prompt
