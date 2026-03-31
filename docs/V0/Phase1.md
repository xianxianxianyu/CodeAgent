# Phase 1：ACP 协议层打通 + 契约测试

## 目标

把 `acp_adapter.py` 从骨架改成可用最小版，通过 fake ACP server 验证协议正确性，补齐协议排障日志和 run 状态文件。

这是绝对最高优先级。没有这一层，上层所有 Orchestrator/Runner/Reviewer 的正确性都只是"在 mock 假设下成立"。

---

## 前置状态

- V0 M1-M3 已完成，227 个单元测试通过
- `acp_adapter.py` 目前是骨架，无真实子进程通信
- 系统缺少协议日志和 run 状态文件

---

## 成功标准

- 能启动 ACP session（子进程 + stdin/stdout）
- 能发送一个最小任务
- 能收到至少一次有效响应
- 能把结果写入 artifact
- 失败时能拿到 raw ACP log
- 所有契约测试通过

---

## 模块清单

### 1. ACP Adapter 重写

文件：`src/orchestrator/adapters/acp_adapter.py`

#### 1.1 最小可用接口

```python
class ACPAdapter(BaseAdapter):
    def start_session(self, agent_config) -> str:
        """启动 ACP server 子进程，建立 stdin/stdout 通道。"""

    def send_task(self, session_id: str, method: str, params: dict) -> dict:
        """发送 JSON-RPC 请求，等待响应。"""

    def receive_updates(self, session_id: str, timeout: int = 30) -> list[dict]:
        """读取 NDJSON 事件流。"""

    def close_session(self, session_id: str) -> None:
        """关闭子进程，清理资源。"""

    def health_check(self, agent_config) -> bool:
        """检查 CLI 是否可用。"""
```

#### 1.2 协议细节

- 传输层：子进程 + stdin/stdout
- 消息格式：NDJSON（每行一条 JSON）
- 协议：JSON-RPC 2.0
- 消息模型最小字段：
  - `id`：request id
  - `method`：方法名
  - `params`：参数
  - `result`：成功响应
  - `error`：错误响应（code + message）

#### 1.3 会话生命周期

```text
start_session()
  → 启动子进程
  → 发送 initialize 请求
  → 等待 ready 响应
  → 返回 session_id

send_task()
  → 构造 JSON-RPC request
  → 写入 stdin
  → 从 stdout 读取响应行
  → 匹配 request id
  → 返回 result 或抛出异常

close_session()
  → 发送 shutdown 请求（可选）
  → 终止子进程
  → 清理文件句柄
```

#### 1.4 错误处理

- `ACPSessionError`：session 启动/关闭失败
- `ACPRequestError`：请求返回 error object
- `ACPTimeoutError`：响应超时
- `ACPProtocolError`：malformed JSON / 缺字段

---

### 2. 协议排障日志

文件：通过 `ArtifactManager` 写入

#### 2.1 日志位置

```text
runs/<run_id>/logs/acp-main.ndjson
runs/<run_id>/logs/acp-secondary.ndjson
```

#### 2.2 日志格式

每行一条原始消息：

```json
{"ts":"2026-03-31T10:00:00Z","dir":"out","msg":{"id":"1","method":"...","params":{}}}
{"ts":"2026-03-31T10:00:01Z","dir":"in","msg":{"id":"1","result":{"status":"ok"}}}
```

字段说明：
- `ts`：ISO 时间戳
- `dir`：`out`（发出）/ `in`（收到）
- `msg`：原始 JSON-RPC 消息

#### 2.3 实现要求

- 每次 `send_task` 前写一条 `out`
- 每次收到响应写一条 `in`
- 错误响应也要记录
- 不做聚合、不做分析，只做原始记录

---

### 3. Run Status 文件

文件：`runs/<run_id>/00_status.json`

#### 3.1 格式

```json
{
  "run_id": "2026-03-31-sdd-demo",
  "mode": "sdd",
  "stage": "S4_PHASE_EXECUTION",
  "phase_id": "P01",
  "task_id": "T02",
  "status": "running",
  "last_error": null
}
```

#### 3.2 更新时机

- orchestrator 每次状态转移时更新 `stage`
- runner 每次开始/结束 task 时更新 `task_id` + `status`
- 出错时写入 `last_error`
- 完成时 `status` = `"done"`

---

### 4. Fake ACP Server

文件：`tests/contract/fake_acp_server.py`

#### 4.1 功能

1. 从 stdin 读 JSON-RPC 请求
2. 按 request id 返回 JSON-RPC response
3. 可选输出 event/update
4. 支持多种模式：
   - `normal`：正常成功响应
   - `timeout`：不返回，模拟超时
   - `malformed`：返回非法 JSON
   - `error`：返回 JSON-RPC error object
   - `crash`：中途退出进程

#### 4.2 使用方式

```python
# 作为子进程启动
proc = subprocess.Popen(
    ["python", "tests/contract/fake_acp_server.py", "--mode", "normal"],
    stdin=subprocess.PIPE,
    stdout=subprocess.PIPE
)
```

---

### 5. 契约测试

文件：`tests/contract/test_acp_adapter_protocol.py`、`tests/contract/test_acp_adapter_errors.py`

#### 5.1 协议正常路径（test_acp_adapter_protocol.py）

| Case | 测什么 | 通过标准 |
|------|--------|----------|
| A：session 启动 | adapter 能否启动子进程、发送初始化请求、收到合法响应 | session handle 不为空，初始状态 ready，无异常 |
| B：普通 request-response | request id 匹配、单次调用成功返回、返回内容可解析 | result 非空，id 匹配，原始消息写入协议日志 |
| C：连续多次请求 | 多条连续消息是否串包、错配 | 3~5 次请求全部正确对应，无 id 错配 |
| D：session 关闭 | 子进程能否正常终止 | 进程退出码 0，无资源泄漏 |

#### 5.2 协议错误路径（test_acp_adapter_errors.py）

| Case | 测什么 | 通过标准 |
|------|--------|----------|
| E：error response | server 返回 error object | 抛出 `ACPRequestError`，错误写入 log |
| F：malformed message | server 返回非法 JSON 或缺字段 | 不卡死，抛出可解释错误，原始行可回溯 |
| G：超时 | server 不返回 | 在限定时间内失败，session 状态变 timeout，日志有记录 |
| H：子进程异常退出 | server 中途 crash | session 状态更新，不无限等待，错误可定位 |

---

## pytest 配置

### marker

```python
@pytest.mark.contract
```

### 运行

```bash
pytest -m "contract"
```

---

## 产物清单

完成后应新增/修改：

| 文件 | 说明 |
|------|------|
| `src/orchestrator/adapters/acp_adapter.py` | 重写为真实 ACP 适配器 |
| `src/orchestrator/schemas/acp.py` | ACP 消息模型（可选，也可内联） |
| `tests/contract/fake_acp_server.py` | 假 ACP server |
| `tests/contract/test_acp_adapter_protocol.py` | 协议正常路径测试 |
| `tests/contract/test_acp_adapter_errors.py` | 协议错误路径测试 |
| `runs/<run_id>/logs/*.ndjson` | 协议日志（运行时产生） |
| `runs/<run_id>/00_status.json` | run 状态文件（运行时产生） |

---

## 不做的事情

- 不接真实 CLI（Phase 3 做）
- 不做完整 tracing 平台
- 不做 checkpoint / rollback
- 不做 ask-user 交互
- 不做多 CLI 并行
