from __future__ import annotations

import json
import subprocess
import uuid
from pathlib import Path

from orchestrator.schemas.agent import AgentConfig


class ACPAdapter:
    """
    ACP 协议模式。
    通过 ndJson stdin/stdout 与 ACP server 通信。
    """

    def __init__(self):
        self._processes: dict[str, subprocess.Popen] = {}
        self._session_map: dict[str, str] = {}  # session_id -> agent_id
        self._request_id: int = 0

    def _next_request_id(self) -> int:
        self._request_id += 1
        return self._request_id

    def _send_jsonrpc(
        self,
        process: subprocess.Popen,
        method: str,
        params: dict | None = None,
    ) -> int:
        rid = self._next_request_id()
        msg = {"jsonrpc": "2.0", "method": method, "id": rid}
        if params:
            msg["params"] = params
        line = json.dumps(msg, ensure_ascii=False) + "\n"
        process.stdin.write(line.encode("utf-8"))
        process.stdin.flush()
        return rid

    def _read_response(self, process: subprocess.Popen, expected_id: int) -> dict:
        """逐行读取 stdout 直到收到匹配的 JSON-RPC response。"""
        while True:
            line = process.stdout.readline()
            if not line:
                raise ConnectionError("ACP process closed stdout unexpectedly")
            try:
                data = json.loads(line)
            except json.JSONDecodeError:
                continue
            if data.get("id") == expected_id:
                return data
            # 忽略通知类消息（无 id）

    def _read_events_until_done(self, process: subprocess.Popen, expected_id: int) -> str:
        """读取 sessionUpdate 事件直到收到最终响应。"""
        chunks: list[str] = []
        while True:
            line = process.stdout.readline()
            if not line:
                raise ConnectionError("ACP process closed stdout during prompt")
            try:
                data = json.loads(line)
            except json.JSONDecodeError:
                continue

            # 最终响应
            if data.get("id") == expected_id:
                return "".join(chunks)

            # sessionUpdate 事件
            method = data.get("method")
            if method == "sessionUpdate":
                update = data.get("params", {}).get("update", {})
                if update.get("type") == "agent_message_chunk":
                    chunks.append(update.get("text", ""))

    def start_session(self, agent_config: AgentConfig) -> str:
        """启动 ACP 子进程并建立会话。"""
        cmd_parts = [agent_config.command] + agent_config.args
        env = None
        if agent_config.env:
            import os
            env = {**os.environ, **agent_config.env}

        process = subprocess.Popen(
            cmd_parts,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
        )

        # initialize
        init_id = self._send_jsonrpc(process, "initialize", {"protocolVersion": 1})
        self._read_response(process, init_id)

        # newSession
        new_id = self._send_jsonrpc(process, "newSession", {"cwd": str(Path.cwd())})
        resp = self._read_response(process, new_id)
        session_id = resp.get("result", {}).get("sessionId", "")
        if not session_id:
            session_id = f"acp-{uuid.uuid4().hex[:8]}"

        agent_key = f"agent-{agent_config.id}"
        self._processes[agent_key] = process
        self._session_map[session_id] = agent_config.id
        return session_id

    def send_prompt(
        self,
        session_id: str,
        prompt: str,
        context_files: list[str] | None = None,
    ) -> str:
        """发送 prompt 并收集完整响应。"""
        agent_id = self._session_map.get(session_id)
        if agent_id is None:
            raise KeyError(f"Session not found: {session_id}")

        agent_key = f"agent-{agent_id}"
        process = self._processes.get(agent_key)
        if process is None:
            raise KeyError(f"No process for agent: {agent_id}")

        full_prompt = self._build_prompt(prompt, context_files)
        prompt_id = self._send_jsonrpc(
            process,
            "prompt",
            {
                "sessionId": session_id,
                "messages": [
                    {
                        "role": "user",
                        "parts": [{"type": "text", "text": full_prompt}],
                    }
                ],
            },
        )

        return self._read_events_until_done(process, prompt_id)

    def end_session(self, session_id: str) -> None:
        """关闭 ACP 会话和子进程。"""
        agent_id = self._session_map.pop(session_id, None)
        if agent_id is None:
            return
        agent_key = f"agent-{agent_id}"
        process = self._processes.pop(agent_key, None)
        if process is None:
            return
        try:
            process.stdin.close()
        except Exception:
            pass
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()

    def health_check(self, agent_config: AgentConfig) -> bool:
        """检查 agent 是否可用，尝试 start_session。"""
        try:
            session_id = self.start_session(agent_config)
            self.end_session(session_id)
            return True
        except Exception:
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
