# Task 3：CLI Registry

## 主体

实现 `src/orchestrator/core/registry.py`，维护每个 code CLI 的能力画像和接入方式。所有调度决策从这里读取 agent 信息。

## 任务

### 3.1 实现 CLIRegistry 类

```python
from orchestrator.schemas.agent import AgentConfig, AgentsConfig

class CLIRegistry:
    def __init__(self):
        self._agents: dict[str, AgentConfig] = {}
        self._loaded: bool = False

    @classmethod
    def from_yaml(cls, path: str) -> "CLIRegistry":
        """从 YAML 文件加载所有 agent 定义。解析 -> 校验 -> 缓存。"""

    def load(self, path: str) -> None:
        """
        加载 YAML 配置文件。
        1. 读取文件内容
        2. 解析 YAML
        3. 用 AgentsConfig Pydantic 模型校验
        4. 检查有且仅有一个 role=main
        5. 存入 self._agents dict（key = agent_id）
        """

    def get_agent(self, agent_id: str) -> AgentConfig:
        """按 ID 查询。不存在抛 KeyError。"""

    def list_by_role(self, role: str) -> list[AgentConfig]:
        """返回指定角色的所有 agent。role in ["main", "secondary", "specialist"]。"""

    def get_main(self) -> AgentConfig:
        """快捷方法，返回唯一 role=main 的 agent。无 main 或多个 main 时报错。"""

    def list_all(self) -> list[AgentConfig]:
        """返回所有已注册 agent。"""

    @staticmethod
    def validate_config(config: AgentsConfig) -> list[str]:
        """
        校验配置合法性，返回错误消息列表（空 = 合法）。
        检查项：
        1. 每个 agent 必须有 id, role, transport, command
        2. transport 必须是 "acp" 或 "cli"
        3. 有且仅有一个 role=main
        4. id 不能重复
        """
```

### 3.2 实现默认配置文件

在 `src/orchestrator/config/agents.yaml` 中放入 M1 文档定义的默认配置（3 个 agent）：

```yaml
version: 1
agents:
  - id: claude_code
    role: main
    transport: acp
    command: "claude"
    args: ["--acp"]
    env: {}
    strengths: [planning, architecture, refactor, debugging]
    preferred_stages: [S1, S2, S3, S4, S6]
    writable: true

  - id: codex_cli
    role: secondary
    transport: acp
    command: "codex"
    args: ["--acp"]
    env: {}
    strengths: [detail_check, review, patching]
    preferred_stages: [S1, S2, S5]
    writable: false

  - id: gemini_cli
    role: specialist
    transport: acp
    command: "gemini"
    args: ["--acp"]
    env: {}
    strengths: [frontend, ui]
    preferred_stages: [S4]
    writable: true
```

### 3.3 错误处理

```
Registry.load("not-exist.yaml")
  -> FileNotFoundError，明确提示文件路径

Registry.load("agents.yaml")  # 内容缺少 command 字段
  -> 校验错误，列出所有缺失/非法字段

Registry.get_agent("not_exist")
  -> KeyError: "Agent 'not_exist' not found. Available: [claude_code, codex_cli, gemini_cli]"

Registry.get_main()  # 配置中有 2 个 role=main
  -> ValueError: "Expected exactly 1 main agent, found 2: [claude_code, other]"
```

## 方向

- YAML 解析用 PyYAML，校验用 Pydantic
- 不做配置热更新，load 一次后内存缓存
- 后续 M2 加 routing.yaml 时，Registry 不需要改动，Router 独立读取

## 参考开源项目

| 项目 | 参考点 | 文件 |
|------|--------|------|
| OpenHands | `Agent._registry` dict + `register()` / `get_cls()` 类方法 | `openhands/controller/agent.py:33-191` |
| OpenCode | `Agent.Info` zod schema + 权限 ruleset | `packages/opencode/src/agent/agent.ts` |
| Spec Kit | Preset 解析 + 校验 | `src/specify_cli/presets.py` — PresetManifest Pydantic 模型 |

## 验收条件

- [ ] `from_yaml("config/agents.yaml")` 成功加载 3 个 agent
- [ ] `get_main()` 返回 claude_code
- [ ] `list_by_role("secondary")` 返回 [codex_cli]
- [ ] `get_agent("not_exist")` 抛 KeyError 且错误消息列出可用 ID
- [ ] 配置文件中有 2 个 main 时 `load()` 抛 ValueError
- [ ] 配置文件中无 main 时 `validate_config()` 返回非空错误列表
- [ ] 配置文件中 id 重复时 `validate_config()` 返回错误
- [ ] transport 不是 "acp"/"cli" 时 Pydantic ValidationError
- [ ] 文件不存在时 `load()` 抛 FileNotFoundError
- [ ] 单元测试覆盖率 > 90%，测试文件：`tests/unit/test_registry.py`
