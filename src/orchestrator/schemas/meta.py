from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class StatusTransition(BaseModel):
    from_state: str
    to_state: str
    at: datetime


class RunMeta(BaseModel):
    run_id: str
    mode: Literal["fix_bug", "sdd"]
    project_root: str = ""
    main_cli: str = ""
    secondary_clis: list[str] = []
    created_at: datetime = Field(default_factory=datetime.now)
    status: Literal["init", "running", "done", "error", "paused"] = "init"
    history: list[StatusTransition] = Field(default_factory=list)
    user_request: str = ""
