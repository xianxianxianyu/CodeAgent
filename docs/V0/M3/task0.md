# Task 0：Review Schemas

## 主体

在 `src/orchestrator/schemas/` 下新增 Review 和 Closeout 相关数据结构定义，为 M3 所有模块提供类型基础。

## 依赖

- M2 Task 0（schemas 包已存在）

## 任务

### 0.1 新增 `review.py`

定义 ReviewResult 数据结构：

```python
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
```

### 0.2 新增 `closeout.py`

定义 CloseoutResult 数据结构：

```python
from pydantic import BaseModel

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
```

### 0.3 扩展 `execution.py`

新增 VerifyResult（M1 已有基础版，需扩展）：

```python
class VerifyResult(BaseModel):
    command: str
    status: str  # "passed" | "failed"
    output: str = ""
    duration_seconds: float = 0.0
```

## 方向

- 所有数据结构用 Pydantic BaseModel，支持 JSON 序列化
- ReviewResult 用于 reviewer.py 的输入/输出
- CloseoutResult 用于 synthesizer.py 的输出
- confidence 默认值 0.5（中等信心）

## 验收条件

- [ ] ReviewResult 必填字段：phase_id, reviewer_cli, summary
- [ ] ReviewIssue 必填字段：issue
- [ ] CloseoutResult 必填字段：run_id, summary
- [ ] 所有 schema 能从 JSON 反序列化
- [ ] 单元测试覆盖率 > 90%，测试文件：`tests/unit/test_review_schemas.py`
