# Task 4：ACP Adapter（最小版）

## 主体

实现 `src/orchestrator/adapters/acp_adapter.py`，通过 ACP 协议与 code CLI 通信。支持 ACP 模式和 CLI fallback 模式。

这是整个系统与外部 code CLI 通信的唯一通道。

## 任务

### 4.1 实现 BaseAdapter 抽象基类

```python
from abc import ABC, abstractmethod
from orchestrator.schemas.agent import AgentConfig

class BaseAdapter(ABC):
    """通信适配器基类"""

    @abstractmethod
    def start_session(self, agent_config: AgentConfig) -> str:
        """启动会话，返回 session_id"""

    @abstractmethod
    def send_prompt(self, session_id: str, prompt: str, context_files: list[str] | None) -> str:
        """发送 prompt，返回响应文本"""

    @abstractmethod
    def end_session(self, session_id: str) -> None:
        """关闭会话"""

    @abstractmethod
    def health_check(self, agent_config: AgentConfig) -> bool:
        """检查 agent 是否可用"""
```

### 4.2 实现 CLIAdapter（fallback 模式）

```python
class CLIAdapter(BaseAdapter):
    """
    直接命令行调用模式（fallback）。
    通过 subprocess 调用 agent，捕获 stdout。

    适用于不支持 ACP 的 CLI 工具。
    """

    def __init__(self):
        self._sessions: dict[str, subprocess.Popen] = {}

    def start_session(self, agent_config: AgentConfig) -> str:
        """
        不真正建立长连接。
        记录 agent_config 以备后续使用。
        返回 f"cli-{agent_config.id}" 作为 session_id。
        """

    def send_prompt(self, session_id: str, prompt: str, context_files: list[str] | None) -> str:
        """
        构造命令并执行：
        1. 如果有 context_files，把文件内容拼接到 prompt 开头
        2. 执行: echo "{prompt}" | {command} --print 2>&1
        3. 捕获 stdout 作为响应
        4. 设置超时（默认 5 分钟）
        """

    def end_session(self, session_id: str) -> None:
        """CLI 模式无长连接，no-op。"""

    def health_check(self, agent_config: AgentConfig) -> bool:
        """
        检查 command 是否可执行。
        尝试执行 {command} --version 或 {command} --help。
        10s 超时返回 False。
        """
```

### 4.3 实现 ACPAdapter（ACP 模式）

```python
class ACPAdapter(BaseAdapter):
    """
    ACP 协议模式。
    通过 ndJson stdin/stdout 与 ACP server 通信。

    协议流程：
    1. 启动子进程: {command} {args}
    2. 发送 initialize 请求 (JSON-RPC)
    3. 接收 capabilities 响应
    4. 发送 newSession 请求
    5. 接收 session_id
    6. 后续通过 prompt 请求发送任务
    7. 流式接收 sessionUpdate 事件
    """

    def __init__(self):
        self._processes: dict[str, subprocess.Popen] = {}
        self._session_map: dict[str, str] = {}  # session_id -> agent_id
        self._request_id: int = 0

    def _next_request_id(self) -> int:
        """自增请求 ID"""
        self._request_id += 1
        return self._request_id

    def start_session(self, agent_config: AgentConfig) -> str:
        """
        启动 ACP 子进程并建立会话。
        1. 启动 subprocess.Popen(agent_config.command, *agent_config.args, stdin=PIPE, stdout=PIPE)
        2. 写入 initialize JSON-RPC 到 stdin
        3. 从 stdout 读取 capabilities 响应
        4. 写入 newSession JSON-RPC
        5. 读取 session_id
        6. 返回 session_id
        """

    def send_prompt(self, session_id: str, prompt: str, context_files: list[str] | None) -> str:
        """
        发送 prompt 并收集完整响应。
        1. 如果有 context_files，把文件内容拼接到 prompt 开头
        2. 写入 prompt JSON-RPC
        3. 流式读取 sessionUpdate 事件
        4. 收集所有 text 类型的事件内容
        5. 拼接为完整响应文本返回
        """

    def end_session(self, session_id: str) -> None:
        """
        关闭 ACP 会话。
        1. 写入 close JSON-RPC（如果协议支持）
        2. 关闭 stdin
        3. 等待子进程退出（最多 5s）
        4. 强制 kill 如果不退出
        """

    def health_check(self, agent_config: AgentConfig) -> bool:
        """
        检查 agent 是否可用。
        尝试 start_session，如果能在 10s 内完成则可用。
        不可用则返回 False。
        """
```

### 4.4 JSON-RPC 消息格式

```json
// initialize
{"jsonrpc": "2.0", "method": "initialize", "params": {"protocolVersion": 1}, "id": 1}

// newSession
{"jsonrpc": "2.0", "method": "newSession", "params": {"cwd": "/path/to/project"}, "id": 2}

// prompt
{"jsonrpc": "2.0", "method": "prompt", "params": {"sessionId": "xxx", "messages": [{"role": "user", "parts": [{"type": "text", "text": "..."}]}]}, "id": 3}

// 响应
{"jsonrpc": "2.0", "result": {"status": "success", "output": {...}}, "id": 3}

// sessionUpdate 事件
{"method": "sessionUpdate", "params": {"update": {"type": "agent_message_chunk", "text": "..."}}}
```

### 4.5 实现工厂方法

```python
def create_adapter(transport: str) -> BaseAdapter:
    """根据 transport 类型创建对应的 adapter"""
    if transport == "acp":
        return ACPAdapter()
    elif transport == "cli":
        return CLIAdapter()
    else:
        raise ValueError(f"Unknown transport: {transport}")
```

放在 `src/orchestrator/adapters/__init__.py` 或 `adapters/factory.py`。

## 方向

- 先实现并验证 CLI fallback 模式，ACP 协议可以后续调试
- ndJson 通信用 `subprocess.Popen` + 逐行读 stdout，不用第三方库
- 所有异常（连接失败、超时、子进程崩溃）都转化为明确的 Python 异常类
- session 管理用内存 dict，不需要持久化

## 参考开源项目

| 项目 | 参考点 | 文件 |
|------|--------|------|
| OpenCode | ACP 完整协议实现：ndJson、initialize/newSession/prompt 流程 | `packages/opencode/src/acp/agent.ts` — 1125 行 ACP.Agent 类；`packages/opencode/src/cli/cmd/acp.ts` — 启动入口 |
| OpenCode | ndJsonStream：stdin/stdout 的 ndjson 读写 | `packages/opencode/src/acp/agent.ts` — 通信层 |
| OpenHands | Agent 子进程管理：start_delegate 创建 child controller | `openhands/controller/agent_controller.py:735-794` — start_delegate |

## 验收条件

- [ ] **CLIAdapter**：`send_prompt` 能通过 subprocess 发送 prompt 并收到 stdout
- [ ] **CLIAdapter**：`health_check` 对不存在的命令返回 False，对存在的命令返回 True
- [ ] **CLIAdapter**：执行超时（>5min）时抛出 TimeoutError 或返回错误信息
- [ ] **ACPAdapter**：`start_session` 能启动子进程并收到 session_id（mock subprocess 时）
- [ ] **ACPAdapter**：`send_prompt` 能发送 JSON-RPC 并收集文本响应
- [ ] **ACPAdapter**：`end_session` 关闭子进程不泄漏
- [ ] **ACPAdapter**：子进程异常退出时，`send_prompt` 抛出 ConnectionError
- [ ] **create_adapter("acp")` 返回 ACPAdapter 实例
- [ ] **create_adapter("cli")` 返回 CLIAdapter 实例
- [ ] **create_adapter("unknown")` 抛出 ValueError
- [ ] CLIAdapter 端到端测试：用 `echo` 命令模拟 agent，验证 prompt/response 流程
- [ ] 单元测试覆盖率 > 85%，测试文件：`tests/unit/test_adapters.py`
