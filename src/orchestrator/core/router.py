from __future__ import annotations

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
        """返回本阶段应参与的 agent_id 列表。"""
        rule = self._config.stage_rules.get(stage)
        if rule is None:
            return [self._registry.get_main().id]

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
        """根据 task 类型选择执行者。"""
        rule = self._config.task_routing.get(task_type)
        if rule is None:
            return self._registry.get_main().id

        if self._is_agent_available(rule.preferred, available_agents):
            return rule.preferred

        if rule.fallback and self._is_agent_available(rule.fallback, available_agents):
            return rule.fallback

        raise RuntimeError(
            f"No available agent for task_type '{task_type}': "
            f"preferred='{rule.preferred}' unavailable, fallback='{rule.fallback}' unavailable"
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
