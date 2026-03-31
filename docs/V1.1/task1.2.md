# Task 1.2：ACP Adapter 重写

## 主体

重写 `src/orchestrator/adapters/acp_adapter.py`，基于 Task 1.1 的消息模型和异常体系，实现真实的子进程 + stdin/stdout + JSON-RPC/NDJSON 通信。

## 依赖

- Task 1.1（ACP 消息模型 + 异常体系）

## 任务

### 1. 重写 ACPAdapter

在现有骨架基础上增强，核心改动：

#### 1.1 引入消息模型和异常

- 所有发出的消息用 `ACPRequest` 构造
- 所有收到的消息用 `ACPResponse` 或 `ACPEvent` 解析
- 所有错误用 Task 1.1 定义的异常类型抛出

#### 1.2 增加超时机制

```python
def _read_response(self, process, expected_id, timeout=60) -> ACPResponse:
    """逐行读取 stdout，匹配 id，超时抛 ACPTimeoutError。"""
```

- `start_session` 超时：30s
- `send_prompt` 超时：300s（可配置）
- `end_session` 超时：5s

#### 1.3 增加协议校验

- 收到的 JSON 缺少 `jsonrpc` 字段 → `ACPProtocolError`
- 收到的 JSON 无法解析 → `ACPProtocolError`，记录原始行
- 收到 error object → `ACPRequestError(code, message, data)`
- 子进程 stdout EOF → `ACPSessionError`

#### 1.4 增加日志回调

```python
class ACPAdapter:
    def __init__(self, log_callback=None):
        self._log_callback = log_callback  # (entry: ACPLogEntry) -> None
```

每次发送/接收消息时调用 `log_callback`，由外部决定写到哪里。

#### 1.5 让 ACPAdapter 继承 BaseAdapter

确保接口兼容：

```python
class ACPAdapter(BaseAdapter):
    def start_session(self, agent_config: AgentConfig) -> str: ...
    def send_prompt(self, session_id, prompt, context_files=None) -> str: ...
    def end_session(self, session_id) -> None: ...
    def health_check(self, agent_config) -> bool: ...
```

### 2. 会话生命周期完整实现

```text
start_session(agent_config)
  → subprocess.Popen(cmd, stdin=PIPE, stdout=PIPE, stderr=PIPE)
  → _send_jsonrpc("initialize", {"protocolVersion": 1})
  → _read_response(timeout=30)  # ACPSessionError if fail
  → _send_jsonrpc("newSession", {"cwd": ...})
  → _read_response(timeout=30)  # ACPSessionError if fail
  → return session_id

send_prompt(session_id, prompt)
  → _send_jsonrpc("prompt", {sessionId, messages})
  → _read_events_until_done(timeout=300)  # ACPTimeoutError if timeout
  → return collected text

end_session(session_id)
  → _send_jsonrpc("endSession", {sessionId})  # best effort
  → process.stdin.close()
  → process.wait(timeout=5)
  → process.kill() if timeout
```

### 3. 资源清理

- `end_session` 必须关闭 stdin、等待进程退出、超时则 kill
- adapter 析构时清理所有残留进程
- 异常路径也要确保进程被清理

## 验收条件

- [ ] `ACPAdapter` 继承 `BaseAdapter`，接口兼容
- [ ] `start_session` 能启动子进程、发送 initialize + newSession、收到响应
- [ ] `start_session` 超时 30s 抛 `ACPTimeoutError`
- [ ] `start_session` 子进程启动失败抛 `ACPSessionError`
- [ ] `send_prompt` 能发送 prompt、收集 sessionUpdate 事件、返回完整文本
- [ ] `send_prompt` 超时抛 `ACPTimeoutError`
- [ ] 收到 error object 抛 `ACPRequestError`
- [ ] 收到 malformed JSON 抛 `ACPProtocolError`
- [ ] 子进程 EOF 抛 `ACPSessionError`
- [ ] `end_session` 能正常关闭进程，超时则 kill
- [ ] `log_callback` 在每次发送/接收时被调用
- [ ] 不破坏现有 227 个测试（现有测试用 mock，不受影响）
- [ ] 无需新增测试文件（Task 1.3 的 fake server + 契约测试覆盖）
