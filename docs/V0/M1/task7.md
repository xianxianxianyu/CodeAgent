# Task 7：CLI 入口 + 端到端集成测试

## 主体

实现 `src/orchestrator/cli.py` 的 `fix-bug` 命令入口，并编写 M1 端到端集成测试。这是 M1 的收口 task。

## 依赖

- Task 0（项目脚手架）
- Task 1~6（所有模块）

## 任务

### 7.1 实现 CLI 入口

```python
# src/orchestrator/cli.py
import argparse
import sys
from pathlib import Path

def main():
    parser = argparse.ArgumentParser(prog="codeagent", description="轻量多 Code CLI 调度系统")
    subparsers = parser.add_subparsers(dest="command")

    # fix-bug 子命令
    fix_parser = subparsers.add_parser("fix-bug", help="修复一个 bug")
    fix_parser.add_argument("request", help="bug 描述")
    fix_parser.add_argument("--project", "-p", default=".", help="项目路径（默认当前目录）")
    fix_parser.add_argument("--config", "-c", default=None, help="agents 配置文件路径")
    fix_parser.add_argument("--verbose", "-v", action="store_true", help="详细输出")

    args = parser.parse_args()

    if args.command == "fix-bug":
        sys.exit(_run_fix_bug(args))
    else:
        parser.print_help()
        sys.exit(1)

def _default_config_path() -> str:
    """返回包内默认 agents.yaml 路径"""
    return str(Path(__file__).parent / "config" / "agents.yaml")

def _run_fix_bug(args) -> int:
    """组装所有模块并执行 fix bug 流程，返回 exit code"""
    try:
        # 1. 加载 Registry
        config_path = args.config or _default_config_path()
        registry = CLIRegistry.from_yaml(config_path)

        # 2. 创建各模块
        artifact_mgr = ArtifactManager(base_dir=str(Path(args.project).resolve() / "runs"))
        adapter_factory = create_adapter
        runner = ExecutionRunner(artifact_mgr, registry, adapter_factory)
        orchestrator = FixBugOrchestrator(artifact_mgr, registry, runner)

        # 3. 启动
        project_root = str(Path(args.project).resolve())
        print(f"[codeagent] Starting fix-bug: {args.request}")
        run_id = orchestrator.start_fix_bug(args.request, project_root)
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
```

### 7.2 集成测试：Mock Agent 全流程

```python
# tests/integration/test_fix_bug_flow.py

import tempfile
import shutil
from pathlib import Path
import subprocess

from orchestrator.core.artifact import ArtifactManager
from orchestrator.core.registry import CLIRegistry
from orchestrator.core.runner import ExecutionRunner
from orchestrator.core.orchestrator import FixBugOrchestrator
from orchestrator.schemas.run_state import FixBugStage
from orchestrator.adapters import BaseAdapter
from orchestrator.schemas.agent import AgentConfig


class MockAdapter(BaseAdapter):
    """测试用 mock adapter，根据 prompt 关键词返回预设响应"""

    def __init__(self):
        self.calls: list[str] = []

    def start_session(self, agent_config: AgentConfig) -> str:
        return "mock-session-001"

    def send_prompt(self, session_id: str, prompt: str, context_files=None) -> str:
        self.calls.append(prompt)
        if "分析" in prompt or "bug" in prompt.lower():
            return "# Bug 分析\n\n`divide(a, b)` 函数未处理 `b=0` 的情况，直接执行 `a/b` 导致 ZeroDivisionError。\n\n## 复现步骤\n1. 调用 divide(1, 0)\n2. 抛出 ZeroDivisionError"
        elif "计划" in prompt or "plan" in prompt.lower():
            return "# 修复计划\n\n## 修改文件\n- `calculator.py`\n\n## 修改内容\n在 `divide` 函数中添加 `b == 0` 检查，返回 0 或抛出自定义异常"
        elif "执行" in prompt or "修复" in prompt:
            return "已修复 calculator.py 中的除零问题"
        return "done"

    def end_session(self, session_id: str) -> None:
        pass

    def health_check(self, agent_config: AgentConfig) -> bool:
        return True


class TestFixBugEndToEnd:

    def setup_method(self):
        self.tmp_dir = tempfile.mkdtemp()
        self.test_repo = Path(self.tmp_dir) / "test-project"
        self.test_repo.mkdir()
        # 创建有 bug 的文件
        (self.test_repo / "calculator.py").write_text(
            "def divide(a, b):\n    return a / b\n"
        )
        # git init
        subprocess.run(["git", "init"], cwd=self.test_repo, capture_output=True)
        subprocess.run(["git", "add", "."], cwd=self.test_repo, capture_output=True)
        subprocess.run(["git", "commit", "-m", "init"], cwd=self.test_repo,
                       capture_output=True)
        # 测试用 agents.yaml（单 agent，transport=cli，command=echo）
        self.config_path = Path(self.tmp_dir) / "agents.yaml"
        self.config_path.write_text("""
version: 1
agents:
  - id: test_agent
    role: main
    transport: cli
    command: "echo"
    args: []
    strengths: [debugging]
    writable: true
""")

    def teardown_method(self):
        shutil.rmtree(self.tmp_dir)

    def test_full_fix_bug_flow_with_mock(self):
        """用 MockAdapter 跑通 INIT -> DONE 全流程"""
        registry = CLIRegistry.from_yaml(str(self.config_path))
        artifact = ArtifactManager(base_dir=str(self.test_repo / "runs"))
        mock_adapter = MockAdapter()

        runner = ExecutionRunner(
            artifact, registry,
            adapter_factory=lambda transport: mock_adapter
        )
        orchestrator = FixBugOrchestrator(artifact, registry, runner)

        # 执行
        run_id = orchestrator.start_fix_bug("修复 divide 除零异常", str(self.test_repo))
        state = orchestrator.run_to_completion(run_id)

        # 验证
        assert state.current_stage == FixBugStage.DONE

        # 验证工件
        assert artifact.exists(run_id, "00_meta.json")
        assert artifact.exists(run_id, "10_bug.md")
        assert artifact.exists(run_id, "20_plan.md")

        meta = artifact.read_json(run_id, "00_meta.json")
        assert meta["status"] == "done"
        assert meta["mode"] == "fix_bug"
        assert len(meta["history"]) >= 4  # INIT + 3 transfers

        # 验证 adapter 被调用了 3 次（understand, plan, fix）
        assert len(mock_adapter.calls) == 3

    def test_resume_from_interrupt(self):
        """验证中断后能从正确阶段恢复"""
        registry = CLIRegistry.from_yaml(str(self.config_path))
        artifact = ArtifactManager(base_dir=str(self.test_repo / "runs"))
        mock_adapter = MockAdapter()
        runner = ExecutionRunner(artifact, registry,
                                 adapter_factory=lambda t: mock_adapter)
        orchestrator = FixBugOrchestrator(artifact, registry, runner)

        # 启动并执行到 BUG_UNDERSTAND
        run_id = orchestrator.start_fix_bug("修复除零异常", str(self.test_repo))
        # start_fix_bug 已经执行了 INIT -> BUG_UNDERSTAND

        # 手动 advance 一次到 QUICK_PLAN
        orchestrator.advance(run_id)  # BUG_UNDERSTAND -> QUICK_PLAN

        # 重建 orchestrator（模拟中断后重启）
        new_orchestrator = FixBugOrchestrator(artifact, registry, runner)
        state = new_orchestrator.resume(run_id)

        assert state.current_stage == FixBugStage.QUICK_PLAN

        # 继续到完成
        new_orchestrator.run_to_completion(run_id)

        meta = artifact.read_json(run_id, "00_meta.json")
        assert meta["status"] == "done"
```

### 7.3 集成测试：CLI 命令行

```python
def test_cli_fix_bug_command(self):
    """验证 codeagent fix-bug 命令可执行"""
    result = subprocess.run(
        [sys.executable, "-m", "orchestrator.cli", "fix-bug",
         "修复除零bug", "-p", str(self.test_repo),
         "--config", str(self.config_path)],
        capture_output=True, text=True, timeout=120
    )
    assert result.returncode == 0
    assert "Run created" in result.stdout
```

### 7.4 conftest 共享 fixtures

```python
# tests/conftest.py
import pytest
import tempfile
from pathlib import Path

from orchestrator.core.artifact import ArtifactManager
from orchestrator.core.registry import CLIRegistry
from orchestrator.adapters import BaseAdapter
from orchestrator.schemas.agent import AgentConfig


class MockAdapter(BaseAdapter):
    def start_session(self, agent_config): return "mock"
    def send_prompt(self, session_id, prompt, context_files=None): return "mock response"
    def end_session(self, session_id): pass
    def health_check(self, agent_config): return True


@pytest.fixture
def tmp_dir():
    d = tempfile.mkdtemp()
    yield Path(d)
    shutil.rmtree(d)


@pytest.fixture
def artifact_mgr(tmp_dir):
    return ArtifactManager(base_dir=str(tmp_dir / "runs"))


@pytest.fixture
def registry():
    config = Path(__file__).parent / "fixtures" / "test_agents.yaml"
    return CLIRegistry.from_yaml(str(config))


@pytest.fixture
def mock_adapter():
    return MockAdapter()
```

## 方向

- CLI 用 `argparse`，不用 `click`（减少依赖）
- 集成测试用 MockAdapter，不依赖真实 CLI
- 测试仓库用 `tempfile.mkdtemp` + `git init`，每次独立
- `codeagent` 命令通过 `pyproject.toml` 的 `[project.scripts]` 注册
- fixtures 放 `tests/fixtures/` 和 `tests/conftest.py`

## 参考开源项目

| 项目 | 参考点 | 文件 |
|------|--------|------|
| Spec Kit | CLI 命令注册与参数解析 | `src/specify_cli/` — argparse 命令定义 |
| Cline | 入口组装 | `src/core/controller/index.ts` — initTask() |

## 验收条件

- [ ] `codeagent fix-bug "修复xxx" -p /path` 命令可执行
- [ ] `codeagent --help` 输出正确帮助信息
- [ ] `codeagent fix-bug --help` 输出子命令帮助
- [ ] 集成测试：MockAdapter 全流程跑通 INIT -> DONE
- [ ] 集成测试：Resume 从中断点恢复正确
- [ ] 集成测试：CLI 命令行返回 exit code 0
- [ ] `pytest tests/` 全部通过（unit + integration）
- [ ] 所有测试文件：`tests/integration/test_fix_bug_flow.py`、`tests/conftest.py`
