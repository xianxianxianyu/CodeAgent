from __future__ import annotations

from pydantic import BaseModel


class TaskDef(BaseModel):
    task_id: str
    phase_id: str
    goal: str
    owner_cli: str = "claude_code"
    files: list[str] = []
    dependencies: list[str] = []
    plan_hint: str = ""
    verify: list[str] = []
    done_definition: list[str] = []


class PhaseDef(BaseModel):
    phase_id: str
    goal: str
    tasks: list[str]
    tasks_detail: list[dict] = []
    estimated_files: list[str] = []
    dependencies: list[str] = []


class PhasePlan(BaseModel):
    phases: list[PhaseDef]
