# Task 1：Artifact Manager SDD 扩展

## 主体

在 M1 的 `ArtifactManager` 基础上扩展，支持 SDD 流程更复杂的目录结构（tasks/、phases/、reviews/ 子目录）。

## 依赖

- M1 Task 2（ArtifactManager）
- M2 Task 0（SDDStage、PhasePlan、TaskDef）

## 任务

### 1.1 新增子目录保障方法

```python
def _ensure_subdir(self, run_id: str, subdir: str) -> Path:
    """确保 run 下的子目录存在，返回其绝对路径。"""
    run_path = self._resolve(run_id)
    subdir_path = run_path / subdir
    subdir_path.mkdir(parents=True, exist_ok=True)
    return subdir_path
```

封装三个语义化方法：

```python
def ensure_tasks_dir(self, run_id: str) -> Path:
    return self._ensure_subdir(run_id, "tasks")

def ensure_phases_dir(self, run_id: str) -> Path:
    return self._ensure_subdir(run_id, "phases")

def ensure_reviews_dir(self, run_id: str) -> Path:
    return self._ensure_subdir(run_id, "reviews")
```

### 1.2 批量读取方法

```python
def read_many(self, run_id: str, paths: list[str]) -> dict[str, str]:
    """
    一次性读取多个工件。
    返回 {relative_path: content} 字典。
    不存在的文件跳过（不在结果中），不抛异常。
    """
    result = {}
    for p in paths:
        try:
            result[p] = self.read(run_id, p)
        except FileNotFoundError:
            continue
    return result
```

### 1.3 SDD 目录结构校验

```python
def validate_sdd_structure(self, run_id: str) -> list[str]:
    """
    检查 SDD run 的必要工件是否存在。
    返回缺失文件列表（空列表表示全部存在）。

    必要文件（按阶段检查）：
    - 始终需要：00_meta.json
    - S1 后需要：10_what.md
    - S2 后需要：20_implement.md
    - S3 后需要：30_phase_plan.md, 30_phase_plan.json
    """
    errors = []
    if not self.exists(run_id, "00_meta.json"):
        errors.append("00_meta.json")
        return errors  # meta 不存在无法推断阶段

    meta = self.read_json(run_id, "00_meta.json")
    history = meta.get("history", [])
    reached_stages = {h.get("to_state", "") for h in history}

    if "S1_WHAT_DRAFT" in reached_stages and not self.exists(run_id, "10_what.md"):
        errors.append("10_what.md")
    if "S2_HOW_DRAFT" in reached_stages and not self.exists(run_id, "20_implement.md"):
        errors.append("20_implement.md")
    if "S3_TASK_PLANNING" in reached_stages:
        if not self.exists(run_id, "30_phase_plan.md"):
            errors.append("30_phase_plan.md")
        if not self.exists(run_id, "30_phase_plan.json"):
            errors.append("30_phase_plan.json")

    return errors
```

### 1.4 create_run 适配 SDD

M1 的 `create_run` 已支持 `mode="sdd"` 创建在 `runs/` 下。无需修改 `create_run` 逻辑，但 `write_md` / `write_json` 已经支持子目录自动创建。验证现有代码是否兼容。

## 方向

- 不破坏 M1 的 fix_bug 流程——所有新增方法对 fix_bug run 也可用
- `validate_sdd_structure` 是保守校验：只检查已达到阶段的必要工件，不要求全部
- `read_many` 返回字典，调用方按需取用
- 子目录创建幂等：多次调用 `ensure_*_dir` 安全

## 参考开源项目

| 项目 | 参考点 | 文件 |
|------|--------|------|
| Spec Kit | 7 阶段文件结构 | `templates/` — 每阶段对应独立文件 |
| OpenHands | 事件日志存储 | `openhands/storage/` — 按目录组织 |

## 验收条件

- [ ] `ensure_tasks_dir` / `ensure_phases_dir` / `ensure_reviews_dir` 创建正确子目录
- [ ] `read_many` 一次读取多个工件，不存在者跳过
- [ ] `read_many` 返回的 key 是传入的 relative_path
- [ ] `validate_sdd_structure` 对空 run 返回 `["00_meta.json"]` 错误
- [ ] `validate_sdd_structure` 对完整 SDD run 返回空列表
- [ ] `validate_sdd_structure` 只检查已达到阶段的工件
- [ ] M1 的 fix_bug 测试全部仍然通过
- [ ] 单元测试覆盖率 > 90%，测试文件：`tests/unit/test_artifact.py`（追加）
