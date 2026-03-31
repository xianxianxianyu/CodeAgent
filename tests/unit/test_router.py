from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from orchestrator.core.registry import CLIRegistry
from orchestrator.core.router import StageRouter
from orchestrator.schemas.routing import RoutingConfig, StageRule, TaskRoutingRule


@pytest.fixture
def registry():
    return CLIRegistry.from_yaml("src/orchestrator/config/agents.yaml")


@pytest.fixture
def routing_config():
    return RoutingConfig(
        stage_rules={
            "S1_WHAT_DRAFT": StageRule(
                proposal_agents=["main", "secondary"],
                summarizer="main"
            ),
            "S3_TASK_PLANNING": StageRule(
                proposal_agents=["main"],
                summarizer="main"
            ),
            "S5_PHASE_REVIEW": StageRule(
                reviewer_agents=["secondary"]
            ),
        },
        task_routing={
            "frontend": TaskRoutingRule(
                preferred="gemini_cli",
                fallback="claude_code"
            ),
            "review": TaskRoutingRule(
                preferred="codex_cli"
            ),
        }
    )


@pytest.fixture
def router(registry, routing_config):
    return StageRouter(registry, routing_config)


class TestRouteStageAgents:
    def test_s1_returns_main_and_secondary(self, router):
        agents = router.route_stage_agents("S1_WHAT_DRAFT")
        assert "claude_code" in agents
        assert "codex_cli" in agents

    def test_s3_returns_main_only(self, router):
        agents = router.route_stage_agents("S3_TASK_PLANNING")
        assert "claude_code" in agents
        assert len(agents) == 1

    def test_s5_returns_secondary(self, router):
        agents = router.route_stage_agents("S5_PHASE_REVIEW")
        assert "codex_cli" in agents

    def test_unknown_stage_returns_main(self, router):
        agents = router.route_stage_agents("UNKNOWN_STAGE")
        assert agents == ["claude_code"]


class TestSelectTaskOwner:
    def test_preferred_available(self, router):
        owner = router.select_task_owner("frontend", ["gemini_cli", "claude_code"])
        assert owner == "gemini_cli"

    def test_preferred_unavailable_fallback_used(self, router):
        owner = router.select_task_owner("frontend", ["claude_code"])
        assert owner == "claude_code"

    def test_no_fallback_raises(self, router):
        with pytest.raises(RuntimeError) as exc:
            router.select_task_owner("review", ["other_agent"])
        assert "No available agent" in str(exc.value)

    def test_unknown_type_returns_main(self, router):
        owner = router.select_task_owner("unknown_type")
        assert owner == "claude_code"


class TestGetSummarizer:
    def test_returns_main_for_s1(self, router):
        summarizer = router.get_summarizer("S1_WHAT_DRAFT")
        assert summarizer == "claude_code"

    def test_unknown_stage_returns_main(self, router):
        summarizer = router.get_summarizer("UNKNOWN")
        assert summarizer == "claude_code"


class TestFromYaml:
    def test_loads_from_file(self, registry):
        router = StageRouter.from_yaml(registry, "src/orchestrator/config/routing.yaml")
        agents = router.route_stage_agents("S1_WHAT_DRAFT")
        assert "claude_code" in agents

    def test_task_routing_loaded(self, registry):
        router = StageRouter.from_yaml(registry, "src/orchestrator/config/routing.yaml")
        owner = router.select_task_owner("frontend", ["claude_code"])
        assert owner == "claude_code"
