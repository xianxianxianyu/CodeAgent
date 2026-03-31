# Task 2.4：Phase Review + Closeout 集成测试（Stub 驱动）

## 主体

专项验证 phase review 回流和 closeout 汇总逻辑在真实编排链路下的正确性。

## 依赖

- Task 2.1（Fixture Repo + conftest）
- Task 2.3（SDD 集成测试已验证基础 SDD 链路）

## 任务

### 测试文件

`tests/integration/test_phase_review_stubbed.py`
`tests/integration/test_closeout_stubbed.py`

所有测试使用 `@pytest.mark.integration` 标记。

---

### Phase Review 测试

文件：`tests/integration/test_phase_review_stubbed.py`

#### 用例 9：review 正常生成

```python
@pytest.mark.integration
def test_phase_review_normal(artifact_mgr, fake_secondary_config):
    """
    副 CLI 被调用，生成结构化 review。
    """
```

前置：手动写入 `phases/P01_exec.md` 和 `30_phase_plan.json`，模拟 S4 已完成。

验证：
- `reviews/P01_secondary_review.json` 存在
- `reviews/P01_secondary_review.md` 存在
- JSON 中包含 `phase_id`、`reviewer_cli`、`summary`、`confidence`
- `must_fix` 和 `optional` 是列表
- `confidence` 在 0~1 之间

#### 用例 10：review 包含完整字段

```python
@pytest.mark.integration
def test_phase_review_full_fields(artifact_mgr, fake_secondary_config):
    """
    fake server 返回包含 must_fix、optional、ask_user 的完整 review。
    """
```

fake secondary 返回：
```text
### summary
Found issues

### must_fix
- issue: Missing validation
  file: routes.py
  suggestion: Add input check

### optional
- issue: Could add logging
  file: app.py

### ask_user
- Should we add rate limiting?

### confidence
0.75
```

验证：
- `must_fix` 有 1 项，file = "routes.py"
- `optional` 有 1 项
- `ask_user` 有 1 项
- `confidence` = 0.75

---

### Closeout 测试

文件：`tests/integration/test_closeout_stubbed.py`

#### 用例 11：正常 closeout

```python
@pytest.mark.integration
def test_closeout_normal(artifact_mgr, fake_acp_agent_config):
    """
    所有 phase 完成，所有 review 存在，closeout 正常汇总。
    """
```

前置：手动写入：
- `00_meta.json`
- `phases/P01_exec.md`
- `reviews/P01_secondary_review.json`（confidence=0.8）
- `30_phase_plan.json`（1 phase, 2 tasks）

验证：
- `90_closeout.json` 存在
- `90_closeout.md` 存在
- `completed_phases` = ["P01"]
- `total_tasks` = 2
- `overall_confidence` = 0.8
- `summary` 非空

#### 用例 12：部分 review 缺失的 closeout

```python
@pytest.mark.integration
def test_closeout_partial_reviews(artifact_mgr, fake_acp_agent_config):
    """
    两个 phase 完成，但只有 P01 有 review，P02 review 缺失。
    """
```

前置：手动写入：
- `phases/P01_exec.md` + `reviews/P01_secondary_review.json`（confidence=0.8）
- `phases/P02_exec.md`（无对应 review）

验证：
- closeout 仍能生成
- `completed_phases` = ["P01", "P02"]
- `overall_confidence` 只基于有 review 的 phase（0.8）
- closeout 中能体现 P02 review 缺失

#### 用例 13：closeout 汇总 must_fix 和 ask_user

```python
@pytest.mark.integration
def test_closeout_aggregates_reviews(artifact_mgr, fake_acp_agent_config):
    """
    多个 phase review 的 must_fix 和 ask_user 被正确汇总到 closeout。
    """
```

前置：手动写入两个 review：
- P01 review：must_fix=["Bug A"], ask_user=["Deploy?"]
- P02 review：must_fix=["Bug B"], optional=["Refactor"]

验证：
- closeout 中 must_fix 相关内容包含 "Bug A" 和 "Bug B"
- closeout 中 ask_user 包含 "Deploy?"

---

## 验收条件

- [ ] 用例 9（review 正常生成）通过
- [ ] 用例 10（review 完整字段）通过
- [ ] 用例 11（正常 closeout）通过
- [ ] 用例 12（部分 review 缺失）通过
- [ ] 用例 13（closeout 汇总）通过
- [ ] 所有测试使用 `@pytest.mark.integration`
- [ ] `pytest -m "integration" -k "review or closeout"` 能独立运行
- [ ] 不破坏现有测试
