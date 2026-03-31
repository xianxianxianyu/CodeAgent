# Task 2：Artifact Manager

## 主体

实现 `src/orchestrator/core/artifact.py`，文件工件系统的读写层。所有模块通过它与 run 文件夹交互，不直接操作文件系统。

## 任务

### 2.1 实现 ArtifactManager 类

```python
class ArtifactManager:
    def __init__(self, base_dir: str = "runs"):
        """base_dir 是 runs/ 目录的绝对路径"""

    def create_run(self, mode: str, name: str) -> str:
        """
        创建 run 目录结构，写入 00_meta.json（status="init"）。
        目录名格式：YYYY-MM-DD-{name}
        返回 run_id（即目录名）。

        fix_bug 模式 -> base_dir/fixes/YYYY-MM-DD-name/
        sdd 模式 -> base_dir/runs/YYYY-MM-DD-name/
        """

    def write_md(self, run_id: str, relative_path: str, content: str) -> None:
        """写入 markdown 文件。自动创建中间目录。"""

    def write_json(self, run_id: str, relative_path: str, data: dict) -> None:
        """写入 JSON 文件，ensure_ascii=False, indent=2。"""

    def read(self, run_id: str, relative_path: str) -> str:
        """读取任意工件文件，返回原始字符串。文件不存在抛 FileNotFoundError。"""

    def read_json(self, run_id: str, relative_path: str) -> dict:
        """读取 JSON 工件，返回 dict。"""

    def list_artifacts(self, run_id: str) -> list[str]:
        """列出 run 下所有文件的相对路径（递归，排除 .git 等隐藏目录）。"""

    def update_status(self, run_id: str, status: str, transition_from: str | None = None) -> None:
        """
        读取 00_meta.json，更新 status，追加 history 记录。
        transition_from 默认取 history 最后一条的 to_state。
        """

    def exists(self, run_id: str, relative_path: str) -> bool:
        """检查工件是否存在。"""

    def run_dir(self, run_id: str) -> str:
        """返回 run 目录的绝对路径。"""

    def find_run(self, run_id: str) -> str | None:
        """在 fixes/ 和 runs/ 下查找 run 目录，返回绝对路径或 None。"""
```

### 2.2 目录路径计算逻辑

```
base_dir/
├── fixes/                    # fix_bug 模式
│   └── 2026-03-30-bug-name/
│       ├── 00_meta.json
│       ├── 10_bug.md
│       ├── 20_plan.md
│       └── 30_do.md
└── runs/                     # sdd 模式
    └── 2026-03-30-feature/
        ├── 00_meta.json
        ├── 10_what.md
        ├── ...
```

- `create_run("fix_bug", "login-null-pointer")` -> `fixes/2026-03-30-login-null-pointer/`
- `create_run("sdd", "todo-api")` -> `runs/2026-03-30-todo-api/`
- 同名 run 已存在时追加 `-2`、`-3` 后缀

### 2.3 00_meta.json 生成

`create_run` 时自动生成：

```json
{
  "run_id": "2026-03-30-login-null-pointer",
  "mode": "fix_bug",
  "project_root": "",
  "main_cli": "",
  "created_at": "2026-03-30T10:00:00.123456+08:00",
  "status": "init",
  "history": [
    {"from": "", "to": "INIT", "at": "2026-03-30T10:00:00.123456+08:00"}
  ]
}
```

### 2.4 update_status 行为

```
update_status(run_id, "running", transition_from="INIT")
  -> 读取 00_meta.json
  -> status = "running"
  -> history.append({"from": "INIT", "to": "BUG_UNDERSTAND", "at": now()})
  -> 写回 00_meta.json
```

注意：`transition_from` 如果不传，自动取 history 最后一条的 `to` 字段。

## 方向

- 所有文件操作走 `pathlib.Path`，不用 `os.path`
- JSON 写入用 `json.dumps(data, ensure_ascii=False, indent=2)` 保持中文可读
- 目录名中的特殊字符（中文、空格）做 slugify 处理或原样保留
- 不做文件锁，M1 不需要并发写入

## 参考开源项目

| 项目 | 参考点 | 文件 |
|------|--------|------|
| Spec Kit | `create-new-feature.sh` 创建分支目录 + 拷贝模板 | `scripts/bash/create-new-feature.sh` — 目录结构初始化 |
| OpenCode | Session 数据持久化 | `packages/opencode/src/session/index.ts` — Session.create() 创建目录和记录 |

## 验收条件

- [ ] `create_run("fix_bug", "login-null-pointer")` 创建 `fixes/2026-03-30-login-null-pointer/00_meta.json`
- [ ] `create_run("sdd", "todo-api")` 创建 `runs/2026-03-30-todo-api/00_meta.json`
- [ ] 同名 run 第二次创建时自动加后缀 `-2`
- [ ] `write_md` + `read` round-trip：写入的内容能原样读回（含中文）
- [ ] `write_json` + `read_json` round-trip：dict 不丢失字段
- [ ] `update_status` 追加 history 不覆盖旧记录：调用两次后 history 长度为 3
- [ ] `list_artifacts` 返回所有已写入文件的相对路径列表
- [ ] `read` 不存在的文件抛 `FileNotFoundError`
- [ ] `exists` 对存在/不存在的路径返回正确的 bool
- [ ] 单元测试覆盖率 > 90%，测试文件：`tests/unit/test_artifact.py`
