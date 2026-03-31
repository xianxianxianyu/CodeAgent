from orchestrator.core.artifact import ArtifactManager
from orchestrator.core.runner import ExecutionRunner
from orchestrator.schemas.closeout import CloseoutResult
from orchestrator.schemas.review import ReviewResult


class CloseoutSynthesizer:
    def __init__(self, artifact_mgr: ArtifactManager, runner: ExecutionRunner):
        self._artifact = artifact_mgr
        self._runner = runner

    def synthesize(self, run_id: str, main_cli: str) -> CloseoutResult:
        """生成 closeout。"""
        exec_records = self._collect_exec_records(run_id)
        reviews = self._collect_reviews(run_id)
        classified = self._classify_issues(reviews)

        prompt = self._build_closeout_prompt(run_id, exec_records, classified)
        result = self._runner.run_task(run_id, "closeout", main_cli, prompt)

        closeout = self.parse_closeout(result.summary, run_id, exec_records, reviews)
        self._write_closeout(run_id, closeout)
        return closeout

    def _collect_exec_records(self, run_id: str) -> list[dict]:
        """读取所有 phase 执行记录。"""
        artifacts = self._artifact.list_artifacts(run_id)
        phase_files = [a for a in artifacts if "phases" in a and a.endswith("_exec.md")]

        records = []
        for pf in phase_files:
            phase_id = pf.replace("\\", "/").split("/")[1].split("_exec")[0]
            content = self._artifact.read(run_id, pf)
            records.append({"phase_id": phase_id, "content": content})
        return records

    def _collect_reviews(self, run_id: str) -> list[ReviewResult]:
        """读取所有 phase review。"""
        artifacts = self._artifact.list_artifacts(run_id)
        review_files = [a for a in artifacts if "reviews" in a and a.endswith(".json")]

        reviews = []
        for rf in review_files:
            try:
                data = self._artifact.read_json(run_id, rf)
                reviews.append(ReviewResult(**data))
            except:
                continue
        return reviews

    def _classify_issues(self, reviews: list[ReviewResult]) -> dict:
        """分类所有 review 意见。"""
        all_must_fix = []
        all_optional = []
        all_ask_user = []

        for review in reviews:
            for issue in review.must_fix:
                all_must_fix.append({"phase": review.phase_id, "issue": issue})
            for issue in review.optional:
                all_optional.append({"phase": review.phase_id, "issue": issue})
            all_ask_user.extend(review.ask_user)

        return {
            "must_fix": all_must_fix,
            "optional": all_optional,
            "ask_user": list(set(all_ask_user))
        }

    def _build_closeout_prompt(self, run_id: str, exec_records: list[dict], classified: dict) -> str:
        meta = self._artifact.read_json(run_id, "00_meta.json")

        return f"""你是项目收口负责人。请基于以下执行记录和审阅意见，产出最终 closeout。

## 用户需求
{meta.get("user_request", "")}

## 执行记录
{self._format_exec_records(exec_records)}

## 审阅意见汇总
Must Fix: {len(classified["must_fix"])} 项
Optional: {len(classified["optional"])} 项
Ask User: {len(classified["ask_user"])} 项

## 输出要求
1. 总结：3-5 句话概述完成了什么
2. 采纳的 review：哪些问题已经修复
3. 遗留 must-fix：哪些必须修但还没修
4. 可延后项：哪些可以放到后续迭代
5. 需要用户决策的问题
6. 建议的下一步行动
7. 整体信心值 (0-1)
"""

    def _format_exec_records(self, records: list[dict]) -> str:
        lines = []
        for r in records:
            lines.append(f"### Phase {r['phase_id']}")
            lines.append(r['content'][:500])
        return "\n\n".join(lines)

    def parse_closeout(self, response_text: str, run_id: str, exec_records: list, reviews: list) -> CloseoutResult:
        """解析 closeout 响应。"""
        summary = self._extract_section(response_text, "总结") or "Closeout completed"

        return CloseoutResult(
            run_id=run_id,
            completed_phases=[r["phase_id"] for r in exec_records],
            total_tasks=self._count_total_tasks(run_id),
            completed_tasks=self._count_completed_tasks(run_id),
            summary=summary,
            overall_confidence=self._calculate_overall_confidence(reviews)
        )

    def _extract_section(self, text: str, section_name: str) -> str:
        """提取 section。"""
        import re
        pattern = rf"##?\s*{section_name}[：:]\s*\n(.*?)(?=\n##|\Z)"
        match = re.search(pattern, text, re.DOTALL | re.IGNORECASE)
        return match.group(1).strip() if match else ""

    def _count_total_tasks(self, run_id: str) -> int:
        try:
            plan = self._artifact.read_json(run_id, "30_phase_plan.json")
            return sum(len(p.get("tasks", [])) for p in plan.get("phases", []))
        except:
            return 0

    def _count_completed_tasks(self, run_id: str) -> int:
        artifacts = self._artifact.list_artifacts(run_id)
        task_files = [a for a in artifacts if "tasks" in a and a.endswith(".json")]
        return len(task_files)

    def _calculate_overall_confidence(self, reviews: list[ReviewResult]) -> float:
        if not reviews:
            return 0.5
        return sum(r.confidence for r in reviews) / len(reviews)

    def _write_closeout(self, run_id: str, closeout: CloseoutResult):
        """写入 closeout 工件。"""
        self._artifact.write_json(run_id, "90_closeout.json", closeout.model_dump())
        self._artifact.write_md(run_id, "90_closeout.md", self._format_closeout_md(closeout))

    def _format_closeout_md(self, closeout: CloseoutResult) -> str:
        lines = [
            f"# Closeout Report",
            f"\nRun ID: {closeout.run_id}",
            f"\n## Summary\n\n{closeout.summary}",
            f"\n## Progress",
            f"- Completed Phases: {', '.join(closeout.completed_phases)}",
            f"- Tasks: {closeout.completed_tasks}/{closeout.total_tasks}",
            f"- Overall Confidence: {closeout.overall_confidence:.2f}",
        ]
        return "\n".join(lines)
