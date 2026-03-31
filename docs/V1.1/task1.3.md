# Task 1.3：Fake ACP Server + 协议契约测试

## 主体

编写 `fake_acp_server.py` 作为测试用假 ACP server，然后基于它编写协议正常路径和错误路径的契约测试。

## 依赖

- Task 1.1（ACP 消息模型 + 异常体系）
- Task 1.2（ACP Adapter 重写）

## 任务

### 1. Fake ACP Server

文件：`tests/contract/fake_acp_server.py`

一个可作为子进程启动的 Python 脚本，通过 stdin/stdout 模拟 ACP server 行为。

#### 1.1 启动方式

```python
proc = subprocess.Popen(
    ["python", "tests/contract/fake_acp_server.py", "--mode", "normal"],
    stdin=subprocess.PIPE,
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE
)
```

#### 1.2 支持的模式

通过 `--mode` 参数切换：

| 模式 | 行为 |
|------|------|
| `normal` | 正常响应所有请求 |
| `timeout` | 收到 prompt 后不返回，模拟超时 |
| `malformed` | 返回非法 JSON |
| `error` | 返回 JSON-RPC error object |
| `crash` | 收到 prompt 后立即退出进程 |
| `slow` | 延迟 N 秒后返回（通过 `--delay` 参数） |

#### 1.3 正常模式行为

```text
收到 initialize → 返回 {"jsonrpc":"2.0","id":N,"result":{"protocolVersion":1}}
收到 newSession → 返回 {"jsonrpc":"2.0","id":N,"result":{"sessionId":"fake-session-001"}}
收到 prompt    → 发送若干 sessionUpdate 事件 → 返回最终 response
收到 endSession → 返回 {"jsonrpc":"2.0","id":N,"result":{}} → 退出
```

#### 1.4 prompt 响应格式

正常模式下，收到 prompt 后：

1. 发送 1~3 条 sessionUpdate 事件：
```json
{"jsonrpc":"2.0","method":"sessionUpdate","params":{"update":{"type":"agent_message_chunk","text":"Hello "}}}
{"jsonrpc":"2.0","method":"sessionUpdate","params":{"update":{"type":"agent_message_chunk","text":"World"}}}
```

2. 发送最终响应：
```json
{"jsonrpc":"2.0","id":N,"result":{"status":"completed"}}
```

#### 1.5 error 模式响应

```json
{"jsonrpc":"2.0","id":N,"error":{"code":-32000,"message":"Internal error","data":null}}
```

#### 1.6 malformed 模式响应

直接输出非法字符串：
```text
this is not json at all
```

---

### 2. 协议正常路径测试

文件：`tests/contract/test_acp_adapter_protocol.py`

所有测试使用 `@pytest.mark.contract` 标记。

#### Case A：session 启动

```python
def test_session_start():
    """adapter 能启动子进程、发送 initialize、收到 ready。"""
    # 启动 fake server (normal mode)
    # 调用 adapter.start_session(agent_config)
    # 断言：session_id 不为空
    # 断言：无异常抛出
    # 清理：adapter.end_session()
```

#### Case B：普通 request-response

```python
def test_send_prompt_basic():
    """发送 prompt，收到完整响应文本。"""
    # start_session
    # send_prompt("Hello")
    # 断言：返回文本包含 fake server 的 chunk 内容
    # 断言：request id 匹配（通过 log_callback 验证）
```

#### Case C：连续多次请求

```python
def test_multiple_prompts():
    """连续发送 3~5 次 prompt，全部正确返回。"""
    # start_session
    # for i in range(5):
    #     result = send_prompt(f"Prompt {i}")
    #     断言：result 非空
    # 断言：log_callback 被调用 >= 10 次（5 out + 5 in）
```

#### Case D：session 关闭

```python
def test_session_close():
    """子进程能正常终止。"""
    # start_session
    # end_session
    # 断言：进程已退出
    # 断言：无资源泄漏（process.poll() is not None）
```

---

### 3. 协议错误路径测试

文件：`tests/contract/test_acp_adapter_errors.py`

所有测试使用 `@pytest.mark.contract` 标记。

#### Case E：error response

```python
def test_error_response():
    """server 返回 error object → 抛出 ACPRequestError。"""
    # 启动 fake server (error mode)
    # start_session (initialize/newSession 正常)
    # send_prompt → 期望抛出 ACPRequestError
    # 断言：error.code == -32000
    # 断言：error.message 包含 "Internal error"
```

#### Case F：malformed message

```python
def test_malformed_response():
    """server 返回非法 JSON → 抛出 ACPProtocolError。"""
    # 启动 fake server (malformed mode)
    # start_session
    # send_prompt → 期望抛出 ACPProtocolError
    # 断言：不卡死（有超时保护）
```

#### Case G：超时

```python
def test_timeout():
    """server 不返回 → ACPTimeoutError。"""
    # 启动 fake server (timeout mode)
    # start_session
    # send_prompt(timeout=3) → 期望抛出 ACPTimeoutError
    # 断言：在 5s 内返回（不会无限等待）
```

#### Case H：子进程异常退出

```python
def test_process_crash():
    """server 中途 crash → ACPSessionError。"""
    # 启动 fake server (crash mode)
    # start_session
    # send_prompt → 期望抛出 ACPSessionError
    # 断言：session 状态更新
    # 断言：不会无限等待
```

---

## pytest 配置

### conftest.py

文件：`tests/contract/conftest.py`

```python
import pytest
import subprocess

@pytest.fixture
def fake_acp_agent_config():
    """返回指向 fake_acp_server.py 的 AgentConfig。"""
    from orchestrator.schemas.agent import AgentConfig
    return AgentConfig(
        id="fake_acp",
        role="main",
        transport="acp",
        command="python",
        args=["tests/contract/fake_acp_server.py", "--mode", "normal"],
        strengths=["testing"],
        preferred_stages=["S1"],
    )

@pytest.fixture
def fake_acp_error_config():
    """error 模式的 AgentConfig。"""
    ...

# 类似地为 timeout / malformed / crash 各建一个 fixture
```

### marker 注册

在 `pyproject.toml` 中添加：

```toml
[tool.pytest.ini_options]
markers = [
    "contract: ACP protocol contract tests",
]
```

## 验收条件

- [ ] `fake_acp_server.py` 能作为子进程启动，支持 normal / timeout / malformed / error / crash 五种模式
- [ ] normal 模式下能正确处理 initialize → newSession → prompt → endSession 完整流程
- [ ] Case A~D（正常路径）全部通过
- [ ] Case E~H（错误路径）全部通过
- [ ] 所有契约测试使用 `@pytest.mark.contract` 标记
- [ ] `pytest -m "contract"` 能独立运行
- [ ] 不破坏现有测试
