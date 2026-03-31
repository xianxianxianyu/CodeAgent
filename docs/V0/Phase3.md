# Phase 3：真实 CLI 烟测（单 CLI → 双 CLI）

## 目标

接入真实 CLI，先跑通最短闭环，再逐步加副 CLI。验证系统在真实世界中能否工作。

这一阶段是"系统成立"的关键里程碑。只要这条线跑通，系统就不是概念验证，而是有真实最小工作流的产品雏形。

---

## 前置条件

- Phase 1 完成：ACP adapter 可用、协议日志就绪
- Phase 2 完成：fix bug 和 SDD 在 stub 下端到端跑通，故障场景已覆盖
- 至少有 1 个可用的 ACP-compatible CLI（如 Claude Code）

---

## 成功标准

- `fix bug`：连续 3 次通过
- `SDD 单 phase`（主 CLI 单独）：连续 3 次通过
- `SDD 单 phase`（主 + 副 CLI）：连续 2 次通过
- artifact 和日志足以独立排错
- 至少有 5 个失败场景能稳定复现并定位

只有满足以上条件，才进入下一轮功能开发。

---

## 核心原则

1. **先接一个主 CLI，跑通。再接一个副 CLI，跑通。第三个 specialist CLI 最后再加。**
2. **真实烟测最该验证的是子进程生命周期、消息流、响应收集，而不是模型本身有多聪明。**
3. **因为真实模型会有波动，不要只跑一次。**
4. **这一层一定要克制。**

---

## 模块清单

### 1. 真实主 CLI：fix bug 烟测

文件：`tests/e2e/test_fix_bug_real_main_cli.py`

#### 1.1 目标

只验证这条链路：
- CLI entry → ACP adapter → orchestrator → runner → artifact manager

#### 1.2 测试任务

选一个非常小的 repo fixture，例如：
- 一个故意 failing 的单元测试
- 一个明显的字符串 bug
- 一个简单的 config key 拼写错误

使用 `tests/fixtures/bug_small_python/`：

```text
tests/fixtures/bug_small_python/
  app.py          # 包含一个明显 bug
  test_app.py     # 一个 failing 测试
  requirements.txt
```

#### 1.3 验证点

- 真实 session 能启动
- 主 CLI 能读 workspace
- 能返回 plan
- 能实施修改
- verify 能跑
- `fixes/<run_id>/` 完整生成：
  - `00_meta.json`
  - `00_status.json`
  - `10_bug.md`
  - `20_plan.md`
  - `30_do.md`
  - `logs/acp-main.ndjson`

#### 1.4 通过线

连续 3 次通过。

---

### 2. 真实主 CLI：单 phase SDD 烟测

文件：`tests/e2e/test_sdd_single_phase_real_main_cli.py`

#### 2.1 目标

验证 S1/S2/S3/S4/S6 最小闭环。不接 secondary，先让主 CLI 单独完成。

#### 2.2 Fixture Repo

使用 `tests/fixtures/sdd_single_phase_python/`：

```text
tests/fixtures/sdd_single_phase_python/
  backend/
    app.py        # 1~2 个文件
    routes.py
  tests/
    test_app.py   # 1~2 个测试
  requirements.txt
```

配合一个明确的新功能 request，例如："给 app.py 添加一个 /health 接口，返回 JSON `{"status": "ok"}`"。

#### 2.3 验证点

- `runs/<run_id>/` 完整生成：
  - `00_meta.json`
  - `00_status.json`
  - `10_what.md`
  - `20_implement.md`
  - `30_phase_plan.json`
  - `tasks/T01.json`（至少一个）
  - `phases/P01_exec.md`
  - `90_closeout.md`
  - `logs/acp-main.ndjson`
- 至少一个 task 真正改了文件
- verify 通过

#### 2.4 通过线

连续 3 次通过。

---

### 3. 真实主 + 副 CLI：单 phase SDD 烟测

文件：`tests/e2e/test_sdd_single_phase_main_plus_secondary.py`

#### 3.1 目标

只新增一个变量：secondary review。

#### 3.2 流程

- S1：主副 CLI 都出 what 草案，主 CLI summary
- S2：主副 CLI 都出 how 草案，主 CLI summary
- S3：主 CLI 产出 1 个 phase、1~2 个 task
- S4：主 CLI 执行
- S5：副 CLI review
- S6：主 CLI closeout

#### 3.3 验证点

- secondary session 能独立启动
- S1/S2 阶段副 CLI 被调用
- 能基于 phase 结果生成 review
- `reviews/P01_secondary_review.md` 和 `.json` 生成
- closeout 真读取 review
- review 失败时主流程能感知
- `logs/acp-secondary.ndjson` 有记录

#### 3.4 通过线

连续 2 次通过。

---

### 4. 真实环境下的故障观察

不是新写故障注入测试，而是在真实烟测中观察和记录：

#### 4.1 需要观察的场景

- CLI 返回非预期格式的响应
- CLI 执行时间过长
- CLI 修改了非预期文件
- verify 在真实环境下失败
- review 内容质量波动

#### 4.2 记录方式

每次真实烟测后，检查：
- `logs/acp-*.ndjson` 是否完整
- `00_status.json` 是否准确反映最终状态
- artifact 是否完整
- 如有异常，记录到 `docs/V0/smoke_test_log.md`

---

## pytest 配置

### marker

```python
@pytest.mark.e2e
@pytest.mark.real_cli
@pytest.mark.slow
```

### 运行

```bash
pytest -m "e2e and not real_cli"  # stub E2E（Phase 2 的）
pytest -m "real_cli"              # 真实 CLI 烟测
pytest -m "real_cli" --count=3    # 连续跑 3 次验证稳定性
```

### 注意事项

- 真实 CLI 测试不设为 CI required（在稳定前）
- 手动或 nightly 运行
- 每次运行保留完整 run 目录用于事后分析

---

## CI 运行顺序

### PR 默认跑（Phase 1 + 2 的测试）

```bash
pytest -m "unit"
pytest -m "contract"
pytest -m "integration"
```

### 手动或 nightly 跑（Phase 3 的测试）

```bash
pytest -m "real_cli"
pytest -m "fault"
```

### 门槛

在 ACP 没打通前，不要把真实 CLI 测试设成 required。等跑稳定后，再逐步收紧。

---

## 产物清单

完成后应新增：

| 文件 | 说明 |
|------|------|
| `tests/fixtures/bug_small_python/` | fix bug 测试 fixture repo |
| `tests/fixtures/sdd_single_phase_python/` | SDD 测试 fixture repo |
| `tests/e2e/test_fix_bug_real_main_cli.py` | fix bug 真实 CLI 烟测 |
| `tests/e2e/test_sdd_single_phase_real_main_cli.py` | SDD 单 phase 真实主 CLI 烟测 |
| `tests/e2e/test_sdd_single_phase_main_plus_secondary.py` | SDD 双 CLI 烟测 |
| `docs/V0/smoke_test_log.md` | 烟测观察记录（手动维护） |

---

## 进入下一轮功能开发的条件

必须同时满足：

1. 主 CLI 真实跑通 `fix bug`
2. 主 CLI + 副 CLI 真实跑通一次单 phase `SDD`
3. 至少有 5 个失败场景能稳定复现并定位
4. artifact 和日志足以独立排错

满足后可以开始考虑：
- ask-user 暂停点（最高优先）
- checkpoint / rollback
- 更强 review policy
- 更多 CLI 类型
- tracing 平台

---

## 不做的事情

- 不做多 phase 复杂并行真实 E2E
- 不做更强 review policy
- 不做 ask-user 真交互
- 不做 checkpoint / rollback
- 不接第三个 specialist CLI
- 不做 tracing 平台
- 不做 UI
