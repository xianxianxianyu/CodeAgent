from __future__ import annotations

from enum import Enum


class SDDStage(str, Enum):
    INIT = "INIT"
    S0_BASE_CONTEXT = "S0_BASE_CONTEXT"
    S1_WHAT_DRAFT = "S1_WHAT_DRAFT"
    S2_HOW_DRAFT = "S2_HOW_DRAFT"
    S3_TASK_PLANNING = "S3_TASK_PLANNING"
    S4_PHASE_EXECUTION = "S4_PHASE_EXECUTION"
    S5_PHASE_REVIEW = "S5_PHASE_REVIEW"
    S6_CLOSEOUT = "S6_CLOSEOUT"
    DONE = "DONE"
