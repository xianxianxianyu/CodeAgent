# 轻量多 Code CLI 调度系统架构设计

## 1. 项目定义

本项目是一个**轻量的多 Code CLI 调度层**，不是另一个全能 code agent。
它的核心目标是：

1. 用**一个主 code CLI**负责规划、任务拆解、阶段推进、结果汇总。
2. 用**一个或两个副 code CLI**负责多方案补充、阶段性 review、judge、补问。
3. 提供两个显式入口：`SDD` 和 `fix bug`。
4. 用**最小工件集合**完成一次完整开发闭环。
5. 优先通过 **ACP** 接入不同 coding harness，而不是依赖脆弱的 PTY scraping。Spec Kit 的 `constitution/specify/clarify/plan/tasks/implement` 骨架、Cline 的 `Plan Mode + Deep Planning`、OpenHands SDK 的 modular agent/runtime、OpenClaw 的 ACP coding harness 接入，都证明这条“轻量骨架 + 分阶段执行 + 统一接入”的路线是成立的。([GitHub Docs](https://github.github.com/spec-kit/quickstart.html))

------

## 2. 设计目标

### 2.1 第一版必须解决的问题

- 如何稳定接入 2~3 个 code CLI
- 如何确定主副 CLI 分工
- 如何让 SDD 流程尽量轻
- 如何让不同 task 路由给不同 CLI
- 如何让副 CLI 在 phase 结束后做轻量 review
- 如何把所有中间产物落成文件，避免全靠聊天上下文

### 2.2 第一版明确不做的事情

- 不做 DAG 工件系统
- 不做复杂多角色 agent 编排
- 不做重型 team workflow / kanban / PR 平台
- 不做复杂 judge pipeline
- 不做大规模并发调度
- 不做太重的 prompt 工程

### 2.3 核心设计原则

1. **主 CLI 永远是总控**
2. **副 CLI 只做补充与审阅**
3. **工件文件夹是唯一真相来源**
4. **阶段切换优先于大 prompt 一把梭**
5. **ACP 优先于 PTY scraping**
6. **先跑通轻量闭环，再加 checkpoint / hooks / tracing**

------

## 3. 总体框架

## 3.1 双入口

系统提供两个入口：

### A. `SDD`

用于：

- 新功能
- 中等以上复杂改动
- 需求尚需澄清
- 需要阶段性交付
- 需要主副 CLI 协同出方案

### B. `fix bug`

用于：

- 明确的小 bug
- 小范围已有模式修改
- 不需要完整规格讨论
- 不需要 phase/task 拆解

这和 Cline 官方的 Plan/Act 分层非常一致：复杂任务先规划再执行，小任务不必强行走重流程；而 `/deep-planning` 则适合复杂任务的实现前设计。([Cline Documentation](https://docs.cline.bot/core-workflows/plan-and-act))

------

## 3.2 SDD 六阶段

### S0. Base Context

常驻底座，不是一次 run 一个阶段。

职责：

- 项目规则
- 项目记忆
- 代码风格
- 忽略路径
- 各 CLI 能力画像
- 路由偏好

借鉴：

- Spec Kit 的 `constitution`
- Cline 的 rules / workflows / hooks 思想
  Spec Kit 把项目原则放在最前面；Cline 则把长期规则和工作流从单次任务中抽离出来。([GitHub Docs](https://github.github.com/spec-kit/quickstart.html))

### S1. What Draft

先定义 what / why，不进入 how。

职责：

- 主副 CLI 都可给 what 草案
- 主 CLI 汇总
- 输出 `what.md`

借鉴：

- Spec Kit `specify + clarify`
  Spec Kit 明确要求先关注 what/why，再在 planning 前做 clarification，以减少后续返工。([GitHub Docs](https://github.github.com/spec-kit/quickstart.html))

### S2. How Draft

这是实现方案阶段，本质上等于轻量版 Deep Planning。

职责：

- 主副 CLI 都读代码库和 `what.md`
- 各自提交 how 草案
- 主 CLI 汇总
- 输出 `implement.md`

借鉴：

- Cline `/deep-planning`
- Cline Plan Mode
  Cline 的 Deep Planning 明确是“先系统性探索代码库、提出问题、再形成 implementation plan，写代码前完成架构思考”。([Cline Documentation](https://docs.cline.bot/core-workflows/plan-and-act))

### S3. Task Planning

只允许主 CLI 执行。

职责：

- 输出 `phase_plan.md`
- 输出 `tasks/Txx.md`
- 为每个 task 标记 owner CLI、verify、done_definition

借鉴：

- Spec Kit `/speckit.tasks`
- Spec Kit phased implementation 提示
  Spec Kit 官方把 `/speckit.tasks` 定义为从 plan 生成 actionable task list，并建议复杂项目按 phase 实施，避免压垮 agent 上下文。([GitHub Docs](https://github.github.com/spec-kit/quickstart.html))

### S4. Phase Execution

主 CLI 推进 phase，但 task 可以分派给不同 code CLI。

职责：

- 读取当前 phase 的 task
- 选择具体 code CLI
- 调用对应 CLI 执行
- 收集结果
- 写入 phase 执行记录

借鉴：

- OpenHands sub-agent delegation
- OpenClaw ACP agents
- acpx
  OpenHands 的 delegation 允许主 agent 生成多个独立上下文的 sub-agent，再合并结果；OpenClaw 的 ACP runtime 明确用于运行 Claude Code、Codex、Gemini CLI 等外部 coding harness；acpx 则强调应通过结构化协议与 coding agent 通信，而不是靠 PTY scraping。([OpenHands Docs](https://docs.openhands.dev/sdk/guides/agent-delegation))

### S5. Phase Review

每个 phase 结束后，调用副 CLI 做一次轻量 review/judge。

职责：

- 读取 phase 结果与 diff
- 输出副 CLI 的 review
- 不做复杂多轮投票
- 不做过重 prompt

借鉴：

- OpenHands iterative refinement 的“执行后 critique，再决定是否返修”的闭环
  你当前不需要完整照搬，只借“phase 完成后做一次外部 critique”的模式即可。([OpenHands Docs](https://docs.openhands.dev/sdk/guides/iterative-refinement?utm_source=chatgpt.com))

### S6. Closeout

只允许主 CLI 执行。

职责：

- 汇总所有 phase 执行结果
- 汇总所有副 CLI review
- 判断 must-fix / can-defer / ask-user
- 输出最终结案文档

------

## 3.3 `fix bug` 流程

`fix bug` 是并列入口，不是缩略版 SDD。

流程只保留：

1. 快速理解问题
2. 主 CLI 快速 plan
3. 主 CLI 直接 do
4. 输出最小记录

```text
fix bug
  ├── quick understand
  ├── quick plan
  ├── do
  └── minimal result record
```

它的目标不是“完整追踪每一步”，而是“尽快把小 bug 修好”。
这和 Cline 的模式边界一致：简单任务不必强行走复杂 planning。([Cline Documentation](https://docs.cline.bot/core-workflows/plan-and-act))

------

## 4. 系统目录结构

## 4.1 SDD 目录结构

```text
project-root/
  orchestrator/
    core/
    adapters/
    schemas/
    templates/
    config/
  runs/
    2026-03-30-feature-name/
      00_meta.json
      10_what.md
      20_implement.md
      30_phase_plan.md
      tasks/
        T01.md
        T02.md
        T03.md
      phases/
        P01_exec.md
        P02_exec.md
      reviews/
        P01_secondary_review.md
        P02_secondary_review.md
      90_closeout.md
```

## 4.2 fix bug 目录结构

```text
project-root/
  fixes/
    2026-03-30-bug-name/
      00_meta.json
      10_bug.md
      20_plan.md
      30_do.md
```

## 4.3 设计说明

这里借的是 Spec Kit 的“工件化”思想，但做了明显减法：
保留 what / implement / tasks / phase exec / phase review / closeout，不保留完整命令体系，不引入 DAG 和团队层。Spec Kit 官方流程本身就是 `constitution -> specify -> clarify -> plan -> tasks -> implement`，所以你这样裁剪是自然的。([GitHub Docs](https://github.github.com/spec-kit/quickstart.html))

------

## 5. 模块设计

## 5.1 Orchestrator Kernel

### 职责

- 接收入口：`SDD` / `fix bug`
- 驱动状态机
- 调用主 CLI / 副 CLI
- 控制工件生成
- 汇总阶段结果

### 输入

- user request
- project path
- mode (`sdd` / `fix_bug`)
- selected main cli
- selected secondary cli list

### 输出

- run state
- artifacts
- routing decisions
- final closeout

### 借鉴来源

OpenHands SDK 适合作为“程序化 runtime”参考，因为它本身就是一个 modular SDK，用于构建写代码 agent，既支持一次性任务，也支持多 agent 的大任务。([OpenHands Docs](https://docs.openhands.dev/sdk))

------

## 5.2 CLI Registry

### 职责

维护每个 code CLI 的能力画像和接入方式。

### 最小字段

```yaml
version: 1
agents:
  - id: claude_code
    role: main
    transport: acp
    command: "claude-code-acp"
    args: []
    env: {}
    strengths:
      - planning
      - architecture
      - refactor
    preferred_stages:
      - S1
      - S2
      - S3
      - S6
    writable: true

  - id: codex_cli
    role: secondary
    transport: acp
    command: "codex-acp"
    args: []
    env: {}
    strengths:
      - detail_check
      - review
      - patching
    preferred_stages:
      - S1
      - S2
      - S5
    writable: false

  - id: gemini_cli
    role: specialist
    transport: acp
    command: "gemini-acp"
    args: []
    env: {}
    strengths:
      - frontend
      - ui
    preferred_stages:
      - S4
    writable: true
```

### 设计说明

Registry 不只是“命令配置”，而是**调度依据**。
OpenClaw ACP 文档已经明确 ACP runtime 用于运行多种外部 coding harness；acpx 也强调一个统一命令面向多个 ACP-compatible agents。([OpenClaw](https://docs.openclaw.ai/tools/acp-agents))

------

## 5.3 Stage Router

### 职责

根据阶段和 task 类型决定调用哪个 CLI。

### 路由规则

```yaml
stage_rules:
  S1:
    proposal_agents: [main, secondary]
    summarizer: main
  S2:
    proposal_agents: [main, secondary]
    summarizer: main
  S3:
    proposal_agents: [main]
    summarizer: main
  S4:
    executor: main
    task_routing: enabled
  S5:
    reviewer_agents: [secondary]
  S6:
    proposal_agents: [main]
    summarizer: main
```

### task 路由示例

```yaml
task_routing:
  frontend:
    preferred: gemini_cli
    fallback: claude_code
  architecture:
    preferred: claude_code
    fallback: codex_cli
  review:
    preferred: codex_cli
  detail_completion:
    preferred: codex_cli
    fallback: claude_code
```

### 设计说明

Router 第一版不需要“智能体自己全自动推断”，规则优先就够了。
这里借 OpenHands delegation 的“主代理分派、子代理独立上下文、结果回收”思想，但不必把系统做成通用多 agent 平台。([OpenHands Docs](https://docs.openhands.dev/sdk/guides/agent-delegation))

------

## 5.4 Artifact Manager

### 职责

- 创建 run 文件夹
- 写入 markdown/json 工件
- 统一命名
- 维护工件索引

### 建议接口

```python
class ArtifactManager:
    def create_run(mode: str, name: str) -> str: ...
    def write_markdown(run_id: str, relative_path: str, content: str) -> None: ...
    def write_json(run_id: str, relative_path: str, data: dict) -> None: ...
    def read(run_id: str, relative_path: str) -> str: ...
    def list_artifacts(run_id: str) -> list[str]: ...
```

### 设计说明

这一层是你的“单一事实源”。
以后哪怕接 UI、trace、timeline，也应该从这层读，而不是从聊天历史里猜。

------

## 5.5 Task Planner

### 职责

- 读取 `what.md`
- 读取 `implement.md`
- 生成 phases
- 生成 tasks
- 标 owner_cli / verify / done_definition

### 建议输出格式

```yaml
phase_plan:
  - phase_id: P01
    goal: 搭建后端接口与最小可运行骨架
    tasks: [T01, T02]
  - phase_id: P02
    goal: 接入前端页面与交互
    tasks: [T03, T04]
```

### 单个 task 模板

```markdown
# T01

## goal
实现最小可运行的后端路由骨架

## owner_cli
claude_code

## files
- backend/app.py
- backend/routes.py

## dependencies
- none

## plan_hint
先建立最小路由，再补充错误处理

## verify
- pytest tests/test_routes.py
- python -m backend.app

## done_definition
- 路由可启动
- 测试通过
- 与 implement.md 中接口约定一致
```

### 借鉴来源

这里直接借 Spec Kit 的 `/speckit.tasks` 精神即可：从技术计划变成可执行 task list。([GitHub Docs](https://github.github.com/spec-kit/quickstart.html))

------

## 5.6 Execution Runner

### 职责

- 读取当前 phase 的 tasks
- 按 task 逐个调用具体 code CLI
- 收集输出
- 更新 phase 记录

### 建议接口

```python
class ExecutionRunner:
    def run_task(self, run_id: str, task_id: str, agent_id: str) -> dict: ...
    def run_phase(self, run_id: str, phase_id: str) -> dict: ...
```

### 单个 task 执行输入

```json
{
  "run_id": "2026-03-30-feature-name",
  "phase_id": "P01",
  "task_id": "T01",
  "agent_id": "claude_code",
  "context_files": [
    "10_what.md",
    "20_implement.md",
    "tasks/T01.md"
  ]
}
```

### 单个 task 执行输出

```json
{
  "task_id": "T01",
  "agent_id": "claude_code",
  "status": "success",
  "changed_files": [
    "backend/app.py",
    "backend/routes.py"
  ],
  "summary": "已完成最小路由骨架和错误处理",
  "verify_results": [
    {"command": "pytest tests/test_routes.py", "status": "passed"}
  ]
}
```

### 借鉴来源

OpenClaw 的 ACP runtime 和 OpenHands ACPAgent 都适合做这一层的后端接入，而 acp-bridge 与 openclaw-code-agent 说明“一个调度层管理多个 coding session”是非常实际的做法。OpenClaw ACP 文档明确说 ACP 用于 Claude Code、Codex、Gemini CLI 等外部 harness；openclaw-code-agent 则明确支持从 chat 启动 Claude Code 和 Codex 的托管 session，在执行前 review plan，并把工作隔离到 git worktree 中。([OpenClaw](https://docs.openclaw.ai/tools/acp-agents))

------

## 5.7 Secondary Review Adapter

### 职责

- phase 完成后调用副 CLI
- 让副 CLI 审阅本 phase 的产物
- 产出最小 review 结构
- 写入 `reviews/Pxx_secondary_review.md`

### 第一版 review 模板

```markdown
# P01 Secondary Review

## summary
本阶段目标基本完成，但存在 2 个需要注意的问题。

## must_fix
- backend/routes.py 中异常分支未统一返回格式

## optional
- app.py 的配置读取可以进一步抽离

## ask_user
- 是否允许接口错误信息包含调试字段

## confidence
0.78
```

### 设计说明

这里不要把 review 做成重型 judge 框架。
只需要“副 CLI 读 phase 结果 -> 给出简洁评价 -> 主 CLI 在 S6 再决定怎么处理”。

### 借鉴来源

OpenHands 的 iterative refinement 非常适合作为未来增强方向：先执行，再 critique，再决定是否返修。你当前版本只需要保留这个最小闭环。([OpenHands Docs](https://docs.openhands.dev/sdk/guides/iterative-refinement?utm_source=chatgpt.com))

### 工程注意

如果副 CLI 通过 ACPAgent 接入，不要把 review 设计成 ACPAgent 内部的 critic 系统，而应设计成**编排层发起的一次外部问询**。OpenHands 近期发布说明里提到 ACPAgent 支持 `ask_agent` 与 `fork_session`，这正适合做“旁路补问/旁路审阅”，而不污染主执行流。([GitHub](https://github.com/OpenHands/software-agent-sdk/releases))

------

## 5.8 Closeout Synthesizer

### 职责

- 汇总所有 phase 执行记录
- 汇总所有副 CLI review
- 形成最终判断
- 输出 `90_closeout.md`

### closeout 模板

```markdown
# Closeout

## completed
- 完成后端最小骨架
- 完成前端页面接入
- 完成基础交互联调

## adopted_reviews
- 修复了接口错误格式不统一的问题
- 保留了配置抽离建议，后续处理

## must_fix_remaining
- 无

## ask_user
- 是否需要进一步美化前端交互状态

## next_actions
- 可以进入下一轮需求迭代
```

### 设计说明

Closeout 只回答四件事：

1. 做了什么
2. 采纳了哪些 review
3. 还有什么问题
4. 现在是否需要问用户

------

## 6. 状态机设计

## 6.1 SDD 状态机

```text
INIT
  -> S0_BASE_CONTEXT
  -> S1_WHAT_DRAFT
  -> S2_HOW_DRAFT
  -> S3_TASK_PLANNING
  -> S4_PHASE_EXECUTION
      -> S5_PHASE_REVIEW
      -> (if more phases) S4_PHASE_EXECUTION
  -> S6_CLOSEOUT
  -> DONE
```

## 6.2 fix bug 状态机

```text
INIT
  -> BUG_UNDERSTAND
  -> QUICK_PLAN
  -> DO
  -> DONE
```

## 6.3 状态转移规则

```yaml
transitions:
  - from: S1_WHAT_DRAFT
    to: S2_HOW_DRAFT
    condition: what.md generated

  - from: S2_HOW_DRAFT
    to: S3_TASK_PLANNING
    condition: implement.md approved by main cli

  - from: S3_TASK_PLANNING
    to: S4_PHASE_EXECUTION
    condition: phase_plan and tasks generated

  - from: S4_PHASE_EXECUTION
    to: S5_PHASE_REVIEW
    condition: current phase finished

  - from: S5_PHASE_REVIEW
    to: S4_PHASE_EXECUTION
    condition: more phases remain

  - from: S5_PHASE_REVIEW
    to: S6_CLOSEOUT
    condition: last phase reviewed
```

------

## 7. Schema 设计

## 7.1 `00_meta.json`

```json
{
  "run_id": "2026-03-30-feature-name",
  "mode": "sdd",
  "project_root": "/path/to/project",
  "main_cli": "claude_code",
  "secondary_clis": ["codex_cli"],
  "created_at": "2026-03-30T10:00:00Z",
  "status": "running"
}
```

## 7.2 CLI Registry Schema

```json
{
  "id": "claude_code",
  "role": "main",
  "transport": "acp",
  "command": "claude-code-acp",
  "args": [],
  "env": {},
  "strengths": ["planning", "architecture", "refactor"],
  "preferred_stages": ["S1", "S2", "S3", "S6"],
  "writable": true
}
```

## 7.3 Task Schema

```json
{
  "task_id": "T01",
  "phase_id": "P01",
  "goal": "实现最小后端路由骨架",
  "owner_cli": "claude_code",
  "files": ["backend/app.py", "backend/routes.py"],
  "dependencies": [],
  "plan_hint": "先路由，后错误处理",
  "verify": ["pytest tests/test_routes.py"],
  "done_definition": [
    "可启动",
    "测试通过",
    "接口格式符合 implement.md"
  ]
}
```

## 7.4 Review Schema

```json
{
  "phase_id": "P01",
  "reviewer_cli": "codex_cli",
  "summary": "阶段目标基本完成，但存在1个必须修问题",
  "must_fix": [
    "异常返回格式不统一"
  ],
  "optional": [
    "配置读取可再抽离"
  ],
  "ask_user": [
    "是否需要暴露更多调试字段"
  ],
  "confidence": 0.78
}
```

------

## 8. 模块接口总览

```python
class OrchestratorKernel:
    def start_sdd(self, request: str, project_root: str) -> str: ...
    def start_fix_bug(self, request: str, project_root: str) -> str: ...
    def resume(self, run_id: str) -> None: ...

class CLRegistry:
    def load(self) -> dict: ...
    def get_agent(self, agent_id: str) -> dict: ...
    def list_by_role(self, role: str) -> list[dict]: ...

class StageRouter:
    def route_stage_agents(self, stage: str, run_id: str) -> list[str]: ...
    def select_task_owner(self, task: dict) -> str: ...

class ArtifactManager:
    def create_run(self, mode: str, name: str) -> str: ...
    def write_markdown(self, run_id: str, path: str, content: str) -> None: ...
    def write_json(self, run_id: str, path: str, data: dict) -> None: ...
    def read(self, run_id: str, path: str) -> str: ...

class TaskPlanner:
    def build_phase_plan(self, run_id: str) -> dict: ...
    def build_tasks(self, run_id: str) -> list[dict]: ...

class ExecutionRunner:
    def run_task(self, run_id: str, task_id: str, agent_id: str) -> dict: ...
    def run_phase(self, run_id: str, phase_id: str) -> dict: ...

class SecondaryReviewAdapter:
    def review_phase(self, run_id: str, phase_id: str, reviewer_id: str) -> dict: ...

class CloseoutSynthesizer:
    def synthesize(self, run_id: str) -> str: ...
```

------

## 9. 开源借鉴映射

## 9.1 Spec Kit：借骨架，不照搬

借：

- constitution
- specify
- clarify
- plan
- tasks
- phased implementation

不借：

- 完整命令体系
- 全量流程仪式感

依据：Spec Kit 官方 quickstart 与仓库说明明确给出上述流程，并强调 planning 前先 clarify、复杂任务按 phase 实施。([GitHub Docs](https://github.github.com/spec-kit/quickstart.html))

## 9.2 Cline：借阶段感与 UX

借：

- Plan / Act 分离
- Deep Planning
- 复杂任务先规划
- 小任务不走重流程

不借：

- 全量 IDE 交互面
- 全量 workflows 体系

依据：Cline 官方文档明确区分 Plan Mode 与 Deep Planning，前者只读不改，后者先探索代码库再形成详细计划。([Cline Documentation](https://docs.cline.bot/core-workflows/plan-and-act))

## 9.3 OpenHands SDK：借运行时内核

借：

- modular SDK 思路
- sub-agent delegation
- ACPAgent
- future iterative refinement

不借：

- 一整套产品界面
- 完整 critic 系统

依据：OpenHands SDK 官方定位就是“构建写代码 agent 的 modular SDK”，delegation 用于主代理分派并合并结果。([OpenHands Docs](https://docs.openhands.dev/sdk))

## 9.4 OpenClaw ACP / acpx：借统一接入层

借：

- ACP runtime 接 coding harness
- 多 CLI 统一协议
- 避免 PTY scraping

不借：

- 更大的 OpenClaw 平台能力

依据：OpenClaw ACP 文档明确说明 ACP sessions 用于运行 Claude Code、Codex、Gemini CLI 等外部 coding harness；acpx 则明确主张 agent 与 orchestrator 通过结构化协议通信，而不是 PTY scraping。([OpenClaw](https://docs.openclaw.ai/tools/acp-agents))

## 9.5 openclaw-code-agent：借“多托管 coding session”形态

借：

- 托管 Claude Code / Codex session
- plan before execution
- worktree 隔离
- merge / PR 收口思路

不借：

- 完整插件生态

依据：其 README 直接说明它能从聊天里启动 Claude Code 和 Codex 的托管 coding session、先 review plan，再执行，并把工作隔离在 git worktree 中。([GitHub](https://github.com/goldmar/openclaw-code-agent))

------

## 10. 第一版开发优先级

## P0：必须完成

1. Orchestrator Kernel
2. CLI Registry
3. Stage Router
4. Artifact Manager
5. Task Planner
6. Execution Runner
7. Secondary Review Adapter
8. Closeout Synthesizer
9. ACP-first adapter

## P1：先留接口，不马上做

1. checkpoint / rollback
2. ask-user hook
3. event log / tracing
4. 并行 phase 内 task
5. 更强的 review policy

OpenHands 的 `ask_agent + fork_session`、iterative refinement，以及 Cline 的 hooks/checkpoints，都适合作为第二阶段增强方向，但不应阻塞第一版轻量闭环。([GitHub](https://github.com/OpenHands/software-agent-sdk/releases))

------

## 11. 最终结论

第一版最合理的技术路线是：

**Spec Kit 做骨架减法，Cline 提供阶段交互模型，OpenHands SDK 提供可编排运行时思路，OpenClaw/ACP 提供多 Code CLI 统一接入，副 CLI review 保持轻量外部问询。** 这条路线既保留了 SDD 的结构化优势，又不会把系统做成沉重的平台。([GitHub Docs](https://github.github.com/spec-kit/quickstart.html))

------

