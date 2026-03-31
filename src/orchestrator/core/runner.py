from __future__ import annotations

import subprocess
import time
from typing import Callable

from orchestrator.adapters.cli_adapter import BaseAdapter
from orchestrator.core.artifact import ArtifactManager
from orchestrator.core.registry import CLIRegistry
from orchestrator.schemas.execution import ExecutionResult
from orchestrator.schemas.execution import VerifyResult


class ExecutionRunner:
    def __init__(
        self,
        artifact_mgr: ArtifactManager,
        registry: CLIRegistry,
        adapter_factory: Callable[[str], BaseAdapter],
        project_root: str = ".",
    ):
        self.artifact_mgr = artifact_mgr
        self.registry = registry
        self.adapter_factory = adapter_factory
        self.project_root = project_root

    def run_task(
        self,
        run_id: str,
        task_id: str,
        agent_id: str,
        prompt: str,
        context_files: list[str] | None = None,
        timeout: int = 300,
    ) -> ExecutionResult:
        """执行单个 task 的完整流程。"""
        before_snapshot = self._take_git_snapshot()
        start = time.time()

        try:
            agent_config = self.registry.get_agent(agent_id)
            adapter = self.adapter_factory(agent_config.transport)
            session_id = adapter.start_session(agent_config)

            full_prompt = self._build_prompt_with_context(
                prompt, run_id, context_files
            )
            response = adapter.send_prompt(session_id, full_prompt)
            adapter.end_session(session_id)

            duration = time.time() - start
            changed = self._collect_changed_files(before_snapshot)

            result = ExecutionResult(
                task_id=task_id,
                agent_id=agent_id,
                status="success",
                summary=response[:500] if response else "",
                changed_files=changed,
                duration_seconds=round(duration, 2),
            )

        except TimeoutError:
            changed = self._collect_changed_files(before_snapshot)
            result = ExecutionResult(
                task_id=task_id,
                agent_id=agent_id,
                status="timeout",
                changed_files=changed,
                summary=f"执行超时（{timeout}s）",
                duration_seconds=timeout,
            )

        except Exception as e:
            result = ExecutionResult(
                task_id=task_id,
                agent_id=agent_id,
                status="error",
                error_message=str(e),
            )

        return result

    def _take_git_snapshot(self) -> str:
        """执行 git status --porcelain，返回输出。"""
        try:
            r = subprocess.run(
                ["git", "status", "--porcelain"],
                capture_output=True,
                text=True,
                cwd=self.project_root,
                timeout=10,
            )
            return r.stdout
        except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
            return ""

    def _collect_changed_files(self, before_snapshot: str) -> list[str]:
        """对比执行前后 git diff --name-only。非 git 仓库时返回空列表。"""
        try:
            r = subprocess.run(
                ["git", "diff", "--name-only"],
                capture_output=True,
                text=True,
                cwd=self.project_root,
                timeout=10,
            )
            if r.returncode != 0:
                return []
            after_files = r.stdout.strip().split("\n") if r.stdout.strip() else []
            return [f for f in after_files if f]
        except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
            return []

    def _build_prompt_with_context(
        self,
        base_prompt: str,
        run_id: str,
        context_files: list[str] | None,
    ) -> str:
        """把 context_files 内容拼接到 prompt 前。"""
        if not context_files:
            return base_prompt

        parts = ["## 上下文文件\n"]
        for cf in context_files:
            try:
                content = self.artifact_mgr.read(run_id, cf)
            except FileNotFoundError:
                content = f"(文件 {cf} 不存在)"
            parts.append(f"### {cf}\n{content}\n")

        parts.append("---\n")
        parts.append(base_prompt)
        return "\n".join(parts)

    def _write_execution_record(
        self, run_id: str, result: ExecutionResult
    ) -> None:
        """将 ExecutionResult 格式化为 markdown 写入 30_do.md。"""
        lines = [
            "# 执行记录\n",
            f"## task_id: {result.task_id}",
            f"## agent_id: {result.agent_id}",
            f"## status: {result.status}",
            "## summary",
            result.summary or result.error_message or "",
            "## changed_files",
        ]
        for f in result.changed_files:
            lines.append(f"- {f}")
        if not result.changed_files:
            lines.append("(none)")
        lines.append(f"\n## duration\n{result.duration_seconds}s")

        self.artifact_mgr.write_md(run_id, "30_do.md", "\n".join(lines))

    def run_verify(self, run_id: str, command: str, timeout: int = 30) -> VerifyResult:
        """执行验证命令（测试、lint 等）。"""
        start = time.time()
        try:
            result = subprocess.run(
                command,
                shell=True,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=self.project_root
            )
            duration = time.time() - start
            status = "passed" if result.returncode == 0 else "failed"
            output = result.stdout + result.stderr

            verify_result = VerifyResult(
                command=command,
                status=status,
                output=output[:2000],
                duration_seconds=round(duration, 2)
            )
            self.artifact_mgr.write_json(
                run_id,
                f"verify/{command.replace(' ', '_')[:50]}.json",
                verify_result.model_dump()
            )
            return verify_result
        except subprocess.TimeoutExpired:
            duration = time.time() - start
            return VerifyResult(
                command=command,
                status="failed",
                output=f"Timeout after {timeout}s",
                duration_seconds=round(duration, 2)
            )

    def capture_git_diff(self, run_id: str, label: str = "before") -> str:
        """捕获当前 git diff。"""
        try:
            result = subprocess.run(
                ["git", "diff", "HEAD"],
                capture_output=True,
                text=True,
                cwd=self.project_root
            )
            diff_content = result.stdout
            self.artifact_mgr.write_md(run_id, f"diffs/{label}.diff", diff_content)
            return diff_content
        except Exception:
            return ""
