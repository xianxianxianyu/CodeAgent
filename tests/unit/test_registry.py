from __future__ import annotations

import pytest
import yaml

from orchestrator.core.registry import CLIRegistry
from orchestrator.schemas.agent import AgentConfig, AgentsConfig


CONFIG_DIR = "src/orchestrator/config/agents.yaml"


class TestFromYaml:
    def test_load_default_config(self):
        reg = CLIRegistry.from_yaml(CONFIG_DIR)
        assert reg._loaded is True
        assert len(reg.list_all()) == 3

    def test_file_not_found(self):
        with pytest.raises(FileNotFoundError, match="not-exist.yaml"):
            CLIRegistry.from_yaml("not-exist.yaml")


class TestLoad:
    def test_load_success(self, tmp_path):
        cfg = tmp_path / "agents.yaml"
        cfg.write_text(
            yaml.dump(
                {
                    "version": 1,
                    "agents": [
                        {
                            "id": "a",
                            "role": "main",
                            "transport": "cli",
                            "command": "echo",
                        },
                        {
                            "id": "b",
                            "role": "secondary",
                            "transport": "cli",
                            "command": "cat",
                        },
                    ],
                }
            )
        )
        reg = CLIRegistry()
        reg.load(str(cfg))
        assert len(reg.list_all()) == 2
        assert reg._loaded is True

    def test_load_invalid_transport(self, tmp_path):
        cfg = tmp_path / "bad.yaml"
        cfg.write_text(
            yaml.dump(
                {
                    "version": 1,
                    "agents": [
                        {
                            "id": "x",
                            "role": "main",
                            "transport": "http",
                            "command": "curl",
                        },
                    ],
                }
            )
        )
        with pytest.raises(ValueError):
            reg = CLIRegistry()
            reg.load(str(cfg))

    def test_load_two_mains_raises(self, tmp_path):
        cfg = tmp_path / "two_main.yaml"
        cfg.write_text(
            yaml.dump(
                {
                    "version": 1,
                    "agents": [
                        {
                            "id": "a",
                            "role": "main",
                            "transport": "cli",
                            "command": "echo",
                        },
                        {
                            "id": "b",
                            "role": "main",
                            "transport": "cli",
                            "command": "cat",
                        },
                    ],
                }
            )
        )
        with pytest.raises(ValueError, match="Expected exactly 1 main agent"):
            CLIRegistry().load(str(cfg))

    def test_load_no_mains_raises(self, tmp_path):
        cfg = tmp_path / "no_main.yaml"
        cfg.write_text(
            yaml.dump(
                {
                    "version": 1,
                    "agents": [
                        {
                            "id": "a",
                            "role": "secondary",
                            "transport": "cli",
                            "command": "echo",
                        },
                    ],
                }
            )
        )
        with pytest.raises(ValueError, match="No agent with role=main"):
            CLIRegistry().load(str(cfg))

    def test_load_duplicate_ids_raises(self, tmp_path):
        cfg = tmp_path / "dup.yaml"
        cfg.write_text(
            yaml.dump(
                {
                    "version": 1,
                    "agents": [
                        {
                            "id": "dup",
                            "role": "main",
                            "transport": "cli",
                            "command": "echo",
                        },
                        {
                            "id": "dup",
                            "role": "secondary",
                            "transport": "cli",
                            "command": "cat",
                        },
                    ],
                }
            )
        )
        with pytest.raises(ValueError, match="Duplicate agent id"):
            CLIRegistry().load(str(cfg))


class TestGetAgent:
    @pytest.fixture
    def reg(self):
        return CLIRegistry.from_yaml(CONFIG_DIR)

    def test_get_existing(self, reg):
        agent = reg.get_agent("claude_code")
        assert agent.id == "claude_code"
        assert agent.role == "main"

    def test_get_not_found(self, reg):
        with pytest.raises(KeyError, match="not_exist"):
            reg.get_agent("not_exist")

    def test_key_error_lists_available(self, reg):
        with pytest.raises(KeyError, match="claude_code"):
            reg.get_agent("missing")


class TestListByRole:
    @pytest.fixture
    def reg(self):
        return CLIRegistry.from_yaml(CONFIG_DIR)

    def test_main(self, reg):
        mains = reg.list_by_role("main")
        assert len(mains) == 1
        assert mains[0].id == "claude_code"

    def test_secondary(self, reg):
        secs = reg.list_by_role("secondary")
        assert len(secs) == 1
        assert secs[0].id == "codex_cli"

    def test_specialist(self, reg):
        specs = reg.list_by_role("specialist")
        assert len(specs) == 1
        assert specs[0].id == "gemini_cli"

    def test_empty_role(self, reg):
        assert reg.list_by_role("unknown") == []


class TestGetMain:
    def test_returns_main(self):
        reg = CLIRegistry.from_yaml(CONFIG_DIR)
        main = reg.get_main()
        assert main.id == "claude_code"

    def test_no_main_raises(self, tmp_path):
        cfg = tmp_path / "no_main.yaml"
        cfg.write_text(
            yaml.dump(
                {
                    "version": 1,
                    "agents": [
                        {
                            "id": "a",
                            "role": "secondary",
                            "transport": "cli",
                            "command": "echo",
                        },
                    ],
                }
            )
        )
        reg = CLIRegistry()
        with pytest.raises(ValueError, match="No agent with role=main"):
            reg.load(str(cfg))


class TestListAll:
    def test_returns_all(self):
        reg = CLIRegistry.from_yaml(CONFIG_DIR)
        all_agents = reg.list_all()
        assert len(all_agents) == 3
        ids = {a.id for a in all_agents}
        assert ids == {"claude_code", "codex_cli", "gemini_cli"}


class TestValidateConfig:
    def test_valid_config(self):
        config = AgentsConfig(
            agents=[
                AgentConfig(id="a", role="main", transport="cli", command="echo"),
                AgentConfig(id="b", role="secondary", transport="cli", command="cat"),
            ]
        )
        errors = CLIRegistry.validate_config(config)
        assert errors == []

    def test_no_main(self):
        config = AgentsConfig(
            agents=[
                AgentConfig(id="a", role="secondary", transport="cli", command="echo"),
            ]
        )
        errors = CLIRegistry.validate_config(config)
        assert any("No agent with role=main" in e for e in errors)

    def test_duplicate_ids(self):
        config = AgentsConfig(
            agents=[
                AgentConfig(id="dup", role="main", transport="cli", command="echo"),
                AgentConfig(id="dup", role="secondary", transport="cli", command="cat"),
            ]
        )
        errors = CLIRegistry.validate_config(config)
        assert any("Duplicate" in e for e in errors)

    def test_multiple_mains(self):
        config = AgentsConfig(
            agents=[
                AgentConfig(id="a", role="main", transport="cli", command="echo"),
                AgentConfig(id="b", role="main", transport="cli", command="cat"),
            ]
        )
        errors = CLIRegistry.validate_config(config)
        assert any("Expected exactly 1 main agent" in e for e in errors)
