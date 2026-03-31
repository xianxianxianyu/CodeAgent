from orchestrator.core.artifact import ArtifactManager


class TaskDependencyAnalyzer:
    def __init__(self, artifact_mgr: ArtifactManager):
        self._artifact = artifact_mgr

    def analyze_phase_tasks(self, run_id: str, phase_id: str) -> dict:
        """分析 phase 内 task 依赖关系。"""
        try:
            plan = self._artifact.read_json(run_id, "30_phase_plan.json")
        except FileNotFoundError:
            return {"parallel_groups": [], "sequential": []}

        phase = next((p for p in plan["phases"] if p["phase_id"] == phase_id), None)
        if not phase:
            return {"parallel_groups": [], "sequential": []}

        tasks = phase.get("tasks_detail", [])
        if not tasks:
            return {"parallel_groups": [], "sequential": []}

        file_deps = self._build_file_dependency_graph(tasks)
        groups = self._group_independent_tasks(tasks, file_deps)

        return {"parallel_groups": groups, "sequential": []}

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
                task_files = set(file_deps.get(tid, {}).get("writes", []))
                if not task_files.intersection(used_files):
                    current_group.append(tid)
                    used_files.update(task_files)
                    remaining.remove(tid)

            if current_group:
                groups.append(current_group)
            else:
                groups.append(remaining)
                break

        return groups


import concurrent.futures
from typing import Callable

from orchestrator.core.runner import ExecutionRunner
from orchestrator.schemas.execution import ExecutionResult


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
                        agent_id="unknown",
                        status="error",
                        summary=f"Execution error: {str(e)}"
                    )

        return results
