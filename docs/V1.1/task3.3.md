# Task 3.3：真实主 + 副 CLI 单 phase SDD 烟测

## 主体

在 Task 3.2 基础上接入副 CLI，验证双 CLI 协作的 SDD 单 phase 完整流程（S1→S2→S3→S4→S5→S6）在真实世界中能跑通。

这是"系统成立"的最终里程碑。

## 依赖

- Task 3.2（真实主 CLI 单 phase SDD 已跑通）
- 至少一个可用的副 CLI（如 Codex CLI、Gemini CLI 或第二个 Claude Code 实例）

## 前置检查

1. Task 3.2 连续 3 次通过
2. 副 CLI 命令可执行
3. 副 CLI 的 ACP 契约测试通过（用 fake server 验证 adapter 兼容性）

---

## 任务

### 测试文件

`tests/e2e/test_sdd_single_phase_main_plus_secondary.py`

所有测试使用 `@pytest.mark.e2e` 和 `@pytest.mark.real_cli` 和 `@pytest.mark.slow` 标记。

### 1. 测试用例

#### 用例 R3：真实双 CLI 单 phase SDD 端到端

```python
@pytest.mark.e2e
@pytest.mark.real_cli
@pytest.mark.slow
def test_sdd_main_plus_secondary(fixture_repo_sdd):
    """
    主 CLI + 副 CLI 完成一次单 phase SDD。
    副 CLI 参与 S1/S2 提案和 S5 review。
    """
```

测试任务：
- 使用 `tests/fixtures/sdd_single_phase_python/`
- request："给 app.py 添加一个 /health 接口，返回 JSON `{"status": "ok"}`"

流程：
- S0：base context
- S1：主 CLI + 副 CLI 都出 what 草案 → 主 CLI summary → `10_what.md`
- S2：主 CLI + 副 CLI 都出 how 草案 → 主 CLI summary → `20_implement.md`
- S3：主 CLI 产出 1 个 phase（副 CLI 不参与）
- S4：主 CLI 执行 task
- S5：副 CLI review → `reviews/P01_secondary_review.md`
- S6：主 CLI closeout（读取 review）→ `90_closeout.md`

验证：
- 所有 SDD artifact 完整生成（同 Task 3.2）
- 额外验证：
  - `reviews/P01_secondary_review.json` 存在
  - `reviews/P01_secondary_review.md` 存在
  - review 包含 `summary`、`confidence`
  - `90_closeout.json` 中的 review 相关字段非空
  - `logs/acp-main.ndjson` 有内容（主 CLI 日志）
  - `logs/acp-secondary.ndjson` 有内容（副 CLI 日志）
- S1/S2 阶段副 CLI 被调用（通过副 CLI 协议日志验证）
- S3 阶段副 CLI 未被调用
- S5 阶段副 CLI 被调用

### 2. 稳定性验证

通过线：连续 2 次通过。

```bash
pytest tests/e2e/test_sdd_single_phase_main_plus_secondary.py -v --count=2
```

双 CLI 比单 CLI 波动更大，所以通过线降为 2 次。

### 3. Review 失败时的行为

```python
@pytest.mark.e2e
@pytest.mark.real_cli
@pytest.mark.slow
def test_sdd_secondary_review_fail_graceful(fixture_repo_sdd):
    """
    如果副 CLI review 失败（超时或返回空），主流程应能感知并继续。
    """
```

设置：副 CLI 配置一个较短的超时（如 30s）

验证：
- 主流程不崩溃
- closeout 仍能生成
- `00_status.json` 最终 status = "done"（review 失败不阻塞 closeout）
- 日志中能看到 review 失败的原因

---

## agents.yaml 配置

需要确认有主 + 副两个 CLI 的配置：

```yaml
agents:
  - id: claude_code
    role: main
    transport: acp
    command: "claude"
    args: ["--acp"]
    strengths: [planning, architecture, refactor]
    preferred_stages: [S1, S2, S3, S6]
    writable: true

  - id: codex_cli
    role: secondary
    transport: acp
    command: "codex"
    args: ["--acp"]
    strengths: [detail_check, review, patching]
    preferred_stages: [S1, S2, S5]
    writable: false
```

如果没有第二个 CLI，可以用同一个 CLI 的两个实例（不同 session）模拟。

---

## 运行方式

```bash
pytest -m "real_cli" -k "main_plus_secondary" -v
```

---

## 验收条件

- [ ] 副 CLI session 能独立启动
- [ ] S1/S2 阶段副 CLI 被调用并返回提案
- [ ] S3 阶段副 CLI 未被调用
- [ ] S5 阶段副 CLI 生成 review
- [ ] review 写入 `reviews/P01_secondary_review.json` 和 `.md`
- [ ] closeout 读取了 review 内容
- [ ] 主 CLI 和副 CLI 的协议日志都有内容
- [ ] review 失败时主流程能继续
- [ ] 连续 2 次通过
- [ ] 失败时两份协议日志足以独立排错

---

## 进入下一轮功能开发的总门槛

Task 3.1 + 3.2 + 3.3 全部通过后，必须同时满足：

1. 主 CLI 真实跑通 `fix bug`（连续 3 次）
2. 主 CLI 真实跑通单 phase `SDD`（连续 3 次）
3. 主 + 副 CLI 真实跑通单 phase `SDD`（连续 2 次）
4. 至少有 5 个失败场景能稳定复现并定位
5. artifact 和日志足以独立排错

满足后可以开始：
- ask-user 暂停点（最高优先）
- checkpoint / rollback
- 更强 review policy
- 更多 CLI 类型
