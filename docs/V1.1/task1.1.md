# Task 1.1：ACP 消息模型 + 异常体系

## 主体

新建 `src/orchestrator/schemas/acp.py` 和 `src/orchestrator/adapters/acp_errors.py`，定义 ACP 协议的消息模型和异常类型。

## 依赖

无

## 任务

### 1. ACP 消息模型

文件：`src/orchestrator/schemas/acp.py`

```python
from pydantic import BaseModel
from typing import Any, Literal

class ACPRequest(BaseModel):
    jsonrpc: str = "2.0"
    id: int
    method: str
    params: dict[str, Any] | None = None

class ACPResponse(BaseModel):
    jsonrpc: str = "2.0"
    id: int
    result: dict[str, Any] | None = None
    error: ACPError | None = None

class ACPError(BaseModel):
    code: int
    message: str
    data: Any = None

class ACPEvent(BaseModel):
    """无 id 的通知消息（如 sessionUpdate）。"""
    jsonrpc: str = "2.0"
    method: str
    params: dict[str, Any] = {}

class ACPLogEntry(BaseModel):
    ts: str
    dir: Literal["out", "in"]
    msg: dict[str, Any]
```

### 2. 异常体系

文件：`src/orchestrator/adapters/acp_errors.py`

```python
class ACPError(Exception):
    """ACP 基础异常。"""

class ACPSessionError(ACPError):
    """session 启动/关闭失败。"""

class ACPRequestError(ACPError):
    """请求返回 JSON-RPC error object。"""
    def __init__(self, code: int, message: str, data=None):
        self.code = code
        self.message = message
        self.data = data
        super().__init__(f"ACP error {code}: {message}")

class ACPTimeoutError(ACPError):
    """响应超时。"""

class ACPProtocolError(ACPError):
    """malformed JSON / 缺字段 / 协议违规。"""
```

## 验收条件

- [ ] `ACPRequest` / `ACPResponse` / `ACPError` / `ACPEvent` / `ACPLogEntry` 全部可实例化并 `model_dump()`
- [ ] `ACPSessionError` / `ACPRequestError` / `ACPTimeoutError` / `ACPProtocolError` 全部可抛出和捕获
- [ ] `ACPRequestError` 包含 `code`、`message`、`data` 属性
- [ ] 单元测试文件：`tests/unit/test_acp_schemas.py`，覆盖所有模型和异常
- [ ] 不破坏现有 227 个测试
