from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Union

from pydantic import BaseModel, Field


class FixBugStage(str, Enum):
    INIT = "INIT"
    BUG_UNDERSTAND = "BUG_UNDERSTAND"
    QUICK_PLAN = "QUICK_PLAN"
    DO = "DO"
    DONE = "DONE"


class RunState(BaseModel):
    run_id: str
    current_stage: Union[FixBugStage, str]
    artifacts: list[str] = []
    started_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
