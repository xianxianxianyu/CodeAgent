# Task 3.1：真实主 CLI fix bug 烟测

## 主体

接入一个真实主 CLI（如 Claude Code），验证 `fix bug` 流程在真实世界中能端到端跑通。

## 依赖

- Phase 1 全部完成（ACP adapter 可用）
- Phase 2 全部完成（stub 下已验证正确性）
- 至少一个 ACP-compatible CLI 已安装并可用

## 前置检查

在开始本 task 前，确认：

1. 真实 CLI 命令可执行（如 `claude-code --version`）
2. ACP adapter 的契约测试全部通过
3. fix bug 的 stub 集成测试全部通过

---

## 任务

### 测试文件

`tests/e2e/test_fix_bug_real_main_cli.py`

所有测试使用 `@pytest.mark.e2e` 和 `@pytest.mark.real_cli` 和 `@pytest.mark.slow` 标记。

### 1. 测试用例

#### 用例 R1：真实 fix bug 端到端

```python
@pytest.mark.e2e
@pytest.mark.real_cli
@pytest.mark.slow
def test_fix_bug_real_cli(fixture_repo_bug):
    """
    用真实主 CLI 修复 bug_small_python fixture 中的拼写错误。
    """
```

测试任务：
- 使用 `tests/fixtures/bug_small_python/`
- request："修复 app.py 中 greet 函数的变量名拼写错误，nam 应该是 name"
- 这是一个非常简单的 bug，任何 CLI 都能修

验证：
- 真实 session 能启动（不超时）
- 主 CLI 能读 workspace
- `fixes/<run_id>/` 完整生成：
  - `00_meta.json`（mode = "fix_bug"）
  - `00_status.json`（status = "done"）
  - `10_bug.md`（非空）
  - `20_plan.md`（非空）
  - `30_do.md`（非空）
  - `logs/acp-*.ndjson`（有内容）
- `app.py` 中的 bug 被修复（`nam` → `name`）
- `test_app.py` 中的 `test_greet` 能通过

### 2. 稳定性验证

通过线：连续 3 次通过。

```bash
# 手动运行 3 次
pytest tests/e2e/test_fix_bug_real_main_cli.py -v --count=3
# 或
for i in 1 2 3; do pytest tests/e2e/test_fix_bug_real_main_cli.py -v; done
```

如果 3 次中有失败：
- 检查 `logs/acp-*.ndjson` 定位协议问题
- 检查 `00_status.json` 定位状态问题
- 记录失败原因到 `docs/V0/smoke_test_log.md`

### 3. 事后分析

每次运行后保留完整 run 目录，检查：
- 协议日志是否完整（有 out 就有对应 in）
- 状态文件是否准确反映最终状态
- artifact 是否完整
- CLI 响应质量是否足够

---

## agents.yaml 配置

需要确认 `src/orchestrator/config/agents.yaml` 中有真实 CLI 的配置：

```yaml
agents:
  - id: claude_code
    role: main
    transport: acp
    command: "claude"  # 或实际的 CLI 命令
    args: ["--acp"]    # 或实际的 ACP 启动参数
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
```

---

## 运行方式

```bash
# 不在 CI 中自动运行，手动或 nightly
pytest -m "real_cli" -k "fix_bug" -v
```

---

## 验收条件

- [ ] 真实 CLI session 能启动
- [ ] 真实 CLI 能读取 fixture repo
- [ ] 真实 CLI 能返回 plan
- [ ] 真实 CLI 能实施修改
- [ ] bug 被实际修复（`test_greet` 通过）
- [ ] 所有 artifact 完整生成
- [ ] 协议日志完整
- [ ] `00_status.json` 最终 status = "done"
- [ ] 连续 3 次通过
- [ ] 失败时日志足以独立排错
