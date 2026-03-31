# Task 2.1：测试 Fixture Repo + 集成测试基础设施

## 主体

创建测试用 fixture 仓库、集成测试公共 conftest、pytest marker 注册，为后续集成测试和故障注入测试提供基础。

## 依赖

- Task 1.3（fake_acp_server.py）
- Task 1.4（ACPLogger + RunStatusManager）

## 任务

### 1. Fixture Repo

#### 1.1 fix bug fixture

目录：`tests/fixtures/bug_small_python/`

```text
tests/fixtures/bug_small_python/
  app.py
  test_app.py
```

`app.py`：

```python
def greet(name):
    # Bug: 应该是 f"Hello, {name}!" 但写成了拼接错误
    return "Hello, " + nam + "!"

def add(a, b):
    return a + b
```

`test_app.py`：

```python
from app import greet, add

def test_greet():
    assert greet("World") == "Hello, World!"

def test_add():
    assert add(1, 2) == 3
```

这个 fixture 的特点：bug 非常明显（`nam` 拼写错误），任何 CLI 都能修。

#### 1.2 SDD 单 phase fixture

目录：`tests/fixtures/sdd_single_phase_python/`

```text
tests/fixtures/sdd_single_phase_python/
  backend/
    app.py
    routes.py
  tests/
    test_app.py
  requirements.txt
```

`backend/app.py`：

```python
from flask import Flask

app = Flask(__name__)

@app.route("/")
def index():
    return {"message": "Hello"}

if __name__ == "__main__":
    app.run(debug=True)
```

`backend/routes.py`：

```python
# 空文件，等待 SDD 流程添加新路由
```

`tests/test_app.py`：

```python
from backend.app import app

def test_index():
    client = app.test_client()
    resp = client.get("/")
    assert resp.status_code == 200
```

`requirements.txt`：

```text
flask
pytest
```

---

### 2. 集成测试 conftest

文件：`tests/integration/conftest.py`

```python
import pytest
import shutil
from pathlib import Path
from orchestrator.core.artifact import ArtifactManager
from orchestrator.core.registry import CLIRegistry
from orchestrator.core.router import StageRouter
from orchestrator.core.planner import TaskPlanner
from orchestrator.core.runner import ExecutionRunner
from orchestrator.core.reviewer import PhaseReviewer
from orchestrator.core.synthesizer import CloseoutSynthesizer
from orchestrator.core.run_status import RunStatusManager
from orchestrator.core.acp_logger import ACPLogger

@pytest.fixture
def tmp_workspace(tmp_path):
    """临时工作目录。"""
    return tmp_path

@pytest.fixture
def artifact_mgr(tmp_path):
    return ArtifactManager(base_dir=str(tmp_path / "runs"))

@pytest.fixture
def registry():
    return CLIRegistry.from_yaml("src/orchestrator/config/agents.yaml")

@pytest.fixture
def status_mgr(artifact_mgr):
    return RunStatusManager(artifact_mgr)

@pytest.fixture
def fixture_repo_bug(tmp_path):
    """复制 bug fixture 到临时目录。"""
    src = Path("tests/fixtures/bug_small_python")
    dst = tmp_path / "bug_repo"
    shutil.copytree(src, dst)
    return dst

@pytest.fixture
def fixture_repo_sdd(tmp_path):
    """复制 SDD fixture 到临时目录。"""
    src = Path("tests/fixtures/sdd_single_phase_python")
    dst = tmp_path / "sdd_repo"
    shutil.copytree(src, dst)
    return dst

@pytest.fixture
def fake_acp_agent_config():
    """指向 fake_acp_server.py normal 模式的 AgentConfig。"""
    from orchestrator.schemas.agent import AgentConfig
    return AgentConfig(
        id="fake_main",
        role="main",
        transport="acp",
        command="python",
        args=["tests/contract/fake_acp_server.py", "--mode", "normal"],
        strengths=["planning", "architecture"],
        preferred_stages=["S1", "S2", "S3", "S6"],
    )

@pytest.fixture
def fake_secondary_config():
    """指向 fake_acp_server.py normal 模式的副 CLI AgentConfig。"""
    from orchestrator.schemas.agent import AgentConfig
    return AgentConfig(
        id="fake_secondary",
        role="secondary",
        transport="acp",
        command="python",
        args=["tests/contract/fake_acp_server.py", "--mode", "normal"],
        strengths=["review", "detail_check"],
        preferred_stages=["S1", "S2", "S5"],
    )
```

---

### 3. pytest marker 注册

文件：`pyproject.toml`（追加）

```toml
[tool.pytest.ini_options]
markers = [
    "contract: ACP protocol contract tests",
    "integration: orchestrator integration tests with fake ACP",
    "e2e: end-to-end tests",
    "real_cli: tests requiring real CLI (manual/nightly only)",
    "slow: slow running tests",
    "fault: fault injection tests",
]
```

---

### 4. 故障注入测试 conftest

文件：`tests/fault_injection/conftest.py`

```python
import pytest
from orchestrator.schemas.agent import AgentConfig

@pytest.fixture
def fake_acp_timeout_config():
    return AgentConfig(
        id="fake_timeout",
        role="main",
        transport="acp",
        command="python",
        args=["tests/contract/fake_acp_server.py", "--mode", "timeout"],
        strengths=[],
        preferred_stages=[],
    )

@pytest.fixture
def fake_acp_error_config():
    return AgentConfig(
        id="fake_error",
        role="main",
        transport="acp",
        command="python",
        args=["tests/contract/fake_acp_server.py", "--mode", "error"],
        strengths=[],
        preferred_stages=[],
    )

@pytest.fixture
def fake_acp_malformed_config():
    return AgentConfig(
        id="fake_malformed",
        role="main",
        transport="acp",
        command="python",
        args=["tests/contract/fake_acp_server.py", "--mode", "malformed"],
        strengths=[],
        preferred_stages=[],
    )

@pytest.fixture
def fake_acp_crash_config():
    return AgentConfig(
        id="fake_crash",
        role="main",
        transport="acp",
        command="python",
        args=["tests/contract/fake_acp_server.py", "--mode", "crash"],
        strengths=[],
        preferred_stages=[],
    )
```

---

## 验收条件

- [ ] `tests/fixtures/bug_small_python/` 存在，`test_app.py` 中 `test_greet` 会失败（因为 bug）
- [ ] `tests/fixtures/sdd_single_phase_python/` 存在，`test_app.py` 中 `test_index` 能通过
- [ ] `tests/integration/conftest.py` 提供所有公共 fixture
- [ ] `tests/fault_injection/conftest.py` 提供所有故障模式 fixture
- [ ] `pyproject.toml` 注册了 contract / integration / e2e / real_cli / slow / fault marker
- [ ] `pytest -m "integration"` 和 `pytest -m "fault"` 能正确筛选
- [ ] 不破坏现有测试
