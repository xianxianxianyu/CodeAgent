# Task 2.3：SDD 单 phase 集成测试（Stub 驱动）

## 主体

用 fake ACP server 驱动真实 orchestrator，验证 SDD 单 phase 流程端到端跑通，包括正常闭环、多方案汇总、S3 权限控制。

## 依赖

- Task 2.1（Fixture Repo + conftest）
- Task 2.2（fix bug 集成测试已验证基础链路）

## 任务

### 测试文件

`tests/integration/test_sdd_single_phase_stubbed.py`

所有测试使用 `@pytest.mark.integration` 标记。

### 用例 4：单 phase 正常闭环

```python
@pytest.mark.integration
def test_sdd_single_phase_normal(artifact_mgr, status_mgr, fixture_repo_sdd,
                                  fake_acp_agent_config, fake_secondary_config):
    """
    完整 SDD 单 phase 流程：
    INIT → S0 → S1 → S2 → S3 → S4 → S5(review) → S6 → DONE
    """
```

fake main server 行为：
- S0：返回 base context 确认
- S1：返回 what draft
- S2：返回 implement draft
- S3：返回 1 个 phase、2 个 task 的 JSON
- S4：执行 task，返回执行总结
- S6：返回 closeout 总结

fake secondary server 行为：
- S1：返回副 CLI 的 what 草案
- S2：返回副 CLI 的 how 草案
- S5：返回 review（含 must_fix、optional、confidence）

验证：
- `runs/<run_id>/00_meta.json` 存在，mode = "sdd"
- `00_status.json` 最终 status = "done"，stage = "DONE"
- `10_what.md` 存在且非空
- `20_implement.md` 存在且非空
- `30_phase_plan.json` 存在，包含至少 1 个 phase
- `tasks/` 下至少有 1 个 task 文件
- `phases/P01_exec.md` 存在且非空
- `reviews/P01_secondary_review.json` 存在
- `reviews/P01_secondary_review.md` 存在
- `90_closeout.json` 存在
- `90_closeout.md` 存在
- closeout 中 `completed_phases` 包含 "P01"
- closeout 中 `must_fix` / `optional` / `ask_user` 被正确汇总
- `logs/acp-fake_main.ndjson` 有内容
- `logs/acp-fake_secondary.ndjson` 有内容

### 用例 5：S1/S2 多方案但主 CLI summary

```python
@pytest.mark.integration
def test_sdd_multi_proposal_summary(artifact_mgr, status_mgr, fixture_repo_sdd,
                                     fake_acp_agent_config, fake_secondary_config):
    """
    S1/S2 阶段主副 CLI 都被调用，但最终只有主 CLI 写正式工件。
    """
```

验证：
- S1 阶段：主 CLI 和副 CLI 都被调用（通过协议日志验证）
- S2 阶段：主 CLI 和副 CLI 都被调用
- 最终 `10_what.md` 只由主 CLI 写入
- 最终 `20_implement.md` 只由主 CLI 写入
- 副 CLI 的原始提案不出现在正式工件路径中

### 用例 6：S3 只允许主 CLI

```python
@pytest.mark.integration
def test_sdd_s3_main_only(artifact_mgr, status_mgr, fixture_repo_sdd,
                           fake_acp_agent_config, fake_secondary_config):
    """
    S3 阶段只有主 CLI 参与 task planning，副 CLI 不被调用。
    """
```

验证：
- S3 阶段副 CLI 的协议日志中无 S3 相关请求
- `30_phase_plan.json` 由主 CLI 产出
- router 正确限制了 S3 只给主 CLI

---

### 测试文件（多 phase）

`tests/integration/test_sdd_multi_phase_stubbed.py`

### 用例 7：两 phase 顺序推进

```python
@pytest.mark.integration
def test_sdd_two_phases(artifact_mgr, status_mgr, fixture_repo_sdd,
                         fake_acp_agent_config, fake_secondary_config):
    """
    两个 phase 顺序执行：
    P01 执行 → P01 review → P02 执行 → P02 review → closeout
    """
```

fake main server 行为：
- S3 返回 2 个 phase（P01 各 1 个 task，P02 各 1 个 task）

验证：
- `phases/P01_exec.md` 和 `phases/P02_exec.md` 都存在
- `reviews/P01_secondary_review.json` 和 `reviews/P02_secondary_review.json` 都存在
- 状态机顺序正确（通过 `00_status.json` 的变化历史或协议日志验证）
- 每个 phase 的 artifact 独立落盘
- closeout 汇总了两个 phase 的 review

### 用例 8：phase 1 review 产生 must-fix 但不返工

```python
@pytest.mark.integration
def test_sdd_review_must_fix_no_rework(artifact_mgr, status_mgr, fixture_repo_sdd,
                                        fake_acp_agent_config, fake_secondary_config):
    """
    P01 review 包含 must_fix，但系统继续推进到 P02 和 closeout，
    must_fix 被记录在 closeout 的 must_fix_remaining 中。
    """
```

fake secondary server 行为：
- P01 review 返回 must_fix: ["Missing error handling in routes.py"]

验证：
- 系统不自动返工，继续推进 P02
- `90_closeout.json` 中 `must_fix_remaining` 非空
- closeout 能标出 must_fix remaining

---

## 集成方式

```python
def _build_sdd_orchestrator(artifact_mgr, status_mgr, main_config, secondary_config, project_root):
    """组装 SDD 的完整 orchestrator。"""
    from orchestrator.core.orchestrator import SDDOrchestrator
    from orchestrator.core.router import StageRouter
    from orchestrator.core.planner import TaskPlanner
    from orchestrator.core.reviewer import PhaseReviewer
    from orchestrator.core.synthesizer import CloseoutSynthesizer
    from orchestrator.adapters.acp_adapter import ACPAdapter

    # 构建两个 adapter（主 + 副）
    # 构建 registry、router、planner、runner、reviewer、synthesizer
    # 组装 SDDOrchestrator
    ...
```

## 验收条件

- [ ] 用例 4（单 phase 正常闭环）通过：所有 SDD artifact 正确生成
- [ ] 用例 5（多方案汇总）通过：主副 CLI 都被调用，正式工件只由主 CLI 写
- [ ] 用例 6（S3 权限）通过：副 CLI 不参与 S3
- [ ] 用例 7（两 phase）通过：状态机顺序正确，artifact 独立落盘
- [ ] 用例 8（must-fix 不返工）通过：closeout 记录 must_fix_remaining
- [ ] 所有测试使用 `@pytest.mark.integration`
- [ ] `pytest -m "integration" -k "sdd"` 能独立运行
- [ ] 不破坏现有测试
