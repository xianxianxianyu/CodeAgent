# Task 1：Schema 定义层

## 主体

在 `src/orchestrator/schemas/` 下用 Pydantic v2 定义所有 M1 需要的数据结构。这是所有核心模块的数据契约层。

## 任务

### 1.1 Meta Schema (`schemas/meta.py`)

定义 `RunMeta` 模型，对应 `00_meta.json`：

```python
class RunMeta(BaseModel):
    run_id: str                          # "2026-03-30-login-null-pointer"
    mode: Literal["fix_bug", "sdd"]      # 入口模式
    project_root: str                    # 项目绝对路径
    main_cli: str                        # 主 CLI 的 agent_id
    secondary_clis: list[str] = []       # SDD 用，fix_bug 为空
    created_at: datetime                 # ISO8601
    status: Literal["init", "running", "done", "error", "paused"]
    history: list[StatusTransition] = [] # 状态转移记录

class StatusTransition(BaseModel):
    from_state: str                      # "INIT"
    to_state: str                        # "BUG_UNDERSTAND"
    at: datetime                         # 时间戳
```

### 1.2 AgentConfig Schema (`schemas/agent.py`)

定义 `AgentConfig` 模型，对应 `agents.yaml` 中的单个 agent：

```python
class AgentConfig(BaseModel):
    id: str                              # "claude_code"
    role: Literal["main", "secondary", "specialist"]
    transport: Literal["acp", "cli"]     # 通信方式
    command: str                         # "claude"
    args: list[str] = []                 # ["--acp"]
    env: dict[str, str] = {}             # 环境变量
    strengths: list[str] = []            # ["planning", "architecture"]
    preferred_stages: list[str] = []     # ["S1", "S2", "S3"]
    writable: bool = True                # 是否允许写文件

class AgentsConfig(BaseModel):
    version: int = 1
    agents: list[AgentConfig]
```

### 1.3 RunState Schema (`schemas/run_state.py`)

定义运行时状态，Orchestrator 用：

```python
class FixBugStage(str, Enum):
    INIT = "INIT"
    BUG_UNDERSTAND = "BUG_UNDERSTAND"
    QUICK_PLAN = "QUICK_PLAN"
    DO = "DO"
    DONE = "DONE"

class RunState(BaseModel):
    run_id: str
    current_stage: FixBugStage
    artifacts: list[str] = []            # 已生成的工件相对路径
    started_at: datetime
    updated_at: datetime
```

### 1.4 ExecutionResult Schema (`schemas/execution.py`)

定义执行结果，Runner 用：

```python
class ExecutionResult(BaseModel):
    task_id: str
    agent_id: str
    status: Literal["success", "error", "timeout"]
    changed_files: list[str] = []
    summary: str = ""
    verify_results: list[VerifyResult] = []
    duration_seconds: float = 0.0
    error_message: str = ""

class VerifyResult(BaseModel):
    command: str
    status: Literal["passed", "failed", "skipped"]
    output: str = ""
    duration_seconds: float = 0.0
```

## 方向

- 所有 schema 用 Pydantic v2 BaseModel，自带 JSON 序列化/反序列化和校验
- schema 之间不互相导入业务逻辑，只定义纯数据结构
- 字段名和结构与 M1 文档中的 JSON Schema 严格对齐
- 每个 schema 写对应的单元测试：构造、JSON round-trip、校验失败用例

## 参考开源项目

| 项目 | 参考点 | 文件 |
|------|--------|------|
| OpenCode | Zod schema 定义 agent、session、message 等 | `packages/opencode/src/agent/agent.ts` — Agent.Info zod schema |
| OpenHands | dataclass 定义 State、Event、Action、Observation | `openhands/controller/state/state.py` — State dataclass |

## 验收条件

- [ ] `RunMeta` 能正确序列化为 JSON 并反序列化回来，字段不丢失
- [ ] `RunMeta.history` 能追加 `StatusTransition` 不覆盖旧记录
- [ ] `AgentConfig` 校验：缺少 `id` 或 `role` 时 ValidationError
- [ ] `AgentConfig.transport` 只接受 `"acp"` 或 `"cli"`，其他值 ValidationError
- [ ] `ExecutionResult` 的 `status` 为 `"error"` 时 `error_message` 非空
- [ ] 所有 schema 有对应的单元测试文件 `tests/unit/test_schemas.py`
- [ ] 测试覆盖率 > 95%
