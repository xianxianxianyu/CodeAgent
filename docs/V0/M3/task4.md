# Task 4：并行 Task 执行

## 主体

扩展 `src/orchestrator/core/orchestrator.py` — 在 S4 阶段支持同一 phase 内多个 task 的并行执行。

## 依赖

- M2 Task 3（TaskPlanner）
- M2 Task 4（SDDOrchestrator）
- M3 Task 3（Runner 增强）

## 任务

### 4.1 依赖分析

```python
from orchestrator.schemas.task_def import TaskDef

class TaskDependencyAnalyzer:
    def __init__(self, artifact_mgr: ArtifactManager):
        self._artifact = artifact_mgr

    def analyze_phase_tasks(self, run_id: str, phase_id: str) -> dict:
        """分析 phase 内 task 依赖关系。"""
        plan = self._artifact.read_json(run_id, "30_phase_plan.json")
        phase = next((p for p in plan["phases"] if p["phase_id"] == phase_id), None)

        if not phase:
            return {"parallel_groups": [], "sequential": []}

        tasks = phase.get("tasks_detail", [])

        # 基于文件依赖分析
        file_deps = self._build_file_dependency_graph(tasks)
        groups = self._group_independent_tasks(tasks, file_deps)

        return {
            "parallel_groups": groups,
            "sequential": self._extract_sequential_tasks(tasks, file_deps)
        }

    def _build_file_dependency_graph(self, tasks: list[dict]) -> dict:
        """构建文件依赖图。"""
        graph = {}
        for task in tasks:
            tid = task["task_id"]
            files = task.get("files", [])
            graph[tid] = {"reads": files, "writes": files}
        return graph

    def _group_independent_tasks(self, tasks: list[dict], file_deps: dict) -> list[list[str]]:
        """将无文件冲突的 task 分组。"""
        groups = []
        remaining = [t["task_id"] for t in tasks]

        while remaining:
            current_group = []
            used_files = set()

            for tid in remaining[:]:
                task_files = set(file_deps[tid]["writes"])
                if not task_files.intersection(used_files):
                    current_group.append(tid)
                    used_files.update(task_files)
                    remaining.remove(tid)

            if current_group:
                groups.append(current_group)
            else:
                # 有循环依赖，全部串行
                groups.append(remaining)
                break

        return groups

    def _extract_sequential_tasks(self, tasks: list[dict], file_deps: dict) -> list[str]:
        """提取必须串行的 task。"""
        sequential = []
        for task in tasks:
            if task.get("dependencies"):
                sequential.append(task["task_id"])
        return sequential
```

### 4.2 并行执行器

```python
import concurrent.futures
from typing import Callable

class ParallelTaskExecutor:
    def __init__(self, runner: ExecutionRunner, max_workers: int = 3):
        self._runner = runner
        self._max_workers = max_workers

    def execute_task_group(
        self,
        run_id: str,
        task_ids: list[str],
        agent_assignments: dict[str, str],
        prompt_builder: Callable[[str], str]
    ) -> dict[str, ExecutionResult]:
        """并行执行一组 task。"""
        results = {}

        with concurrent.futures.ThreadPoolExecutor(max_workers=self._max_workers) as executor:
            futures = {}

            for tid in task_ids:
                agent_id = agent_assignments.get(tid, "claude_code")
                prompt = prompt_builder(tid)

                future = executor.submit(
                    self._runner.run_task,
                    run_id,
                    tid,
                    agent_id,
                    prompt
                )
                futures[future] = tid

            for future in concurrent.futures.as_completed(futures):
                tid = futures[future]
                try:
                    results[tid] = future.result()
                except Exception as e:
                    results[tid] = ExecutionResult(
                        task_id=tid,
                        status="failed",
                        summary=f"Execution error: {str(e)}"
                    )

        return results
```

### 4.3 扩展 SDDOrchestrator

```python
class SDDOrchestrator:
    def __init__(self, artifact_mgr, registry, runner, router, planner):
        # 原有初始化
        self._dependency_analyzer = TaskDependencyAnalyzer(artifact_mgr)
        self._parallel_executor = ParallelTaskExecutor(runner, max_workers=3)

    def _run_phase_execution(self, run_id: str, meta: dict, main_cli: str):
        """S4: 执行所有 phase（支持并行）。"""
        plan = self._artifact.read_json(run_id, "30_phase_plan.json")

        for phase in plan["phases"]:
            phase_id = phase["phase_id"]

            # 分析依赖
            dep_analysis = self._dependency_analyzer.analyze_phase_tasks(run_id, phase_id)

            # 按组执行
            for group in dep_analysis["parallel_groups"]:
                if len(group) == 1:
                    # 单个 task，直接执行
                    self._execute_single_task(run_id, group[0], main_cli)
                else:
                    # 多个 task，并行执行
                    self._execute_parallel_tasks(run_id, group, phase_id)

            # Phase 完成后执行 review
            self._run_phase_review(run_id, phase_id, meta)

    def _execute_parallel_tasks(self, run_id: str, task_ids: list[str], phase_id: str):
        """并行执行多个 task。"""
        agent_assignments = self._assign_agents_to_tasks(run_id, task_ids)

        results = self._parallel_executor.execute_task_group(
            run_id,
            task_ids,
            agent_assignments,
            lambda tid: self._build_task_prompt(run_id, tid)
        )

        # 写入执行记录
        for tid, result in results.items():
            self._write_task_result(run_id, phase_id, tid, result)

    def _assign_agents_to_tasks(self, run_id: str, task_ids: list[str]) -> dict[str, str]:
        """为 task 分配 agent。"""
        assignments = {}
        for tid in task_ids:
            task = self._artifact.read_json(run_id, f"tasks/{tid}.json")
            assignments[tid] = task.get("owner_cli", "claude_code")
        return assignments
```

### 4.4 安全机制

```python
def _execute_parallel_tasks(self, run_id: str, task_ids: list[str], phase_id: str):
    """并行执行多个 task（带安全检查）。"""
    # 检查文件冲突
    if self._has_file_conflicts(run_id, task_ids):
        # 降级为串行执行
        for tid in task_ids:
            self._execute_single_task(run_id, tid, "claude_code")
        return

    # 并行执行
    agent_assignments = self._assign_agents_to_tasks(run_id, task_ids)
    results = self._parallel_executor.execute_task_group(
        run_id, task_ids, agent_assignments,
        lambda tid: self._build_task_prompt(run_id, tid)
    )

    # 检查结果
    for tid, result in results.items():
        if result.status == "failed":
            # 失败 task 可选择重试
            pass
        self._write_task_result(run_id, phase_id, tid, result)

def _has_file_conflicts(self, run_id: str, task_ids: list[str]) -> bool:
    """检查 task 间是否有文件冲突。"""
    all_files = set()
    for tid in task_ids:
        task = self._artifact.read_json(run_id, f"tasks/{tid}.json")
        files = set(task.get("files", []))
        if files.intersection(all_files):
            return True
        all_files.update(files)
    return False
```

## 方向

- 并行执行仅在同一 phase 内，phase 间仍串行
- 基于文件依赖自动分组，无需手动标注
- 有文件冲突时自动降级为串行执行
- max_workers 默认 3，避免过度并发
- 并行执行可通过配置禁用（兼容性）

## 参考开源项目

| 项目 | 参考点 | 文件 |
|------|--------|------|
| OpenHands | 并行 action 执行 | `openhands/controller/agent_controller.py:parallel_step` |
| Aider | 文件依赖分析 | `aider/coders/base_coder.py:get_rel_fname` |

## 验收条件

- [ ] `TaskDependencyAnalyzer` 能分析 phase 内 task 依赖
- [ ] 无文件冲突的 task 能并行执行
- [ ] 有文件冲突时自动降级为串行执行
- [ ] 并行执行失败不影响其他 task
- [ ] 所有 task 结果都被正确写入 artifacts
- [ ] 并行执行可通过配置禁用
- [ ] 单元测试覆盖率 > 90%，测试文件：`tests/unit/test_parallel_execution.py`
