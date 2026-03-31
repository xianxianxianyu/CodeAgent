from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class VerifyResult(BaseModel):
    command: str
    status: Literal["passed", "failed", "skipped"]
    output: str = ""
    duration_seconds: float = 0.0


class ExecutionResult(BaseModel):
    task_id: str
    agent_id: str
    status: Literal["success", "error", "timeout"]
    changed_files: list[str] = []
    summary: str = ""
    verify_results: list[VerifyResult] = []
    duration_seconds: float = 0.0
    error_message: str = ""
