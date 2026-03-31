# Task 6：Orchestrator Kernel（fix bug 状态机）

## 主体

实现 `src/orchestrator/core/orchestrator.py`，系统的中枢状态机。M1 只实现 `fix bug` 的 5 状态流转。

## 依赖

- Task 1（schemas：`RunMeta`, `RunState`, `FixBugStage`）
- Task 2（ArtifactManager）
- Task 3（CLIRegistry）
- Task 5（ExecutionRunner）

## 任务

### 6.1 实现 FixBugOrchestrator 类

```python
class FixBugOrchestrator:
    def __init__(self, artifact_mgr: ArtifactManager, registry: CLIRegistry, runner: ExecutionRunner):
        self._artifact = artifact_mgr
        self._registry = registry
        self._runner = runner

    def start_fix_bug(self, request: str, project_root: str) -> str:
        """
        启动 fix bug 流程。
        1. 获取 main CLI 配置
        2. 创建 run（artifact.create_run("fix_bug", slugify(request))）
        3. 更新 meta：写入 main_cli、project_root、user_request
        4. 推进到 BUG_UNDERSTAND
        5. 返回 run_id
        """

    def advance(self, run_id: str) -> str:
        """
        推进一个阶段。
        1. 读取当前状态（从工件存在性推断）
        2. 根据当前阶段决定下一步
        3. 执行阶段逻辑（调用 Runner）
        4. 更新 meta status 和 history
        5. 返回下一阶段名

        DONE 状态时抛 RuntimeError("run already completed")
        """

    def run_to_completion(self, run_id: str) -> RunState:
        """
        驱动 run 从当前状态一直执行到 DONE。
        循环调用 advance 直到 DONE。
        最大循环次数 = 10（安全阀）。
        """

    def resume(self, run_id: str) -> RunState:
        """
        恢复一个中断的 run。
        1. 读取 00_meta.json
        2. 检查 status 不是 "done"
        3. 推断当前阶段
        4. 返回 RunState
        """

    def get_state(self, run_id: str) -> RunState:
        """读取 run 的当前状态"""
```

### 6.2 状态转移实现

```python
def _advance_once(self, run_id: str) -> str:
    """执行一次状态转移，返回新阶段名"""
    state = self._infer_stage(run_id)
    meta = self._artifact.read_json(run_id, "00_meta.json")
    main_cli = self._registry.get_main().id

    if state == FixBugStage.INIT:
        # INIT -> BUG_UNDERSTAND
        prompt = f"""分析以下 bug 并输出描述。

## 用户报告的问题
{meta.get("user_request", "")}

请分析项目代码，找出 bug 原因，输出 markdown 格式的 bug 描述。
包含：问题描述、复现步骤、根因分析。
"""
        result = self._runner.run_task(run_id, "understand", main_cli, prompt)
        self._artifact.write_md(run_id, "10_bug.md", result.summary)
        next_stage = FixBugStage.BUG_UNDERSTAND

    elif state == FixBugStage.BUG_UNDERSTAND:
        # BUG_UNDERSTAND -> QUICK_PLAN
        prompt = """阅读 10_bug.md 和相关代码，输出修复计划。

计划要求：
- 具体修改哪些文件
- 每处修改的内容
- 不修改不相关的代码
"""
        result = self._runner.run_task(run_id, "plan", main_cli, prompt,
                                       context_files=["10_bug.md"])
        self._artifact.write_md(run_id, "20_plan.md", result.summary)
        next_stage = FixBugStage.QUICK_PLAN

    elif state == FixBugStage.QUICK_PLAN:
        # QUICK_PLAN -> DO
        prompt = """按照 20_plan.md 中的计划执行修复。

要求：
- 严格按计划修改
- 修改完成后运行相关测试（如果有）
- 不做计划外的修改
"""
        result = self._runner.run_task(run_id, "fix", main_cli, prompt,
                                       context_files=["10_bug.md", "20_plan.md"])
        next_stage = FixBugStage.DO

    elif state == FixBugStage.DO:
        # DO -> DONE
        next_stage = FixBugStage.DONE

    else:
        raise RuntimeError(f"无法从 {state} 转移，已是终态")

    # 更新 meta
    self._artifact.update_status(run_id, "running" if next_stage != FixBugStage.DONE else "done",
                                  transition_from=state.value)
    return next_stage.value
```

### 6.3 状态推断（用于 resume）

```python
def _infer_stage(self, run_id: str) -> FixBugStage:
    """
    从工件存在性推断当前阶段。

    判断逻辑：
    1. 如果 30_do.md 存在 -> DO（准备转到 DONE）
    2. 如果 20_plan.md 存在 -> QUICK_PLAN（准备转到 DO）
    3. 如果 10_bug.md 存在 -> BUG_UNDERSTAND（准备转到 QUICK_PLAN）
    4. 否则 -> INIT
    """
    if self._artifact.exists(run_id, "30_do.md"):
        return FixBugStage.DO
    elif self._artifact.exists(run_id, "20_plan.md"):
        return FixBugStage.QUICK_PLAN
    elif self._artifact.exists(run_id, "10_bug.md"):
        return FixBugStage.BUG_UNDERSTAND
    else:
        return FixBugStage.INIT
```

### 6.4 错误处理

```python
def advance(self, run_id: str) -> str:
    try:
        return self._advance_once(run_id)
    except Exception as e:
        self._artifact.update_status(run_id, "error")
        self._artifact.write_md(run_id, "error.md", f"# 错误\n\n{str(e)}")
        raise
```

## 方向

- Orchestrator 不直接调 adapter，只通过 Runner 间接调用
- 状态转移同步：一次 advance 完成一个阶段
- `start_fix_bug` 创建 run 并推进到 BUG_UNDERSTAND，后续由调用者 advance 或 run_to_completion
- 错误不吞：advance 失败时更新 status=error 并重新抛出
- run_to_completion 循环上限 10 次，防止无限循环

## 参考开源项目

| 项目 | 参考点 | 文件 |
|------|--------|------|
| OpenHands | AgentController.on_event() 状态分发 | `openhands/controller/agent_controller.py:454-486` |
| OpenHands | AgentState 枚举和状态转移 | `openhands/core/schema/agent.py:11-58` |
| Cline | Plan/Act 边界切换 | `src/core/controller/index.ts:388` |

## 验收条件

- [ ] `start_fix_bug` 创建 run 并自动推进到 BUG_UNDERSTAND（mock runner 时）
- [ ] `advance` 推进 BUG_UNDERSTAND -> QUICK_PLAN -> DO -> DONE
- [ ] 每次状态转移后 `00_meta.json` 的 history 增加 1 条记录
- [ ] `00_meta.json` 最终 status 为 "done"
- [ ] `10_bug.md`、`20_plan.md` 被正确写入
- [ ] `resume` 能从任意中断的阶段恢复
- [ ] `run_to_completion` 能从 INIT 自动跑到 DONE
- [ ] `advance` 在 DONE 状态时抛 RuntimeError
- [ ] 阶段执行失败时 status 更新为 "error"，已有工件不丢失
- [ ] `run_to_completion` 循环超过 10 次时抛 RuntimeError
- [ ] 单元测试覆盖率 > 90%，测试文件：`tests/unit/test_orchestrator.py`
