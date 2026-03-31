from __future__ import annotations

import json
from datetime import datetime

import pytest

from orchestrator.core.artifact import ArtifactManager


@pytest.fixture
def tmp_base(tmp_path):
    return str(tmp_path / "runs")


@pytest.fixture
def mgr(tmp_base):
    return ArtifactManager(base_dir=tmp_base)


class TestCreateRun:
    def test_fix_bug_creates_dir_and_meta(self, mgr, tmp_base):
        run_id = mgr.create_run("fix_bug", "login-null-pointer")
        today = datetime.now().strftime("%Y-%m-%d")
        assert run_id.startswith(f"{today}-login-null-pointer")

        run_path = mgr.find_run(run_id)
        assert run_path is not None

        meta = mgr.read_json(run_id, "00_meta.json")
        assert meta["mode"] == "fix_bug"
        assert meta["status"] == "init"
        assert len(meta["history"]) == 1
        assert meta["history"][0]["to_state"] == "INIT"

    def test_sdd_creates_under_runs(self, mgr):
        run_id = mgr.create_run("sdd", "todo-api")
        found = mgr.find_run(run_id)
        assert found is not None
        assert "/runs/" in found.replace("\\", "/")

        meta = mgr.read_json(run_id, "00_meta.json")
        assert meta["mode"] == "sdd"

    def test_duplicate_name_gets_suffix(self, mgr):
        first = mgr.create_run("fix_bug", "dup-name")
        second = mgr.create_run("fix_bug", "dup-name")
        assert first != second
        assert second.endswith("-2")

    def test_triple_duplicate(self, mgr):
        mgr.create_run("fix_bug", "triple")
        mgr.create_run("fix_bug", "triple")
        third = mgr.create_run("fix_bug", "triple")
        assert third.endswith("-3")


class TestWriteRead:
    def test_write_md_read_roundtrip(self, mgr):
        run_id = mgr.create_run("fix_bug", "test")
        mgr.write_md(run_id, "10_bug.md", "# Bug 标题\n\n中文内容测试")
        content = mgr.read(run_id, "10_bug.md")
        assert "中文内容测试" in content
        assert content.startswith("# Bug 标题")

    def test_write_json_read_json_roundtrip(self, mgr):
        run_id = mgr.create_run("fix_bug", "test")
        data = {"key": "值", "num": 42, "nested": {"a": 1}}
        mgr.write_json(run_id, "result.json", data)
        restored = mgr.read_json(run_id, "result.json")
        assert restored == data

    def test_write_md_creates_subdirs(self, mgr):
        run_id = mgr.create_run("fix_bug", "test")
        mgr.write_md(run_id, "sub/dir/file.md", "deep content")
        assert mgr.exists(run_id, "sub/dir/file.md")
        assert mgr.read(run_id, "sub/dir/file.md") == "deep content"

    def test_read_nonexistent_raises(self, mgr):
        run_id = mgr.create_run("fix_bug", "test")
        with pytest.raises(FileNotFoundError):
            mgr.read(run_id, "no_such_file.md")

    def test_json_chinese_readable(self, mgr):
        run_id = mgr.create_run("fix_bug", "test")
        mgr.write_json(run_id, "cn.json", {"标题": "测试"})
        raw = mgr.read(run_id, "cn.json")
        assert "标题" in raw  # ensure_ascii=False


class TestExists:
    def test_exists_true(self, mgr):
        run_id = mgr.create_run("fix_bug", "test")
        mgr.write_md(run_id, "present.md", "here")
        assert mgr.exists(run_id, "present.md") is True

    def test_exists_false(self, mgr):
        run_id = mgr.create_run("fix_bug", "test")
        assert mgr.exists(run_id, "missing.md") is False

    def test_meta_exists_after_create(self, mgr):
        run_id = mgr.create_run("fix_bug", "test")
        assert mgr.exists(run_id, "00_meta.json") is True


class TestListArtifacts:
    def test_empty_after_create(self, mgr):
        run_id = mgr.create_run("fix_bug", "test")
        artifacts = mgr.list_artifacts(run_id)
        assert "00_meta.json" in artifacts
        assert len(artifacts) == 1

    def test_lists_all_files(self, mgr):
        run_id = mgr.create_run("fix_bug", "test")
        mgr.write_md(run_id, "10_bug.md", "bug")
        mgr.write_md(run_id, "20_plan.md", "plan")
        mgr.write_json(run_id, "result.json", {"ok": True})
        artifacts = mgr.list_artifacts(run_id)
        assert set(artifacts) == {"00_meta.json", "10_bug.md", "20_plan.md", "result.json"}

    def test_excludes_hidden_dirs(self, mgr):
        run_id = mgr.create_run("fix_bug", "test")
        mgr.write_md(run_id, "visible.md", "yes")
        # 人工创建 .git 隐藏目录中的文件
        from pathlib import Path
        hidden = Path(mgr.run_dir(run_id)) / ".git" / "config"
        hidden.parent.mkdir(parents=True)
        hidden.write_text("hidden")
        artifacts = mgr.list_artifacts(run_id)
        assert ".git/config" not in artifacts
        assert "visible.md" in artifacts


class TestUpdateStatus:
    def test_single_update(self, mgr):
        run_id = mgr.create_run("fix_bug", "test")
        mgr.update_status(run_id, "running", transition_from="INIT")
        meta = mgr.read_json(run_id, "00_meta.json")
        assert meta["status"] == "running"
        assert len(meta["history"]) == 2
        assert meta["history"][1]["from_state"] == "INIT"
        assert meta["history"][1]["to_state"] == "running"

    def test_multiple_updates_accumulate_history(self, mgr):
        run_id = mgr.create_run("fix_bug", "test")
        mgr.update_status(run_id, "running", transition_from="INIT")
        mgr.update_status(run_id, "done")
        meta = mgr.read_json(run_id, "00_meta.json")
        assert len(meta["history"]) == 3
        # 第二次 update_status 不传 transition_from，自动取上一次的 to_state
        assert meta["history"][2]["from_state"] == "running"
        assert meta["history"][2]["to_state"] == "done"

    def test_auto_from_state(self, mgr):
        run_id = mgr.create_run("fix_bug", "test")
        mgr.update_status(run_id, "running")
        meta = mgr.read_json(run_id, "00_meta.json")
        assert meta["history"][1]["from_state"] == "INIT"


class TestRunDir:
    def test_returns_absolute_path(self, mgr):
        run_id = mgr.create_run("fix_bug", "test")
        rd = mgr.run_dir(run_id)
        assert rd.endswith(run_id) or rd.replace("\\", "/").endswith(run_id)

    def test_nonexistent_run_raises(self, mgr):
        with pytest.raises(FileNotFoundError):
            mgr.run_dir("nonexistent-run")


class TestFindRun:
    def test_find_in_fixes(self, mgr):
        run_id = mgr.create_run("fix_bug", "test")
        assert mgr.find_run(run_id) is not None

    def test_find_in_runs(self, mgr):
        run_id = mgr.create_run("sdd", "test")
        assert mgr.find_run(run_id) is not None

    def test_not_found_returns_none(self, mgr):
        assert mgr.find_run("nope") is None


class TestEnsureSubdirs:
    def test_ensure_tasks_dir(self, mgr):
        run_id = mgr.create_run("sdd", "test-tasks")
        tasks_dir = mgr.ensure_tasks_dir(run_id)
        assert tasks_dir.exists()
        assert tasks_dir.name == "tasks"

    def test_ensure_phases_dir(self, mgr):
        run_id = mgr.create_run("sdd", "test-phases")
        phases_dir = mgr.ensure_phases_dir(run_id)
        assert phases_dir.exists()
        assert phases_dir.name == "phases"

    def test_ensure_reviews_dir(self, mgr):
        run_id = mgr.create_run("sdd", "test-reviews")
        reviews_dir = mgr.ensure_reviews_dir(run_id)
        assert reviews_dir.exists()
        assert reviews_dir.name == "reviews"

    def test_multiple_calls_idempotent(self, mgr):
        run_id = mgr.create_run("sdd", "test-idempotent")
        dir1 = mgr.ensure_tasks_dir(run_id)
        dir2 = mgr.ensure_tasks_dir(run_id)
        assert dir1 == dir2


class TestReadMany:
    def test_read_multiple_files(self, mgr):
        run_id = mgr.create_run("sdd", "test-read-many")
        mgr.write_md(run_id, "10_what.md", "what content")
        mgr.write_md(run_id, "20_implement.md", "how content")
        
        result = mgr.read_many(run_id, ["10_what.md", "20_implement.md"])
        assert len(result) == 2
        assert result["10_what.md"] == "what content"
        assert result["20_implement.md"] == "how content"

    def test_skip_nonexistent_files(self, mgr):
        run_id = mgr.create_run("sdd", "test-skip")
        mgr.write_md(run_id, "10_what.md", "exists")
        
        result = mgr.read_many(run_id, ["10_what.md", "missing.md"])
        assert len(result) == 1
        assert "10_what.md" in result
        assert "missing.md" not in result

    def test_empty_paths(self, mgr):
        run_id = mgr.create_run("sdd", "test-empty")
        result = mgr.read_many(run_id, [])
        assert result == {}


class TestValidateSDDStructure:
    def test_missing_meta(self, mgr, tmp_base):
        from pathlib import Path
        fake_run = Path(tmp_base) / "runs" / "fake-run"
        fake_run.mkdir(parents=True)
        errors = mgr.validate_sdd_structure("fake-run")
        assert errors == ["00_meta.json"]

    def test_empty_run(self, mgr):
        run_id = mgr.create_run("sdd", "test-empty-sdd")
        errors = mgr.validate_sdd_structure(run_id)
        assert errors == []

    def test_s1_reached_missing_what(self, mgr):
        run_id = mgr.create_run("sdd", "test-s1")
        mgr.update_status(run_id, "S1_WHAT_DRAFT")
        errors = mgr.validate_sdd_structure(run_id)
        assert "10_what.md" in errors

    def test_s2_reached_missing_implement(self, mgr):
        run_id = mgr.create_run("sdd", "test-s2")
        mgr.write_md(run_id, "10_what.md", "what")
        mgr.update_status(run_id, "S1_WHAT_DRAFT")
        mgr.update_status(run_id, "S2_HOW_DRAFT")
        errors = mgr.validate_sdd_structure(run_id)
        assert "20_implement.md" in errors

    def test_s3_reached_missing_phase_plan(self, mgr):
        run_id = mgr.create_run("sdd", "test-s3")
        mgr.write_md(run_id, "10_what.md", "what")
        mgr.write_md(run_id, "20_implement.md", "how")
        mgr.update_status(run_id, "S3_TASK_PLANNING")
        errors = mgr.validate_sdd_structure(run_id)
        assert "30_phase_plan.md" in errors
        assert "30_phase_plan.json" in errors

    def test_complete_sdd_structure(self, mgr):
        run_id = mgr.create_run("sdd", "test-complete")
        mgr.write_md(run_id, "10_what.md", "what")
        mgr.update_status(run_id, "S1_WHAT_DRAFT")
        mgr.write_md(run_id, "20_implement.md", "how")
        mgr.update_status(run_id, "S2_HOW_DRAFT")
        mgr.write_md(run_id, "30_phase_plan.md", "plan")
        mgr.write_json(run_id, "30_phase_plan.json", {"phases": []})
        mgr.update_status(run_id, "S3_TASK_PLANNING")
        errors = mgr.validate_sdd_structure(run_id)
        assert errors == []
