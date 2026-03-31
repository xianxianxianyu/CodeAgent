# Task 2.2：fix bug 集成测试（Stub 驱动）

## 主体

用 fake ACP server 驱动真实 orchestrator，验证 `fix bug` 流程端到端跑通，包括正常闭环、verify 失败、无改动三种场景。

## 依赖

- Task 1.2（ACP Adapter 重写）
- Task 1.3（Fake ACP Server）
- Task 1.4（协议日志 + Run Status）
- Task 2.1（Fixture Repo + conftest）

## 任务

### 测试文件

`tests/integration/test_fix_bug_stubbed.py`

所有测试使用 `@pytest.mark.integration` 标记。

### 用例 1：fix bug 正常闭环

```python
@pytest.mark.integration
def test_fix_bug_normal_flow(artifact_mgr, status_mgr, fixture_repo_bug, fake_acp_agent_config):
    """
    完整 fix bug 流程：
    INIT → BUG_UNDERSTAND → QUICK_PLAN → DO → DONE
    """
```

输入：
- request："修复 app.py 中 greet 函数的拼写错误"
- fake server 返回：plan 文本、执行总结、改动文件列表

验证：
- `fixes/<run_id>/00_meta.json` 存在，mode = "fix_bug"
- `00_status.json` 存在，最终 status = "done"，stage = "DONE"
- `10_bug.md` 存在且非空
- `20_plan.md` 存在且非空
- `30_do.md` 存在且非空
- `logs/acp-fake_main.ndjson` 存在且有内容
- run 最终状态 = done

### 用例 2：fix bug verify 失败

```python
@pytest.mark.integration
def test_fix_bug_verify_fail(artifact_mgr, status_mgr, fixture_repo_bug):
    """
    fake server 返回执行成功，但 verify command 返回非零。
    """
```

设置：
- fake server 正常返回 plan 和执行结果
- verify command 设为一个必定失败的命令（如 `exit 1`）

验证：
- `30_do.md` 里包含 verify fail 相关记录
- `00_status.json` 的 status = "failed" 或包含 last_error
- 不继续进入后续不存在的阶段

### 用例 3：fix bug 无实际改动

```python
@pytest.mark.integration
def test_fix_bug_no_changes(artifact_mgr, status_mgr, fixture_repo_bug):
    """
    fake server 返回 summary，但 changed_files 为空。
    """
```

设置：
- fake server 返回 summary 文本但不实际修改文件

验证：
- `30_do.md` 写明"无文件变更"或 changed_files 为空
- 系统不误判为成功提交
- `00_status.json` 有明确状态

---

## 集成方式

测试需要组装真实的 orchestrator 链路：

```python
def _build_fix_bug_orchestrator(artifact_mgr, status_mgr, agent_config, project_root):
    """组装 fix bug 的完整 orchestrator。"""
    from orchestrator.core.registry import CLIRegistry
    from orchestrator.core.runner import ExecutionRunner
    from orchestrator.core.orchestrator import FixBugOrchestrator
    from orchestrator.adapters.acp_adapter import ACPAdapter
    from orchestrator.core.acp_logger import ACPLogger

    # 构建 registry（用 fake agent config）
    registry = CLIRegistry(agents=[agent_config])

    # 构建 adapter（带日志）
    run_id = artifact_mgr.create_run("fix_bug", "test-bug")
    logger = ACPLogger(artifact_mgr, run_id, agent_config.id)
    adapter = ACPAdapter(log_callback=logger.make_callback())

    def adapter_factory(transport):
        return adapter

    runner = ExecutionRunner(artifact_mgr, registry, adapter_factory, str(project_root))
    orchestrator = FixBugOrchestrator(artifact_mgr, registry, runner)

    return orchestrator, run_id, logger
```

---

## assertion 风格

- 不做全文快照死比对
- 断言关键字段/段落存在
- 断言文件存在且非空
- 断言 `00_status.json` 的关键字段值

## 验收条件

- [ ] 用例 1（正常闭环）通过：所有 artifact 正确生成，状态 = done
- [ ] 用例 2（verify 失败）通过：状态 = failed，有 last_error
- [ ] 用例 3（无改动）通过：记录无变更，不误判
- [ ] 所有测试使用 `@pytest.mark.integration`
- [ ] 协议日志 `logs/acp-*.ndjson` 在每个用例中都有内容
- [ ] `00_status.json` 在每个用例中都正确反映最终状态
- [ ] `pytest -m "integration" -k "fix_bug"` 能独立运行
- [ ] 不破坏现有测试
