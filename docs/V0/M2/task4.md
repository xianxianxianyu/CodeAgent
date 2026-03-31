# Task 4：Orchestrator Kernel（SDD 完整版）

## 主体

在 M1 的 `FixBugOrchestrator` 基础上，扩展 `orchestrator.py` 新增 `SDDOrchestrator` 类，实现完整的 SDD 六阶段状态机。

## 依赖

- M1 Task 1~6（schemas, artifact, registry, runner, orchestrator）
- M2 Task 0（SDDStage schemas）
- M2 Task 1（ArtifactManager SDD 扩展）
- M2 Task 2（StageRouter）
- M2 Task 3（TaskPlanner）

## 任务

### 4.1 实现 `SDDOrchestrator` 类

```python
from orchestrator.core.artifact import ArtifactManager
from orchestrator.core.registry import CLIRegistry
from orchestrator.core.runner import ExecutionRunner
from orchestrator.core.router import StageRouter
from orchestrator.core.planner import TaskPlanner
from orchestrator.schemas.run_state import SDDStage, RunState


class SDDOrchestrator:
    def __init__(
        self,
        artifact_mgr: ArtifactManager,
        registry: CLIRegistry,
        runner: ExecutionRunner,
        router: StageRouter,
        planner: TaskPlanner,
    ):
        self._artifact = artifact_mgr
        self._registry = registry
        self._runner = runner
        self._router = router
        self._planner = planner

    def start_sdd(self, request: str, project_root: str = ".") -> str:
        """
        启动 SDD 流程。
        1. 获取 main CLI
        2. 创建 run（mode="sdd"）
        3. 更新 meta
        4. 推进到 S0_BASE_CONTEXT
        5. 返回 run_id
        """
        main = self._registry.get_main()
        slug = request.lower().replace(" ", "-")[:40]
        run_id = self._artifact.create_run("sdd", slug)
        self._artifact.update_meta(
            run_id,
            main_cli=main.id,
            project_root=project_root,
            user_request=request,
        )
        self._advance_once(run_id)
        return run_id

    def advance(self, run_id: str) -> str:
        """推进一个阶段。"""
        stage = self._infer_stage(run_id)
        if stage == SDDStage.DONE:
            raise RuntimeError("run already completed")
        try:
            return self._advance_once(run_id)
        except Exception as e:
            self._artifact.update_status(run_id, "error")
            self._artifact.write_md(run_id, "error.md", f"# 错误\n\n{e}")
            raise

    def run_to_completion(self, run_id: str) -> RunState:
        """驱动到 DONE。最大循环 20 次（SDD 阶段多）。"""
        for _ in range(20):
            stage = self._infer_stage(run_id)
            if stage == SDDStage.DONE:
                return self.get_state(run_id)
            self._advance_once(run_id)
        raise RuntimeError("run_to_completion 超过最大循环次数 (20)")

    def resume(self, run_id: str) -> RunState:
        meta = self._artifact.read_json(run_id, "00_meta.json")
        if meta.get("status") == "done":
            raise RuntimeError("run already completed")
        stage = self._infer_stage(run_id)
        return RunState(run_id=run_id, current_stage=stage)

    def get_state(self, run_id: str) -> RunState:
        stage = self._infer_stage(run_id)
        return RunState(run_id=run_id, current_stage=stage)
```

### 4.2 SDD 状态转移实现

```python
def _advance_once(self, run_id: str) -> str:
    stage = self._infer_stage(run_id)
    meta = self._artifact.read_json(run_id, "00_meta.json")
    main_cli = self._registry.get_main().id

    if stage == SDDStage.INIT:
        # INIT -> S0_BASE_CONTEXT：加载项目上下文
        prompt = f"""加载项目上下文。

## 用户需求
{meta.get("user_request", "")}

## 项目路径
{meta.get("project_root", ".")}

请扫描项目结构，识别技术栈、编码规范、已有代码模式。输出结构化的上下文摘要。
"""
        result = self._runner.run_task(run_id, "S0", main_cli, prompt)
        self._artifact.write_md(run_id, "00_context.md", result.summary)
        next_stage = SDDStage.S0_BASE_CONTEXT

    elif stage == SDDStage.S0_BASE_CONTEXT:
        # S0 -> S1：What Draft（主副都出方案，主汇总）
        self._run_multi_agent_stage(run_id, "S1_WHAT_DRAFT", meta, main_cli)
        next_stage = SDDStage.S1_WHAT_DRAFT

    elif stage == SDDStage.S1_WHAT_DRAFT:
        # S1 -> S2：How Draft（主副都出方案，主汇总）
        self._run_multi_agent_stage(run_id, "S2_HOW_DRAFT", meta, main_cli)
        next_stage = SDDStage.S2_HOW_DRAFT

    elif stage == SDDStage.S2_HOW_DRAFT:
        # S2 -> S3：Task Planning（只主 CLI）
        self._planner.build_phase_plan(run_id, main_cli)
        next_stage = SDDStage.S3_TASK_PLANNING

    elif stage == SDDStage.S3_TASK_PLANNING:
        # S3 -> S4：Phase Execution
        self._run_phase_execution(run_id, meta, main_cli)
        next_stage = SDDStage.S4_PHASE_EXECUTION

    elif stage == SDDStage.S4_PHASE_EXECUTION:
        # S4 完成后 -> S6 Closeout（S5 在 S4 内部循环处理）
        self._run_closeout(run_id, meta, main_cli)
        next_stage = SDDStage.S6_CLOSEOUT

    elif stage == SDDStage.S6_CLOSEOUT:
        # S6 -> DONE
        next_stage = SDDStage.DONE

    else:
        raise RuntimeError(f"无法从 {stage} 转移，已是终态")

    new_status = "running" if next_stage != SDDStage.DONE else "done"
    self._artifact.update_status(
        run_id, new_status, transition_from=stage.value
    )
    return next_stage.value
```

### 4.3 多 Agent 阶段（S1、S2）

```python
def _run_multi_agent_stage(self, run_id: str, stage: str, meta: dict, main_cli: str):
    """S1/S2 的主副提案 + 主汇总流程。"""
    agents = self._router.route_stage_agents(stage, run_id)
    request = meta.get("user_request", "")

    # M2 先做顺序执行（不做并行）
    proposals = []
    for agent_id in agents:
        if stage == "S1_WHAT_DRAFT":
            prompt = f"""阅读以下用户需求，产出 what 草案。
只关注 WHAT 和 WHY，不谈 HOW。

用户需求：{request}

输出 markdown，包含：
- ## 目标
- ## 用户场景（P1/P2/P3 优先级）
- ## 成功标准
- ## 假设与约束
"""
        else:  # S2_HOW_DRAFT
            prompt = """阅读 what.md 和项目代码，产出实现方案。
只关注 HOW，不重复 WHAT。

输出 markdown，包含：
- ## 技术选型
- ## 架构设计
- ## 文件列表
- ## 接口设计
"""
            # 附带 what.md 上下文
            # 通过 runner 的 context_files 机制传入

        context = ["10_what.md"] if stage == "S2_HOW_DRAFT" else []
        result = self._runner.run_task(
            run_id, f"{stage}-{agent_id}", agent_id, prompt,
            context_files=context
        )
        proposals.append(result.summary)

    # 主汇总
    summarizer = self._router.get_summarizer(stage)
    summary_prompt = f"""你是主规划者。以下是 {len(proposals)} 份草案，请汇总为一份统一的文档。
保留所有有价值的角度，去除矛盾，标记需要澄清的点。

"""
    for i, p in enumerate(proposals, 1):
        summary_prompt += f"## 草案 {i}\n{p}\n\n"

    summary_result = self._runner.run_task(
        run_id, f"{stage}-summary", summarizer, summary_prompt
    )

    filename = "10_what.md" if stage == "S1_WHAT_DRAFT" else "20_implement.md"
    self._artifact.write_md(run_id, filename, summary_result.summary)
```

### 4.4 Phase Execution + Phase Review 循环

```python
def _run_phase_execution(self, run_id: str, meta: dict, main_cli: str):
    """S4: 逐 phase 执行，每个 phase 后做 S5 review。"""
    plan_data = self._artifact.read_json(run_id, "30_phase_plan.json")
    self._artifact.ensure_phases_dir(run_id)
    self._artifact.ensure_reviews_dir(run_id)

    for phase in plan_data.get("phases", []):
        phase_id = phase["phase_id"]
        # 读取 phase 的 tasks
        task_ids = phase.get("tasks", [])
        results = []
        for tid in task_ids:
            try:
                task = self._artifact.read_json(run_id, f"tasks/{tid}.json")
            except FileNotFoundError:
                continue

            # 构造执行 prompt
            prompt = f"""执行以下 task：

## Task: {task['task_id']} - {task['goal']}
**涉及文件**: {', '.join(task.get('files', []))}
**执行提示**: {task.get('plan_hint', '')}

完成标准：
"""
            for d in task.get("done_definition", []):
                prompt += f"- {d}\n"

            result = self._runner.run_task(
                run_id, f"S4-{tid}", main_cli, prompt
            )
            results.append({"task_id": tid, "status": result.status, "summary": result.summary})

        # 写 phase 执行记录
        self._artifact.write_md(
            run_id, f"phases/{phase_id}_exec.md",
            self._format_phase_exec(phase_id, phase["goal"], results)
        )

        # S5: Phase Review（副 CLI 审阅）
        self._run_phase_review(run_id, phase_id)

def _run_phase_review(self, run_id: str, phase_id: str):
    """S5: 副 CLI 审阅 phase 执行结果。"""
    reviewers = self._router.route_stage_agents("S5_PHASE_REVIEW", run_id)
    if not reviewers:
        # 没有可用的 reviewer，跳过
        return

    exec_content = self._artifact.read(run_id, f"phases/{phase_id}_exec.md")
    prompt = f"""请审阅以下 phase 执行结果，检查质量和完整性。

## Phase {phase_id} 执行记录
{exec_content}

请输出审阅意见，包含：
- 是否所有 task 都按计划完成
- 代码质量评价
- 需要返工的点（如果有）
"""

    result = self._runner.run_task(
        run_id, f"S5-{phase_id}", reviewers[0], prompt,
        context_files=[f"phases/{phase_id}_exec.md"]
    )
    self._artifact.write_md(
        run_id, f"reviews/{phase_id}_secondary_review.md", result.summary
    )
```

### 4.5 Closeout

```python
def _run_closeout(self, run_id: str, meta: dict, main_cli: str):
    """S6: 主 CLI 汇总收口。"""
    # 收集所有 phase exec 和 review
    artifacts = self._artifact.list_artifacts(run_id)
    phase_execs = [a for a in artifacts if a.startswith("phases/") and a.endswith("_exec.md")]
    reviews = [a for a in artifacts if a.startswith("reviews/")]

    prompt = f"""请汇总整个 SDD 流程的执行结果。

## 需求
{meta.get("user_request", "")}

## Phase 执行记录数量：{len(phase_execs)}
## Review 记录数量：{len(reviews)}

请输出收口文档，包含：
- ## 执行摘要
- ## 已完成功能
- ## 已知限制
- ## 后续建议
"""
    result = self._runner.run_task(run_id, "S6", main_cli, prompt)
    self._artifact.write_md(run_id, "90_closeout.md", result.summary)
```

### 4.6 SDD 状态推断

```python
def _infer_stage(self, run_id: str) -> SDDStage:
    """从工件存在性推断 SDD 当前阶段。"""
    meta = self._artifact.read_json(run_id, "00_meta.json")
    if meta.get("status") == "done":
        return SDDStage.DONE

    if self._artifact.exists(run_id, "90_closeout.md"):
        return SDDStage.S6_CLOSEOUT
    elif self._artifact.exists(run_id, "phases/"):
        return SDDStage.S4_PHASE_EXECUTION
    elif self._artifact.exists(run_id, "30_phase_plan.md"):
        return SDDStage.S3_TASK_PLANNING
    elif self._artifact.exists(run_id, "20_implement.md"):
        return SDDStage.S2_HOW_DRAFT
    elif self._artifact.exists(run_id, "10_what.md"):
        return SDDStage.S1_WHAT_DRAFT
    elif self._artifact.exists(run_id, "00_context.md"):
        return SDDStage.S0_BASE_CONTEXT
    else:
        return SDDStage.INIT
```

### 4.7 辅助方法

```python
def _format_phase_exec(self, phase_id: str, goal: str, results: list[dict]) -> str:
    lines = [f"# Phase {phase_id}: {goal}\n"]
    for r in results:
        lines.append(f"## {r['task_id']}: {r['status']}")
        lines.append(r.get("summary", ""))
        lines.append("")
    return "\n".join(lines)
```

## 方向

- `SDDOrchestrator` 和 `FixBugOrchestrator` 是并列的独立类，不在同一个继承层次
- Router 负责"谁来做"，Planner 负责"怎么拆"，Orchestrator 负责"什么时候做什么"
- S4/S5 在 `_advance_once` 中作为 S3→S4 一步完成（内部循环 phases）
- M2 先做顺序执行（agents 不并行），后续 M3 可加并行
- `_infer_stage` 用文件存在性判断，但 `phases/` 目录存在即代表进入 S4

## 参考开源项目

| 项目 | 参考点 | 文件 |
|------|--------|------|
| OpenHands | 状态转移 | `openhands/controller/agent_controller.py:521-531` |
| Spec Kit | 7 阶段流 | `templates/commands/` — 每阶段一个命令模板 |
| Cline | Plan/Act 边界 | `src/core/prompts/system-prompt/components/act_vs_plan_mode.ts` |

## 验收条件

- [ ] `start_sdd` 创建 run 并推进到 S0_BASE_CONTEXT（mock runner 时）
- [ ] S1 产出 `10_what.md`，内容包含目标、用户场景
- [ ] S2 产出 `20_implement.md`，包含技术选型、架构设计
- [ ] S3 产出 `30_phase_plan.md` + `30_phase_plan.json` + `tasks/` 目录
- [ ] S4 每个 phase 产出 `phases/Pxx_exec.md`
- [ ] S5 每个 phase 产出 `reviews/Pxx_secondary_review.md`（有副 CLI 时）
- [ ] S6 产出 `90_closeout.md`
- [ ] 状态转移有完整 history 记录
- [ ] 任意阶段中断后 `resume` 能从断点继续
- [ ] `advance` 在 DONE 状态时抛 RuntimeError
- [ ] `run_to_completion` 循环超过 20 次时抛 RuntimeError
- [ ] M1 的 fix_bug 测试全部仍然通过
- [ ] 单元测试覆盖率 > 85%，测试文件：`tests/unit/test_sdd_orchestrator.py`
