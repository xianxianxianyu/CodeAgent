from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from orchestrator.schemas.meta import RunMeta, StatusTransition


class ArtifactManager:
    def __init__(self, base_dir: str = "runs"):
        self.base_dir = Path(base_dir).resolve()

    def create_run(self, mode: str, name: str) -> str:
        """创建 run 目录结构，写入 00_meta.json。返回 run_id。"""
        sub_dir = "fixes" if mode == "fix_bug" else "runs"
        date_str = datetime.now().strftime("%Y-%m-%d")
        run_id = f"{date_str}-{name}"

        run_path = self.base_dir / sub_dir / run_id
        if run_path.exists():
            suffix = 2
            while (self.base_dir / sub_dir / f"{run_id}-{suffix}").exists():
                suffix += 1
            run_id = f"{run_id}-{suffix}"
            run_path = self.base_dir / sub_dir / run_id

        run_path.mkdir(parents=True, exist_ok=True)

        now = datetime.now()
        meta = RunMeta(
            run_id=run_id,
            mode=mode,
            status="init",
            created_at=now,
            history=[StatusTransition(from_state="", to_state="INIT", at=now)],
        )
        self._write_json_file(run_path / "00_meta.json", meta.model_dump(mode="json"))
        return run_id

    def write_md(self, run_id: str, relative_path: str, content: str) -> None:
        """写入 markdown 文件。自动创建中间目录。"""
        path = self._resolve(run_id) / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def write_json(self, run_id: str, relative_path: str, data: dict) -> None:
        """写入 JSON 文件，ensure_ascii=False, indent=2。"""
        path = self._resolve(run_id) / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        self._write_json_file(path, data)

    def read(self, run_id: str, relative_path: str) -> str:
        """读取任意工件文件，返回原始字符串。"""
        path = self._resolve(run_id) / relative_path
        if not path.exists():
            raise FileNotFoundError(f"Artifact not found: {path}")
        return path.read_text(encoding="utf-8")

    def read_json(self, run_id: str, relative_path: str) -> dict:
        """读取 JSON 工件，返回 dict。"""
        content = self.read(run_id, relative_path)
        return json.loads(content)

    def list_artifacts(self, run_id: str) -> list[str]:
        """列出 run 下所有文件的相对路径（递归，排除隐藏目录）。"""
        run_path = self._resolve(run_id)
        if not run_path.exists():
            return []
        result = []
        for p in sorted(run_path.rglob("*")):
            if p.is_file() and not any(
                part.startswith(".") for part in p.relative_to(run_path).parts
            ):
                result.append(str(p.relative_to(run_path)))
        return result

    def update_status(
        self, run_id: str, status: str, transition_from: str | None = None
    ) -> None:
        """读取 00_meta.json，更新 status，追加 history 记录。"""
        meta_path = self._resolve(run_id) / "00_meta.json"
        data = json.loads(meta_path.read_text(encoding="utf-8"))

        if transition_from is None and data.get("history"):
            transition_from = data["history"][-1]["to_state"]
        elif transition_from is None:
            transition_from = ""

        now = datetime.now().isoformat()
        data["status"] = status
        data["history"].append(
            {"from_state": transition_from, "to_state": status, "at": now}
        )
        self._write_json_file(meta_path, data)

    def update_meta(self, run_id: str, **fields) -> None:
        """更新 00_meta.json 中的指定字段。"""
        meta_path = self._resolve(run_id) / "00_meta.json"
        data = json.loads(meta_path.read_text(encoding="utf-8"))
        data.update(fields)
        self._write_json_file(meta_path, data)

    def exists(self, run_id: str, relative_path: str) -> bool:
        """检查工件是否存在。"""
        return (self._resolve(run_id) / relative_path).exists()

    def run_dir(self, run_id: str) -> str:
        """返回 run 目录的绝对路径。"""
        return str(self._resolve(run_id))

    def find_run(self, run_id: str) -> str | None:
        """在 fixes/ 和 runs/ 下查找 run 目录，返回绝对路径或 None。"""
        for sub in ("fixes", "runs"):
            candidate = self.base_dir / sub / run_id
            if candidate.exists():
                return str(candidate)
        return None

    def _resolve(self, run_id: str) -> Path:
        """根据 run_id 查找并返回 run 目录的绝对路径。"""
        found = self.find_run(run_id)
        if found:
            return Path(found)
        raise FileNotFoundError(f"Run not found: {run_id}")

    def _write_json_file(self, path: Path, data: dict) -> None:
        path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def _ensure_subdir(self, run_id: str, subdir: str) -> Path:
        """确保 run 下的子目录存在，返回其绝对路径。"""
        run_path = self._resolve(run_id)
        subdir_path = run_path / subdir
        subdir_path.mkdir(parents=True, exist_ok=True)
        return subdir_path

    def ensure_tasks_dir(self, run_id: str) -> Path:
        return self._ensure_subdir(run_id, "tasks")

    def ensure_phases_dir(self, run_id: str) -> Path:
        return self._ensure_subdir(run_id, "phases")

    def ensure_reviews_dir(self, run_id: str) -> Path:
        return self._ensure_subdir(run_id, "reviews")

    def read_many(self, run_id: str, paths: list[str]) -> dict[str, str]:
        """
        一次性读取多个工件。
        返回 {relative_path: content} 字典。
        不存在的文件跳过（不在结果中），不抛异常。
        """
        result = {}
        for p in paths:
            try:
                result[p] = self.read(run_id, p)
            except FileNotFoundError:
                continue
        return result

    def validate_sdd_structure(self, run_id: str) -> list[str]:
        """
        检查 SDD run 的必要工件是否存在。
        返回缺失文件列表（空列表表示全部存在）。
        """
        errors = []
        if not self.exists(run_id, "00_meta.json"):
            errors.append("00_meta.json")
            return errors

        meta = self.read_json(run_id, "00_meta.json")
        history = meta.get("history", [])
        reached_stages = {h.get("to_state", "") for h in history}

        if "S1_WHAT_DRAFT" in reached_stages and not self.exists(run_id, "10_what.md"):
            errors.append("10_what.md")
        if "S2_HOW_DRAFT" in reached_stages and not self.exists(run_id, "20_implement.md"):
            errors.append("20_implement.md")
        if "S3_TASK_PLANNING" in reached_stages:
            if not self.exists(run_id, "30_phase_plan.md"):
                errors.append("30_phase_plan.md")
            if not self.exists(run_id, "30_phase_plan.json"):
                errors.append("30_phase_plan.json")

        return errors
