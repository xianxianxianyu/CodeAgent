# Task 0：项目脚手架与工程规范

## 主体

在 `E:/OS/Codeagent/` 下搭建项目骨架，确立技术选型、目录结构、依赖管理和代码规范。

## 任务

### 0.1 确定技术栈

- 语言：Python 3.11+
- 包管理：uv（或 pip + pyproject.toml）
- 测试：pytest + pytest-cov
- 类型检查：mypy（CI 可选）
- 代码风格：ruff

### 0.2 创建项目目录结构

```
E:/OS/Codeagent/
├── pyproject.toml          # 项目元数据 + 依赖声明
├── src/
│   └── orchestrator/       # 主包
│       ├── __init__.py
│       ├── core/           # 核心模块（artifact, registry, router, orchestrator, runner）
│       │   └── __init__.py
│       ├── adapters/       # 外部适配器（acp_adapter）
│       │   └── __init__.py
│       ├── schemas/        # 数据结构定义（meta, agent_config, task, result）
│       │   └── __init__.py
│       ├── config/         # 默认配置文件
│       │   └── agents.yaml
│       └── cli/            # CLI 入口（fix-bug / sdd 命令）
│           └── __init__.py
├── tests/
│   ├── unit/               # 单元测试
│   ├── integration/        # 集成测试
│   └── conftest.py         # 共享 fixtures
├── docs/
│   └── V0/                 # 已有文档
└── runs/                   # 运行时工件目录（gitignored）
```

### 0.3 初始化 pyproject.toml

```toml
[project]
name = "codeagent"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = [
    "pyyaml>=6.0",
    "pydantic>=2.0",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.0",
    "pytest-cov>=5.0",
    "pytest-asyncio>=0.23",
    "ruff>=0.4",
    "mypy>=1.10",
]

[project.scripts]
codeagent = "orchestrator.cli:main"

[tool.pytest.ini_options]
testpaths = ["tests"]
asyncio_mode = "auto"

[tool.ruff]
line-length = 120
target-version = "py311"
```

### 0.4 创建空模块文件

为每个包创建 `__init__.py`，确保 `import orchestrator.core` 等路径可用。

### 0.5 创建默认 agents.yaml

把 M1 文档中定义的 agents.yaml 模板写入 `src/orchestrator/config/agents.yaml`。

### 0.6 创建 .gitignore

```gitignore
runs/
fixes/
__pycache__/
*.pyc
.pytest_cache/
.ruff_cache/
.mypy_cache/
*.egg-info/
dist/
.venv/
```

## 方向

- 目录结构对齐 M1 文档的模块划分：`core/` 放业务模块，`adapters/` 放外部通信，`schemas/` 放数据定义
- 配置文件跟随代码走，放在包内而不是散落在项目根目录
- 测试目录镜像 src 目录结构

## 验收条件

- [ ] `pip install -e ".[dev]"` 成功，`codeagent` 命令可执行（即使只打印 help）
- [ ] `python -c "from orchestrator.core import artifact"` 不报错（模块路径正确）
- [ ] `python -c "from orchestrator.schemas import meta"` 不报错
- [ ] `pytest tests/` 能跑（即使 0 个测试用例）
- [ ] `ruff check src/` 通过
- [ ] `agents.yaml` 内容与 M1 文档 Schema 一致
- [ ] 目录结构与上述设计一致，无多余文件
