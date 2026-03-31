from __future__ import annotations

import json

import pytest

from orchestrator.schemas.sdd_state import SDDStage
from orchestrator.schemas.task_def import TaskDef, PhaseDef, PhasePlan
from orchestrator.schemas.routing import StageRule, TaskRoutingRule, RoutingConfig
from orchestrator.schemas.run_state import RunState, FixBugStage


class TestSDDStage:
    def test_has_nine_members(self):
        stages = list(SDDStage)
        assert len(stages) == 9

    def test_stage_values(self):
        assert SDDStage.INIT.value == "INIT"
        assert SDDStage.S0_BASE_CONTEXT.value == "S0_BASE_CONTEXT"
        assert SDDStage.S1_WHAT_DRAFT.value == "S1_WHAT_DRAFT"
        assert SDDStage.S2_HOW_DRAFT.value == "S2_HOW_DRAFT"
        assert SDDStage.S3_TASK_PLANNING.value == "S3_TASK_PLANNING"
        assert SDDStage.S4_PHASE_EXECUTION.value == "S4_PHASE_EXECUTION"
        assert SDDStage.S5_PHASE_REVIEW.value == "S5_PHASE_REVIEW"
        assert SDDStage.S6_CLOSEOUT.value == "S6_CLOSEOUT"
        assert SDDStage.DONE.value == "DONE"


class TestTaskDef:
    def test_required_fields(self):
        task = TaskDef(task_id="T01", phase_id="P01", goal="test goal")
        assert task.task_id == "T01"
        assert task.phase_id == "P01"
        assert task.goal == "test goal"

    def test_default_values(self):
        task = TaskDef(task_id="T01", phase_id="P01", goal="test")
        assert task.owner_cli == "claude_code"
        assert task.files == []
        assert task.dependencies == []
        assert task.plan_hint == ""
        assert task.verify == []
        assert task.done_definition == []

    def test_json_serialization(self):
        task = TaskDef(
            task_id="T01",
            phase_id="P01",
            goal="implement feature",
            files=["app.py"],
            done_definition=["tests pass"]
        )
        data = task.model_dump()
        assert data["task_id"] == "T01"
        assert data["files"] == ["app.py"]


class TestPhaseDef:
    def test_required_fields(self):
        phase = PhaseDef(phase_id="P01", goal="phase goal", tasks=["T01"])
        assert phase.phase_id == "P01"
        assert phase.goal == "phase goal"
        assert phase.tasks == ["T01"]

    def test_default_values(self):
        phase = PhaseDef(phase_id="P01", goal="test", tasks=[])
        assert phase.estimated_files == []
        assert phase.dependencies == []


class TestPhasePlan:
    def test_from_json(self):
        data = {
            "phases": [
                {
                    "phase_id": "P01",
                    "goal": "setup",
                    "tasks": ["T01", "T02"],
                    "estimated_files": ["app.py"]
                }
            ]
        }
        plan = PhasePlan(**data)
        assert len(plan.phases) == 1
        assert plan.phases[0].phase_id == "P01"
        assert plan.phases[0].tasks == ["T01", "T02"]

    def test_json_round_trip(self):
        plan = PhasePlan(
            phases=[
                PhaseDef(
                    phase_id="P01",
                    goal="test phase",
                    tasks=["T01"]
                )
            ]
        )
        json_str = json.dumps(plan.model_dump())
        restored = PhasePlan(**json.loads(json_str))
        assert restored.phases[0].phase_id == "P01"


class TestStageRule:
    def test_default_values(self):
        rule = StageRule()
        assert rule.proposal_agents == []
        assert rule.summarizer == "main"
        assert rule.executor == ""
        assert rule.reviewer_agents == []
        assert rule.task_routing == "disabled"

    def test_custom_values(self):
        rule = StageRule(
            proposal_agents=["main", "secondary"],
            summarizer="main",
            task_routing="enabled"
        )
        assert rule.proposal_agents == ["main", "secondary"]
        assert rule.task_routing == "enabled"


class TestTaskRoutingRule:
    def test_required_preferred(self):
        rule = TaskRoutingRule(preferred="claude_code")
        assert rule.preferred == "claude_code"
        assert rule.fallback == ""

    def test_with_fallback(self):
        rule = TaskRoutingRule(preferred="gemini_cli", fallback="claude_code")
        assert rule.preferred == "gemini_cli"
        assert rule.fallback == "claude_code"


class TestRoutingConfig:
    def test_from_dict(self):
        data = {
            "stage_rules": {
                "S1_WHAT_DRAFT": {
                    "proposal_agents": ["main", "secondary"],
                    "summarizer": "main"
                }
            },
            "task_routing": {
                "frontend": {
                    "preferred": "gemini_cli",
                    "fallback": "claude_code"
                }
            }
        }
        config = RoutingConfig(**data)
        assert "S1_WHAT_DRAFT" in config.stage_rules
        assert config.stage_rules["S1_WHAT_DRAFT"].proposal_agents == ["main", "secondary"]
        assert "frontend" in config.task_routing
        assert config.task_routing["frontend"].preferred == "gemini_cli"

    def test_empty_task_routing(self):
        data = {
            "stage_rules": {
                "S3_TASK_PLANNING": {
                    "proposal_agents": ["main"]
                }
            }
        }
        config = RoutingConfig(**data)
        assert config.task_routing == {}


class TestRunStateUnion:
    def test_accepts_fix_bug_stage(self):
        state = RunState(run_id="test-1", current_stage=FixBugStage.INIT)
        assert state.current_stage == FixBugStage.INIT

    def test_accepts_sdd_stage(self):
        state = RunState(run_id="test-2", current_stage=SDDStage.S1_WHAT_DRAFT)
        assert state.current_stage == SDDStage.S1_WHAT_DRAFT

    def test_accepts_string(self):
        state = RunState(run_id="test-3", current_stage="S2_HOW_DRAFT")
        assert state.current_stage == "S2_HOW_DRAFT"
