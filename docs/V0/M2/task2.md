# Task 2：Stage Router

## 主体

实现 `src/orchestrator/core/router.py` — "哪个阶段调哪个 CLI"的决策层。M1 只有一个主 CLI，M2 引入副 CLI 和路由配置。

## 依赖

- M1 Task 3（CLIRegistry）
- M2 Task 0（RoutingConfig, StageRule, TaskRoutingRule schemas）

## 任务

### 2.1 创建 `config/routing.yaml`

```yaml
stage_rules:
  S1_WHAT_DRAFT:
    proposal_agents: [main, secondary]
    summarizer: main
  S2_HOW_DRAFT:
    proposal_agents: [main, secondary]
    summarizer: main
  S3_TASK_PLANNING:
    proposal_agents: [main]
    summarizer: main
  S4_PHASE_EXECUTION:
    executor: main
    task_routing: enabled
  S5_PHASE_REVIEW:
    reviewer_agents: [secondary]
  S6_CLOSEOUT:
    proposal_agents: [main]
    summarizer: main

task_routing:
  frontend:
    preferred: gemini_cli
    fallback: claude_code
  architecture:
    preferred: claude_code
    fallback: codex_cli
  review:
    preferred: codex_cli
  detail_completion:
    preferred: codex_cli
    fallback: claude_code
```

### 2.2 实现 `StageRouter` 类

```python
import yaml
from pathlib import Path
from orchestrator.core.registry import CLIRegistry
from orchestrator.schemas.routing import RoutingConfig

class StageRouter:
    def __init__(self, registry: CLIRegistry, config: RoutingConfig):
        self._registry = registry
        self._config = config

    @classmethod
    def from_yaml(cls, registry: CLIRegistry, path: str) -> StageRouter:
        """从 YAML 文件加载路由配置。"""
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        config = RoutingConfig(**data)
        return cls(registry, config)

    def route_stage_agents(self, stage: str, run_id: str = "") -> list[str]:
        """
        返回本阶段应参与的 agent_id 列表。

        Pipeline:
        1. 读取 stage_rules[stage].proposal_agents（或 reviewer_agents）
        2. 将角色名映射为具体 agent_id（通过 registry.list_by_role）
        3. 过滤掉不可用的 agent（health_check 失败）
        4. 返回 agent_id 列表
        """
        rule = self._config.stage_rules.get(stage)
        if rule is None:
            # 无规则时返回 main agent
            return [self._registry.get_main().id]

        # S5 使用 reviewer_agents
        if stage == "S5_PHASE_REVIEW":
            role_names = rule.reviewer_agents
        else:
            role_names = rule.proposal_agents

        agent_ids = []
        for role in role_names:
            agents = self._registry.list_by_role(role)
            agent_ids.extend([a.id for a in agents])

        return agent_ids

    def select_task_owner(self, task_type: str, available_agents: list[str] | None = None) -> str:
        """
        根据 task 类型和 routing 配置选择执行者。

        Pipeline:
        1. 读取 task_routing[task_type].preferred
        2. 检查 preferred agent 是否可用（在 available_agents 中或 registry 中存在）
        3. 不可用 -> 尝试 fallback
        4. 都不可用 -> 抛出明确异常
        """
        rule = self._config.task_routing.get(task_type)
        if rule is None:
            return self._registry.get_main().id

        # 检查 preferred
        preferred = rule.preferred
        if self._is_agent_available(preferred, available_agents):
            return preferred

        # 检查 fallback
        if rule.fallback and self._is_agent_available(rule.fallback, available_agents):
            return rule.fallback

        # 都不可用
        raise RuntimeError(
            f"No available agent for task_type '{task_type}': "
            f"preferred='{preferred}' unavailable, fallback='{rule.fallback}' unavailable"
        )

    def get_summarizer(self, stage: str) -> str:
        """返回本阶段的汇总 agent_id。"""
        rule = self._config.stage_rules.get(stage)
        if rule is None:
            return self._registry.get_main().id

        summarizer_role = rule.summarizer
        agents = self._registry.list_by_role(summarizer_role)
        if agents:
            return agents[0].id
        return self._registry.get_main().id

    def _is_agent_available(self, agent_id: str, available_agents: list[str] | None) -> bool:
        """检查 agent 是否可用。"""
        try:
            self._registry.get_agent(agent_id)
        except (KeyError, Exception):
            return False
        if available_agents is not None:
            return agent_id in available_agents
        return True
```

### 2.3 默认配置路径

```python
@classmethod
def _default_config_path(cls) -> str:
    return str(Path(__file__).parent.parent / "config" / "routing.yaml")
```

### 2.4 配置缺失的默认行为

当 `routing.yaml` 缺少某个 stage 的规则时，`route_stage_agents` 返回 `[main]`，不抛异常。

## 方向

- Router 只做决策，不做执行（不调用 adapter）
- 配置驱动：所有路由规则来自 `routing.yaml`，不在代码中硬编码
- agent 可用性检查通过 registry 查询 + 可选的 health_check
- 角色（role）到 agent_id 的映射委托给 CLIRegistry

## 参考开源项目

| 项目 | 参考点 | 文件 |
|------|--------|------|
| OpenHands | Agent 委托路由 | `openhands/controller/agent_controller.py:735` — start_delegate |
| OpenCode | Agent 类型系统 | `packages/opencode/src/agent/agent.ts` — Agent.Info |
| Spec Kit | 阶段模板优先级 | `scripts/bash/common.sh:254-329` — resolve_template() |

## 验收条件

- [ ] `route_stage_agents("S1_WHAT_DRAFT")` 返回 `[main_id, secondary_id]`
- [ ] `route_stage_agents("S3_TASK_PLANNING")` 返回 `[main_id]`
- [ ] `route_stage_agents("S5_PHASE_REVIEW")` 返回 `[secondary_id]`
- [ ] `route_stage_agents("S6_CLOSEOUT")` 返回 `[main_id]`
- [ ] `select_task_owner("frontend")` 优先返回 preferred agent
- [ ] `select_task_owner("frontend")` 在 preferred 不可用时返回 fallback
- [ ] `select_task_owner` 在 preferred 和 fallback 都不可用时抛出 RuntimeError
- [ ] `select_task_owner("unknown_type")` 返回 main agent（无路由规则时的默认行为）
- [ ] `get_summarizer("S1_WHAT_DRAFT")` 返回 main agent
- [ ] 未知 stage 返回 `[main_id]`（安全默认值）
- [ ] `routing.yaml` 配置正确写入 `src/orchestrator/config/routing.yaml`
- [ ] 单元测试覆盖率 > 90%，测试文件：`tests/unit/test_router.py`
