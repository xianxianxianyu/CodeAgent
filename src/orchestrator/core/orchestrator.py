from __future__ import annotations

from orchestrator.core.artifact import ArtifactManager
from orchestrator.core.registry import CLIRegistry
from orchestrator.core.runner import ExecutionRunner
from orchestrator.schemas.run_state import FixBugStage, RunState


class FixBugOrchestrator:
    def __init__(
        self,
        artifact_mgr: ArtifactManager,
        registry: CLIRegistry,
        runner: ExecutionRunner,
    ):
        self._artifact = artifact_mgr
        self._registry = registry
        self._runner = runner

    def start_fix_bug(self, request: str, project_root: str = ".") -> str:
        """
        启动 fix bug 流程。
        1. 获取 main CLI 配置
        2. 创建 run
        3. 更新 meta
        4. 推进到 BUG_UNDERSTAND
        5. 返回 run_id
        """
        main = self._registry.get_main()
        slug = request.lower().replace(" ", "-")[:40]
        run_id = self._artifact.create_run("fix_bug", slug)

        self._artifact.update_meta(
            run_id,
            main_cli=main.id,
            project_root=project_root,
            user_request=request,
        )

        self._advance_once(run_id)
        return run_id

    def advance(self, run_id: str) -> str:
        """推进一个阶段。DONE 状态时抛 RuntimeError。"""
        state = self._infer_stage(run_id)
        if state == FixBugStage.DONE:
            raise RuntimeError("run already completed")

        try:
            return self._advance_once(run_id)
        except Exception as e:
            self._artifact.update_status(run_id, "error")
            self._artifact.write_md(run_id, "error.md", f"# 错误\n\n{e}")
            raise

    def run_to_completion(self, run_id: str) -> RunState:
        """驱动 run 从当前状态一直执行到 DONE。最大循环 10 次。"""
        for _ in range(10):
            state = self._infer_stage(run_id)
            if state == FixBugStage.DONE:
                return self.get_state(run_id)
            self._advance_once(run_id)

        raise RuntimeError("run_to_completion 超过最大循环次数 (10)")

    def resume(self, run_id: str) -> RunState:
        """恢复一个中断的 run。"""
        meta = self._artifact.read_json(run_id, "00_meta.json")
        if meta.get("status") == "done":
            raise RuntimeError("run already completed")

        stage = self._infer_stage(run_id)
        return RunState(run_id=run_id, current_stage=stage)

    def get_state(self, run_id: str) -> RunState:
        """读取 run 的当前状态。"""
        stage = self._infer_stage(run_id)
        return RunState(run_id=run_id, current_stage=stage)

    def _advance_once(self, run_id: str) -> str:
        """执行一次状态转移，返回新阶段名。"""
        state = self._infer_stage(run_id)
        meta = self._artifact.read_json(run_id, "00_meta.json")
        main_cli = self._registry.get_main().id

        if state == FixBugStage.INIT:
            prompt = f"""分析以下 bug 并输出描述。

## 用户报告的问题
{meta.get("user_request", "")}

请分析项目代码，找出 bug 原因，输出 markdown 格式的 bug 描述。
包含：问题描述、复现步骤、根因分析。
"""
            result = self._runner.run_task(
                run_id, "understand", main_cli, prompt
            )
            self._artifact.write_md(run_id, "10_bug.md", result.summary)
            next_stage = FixBugStage.BUG_UNDERSTAND

        elif state == FixBugStage.BUG_UNDERSTAND:
            bug_content = ""
            if self._artifact.exists(run_id, "10_bug.md"):
                bug_content = self._artifact.read(run_id, "10_bug.md")
            prompt = f"""阅读以下 bug 分析和项目代码，输出修复计划。

## Bug 分析
{bug_content}

计划要求：
- 具体修改哪些文件
- 每处修改的内容
- 不修改不相关的代码
"""
            result = self._runner.run_task(
                run_id, "plan", main_cli, prompt
            )
            self._artifact.write_md(run_id, "20_plan.md", result.summary)
            next_stage = FixBugStage.QUICK_PLAN

        elif state == FixBugStage.QUICK_PLAN:
            plan_content = ""
            if self._artifact.exists(run_id, "20_plan.md"):
                plan_content = self._artifact.read(run_id, "20_plan.md")
            bug_content = ""
            if self._artifact.exists(run_id, "10_bug.md"):
                bug_content = self._artifact.read(run_id, "10_bug.md")
            prompt = f"""按照计划执行修复。

## Bug 分析
{bug_content}

## 修复计划
{plan_content}

要求：
- 严格按计划修改
- 修改完成后运行相关测试（如果有）
- 不做计划外的修改
"""
            result = self._runner.run_task(
                run_id, "fix", main_cli, prompt
            )
            self._artifact.write_md(run_id, "30_do.md", result.summary)
            next_stage = FixBugStage.DO

        elif state == FixBugStage.DO:
            next_stage = FixBugStage.DONE

        else:
            raise RuntimeError(f"无法从 {state} 转移，已是终态")

        new_status = "running" if next_stage != FixBugStage.DONE else "done"
        self._artifact.update_status(
            run_id, new_status, transition_from=state.value
        )
        return next_stage.value

    def _infer_stage(self, run_id: str) -> FixBugStage:
        """从 meta status 和工件存在性推断当前阶段。"""
        meta = self._artifact.read_json(run_id, "00_meta.json")
        if meta.get("status") == "done":
            return FixBugStage.DONE

        if self._artifact.exists(run_id, "30_do.md"):
            return FixBugStage.DO
        elif self._artifact.exists(run_id, "20_plan.md"):
            return FixBugStage.QUICK_PLAN
        elif self._artifact.exists(run_id, "10_bug.md"):
            return FixBugStage.BUG_UNDERSTAND
        else:
            return FixBugStage.INIT


from orchestrator.core.router import StageRouter
from orchestrator.core.planner import TaskPlanner
from orchestrator.schemas.sdd_state import SDDStage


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

    def _advance_once(self, run_id: str) -> str:
        stage = self._infer_stage(run_id)
        meta = self._artifact.read_json(run_id, "00_meta.json")
        main_cli = self._registry.get_main().id

        if stage == SDDStage.INIT:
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
            self._run_multi_agent_stage(run_id, "S1_WHAT_DRAFT", meta, main_cli)
            next_stage = SDDStage.S1_WHAT_DRAFT

        elif stage == SDDStage.S1_WHAT_DRAFT:
            self._run_multi_agent_stage(run_id, "S2_HOW_DRAFT", meta, main_cli)
            next_stage = SDDStage.S2_HOW_DRAFT

        elif stage == SDDStage.S2_HOW_DRAFT:
            self._planner.build_phase_plan(run_id, main_cli)
            next_stage = SDDStage.S3_TASK_PLANNING

        elif stage == SDDStage.S3_TASK_PLANNING:
            self._run_phase_execution(run_id, meta, main_cli)
            next_stage = SDDStage.S4_PHASE_EXECUTION

        elif stage == SDDStage.S4_PHASE_EXECUTION:
            self._run_closeout(run_id, meta, main_cli)
            next_stage = SDDStage.S6_CLOSEOUT

        elif stage == SDDStage.S6_CLOSEOUT:
            next_stage = SDDStage.DONE

        else:
            raise RuntimeError(f"无法从 {stage} 转移，已是终态")

        new_status = "running" if next_stage != SDDStage.DONE else "done"
        self._artifact.update_status(run_id, new_status, transition_from=stage.value)
        return next_stage.value

    def _run_multi_agent_stage(self, run_id: str, stage: str, meta: dict, main_cli: str):
        """S1/S2 的主副提案 + 主汇总流程。"""
        agents = self._router.route_stage_agents(stage, run_id)
        request = meta.get("user_request", "")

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
            else:
                prompt = """阅读 what.md 和项目代码，产出实现方案。
只关注 HOW，不重复 WHAT。

输出 markdown，包含：
- ## 技术选型
- ## 架构设计
- ## 文件列表
- ## 接口设计
"""
            context = ["10_what.md"] if stage == "S2_HOW_DRAFT" else []
            result = self._runner.run_task(
                run_id, f"{stage}-{agent_id}", agent_id, prompt, context_files=context
            )
            proposals.append(result.summary)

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

    def _run_phase_execution(self, run_id: str, meta: dict, main_cli: str):
        """S4: 逐 phase 执行，每个 phase 后做 S5 review。"""
        plan_data = self._artifact.read_json(run_id, "30_phase_plan.json")
        self._artifact.ensure_phases_dir(run_id)
        self._artifact.ensure_reviews_dir(run_id)

        for phase in plan_data.get("phases", []):
            phase_id = phase["phase_id"]
            task_ids = phase.get("tasks", [])
            results = []
            for tid in task_ids:
                try:
                    task = self._artifact.read_json(run_id, f"tasks/{tid}.json")
                except FileNotFoundError:
                    continue

                prompt = f"""执行以下 task：

## Task: {task['task_id']} - {task['goal']}
**涉及文件**: {', '.join(task.get('files', []))}
**执行提示**: {task.get('plan_hint', '')}

完成标准：
"""
                for d in task.get("done_definition", []):
                    prompt += f"- {d}\n"

                result = self._runner.run_task(run_id, f"S4-{tid}", main_cli, prompt)
                results.append({"task_id": tid, "status": result.status, "summary": result.summary})

            self._artifact.write_md(
                run_id, f"phases/{phase_id}_exec.md",
                self._format_phase_exec(phase_id, phase["goal"], results)
            )
            self._run_phase_review(run_id, phase_id)

    def _run_phase_review(self, run_id: str, phase_id: str):
        """S5: 副 CLI 审阅 phase 执行结果。"""
        reviewers = self._router.route_stage_agents("S5_PHASE_REVIEW", run_id)
        if not reviewers:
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

    def _run_closeout(self, run_id: str, meta: dict, main_cli: str):
        """S6: 主 CLI 汇总收口。"""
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

    def _format_phase_exec(self, phase_id: str, goal: str, results: list[dict]) -> str:
        lines = [f"# Phase {phase_id}: {goal}\n"]
        for r in results:
            lines.append(f"## {r['task_id']}: {r['status']}")
            lines.append(r.get("summary", ""))
            lines.append("")
        return "\n".join(lines)
