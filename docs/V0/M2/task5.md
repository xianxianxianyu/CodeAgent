# Task 5：CLI SDD 入口 + M2 集成测试

## 主体

在 `src/orchestrator/cli/entry.py` 中新增 `sdd` 子命令入口，并编写 M2 端到端集成测试。这是 M2 的收口 task。

## 依赖

- M1 Task 7（CLI entry 已存在）
- M2 Task 0~4（schemas, artifact, router, planner, orchestrator）

## 任务

### 5.1 扩展 CLI 入口

在 `entry.py` 的 `main()` 中新增 `sdd` 子命令：

```python
# 在 main() 的 subparsers 部分新增
sdd_parser = subparsers.add_parser("sdd", help="启动 SDD 结构化开发流程")
sdd_parser.add_argument("request", help="需求描述")
sdd_parser.add_argument("--project", "-p", default=".", help="项目路径")
sdd_parser.add_argument("--config", "-c", default=None, help="agents 配置文件路径")
sdd_parser.add_argument("--routing", "-r", default=None, help="routing 配置文件路径")
sdd_parser.add_argument("--verbose", "-v", action="store_true", help="详细输出")
```

### 5.2 实现 `_run_sdd` 函数

```python
def _run_sdd(args) -> int:
    """组装所有模块并执行 SDD 流程。"""
    try:
        # 1. 加载配置
        config_path = args.config or _default_config_path()
        registry = CLIRegistry.from_yaml(config_path)

        routing_path = args.routing or _default_routing_path()
        router = StageRouter.from_yaml(registry, routing_path)

        # 2. 创建各模块
        artifact_mgr = ArtifactManager(base_dir=str(Path(args.project).resolve() / "runs"))
        adapter_factory = create_adapter
        runner = ExecutionRunner(artifact_mgr, registry, adapter_factory)
        planner = TaskPlanner(artifact_mgr, runner)
        orchestrator = SDDOrchestrator(artifact_mgr, registry, runner, router, planner)

        # 3. 启动
        project_root = str(Path(args.project).resolve())
        print(f"[codeagent] Starting SDD: {args.request}")
        run_id = orchestrator.start_sdd(args.request, project_root)
        print(f"[codeagent] Run created: {run_id}")

        # 4. 驱动到完成
        state = orchestrator.run_to_completion(run_id)

        # 5. 输出结果
        run_dir = artifact_mgr.run_dir(run_id)
        print(f"[codeagent] Status: {state.current_stage}")
        print(f"[codeagent] Artifacts: {run_dir}")
        return 0

    except Exception as e:
        print(f"[codeagent] Error: {e}", file=sys.stderr)
        return 1

def _default_routing_path() -> str:
    return str(Path(__file__).parent.parent / "config" / "routing.yaml")
```

### 5.3 集成测试：Mock Agent SDD 全流程

```python
# tests/integration/test_sdd_flow.py

from orchestrator.core.artifact import ArtifactManager
from orchestrator.core.registry import CLIRegistry
from orchestrator.core.runner import ExecutionRunner
from orchestrator.core.router import StageRouter
from orchestrator.core.planner import TaskPlanner
from orchestrator.core.orchestrator import SDDOrchestrator
from orchestrator.schemas.run_state import SDDStage


class SDDMockAdapter(BaseAdapter):
    """根据调用顺序返回 SDD 各阶段的预设响应。"""

    def __init__(self):
        self.calls = []
        self._call_index = 0

    def start_session(self, agent_config):
        return "sdd-mock-session"

    def send_prompt(self, session_id, prompt, context_files=None):
        self.calls.append(prompt)
        idx = self._call_index
        self._call_index += 1
        responses = [
            "# 项目上下文\n\nPython 项目，FastAPI 框架",
            "# What 草案\n\n## 目标\n实现 Todo API\n## 用户场景\nCRUD 操作\n## 成功标准\nAPI 可用",
            "# How 方案\n\n## 技术选型\nFastAPI + SQLite\n## 文件列表\n- app.py\n- models.py",
            # Task Planner 响应
            '''```json
{
  "phases": [
    {
      "phase_id": "P01",
      "goal": "搭建 API 骨架",
      "tasks": ["T01"],
      "tasks_detail": [
        {
          "task_id": "T01",
          "phase_id": "P01",
          "goal": "实现数据模型和路由",
          "owner_cli": "claude_code",
          "files": ["app.py"],
          "plan_hint": "创建 FastAPI app",
          "done_definition": ["API 可启动"]
        }
      ],
      "estimated_files": ["app.py"]
    }
  ]
}
```''',
            # S4 phase execution
            "已创建 app.py，实现了 Todo CRUD 路由",
            # S5 review
            "# 审阅意见\n\n代码质量良好，已完成所有 task",
            # S1 summary / S2 summary
            "# What 汇总\n\n## 目标\nTodo REST API\n## 用户场景\n增删改查",
            "# How 汇总\n\n## 技术选型\nFastAPI\n## 架构\nRESTful",
            # S6 closeout
            "# 收口\n\n## 执行摘要\nTodo API 已实现\n## 已知限制\n无认证",
        ]
        return responses[idx] if idx < len(responses) else "done"

    def end_session(self, session_id):
        pass

    def health_check(self, agent_config):
        return True


class TestSDDEndToEnd:
    def test_full_sdd_flow(self, artifact_mgr, registry):
        mock_adapter = SDDMockAdapter()
        runner = ExecutionRunner(
            artifact_mgr, registry,
            adapter_factory=lambda t: mock_adapter,
        )
        routing_config_path = "src/orchestrator/config/routing.yaml"
        router = StageRouter.from_yaml(registry, routing_config_path)
        planner = TaskPlanner(artifact_mgr, runner)
        orchestrator = SDDOrchestrator(artifact_mgr, registry, runner, router, planner)

        run_id = orchestrator.start_sdd("实现一个 Todo REST API", "/tmp/project")
        state = orchestrator.run_to_completion(run_id)

        assert state.current_stage == SDDStage.DONE
        assert artifact_mgr.exists(run_id, "00_meta.json")
        assert artifact_mgr.exists(run_id, "10_what.md")
        assert artifact_mgr.exists(run_id, "20_implement.md")
        assert artifact_mgr.exists(run_id, "30_phase_plan.md")

        meta = artifact_mgr.read_json(run_id, "00_meta.json")
        assert meta["status"] == "done"
        assert meta["mode"] == "sdd"
        assert len(meta["history"]) >= 7  # INIT + S0~S6 + DONE

    def test_sdd_resume_from_interrupt(self, artifact_mgr, registry):
        mock_adapter = SDDMockAdapter()
        runner = ExecutionRunner(
            artifact_mgr, registry,
            adapter_factory=lambda t: mock_adapter,
        )
        router = StageRouter.from_yaml(registry, "src/orchestrator/config/routing.yaml")
        planner = TaskPlanner(artifact_mgr, runner)
        orchestrator = SDDOrchestrator(artifact_mgr, registry, runner, router, planner)

        run_id = orchestrator.start_sdd("Todo API", "/tmp/project")
        orchestrator.advance(run_id)  # S0 -> S1

        # 模拟中断后重建
        new_orchestrator = SDDOrchestrator(artifact_mgr, registry, runner, router, planner)
        state = new_orchestrator.resume(run_id)
        assert state.current_stage == SDDStage.S1_WHAT_DRAFT

        new_orchestrator.run_to_completion(run_id)
        meta = artifact_mgr.read_json(run_id, "00_meta.json")
        assert meta["status"] == "done"
```

### 5.4 CLI 帮助测试

```python
def test_sdd_help_output(self):
    """验证 sdd 子命令在帮助信息中。"""
    import argparse
    parser = argparse.ArgumentParser(prog="codeagent")
    subparsers = parser.add_subparsers(dest="command")
    sdd_parser = subparsers.add_parser("sdd", help="启动 SDD 结构化开发流程")
    sdd_parser.add_argument("request", help="需求描述")
    help_str = parser.format_help()
    assert "sdd" in help_str
```

## 方向

- `sdd` 和 `fix-bug` 是并列子命令，共享 registry 和 artifact_mgr
- SDD 流程需要额外传入 `--routing` 配置路径（有默认值）
- 集成测试用 SDDMockAdapter，按调用顺序返回预设响应
- SDDMockAdapter 需要预设足够多的响应（SDD 阶段多）
- M1 的 fix_bug 集成测试仍必须通过

## 参考开源项目

| 项目 | 参考点 | 文件 |
|------|--------|------|
| Spec Kit | CLI 命令注册 | `src/specify_cli/` — argparse 命令定义 |
| Cline | 入口组装 | `src/core/controller/index.ts` — initTask() |

## 验收条件

- [ ] `codeagent sdd "实现xxx" -p /path` 命令可执行
- [ ] `codeagent sdd --help` 输出子命令帮助
- [ ] `codeagent --help` 同时显示 fix-bug 和 sdd 子命令
- [ ] 集成测试：MockAdapter SDD 全流程跑通 INIT -> DONE
- [ ] 集成测试：Resume 从 S1 断点恢复并完成
- [ ] `pytest tests/` 全部通过（M1 unit + M1 integration + M2 unit + M2 integration）
- [ ] 测试文件：`tests/integration/test_sdd_flow.py`
