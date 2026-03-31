# Task 1.4：协议日志 + Run Status 文件

## 主体

实现 ACP 协议排障日志写入和 run 状态文件实时更新，为后续调试和集成测试提供基础设施。

## 依赖

- Task 1.1（ACPLogEntry 模型）
- Task 1.2（ACPAdapter 的 log_callback）

## 任务

### 1. 协议日志写入器

文件：`src/orchestrator/core/acp_logger.py`

```python
import json
from datetime import datetime, timezone
from orchestrator.core.artifact import ArtifactManager
from orchestrator.schemas.acp import ACPLogEntry

class ACPLogger:
    def __init__(self, artifact_mgr: ArtifactManager, run_id: str, agent_id: str):
        self._artifact = artifact_mgr
        self._run_id = run_id
        self._agent_id = agent_id
        self._entries: list[str] = []

    def log(self, entry: ACPLogEntry) -> None:
        """追加一条日志。"""
        self._entries.append(entry.model_dump_json())

    def flush(self) -> None:
        """将缓冲日志写入 artifact。"""
        if not self._entries:
            return
        content = "\n".join(self._entries) + "\n"
        log_path = f"logs/acp-{self._agent_id}.ndjson"

        # 追加写入
        try:
            existing = self._artifact.read(self._run_id, log_path)
            content = existing + content
        except FileNotFoundError:
            pass

        self._artifact.write_md(self._run_id, log_path, content)
        self._entries.clear()

    def make_callback(self):
        """返回可传给 ACPAdapter 的 log_callback。"""
        def callback(entry: ACPLogEntry):
            self.log(entry)
        return callback
```

#### 1.1 日志文件位置

```text
runs/<run_id>/logs/acp-main.ndjson       # 主 CLI
runs/<run_id>/logs/acp-secondary.ndjson   # 副 CLI
```

#### 1.2 日志格式

每行一条 NDJSON：

```json
{"ts":"2026-03-31T10:00:00Z","dir":"out","msg":{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":1}}}
{"ts":"2026-03-31T10:00:01Z","dir":"in","msg":{"jsonrpc":"2.0","id":1,"result":{"protocolVersion":1}}}
```

#### 1.3 集成到 ACPAdapter

在 orchestrator 组装时：

```python
logger = ACPLogger(artifact_mgr, run_id, "main")
adapter = ACPAdapter(log_callback=logger.make_callback())
# ... 执行完毕后
logger.flush()
```

---

### 2. Run Status 文件

扩展 `src/orchestrator/core/artifact.py` 或新建 `src/orchestrator/core/run_status.py`

#### 2.1 Status 模型

文件：`src/orchestrator/schemas/run_status.py`

```python
from pydantic import BaseModel
from typing import Literal

class RunStatus(BaseModel):
    run_id: str
    mode: Literal["sdd", "fix_bug"]
    stage: str = "INIT"
    phase_id: str = ""
    task_id: str = ""
    status: Literal["running", "done", "failed", "timeout"] = "running"
    last_error: str | None = None
```

#### 2.2 Status 管理器

文件：`src/orchestrator/core/run_status.py`

```python
class RunStatusManager:
    def __init__(self, artifact_mgr: ArtifactManager):
        self._artifact = artifact_mgr

    def update(self, run_id: str, **kwargs) -> RunStatus:
        """读取当前状态，合并更新，写回。"""
        try:
            data = self._artifact.read_json(run_id, "00_status.json")
            current = RunStatus(**data)
        except FileNotFoundError:
            current = RunStatus(run_id=run_id, mode="sdd")

        for k, v in kwargs.items():
            if hasattr(current, k):
                setattr(current, k, v)

        self._artifact.write_json(run_id, "00_status.json", current.model_dump())
        return current

    def read(self, run_id: str) -> RunStatus:
        """读取当前状态。"""
        data = self._artifact.read_json(run_id, "00_status.json")
        return RunStatus(**data)
```

#### 2.3 集成到 Orchestrator

在 `orchestrator.py` 的状态转移中调用：

```python
# 每次 _advance_once 开始时
self._status_mgr.update(run_id, stage=current_stage, status="running")

# 每次 task 开始时
self._status_mgr.update(run_id, task_id=task_id)

# 出错时
self._status_mgr.update(run_id, status="failed", last_error=str(e))

# 完成时
self._status_mgr.update(run_id, stage="DONE", status="done")
```

---

## 验收条件

- [ ] `ACPLogger` 能缓冲日志并 flush 到 `logs/acp-{agent_id}.ndjson`
- [ ] 日志格式为 NDJSON，每行包含 `ts`、`dir`、`msg`
- [ ] `make_callback()` 返回的函数可直接传给 `ACPAdapter`
- [ ] `RunStatus` 模型包含 `run_id`、`mode`、`stage`、`phase_id`、`task_id`、`status`、`last_error`
- [ ] `RunStatusManager.update()` 能读取-合并-写回状态
- [ ] `RunStatusManager.read()` 能读取当前状态
- [ ] 单元测试文件：`tests/unit/test_acp_logger.py`（覆盖 log、flush、追加写入）
- [ ] 单元测试文件：`tests/unit/test_run_status.py`（覆盖 update、read、错误状态）
- [ ] 不破坏现有测试
