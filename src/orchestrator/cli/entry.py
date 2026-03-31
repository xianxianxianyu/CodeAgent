import argparse
import sys
from pathlib import Path

from orchestrator.adapters import create_adapter
from orchestrator.core.artifact import ArtifactManager
from orchestrator.core.orchestrator import FixBugOrchestrator, SDDOrchestrator
from orchestrator.core.registry import CLIRegistry
from orchestrator.core.runner import ExecutionRunner
from orchestrator.core.router import StageRouter
from orchestrator.core.planner import TaskPlanner


def _default_config_path() -> str:
    return str(Path(__file__).parent.parent / "config" / "agents.yaml")


def _default_routing_path() -> str:
    return str(Path(__file__).parent.parent / "config" / "routing.yaml")


def _run_fix_bug(args) -> int:
    try:
        config_path = args.config or _default_config_path()
        registry = CLIRegistry.from_yaml(config_path)

        project_root = str(Path(args.project).resolve())
        artifact_mgr = ArtifactManager(
            base_dir=str(Path(project_root) / "runs")
        )
        runner = ExecutionRunner(
            artifact_mgr=artifact_mgr,
            registry=registry,
            adapter_factory=create_adapter,
            project_root=project_root,
        )
        orchestrator = FixBugOrchestrator(artifact_mgr, registry, runner)

        print(f"[codeagent] Starting fix-bug: {args.request}")
        run_id = orchestrator.start_fix_bug(args.request, project_root)
        print(f"[codeagent] Run created: {run_id}")

        state = orchestrator.run_to_completion(run_id)

        run_dir = artifact_mgr.run_dir(run_id)
        print(f"[codeagent] Status: {state.current_stage}")
        print(f"[codeagent] Artifacts: {run_dir}")
        return 0

    except Exception as e:
        print(f"[codeagent] Error: {e}", file=sys.stderr)
        return 1


def _run_sdd(args) -> int:
    try:
        config_path = args.config or _default_config_path()
        registry = CLIRegistry.from_yaml(config_path)

        routing_path = args.routing or _default_routing_path()
        router = StageRouter.from_yaml(registry, routing_path)

        project_root = str(Path(args.project).resolve())
        artifact_mgr = ArtifactManager(base_dir=str(Path(project_root) / "runs"))
        runner = ExecutionRunner(
            artifact_mgr=artifact_mgr,
            registry=registry,
            adapter_factory=create_adapter,
            project_root=project_root,
        )
        planner = TaskPlanner(artifact_mgr, runner)
        orchestrator = SDDOrchestrator(artifact_mgr, registry, runner, router, planner)

        print(f"[codeagent] Starting SDD: {args.request}")
        run_id = orchestrator.start_sdd(args.request, project_root)
        print(f"[codeagent] Run created: {run_id}")

        state = orchestrator.run_to_completion(run_id)

        run_dir = artifact_mgr.run_dir(run_id)
        print(f"[codeagent] Status: {state.current_stage}")
        print(f"[codeagent] Artifacts: {run_dir}")
        return 0

    except Exception as e:
        print(f"[codeagent] Error: {e}", file=sys.stderr)
        return 1


def main():
    parser = argparse.ArgumentParser(
        prog="codeagent", description="轻量多 Code CLI 调度系统"
    )
    subparsers = parser.add_subparsers(dest="command")

    fix_parser = subparsers.add_parser("fix-bug", help="修复一个 bug")
    fix_parser.add_argument("request", help="bug 描述")
    fix_parser.add_argument("--project", "-p", default=".", help="项目路径")
    fix_parser.add_argument("--config", "-c", default=None, help="agents 配置文件路径")
    fix_parser.add_argument("--verbose", "-v", action="store_true", help="详细输出")

    sdd_parser = subparsers.add_parser("sdd", help="启动 SDD 结构化开发流程")
    sdd_parser.add_argument("request", help="需求描述")
    sdd_parser.add_argument("--project", "-p", default=".", help="项目路径")
    sdd_parser.add_argument("--config", "-c", default=None, help="agents 配置文件路径")
    sdd_parser.add_argument("--routing", "-r", default=None, help="routing 配置文件路径")
    sdd_parser.add_argument("--verbose", "-v", action="store_true", help="详细输出")

    args = parser.parse_args()

    if args.command == "fix-bug":
        sys.exit(_run_fix_bug(args))
    elif args.command == "sdd":
        sys.exit(_run_sdd(args))
    else:
        parser.print_help()
        sys.exit(0)
