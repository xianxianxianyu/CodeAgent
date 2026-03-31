# Phase 2：编排层集成测试（Stub 驱动）+ 故障注入

## 目标

用 fake ACP server 驱动真实 orchestrator，验证 `fix bug` 和 `SDD` 两条最短闭环能端到端跑通。同时验证系统在各种故障场景下的行为。

这一阶段不接真实 CLI，只接 Phase 1 产出的 fake ACP server。

---

## 前置条件

- Phase 1 完成：ACP adapter 可用、fake ACP server 就绪、契约测试通过
- 协议日志和 run status 文件已实现

---

## 成功标准

- fix bug 在 stub 下端到端跑通，所有 artifact 正确落盘
- 单 phase SDD 在 stub 下端到端跑通，所有 artifact 正确落盘
- 多 phase SDD 在 stub 下状态机顺序正确
- 至少 5 个故障场景能稳定复现并定位
- run 状态不会混乱，artifact 不会丢，日志能定位失败点

---

## 测试 Fixture 仓库

需要建立固定测试仓库：

```text
tests/fixtures/
  bug_small_python/        # fix bug 用：一个故意 failing 的测试
  sdd_single_phase_python/ # SDD 用：1~2 个文件的小 repo
  sdd_frontend_small/      # 可选：前端小 repo
```

每个 fixture 足够小，且可重复运行。

---

## 模块清单

### 1. fix bug 集成测试

文件：`tests/integration/test_fix_bug_stubbed.py`

涉及模块：`orchestrator.py` → `runner.py` → `acp_adapter.py`（fake）→ `artifact.py`

#### 用例 1：fix bug 正常闭环

输入：
- request：修一个简单 bug
- fake server 返回：plan、执行总结、改动文件列表、verify pass

验证：
- `fixes/<run_id>/00_meta.json` 生成
- `10_bug.md` 生成
- `20_plan.md` 生成
- `30_do.md` 生成
- run 最终状态 = done
- changed_files 被记录
- verify 结果被记录
- `00_status.json` 最终 status = "done"

#### 用例 2：fix bug verify 失败

fake server 返回执行成功，但 runner 的 verify command 失败。

验证：
- `30_do.md` 里明确记录 verify fail
- run 状态 = failed 或 needs_attention
- 不继续进入后续不存在的阶段
- `00_status.json` 有 `last_error`

#### 用例 3：fix bug 无实际改动

fake server 返回 summary，但 changed_files 为空。

验证：
- 系统不误判为成功提交
- `30_do.md` 写明"无文件变更"
- 状态可设为 completed_noop 或 warning

---

### 2. SDD 单 phase 集成测试

文件：`tests/integration/test_sdd_single_phase_stubbed.py`

涉及模块：`orchestrator.py` → `router.py` → `planner.py` → `runner.py` → `reviewer.py` → `synthesizer.py` → `artifact.py`

#### 用例 4：单 phase 正常闭环

fake main server：
- S1 产 what draft
- S2 产 implement draft
- S3 产 1 个 phase、2 个 task
- S4 执行 task

fake secondary server：
- S5 返回简单 review

验证：
- `10_what.md` 生成
- `20_implement.md` 生成
- `30_phase_plan.json` 生成
- `tasks/T01.json` 生成
- `phases/P01_exec.md` 生成
- `reviews/P01_secondary_review.md` 生成
- `90_closeout.md` 生成
- closeout 读取了 review 内容
- `must_fix / optional / ask_user` 被正确汇总
- `00_status.json` 最终 status = "done"

#### 用例 5：S1/S2 多方案但主 CLI summary

验证：
- 主副 CLI 都被调用
- 最终只有主 CLI 写正式 `what.md / implement.md`
- 副 CLI 的原始提案进入 `logs/` 或 `scratch/`，不是正式工件

#### 用例 6：S3 只允许主 CLI

验证：
- secondary 不参与 task planning
- 如果 router 配错，测试能拦住

---

### 3. SDD 多 phase 集成测试

文件：`tests/integration/test_sdd_multi_phase_stubbed.py`

#### 用例 7：两 phase 顺序推进

验证：
- P01 执行 → P01 review → P02 执行 → P02 review → closeout
- 状态机顺序正确
- 每个 phase 的 artifact 独立落盘
- `00_status.json` 中 `phase_id` 正确切换

#### 用例 8：phase 1 review 产生 must-fix，但先不返工

验证：
- review 内容进入 closeout
- 系统不自动返工
- closeout 能标出 must_fix_remaining

---

### 4. Phase Review 集成测试

文件：`tests/integration/test_phase_review_stubbed.py`

#### 用例 9：review 正常生成

验证：
- secondary CLI 被调用
- review 写入 `reviews/P01_secondary_review.json` 和 `.md`
- review 包含 must_fix / optional / confidence

#### 用例 10：review 后 closeout 汇总

验证：
- closeout 读取所有 review
- adopted_reviews / must_fix_remaining / can_defer 正确分类

---

### 5. Closeout 集成测试

文件：`tests/integration/test_closeout_stubbed.py`

#### 用例 11：正常 closeout

验证：
- `90_closeout.json` 和 `90_closeout.md` 生成
- completed_phases 正确
- total_tasks / completed_tasks 正确
- overall_confidence 是 review 平均值

#### 用例 12：部分 review 缺失的 closeout

验证：
- closeout 仍能生成
- 缺失的 review 被标记
- overall_confidence 降低

---

### 6. 故障注入测试

#### 6.1 ACP 故障

文件：`tests/fault_injection/test_acp_timeout.py`、`tests/fault_injection/test_acp_malformed_response.py`

| 用例 | 场景 | 验证 |
|------|------|------|
| session 启动失败 | fake server 不启动 | run 状态更新，有错误落盘，不卡死 |
| 启动后立即退出 | fake server 收到 init 后 exit | session 状态更新，错误可定位 |
| response 超时 | fake server 不返回 | 在限定时间内失败，协议日志有 timeout 记录 |
| 返回非法 JSON | fake server 返回乱码 | 不卡死，抛出可解释错误 |
| 返回 JSON-RPC error | fake server 返回 error object | run 状态正确，错误落盘 |

#### 6.2 Runner 故障

文件：`tests/fault_injection/test_runner_verify_fail.py`

| 用例 | 场景 | 验证 |
|------|------|------|
| verify command 失败 | 测试命令返回非零 | 不把 phase 标成 success，错误有明确来源 |
| git diff 命令失败 | 非 git 仓库 | 优雅降级，不崩溃 |
| changed_files 为空但 summary 非空 | CLI 声称改了但 diff 为空 | 记录 warning，不误判 |

#### 6.3 Secondary Review 故障

文件：`tests/fault_injection/test_secondary_review_fail.py`

| 用例 | 场景 | 验证 |
|------|------|------|
| reviewer CLI 超时 | fake server 不返回 review | phase 标为 reviewed_with_warning |
| review 返回空 | 空字符串 | closeout 能继续，记录 review 不完整 |
| review 缺字段 | 缺 confidence | 使用默认值，不崩溃 |
| review 置信度不是数字 | "high" 而非 0.8 | 降级为默认 0.5 |

#### 6.4 Closeout 故障

文件：`tests/fault_injection/test_closeout_with_partial_reviews.py`

| 用例 | 场景 | 验证 |
|------|------|------|
| phase review 文件不存在 | 某个 review json 缺失 | closeout 不 silently 成功，输出 partial closeout |
| exec 文件损坏 | 非法内容 | closeout 能标记异常 phase |
| ask_user 字段类型错误 | 非 list | 不崩溃，降级处理 |

---

## pytest 配置

### marker

```python
@pytest.mark.integration
@pytest.mark.fault
```

### 运行

```bash
pytest -m "integration"          # 集成测试
pytest -m "fault"                # 故障注入
pytest -m "integration or fault" # 全部
```

### assertion 风格

对 markdown 工件，不做全文快照死比对。断言关键字段存在：
- 标题存在
- task id 存在
- must_fix 段存在
- ask_user 段存在
- changed_files 段存在

因为真实 LLM 文本会波动，不能按整段固定字符串断言。

---

## 产物清单

完成后应新增：

| 文件 | 说明 |
|------|------|
| `tests/fixtures/bug_small_python/` | fix bug 测试 fixture |
| `tests/fixtures/sdd_single_phase_python/` | SDD 测试 fixture |
| `tests/integration/test_fix_bug_stubbed.py` | fix bug 集成测试 |
| `tests/integration/test_sdd_single_phase_stubbed.py` | SDD 单 phase 集成测试 |
| `tests/integration/test_sdd_multi_phase_stubbed.py` | SDD 多 phase 集成测试 |
| `tests/integration/test_phase_review_stubbed.py` | phase review 集成测试 |
| `tests/integration/test_closeout_stubbed.py` | closeout 集成测试 |
| `tests/fault_injection/test_acp_timeout.py` | ACP 超时故障 |
| `tests/fault_injection/test_acp_malformed_response.py` | ACP 非法响应故障 |
| `tests/fault_injection/test_runner_verify_fail.py` | runner 故障 |
| `tests/fault_injection/test_secondary_review_fail.py` | review 故障 |
| `tests/fault_injection/test_closeout_with_partial_reviews.py` | closeout 故障 |

---

## 不做的事情

- 不接真实 CLI（Phase 3 做）
- 不做 ask-user 真交互
- 不做 checkpoint / rollback
- 不做更强 review policy
- 不做多 CLI 并行调度
- 不做 tracing 平台
