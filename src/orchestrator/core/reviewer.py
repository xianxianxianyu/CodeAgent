from orchestrator.core.artifact import ArtifactManager
from orchestrator.core.runner import ExecutionRunner
from orchestrator.schemas.review import ReviewResult, ReviewIssue


class PhaseReviewer:
    def __init__(self, artifact_mgr: ArtifactManager, runner: ExecutionRunner):
        self._artifact = artifact_mgr
        self._runner = runner

    def review_phase(self, run_id: str, phase_id: str, reviewer_id: str) -> ReviewResult:
        """调用副 CLI 审阅 phase。"""
        context = self._build_review_context(run_id, phase_id)
        result = self._runner.run_task(run_id, f"review-{phase_id}", reviewer_id, context)
        review = self.parse_review(result.summary, phase_id, reviewer_id)
        self._write_review(run_id, phase_id, review)
        return review

    def _build_review_context(self, run_id: str, phase_id: str) -> str:
        """构造审阅上下文。"""
        try:
            exec_record = self._artifact.read(run_id, f"phases/{phase_id}_exec.md")
        except FileNotFoundError:
            exec_record = "No execution record found"

        tasks_info = []
        try:
            plan_data = self._artifact.read_json(run_id, "30_phase_plan.json")
            phase = next((p for p in plan_data["phases"] if p["phase_id"] == phase_id), None)

            if phase:
                for tid in phase.get("tasks", []):
                    try:
                        task = self._artifact.read_json(run_id, f"tasks/{tid}.json")
                        tasks_info.append(f"- {tid}: {task['goal']}")
                    except FileNotFoundError:
                        continue
        except FileNotFoundError:
            pass

        return f"""请审阅以下 phase 执行结果。

## Phase {phase_id} 执行记录
{exec_record}

## 该阶段 Tasks
{chr(10).join(tasks_info) if tasks_info else "No tasks found"}

## 审阅要求
按以下格式输出：

### summary
[一段话概述]

### must_fix
- issue: [必须修复的问题]
  file: [文件路径]
  suggestion: [修复建议]

### optional
- issue: [可选改进]
  file: [文件路径]

### ask_user
- [需要用户决策的问题]

### confidence
[0-1 数字，你对这个阶段质量的信心]
"""

    def parse_review(self, response_text: str, phase_id: str, reviewer_id: str) -> ReviewResult:
        """解析副 CLI 响应为结构化结果。"""
        import re

        summary = self._extract_section(response_text, "summary") or "Review completed"
        confidence_str = self._extract_section(response_text, "confidence") or "0.5"

        try:
            confidence = float(re.search(r"[\d.]+", confidence_str).group())
            confidence = max(0.0, min(1.0, confidence))
        except:
            confidence = 0.5

        must_fix = self._parse_issues(self._extract_section(response_text, "must_fix"))
        optional = self._parse_issues(self._extract_section(response_text, "optional"))
        ask_user = self._parse_list(self._extract_section(response_text, "ask_user"))

        return ReviewResult(
            phase_id=phase_id,
            reviewer_cli=reviewer_id,
            summary=summary,
            must_fix=must_fix,
            optional=optional,
            ask_user=ask_user,
            confidence=confidence
        )

    def _extract_section(self, text: str, section_name: str) -> str:
        """提取 markdown section。"""
        import re
        pattern = rf"###\s+{section_name}\s*\n(.*?)(?=\n###|\Z)"
        match = re.search(pattern, text, re.DOTALL | re.IGNORECASE)
        return match.group(1).strip() if match else ""

    def _parse_issues(self, text: str) -> list[ReviewIssue]:
        """解析 issue 列表。"""
        if not text:
            return []

        issues = []
        lines = text.split("\n")
        current_issue = {}

        for line in lines:
            line = line.strip()
            if line.startswith("- issue:"):
                if current_issue.get("issue"):
                    issues.append(ReviewIssue(**current_issue))
                current_issue = {"issue": line.replace("- issue:", "").strip()}
            elif line.startswith("file:"):
                current_issue["file"] = line.replace("file:", "").strip()
            elif line.startswith("suggestion:"):
                current_issue["suggestion"] = line.replace("suggestion:", "").strip()

        if current_issue.get("issue"):
            issues.append(ReviewIssue(**current_issue))

        return issues

    def _parse_list(self, text: str) -> list[str]:
        """解析简单列表。"""
        if not text:
            return []
        return [line.strip("- ").strip() for line in text.split("\n") if line.strip().startswith("-")]

    def _write_review(self, run_id: str, phase_id: str, result: ReviewResult):
        """写入 review 工件。"""
        self._artifact.write_json(
            run_id,
            f"reviews/{phase_id}_secondary_review.json",
            result.model_dump()
        )
        self._artifact.write_md(
            run_id,
            f"reviews/{phase_id}_secondary_review.md",
            self._format_review_md(result)
        )

    def _format_review_md(self, result: ReviewResult) -> str:
        """格式化 review 为 markdown。"""
        lines = [
            f"# Phase {result.phase_id} Review",
            f"\nReviewer: {result.reviewer_cli}",
            f"\n## Summary\n\n{result.summary}",
            f"\n## Confidence: {result.confidence}",
        ]

        if result.must_fix:
            lines.append("\n## Must Fix\n")
            for issue in result.must_fix:
                lines.append(f"- **{issue.issue}**")
                if issue.file:
                    lines.append(f"  - File: {issue.file}")
                if issue.suggestion:
                    lines.append(f"  - Suggestion: {issue.suggestion}")

        if result.optional:
            lines.append("\n## Optional Improvements\n")
            for issue in result.optional:
                lines.append(f"- {issue.issue}")
                if issue.file:
                    lines.append(f"  - File: {issue.file}")

        if result.ask_user:
            lines.append("\n## Questions for User\n")
            for q in result.ask_user:
                lines.append(f"- {q}")

        return "\n".join(lines)
