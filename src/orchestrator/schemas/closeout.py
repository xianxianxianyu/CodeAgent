from pydantic import BaseModel

from orchestrator.schemas.review import ReviewIssue


class AdoptedReview(BaseModel):
    phase: str
    issue: str
    action: str


class DeferredIssue(BaseModel):
    phase: str
    issue: str
    suggested_phase: str = "next_sprint"


class CloseoutResult(BaseModel):
    run_id: str
    completed_phases: list[str]
    total_tasks: int
    completed_tasks: int
    summary: str
    adopted_reviews: list[AdoptedReview] = []
    must_fix_remaining: list[ReviewIssue] = []
    can_defer: list[DeferredIssue] = []
    ask_user: list[str] = []
    next_actions: list[str] = []
    overall_confidence: float = 0.5
