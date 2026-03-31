# Task 5：Execution Runner（基础版）

## 主体

实现 `src/orchestrator/core/runner.py`，Orchestrator 和 Adapter 之间的执行层。接收 task 描述，调用对应 CLI，收集结果，写入工件。

## 依赖

- Task 1（schemas：`ExecutionResult`）
- Task 2（ArtifactManager：读写工件）
- Task 3（CLIRegistry：获取 agent 配置）
- Task 4（Adapter：发送 prompt 收响应）

## 任务

### 5.1 实现 ExecutionRunner 类

```python
class ExecutionRunner:
    def __init__(self, artifact_mgr: ArtifactManager, registry: CLIRegistry, adapter_factory):
        """
        adapter_factory: 可调用对象，create_adapter(transport) -> BaseAdapter
        """

    def run_task(self, run_id: str, task_id: str, agent_id: str, prompt: str,
                 context_files: list[str] | None = None,
                 timeout: int = 300) -> ExecutionResult:
        """
        执行单个 task 的完整流程：
        1. 获取执行前 git 快照 (git status --porcelain)
        2. 从 Registry 获取 agent 配置
        3. 创建对应 adapter
        4. 启动会话
        5. 发送 prompt（含 context_files 内容）
        6. 关闭会话
        7. 对比执行后 git diff
        8. 构造 ExecutionResult
        9. 写入工件 30_do.md
        10. 返回 ExecutionResult
        """
```

### 5.2 Git 变更追踪

```python
def _take_git_snapshot(self, project_root: str) -> str:
    """执行 git status --porcelain，返回输出"""

def _collect_changed_files(self, project_root: str, before_snapshot: str) -> list[str]:
    """
    对比执行前后 git diff --name-only。
    只返回 modified/added/deleted 的文件，排除 untracked。
    非 git 仓库时返回空列表，不崩溃。
    """
```

### 5.3 Context 拼装

```python
def _build_prompt_with_context(self, base_prompt: str, run_id: str,
                               context_files: list[str] | None) -> str:
    """
    如果有 context_files，把文件内容拼接到 prompt 前：

    ---
    ## 上下文文件

    ### 10_bug.md
    {artifact_mgr.read(run_id, "10_bug.md") 的内容}

    ### 20_plan.md
    {artifact_mgr.read(run_id, "20_plan.md") 的内容}

    ---
    {base_prompt}
    """
```

### 5.4 执行记录写入

```python
def _write_execution_record(self, run_id: str, result: ExecutionResult) -> None:
    """
    将 ExecutionResult 格式化为 markdown 写入 30_do.md。

    # 执行记录
    ## task_id: {task_id}
    ## status: {status}
    ## summary
    {summary}
    ## changed_files
    - {file1}
    ## duration
    {duration_seconds}s
    """
```

### 5.5 超时与错误处理

```python
def run_task(self, ...):
    start = time.time()
    try:
        # ... adapter 交互 ...
        duration = time.time() - start
        return ExecutionResult(status="success", duration_seconds=duration, ...)
    except TimeoutError:
        changed = self._collect_changed_files(project_root, before_snapshot)
        return ExecutionResult(
            status="timeout",
            changed_files=changed,
            summary=f"执行超时（{timeout}s）",
            duration_seconds=timeout,
        )
    except Exception as e:
        return ExecutionResult(
            status="error",
            error_message=str(e),
        )
```

## 方向

- Runner 是同步阻塞的：调用后等待结果，不异步
- git 操作通过 `subprocess.run` 调用 git 命令行
- context_files 是 ArtifactManager 中的相对路径，Runner 内部调用 artifact_mgr.read() 获取内容
- adapter 生命周期：每次 run_task 创建新 session，不复用
- 非 git 仓库时 `_collect_changed_files` 返回空列表，不崩溃

## 参考开源项目

| 项目 | 参考点 | 文件 |
|------|--------|------|
| OpenCode | TaskTool 执行：创建 child session -> prompt -> 收集结果 | `packages/opencode/src/tool/task.ts` |
| OpenHands | Action -> Observation 模式 | `openhands/events/action/action.py` + `observation/observation.py` |
| Cline | 工具执行 + checkpoint 保存 | `src/core/task/index.ts:2428-2491` |

## 验收条件

- [ ] `run_task` 能通过 mock adapter 完成一次"执行"，返回 ExecutionResult
- [ ] ExecutionResult 中 status/summary/changed_files/duration_seconds 正确填充
- [ ] `30_do.md` 被 ArtifactManager 正确写入
- [ ] context_files 内容被拼接到 prompt 前面
- [ ] agent 不可用时返回 status="error"，不崩溃
- [ ] 执行超时时返回 status="timeout"，不崩溃
- [ ] 非 git 仓库时 changed_files 为空列表，不崩溃
- [ ] 集成测试：用 CLIAdapter + `echo` 命令模拟 agent，验证 run_task 端到端
- [ ] 单元测试覆盖率 > 85%，测试文件：`tests/unit/test_runner.py`
