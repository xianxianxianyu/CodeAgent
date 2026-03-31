from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class AgentConfig(BaseModel):
    id: str
    role: Literal["main", "secondary", "specialist"]
    transport: Literal["acp", "cli"]
    command: str
    args: list[str] = []
    env: dict[str, str] = {}
    strengths: list[str] = []
    preferred_stages: list[str] = []
    writable: bool = True


class AgentsConfig(BaseModel):
    version: int = 1
    agents: list[AgentConfig]
