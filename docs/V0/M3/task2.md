# Task 2：Closeout Synthesizer

## 主体

实现 `src/orchestrator/core/synthesizer.py` — S6 阶段的总结模块，汇总所有 phase 执行记录和副 CLI review，产出最终结论文档。

## 依赖

- M2 Task 1（ArtifactManager）
- M2 Task 5（ExecutionRunner）
- M3 Task 0（CloseoutResult schemas）
- M3 Task 1（PhaseReviewer）

## 任务

### 2.1 实现 `CloseoutSynthesizer` 类

```python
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
```

### 2.2 收集执行记录和 review

```python
def _collect_exec_records(self, run_id: str) -> list[dict]:
    """读取所有 phase 执行记录。"""
    artifacts = self._artifact.list_artifacts(run_id)
    phase_files = [a for a in artifacts if a.startswith("phases/") and a.endswith("_exec.md")]

    records = []
    for pf in phase_files:
        phase_id = pf.split("/")[1].split("_exec")[0]
        content = self._artifact.read(run_id, pf)
        records.append({"phase_id": phase_id, "content": content})
    return records

def _collect_reviews(self, run_id: str) -> list[ReviewResult]:
    """读取所有 phase review。"""
    artifacts = self._artifact.list_artifacts(run_id)
    review_files = [a for a in artifacts if a.startswith("reviews/") and a.endswith(".json")]

    reviews = []
    for rf in review_files:
        try:
            data = self._artifact.read_json(run_id, rf)
            reviews.append(ReviewResult(**data))
        except:
            continue
    return reviews
```

### 2.3 问题分类

```python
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
```

### 2.4 Closeout prompt 构建

```python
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
```

### 2.5 响应解析

```python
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
```

## 方向

- 所有 phase 的 must_fix 都被收集（不遗漏）
- 无 review 文件时能正常生成 closeout
- overall_confidence 基于各 review 的 confidence 加权计算
- 解析失败时返回基础版 closeout，不阻塞流程

## 参考开源项目

| 项目 | 参考点 | 文件 |
|------|--------|------|
| Spec Kit | `/speckit.analyze` 一致性分析 | `templates/commands/analyze.md` |
| OpenHands | `end_delegate` 结果收集 | `openhands/controller/agent_controller.py:796-861` |

## 验收条件

- [ ] `synthesize` 产出 `90_closeout.md` 和 `90_closeout.json`
- [ ] 所有 phase 的 must_fix 都被收集到
- [ ] 无 review 文件时能正常生成 closeout
- [ ] overall_confidence 基于各 review 的 confidence 计算
- [ ] 单元测试覆盖率 > 90%，测试文件：`tests/unit/test_synthesizer.py`
