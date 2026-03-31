# Task 3.2：真实主 CLI 单 phase SDD 烟测

## 主体

接入真实主 CLI，验证 SDD 单 phase 流程（S1→S2→S3→S4→S6）在真实世界中能端到端跑通。不接副 CLI，先让主 CLI 单独完成。

## 依赖

- Task 3.1（真实 fix bug 已跑通，证明 ACP 链路可用）

## 前置检查

1. Task 3.1 连续 3 次通过
2. SDD 的 stub 集成测试全部通过

---

## 任务

### 测试文件

`tests/e2e/test_sdd_single_phase_real_main_cli.py`

所有测试使用 `@pytest.mark.e2e` 和 `@pytest.mark.real_cli` 和 `@pytest.mark.slow` 标记。

### 1. 测试用例

#### 用例 R2：真实单 phase SDD 端到端

```python
@pytest.mark.e2e
@pytest.mark.real_cli
@pytest.mark.slow
def test_sdd_single_phase_real_cli(fixture_repo_sdd):
    """
    用真实主 CLI 完成一次单 phase SDD。
    不接副 CLI，S5 review 跳过或由主 CLI 自审。
    """
```

测试任务：
- 使用 `tests/fixtures/sdd_single_phase_python/`
- request："给 app.py 添加一个 /health 接口，返回 JSON `{"status": "ok"}`，并添加对应的测试"
- 这是一个非常小的功能，1 个 phase、1~2 个 task 足够

流程：
- S0：base context（读取项目信息）
- S1：what draft（主 CLI 单独完成）
- S2：how draft（主 CLI 单独完成）
- S3：task planning（主 CLI 产出 1 个 phase）
- S4：phase execution（主 CLI 执行 task）
- S6：closeout（主 CLI 总结）

验证：
- `runs/<run_id>/` 完整生成：
  - `00_meta.json`（mode = "sdd"）
  - `00_status.json`（status = "done"，stage = "DONE"）
  - `10_what.md`（非空，包含 /health 相关内容）
  - `20_implement.md`（非空，包含实现方案）
  - `30_phase_plan.json`（至少 1 个 phase）
  - `tasks/` 下至少 1 个 task 文件
  - `phases/P01_exec.md`（非空）
  - `90_closeout.md`（非空）
  - `logs/acp-*.ndjson`（有内容）
- 至少一个 task 真正改了文件
- `/health` 路由被添加到 `app.py`
- 对应测试被添加或已有测试通过

### 2. 稳定性验证

通过线：连续 3 次通过。

```bash
pytest tests/e2e/test_sdd_single_phase_real_main_cli.py -v --count=3
```

如果有失败：
- 检查哪个阶段失败（通过 `00_status.json` 的 `stage` 字段）
- 检查协议日志定位 ACP 问题
- 检查 artifact 完整性
- 记录到 `docs/V0/smoke_test_log.md`

### 3. 关注点

真实 CLI 烟测最该验证的是：
- 子进程生命周期是否稳定
- 消息流是否完整
- 响应收集是否正确
- 长时间执行是否超时

不需要验证：
- 模型生成的代码质量
- 方案是否最优

---

## 验收条件

- [ ] 真实 CLI 能完成 S1→S2→S3→S4→S6 完整流程
- [ ] 所有 SDD artifact 完整生成
- [ ] 至少一个 task 真正修改了文件
- [ ] 协议日志完整
- [ ] `00_status.json` 最终 status = "done"
- [ ] 连续 3 次通过
- [ ] 失败时日志足以独立排错
