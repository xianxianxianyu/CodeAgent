from __future__ import annotations

from pydantic import BaseModel


class StageRule(BaseModel):
    proposal_agents: list[str] = []
    summarizer: str = "main"
    executor: str = ""
    reviewer_agents: list[str] = []
    task_routing: str = "disabled"


class TaskRoutingRule(BaseModel):
    preferred: str
    fallback: str = ""


class RoutingConfig(BaseModel):
    stage_rules: dict[str, StageRule]
    task_routing: dict[str, TaskRoutingRule] = {}
