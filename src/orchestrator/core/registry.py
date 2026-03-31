from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import ValidationError

from orchestrator.schemas.agent import AgentConfig, AgentsConfig


class CLIRegistry:
    def __init__(self):
        self._agents: dict[str, AgentConfig] = {}
        self._loaded: bool = False

    @classmethod
    def from_yaml(cls, path: str) -> CLIRegistry:
        """从 YAML 文件加载所有 agent 定义。解析 -> 校验 -> 缓存。"""
        registry = cls()
        registry.load(path)
        return registry

    def load(self, path: str) -> None:
        """
        加载 YAML 配置文件。
        1. 读取文件内容
        2. 解析 YAML
        3. 用 AgentsConfig Pydantic 模型校验
        4. 检查有且仅有一个 role=main
        5. 存入 self._agents dict（key = agent_id）
        """
        file_path = Path(path)
        if not file_path.exists():
            raise FileNotFoundError(f"Config file not found: {file_path}")

        raw = file_path.read_text(encoding="utf-8")
        data = yaml.safe_load(raw)

        try:
            config = AgentsConfig.model_validate(data)
        except ValidationError as e:
            raise ValueError(str(e)) from e

        errors = self.validate_config(config)
        if errors:
            raise ValueError("\n".join(errors))

        self._agents = {agent.id: agent for agent in config.agents}
        self._loaded = True

    def get_agent(self, agent_id: str) -> AgentConfig:
        """按 ID 查询。不存在抛 KeyError。"""
        if agent_id not in self._agents:
            available = ", ".join(sorted(self._agents.keys()))
            raise KeyError(
                f"Agent '{agent_id}' not found. Available: [{available}]"
            )
        return self._agents[agent_id]

    def list_by_role(self, role: str) -> list[AgentConfig]:
        """返回指定角色的所有 agent。"""
        return [a for a in self._agents.values() if a.role == role]

    def get_main(self) -> AgentConfig:
        """快捷方法，返回唯一 role=main 的 agent。"""
        mains = self.list_by_role("main")
        if len(mains) != 1:
            ids = [a.id for a in mains]
            raise ValueError(
                f"Expected exactly 1 main agent, found {len(mains)}: {ids}"
            )
        return mains[0]

    def list_all(self) -> list[AgentConfig]:
        """返回所有已注册 agent。"""
        return list(self._agents.values())

    @staticmethod
    def validate_config(config: AgentsConfig) -> list[str]:
        """
        校验配置合法性，返回错误消息列表（空 = 合法）。
        """
        errors: list[str] = []
        ids: list[str] = []

        # id 不能重复
        for agent in config.agents:
            if agent.id in ids:
                errors.append(f"Duplicate agent id: '{agent.id}'")
            ids.append(agent.id)

        # 有且仅有一个 role=main
        main_count = sum(1 for a in config.agents if a.role == "main")
        if main_count == 0:
            errors.append("No agent with role=main found")
        elif main_count > 1:
            main_ids = [a.id for a in config.agents if a.role == "main"]
            errors.append(
                f"Expected exactly 1 main agent, found {main_count}: {main_ids}"
            )

        return errors
