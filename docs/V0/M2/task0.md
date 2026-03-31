# Task 0：SDD Schemas

## 主体

在 `src/orchestrator/schemas/` 下新增 SDD 相关数据结构定义，为 M2 所有模块提供类型基础。

## 依赖

- Task 0 M1（schemas 包已存在）

## 任务

### 0.1 新增 `sdd_state.py`

定义 SDD 六阶段枚举和运行状态：

```python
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
```

注意：S4 和 S5 之间会交替循环（每 phase 执行后 review），但 SDDStage 只标记大阶段。

### 0.2 新增 `task_def.py`

定义 PhasePlan 和 TaskDef 数据结构：

```python
from pydantic import BaseModel, Field

class TaskDef(BaseModel):
    task_id: str                          # "T01"
    phase_id: str                         # "P01"
    goal: str                             # task 目标描述
    owner_cli: str = "claude_code"        # 执行 agent
    files: list[str] = []                 # 涉及的文件列表
    dependencies: list[str] = []          # 依赖的其他 task_id
    plan_hint: str = ""                   # 给 agent 的执行提示
    verify: list[str] = []                # 验证命令列表
    done_definition: list[str] = []       # 完成条件

class PhaseDef(BaseModel):
    phase_id: str                         # "P01"
    goal: str                             # phase 目标
    tasks: list[str]                      # task_id 列表 ["T01", "T02"]
    estimated_files: list[str] = []       # 预计涉及的文件
    dependencies: list[str] = []          # 依赖的其他 phase_id

class PhasePlan(BaseModel):
    phases: list[PhaseDef]
```

### 0.3 扩展 `run_state.py`

`RunState.current_stage` 目前类型是 `FixBugStage`，需要支持 SDD 流程。方案：使用 Union 类型或泛化。

```python
from typing import Union

class RunState(BaseModel):
    run_id: str
    current_stage: Union[FixBugStage, SDDStage]
    artifacts: list[str] = []
    started_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
```

### 0.4 新增 `routing.py`

定义路由规则的数据结构：

```python
class StageRule(BaseModel):
    proposal_agents: list[str] = []       # 角色名列表 ["main", "secondary"]
    summarizer: str = "main"              # 汇总者角色
    executor: str = ""                    # 执行者角色（S4）
    reviewer_agents: list[str] = []       # 审阅者角色（S5）
    task_routing: str = "disabled"        # "enabled" 或 "disabled"

class TaskRoutingRule(BaseModel):
    preferred: str                        # 首选 agent_id
    fallback: str = ""                    # 备选 agent_id

class RoutingConfig(BaseModel):
    stage_rules: dict[str, StageRule]
    task_routing: dict[str, TaskRoutingRule] = {}
```

## 方向

- 所有 SDD 数据结构用 Pydantic BaseModel，支持 JSON 序列化
- TaskDef 和 PhasePlan 用于 planner 的输入/输出
- RoutingConfig 用于 router 加载 `routing.yaml`
- RunState 的 current_stage 支持 FixBugStage 和 SDDStage 两种枚举

## 验收条件

- [ ] `SDDStage` 包含 9 个成员：INIT + S0~S6 + DONE
- [ ] `TaskDef` 必填字段：task_id, phase_id, goal
- [ ] `PhasePlan` 能从 JSON 反序列化
- [ ] `RunState` 的 current_stage 接受 FixBugStage 和 SDDStage
- [ ] `RoutingConfig` 能从 routing.yaml 解析
- [ ] 单元测试覆盖率 > 90%，测试文件：`tests/unit/test_sdd_schemas.py`
