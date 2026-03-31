from pydantic import BaseModel


class ReviewIssue(BaseModel):
    issue: str
    file: str = ""
    suggestion: str = ""


class ReviewResult(BaseModel):
    phase_id: str
    reviewer_cli: str
    summary: str
    must_fix: list[ReviewIssue] = []
    optional: list[ReviewIssue] = []
    ask_user: list[str] = []
    confidence: float = 0.5
    reviewed_files: list[str] = []
