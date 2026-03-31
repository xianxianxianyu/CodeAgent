# Task 2.5：故障注入测试

## 主体

验证系统在各种故障场景下的行为：ACP 故障、Runner 故障、Review 故障、Closeout 故障。确保系统不会卡死、状态不会混乱、日志能定位失败点。

## 依赖

- Task 1.3（Fake ACP Server 的 timeout/error/malformed/crash 模式）
- Task 2.1（故障注入 conftest）
- Task 2.2 / 2.3（集成测试已验证正常路径）

## 任务

### 所有测试使用 `@pytest.mark.fault` 标记。

---

### 1. ACP 故障

文件：`tests/fault_injection/test_acp_timeout.py`、`tests/fault_injection/test_acp_malformed_response.py`

#### 用例 F1：session 启动失败

```python
@pytest.mark.fault
def test_acp_session_start_fail():
    """fake server 不存在（命令错误），session 启动失败。"""
```

设置：AgentConfig 的 command 指向不存在的程序

验证：
- 抛出 `ACPSessionError`
- `00_status.json` 的 status = "failed"
- `last_error` 包含可读错误信息
- 不卡死

#### 用例 F2：session 启动后立即退出

```python
@pytest.mark.fault
def test_acp_session_immediate_exit():
    """fake server 收到 initialize 后立即退出。"""
```

设置：fake server crash 模式，在 initialize 阶段退出

验证：
- 抛出 `ACPSessionError`
- 不无限等待

#### 用例 F3：prompt 响应超时

```python
@pytest.mark.fault
def test_acp_prompt_timeout(fake_acp_timeout_config):
    """fake server 收到 prompt 后不返回。"""
```

设置：fake server timeout 模式

验证：
- 在限定时间内抛出 `ACPTimeoutError`
- `00_status.json` 的 status = "failed" 或 "timeout"
- 协议日志中有 out 记录但无对应 in 记录

#### 用例 F4：返回非法 JSON

```python
@pytest.mark.fault
def test_acp_malformed_json(fake_acp_malformed_config):
    """fake server 返回非法 JSON。"""
```

设置：fake server malformed 模式

验证：
- 抛出 `ACPProtocolError`
- 不卡死
- 协议日志中记录了原始行

#### 用例 F5：返回 JSON-RPC error

```python
@pytest.mark.fault
def test_acp_error_response(fake_acp_error_config):
    """fake server 返回 error object。"""
```

设置：fake server error 模式

验证：
- 抛出 `ACPRequestError`
- error.code 和 error.message 可读
- `00_status.json` 有 last_error

---

### 2. Runner 故障

文件：`tests/fault_injection/test_runner_verify_fail.py`

#### 用例 F6：verify command 失败

```python
@pytest.mark.fault
def test_runner_verify_command_fail(artifact_mgr):
    """verify 命令返回非零退出码。"""
```

设置：verify command = "exit 1"

验证：
- `VerifyResult.status` = "failed"
- 不把 phase 标成 success
- 错误有明确来源

#### 用例 F7：verify command 超时

```python
@pytest.mark.fault
def test_runner_verify_timeout(artifact_mgr):
    """verify 命令超时。"""
```

设置：verify command = "sleep 100"，timeout = 2

验证：
- `VerifyResult.status` = "failed"
- output 包含 "Timeout"
- 不卡死

#### 用例 F8：git diff 在非 git 仓库

```python
@pytest.mark.fault
def test_runner_git_diff_no_repo(artifact_mgr, tmp_path):
    """在非 git 仓库中执行 capture_git_diff。"""
```

设置：project_root 指向非 git 目录

验证：
- 返回空字符串
- 不崩溃
- 不抛异常

---

### 3. Secondary Review 故障

文件：`tests/fault_injection/test_secondary_review_fail.py`

#### 用例 F9：reviewer CLI 超时

```python
@pytest.mark.fault
def test_reviewer_timeout(artifact_mgr, fake_acp_timeout_config):
    """副 CLI review 超时。"""
```

设置：fake server timeout 模式

验证：
- 主流程能感知 review 失败
- phase 可标为 reviewed_with_warning 或等价状态
- closeout 能继续

#### 用例 F10：review 返回空内容

```python
@pytest.mark.fault
def test_reviewer_empty_response(artifact_mgr):
    """副 CLI 返回空字符串。"""
```

设置：MockRunner 返回空字符串

验证：
- `parse_review` 返回默认值（summary="Review completed", confidence=0.5）
- 不崩溃
- closeout 能继续，记录 review 不完整

#### 用例 F11：review 缺字段

```python
@pytest.mark.fault
def test_reviewer_missing_fields(artifact_mgr):
    """副 CLI 返回只有 summary，缺少其他字段。"""
```

设置：MockRunner 返回 "### summary\nLooks OK"

验证：
- must_fix = []
- optional = []
- confidence = 0.5（默认）
- 不崩溃

#### 用例 F12：review confidence 不是数字

```python
@pytest.mark.fault
def test_reviewer_invalid_confidence(artifact_mgr):
    """副 CLI 返回 confidence 为非数字。"""
```

设置：MockRunner 返回 "### confidence\nhigh"

验证：
- confidence 降级为 0.5
- 不崩溃

---

### 4. Closeout 故障

文件：`tests/fault_injection/test_closeout_with_partial_reviews.py`

#### 用例 F13：phase review 文件不存在

```python
@pytest.mark.fault
def test_closeout_missing_review(artifact_mgr):
    """某个 phase 的 review json 不存在。"""
```

设置：写入 `phases/P01_exec.md` 但不写 review

验证：
- closeout 仍能生成
- `overall_confidence` = 0.5（默认，无 review）
- 不崩溃

#### 用例 F14：exec 文件内容为空

```python
@pytest.mark.fault
def test_closeout_empty_exec(artifact_mgr):
    """某个 phase 的 exec 文件为空。"""
```

设置：写入空的 `phases/P01_exec.md`

验证：
- closeout 能标记该 phase
- 不崩溃

#### 用例 F15：meta 文件不存在

```python
@pytest.mark.fault
def test_closeout_missing_meta(artifact_mgr):
    """00_meta.json 不存在时 closeout 的行为。"""
```

验证：
- 抛出明确异常或降级处理
- 不 silently 成功

---

## 验收条件

- [ ] F1~F5（ACP 故障）全部通过：不卡死、状态正确、日志可定位
- [ ] F6~F8（Runner 故障）全部通过：优雅降级、不崩溃
- [ ] F9~F12（Review 故障）全部通过：默认值降级、closeout 能继续
- [ ] F13~F15（Closeout 故障）全部通过：不 silently 成功
- [ ] 所有测试使用 `@pytest.mark.fault`
- [ ] `pytest -m "fault"` 能独立运行
- [ ] 至少 5 个故障场景能稳定复现并定位
- [ ] 不破坏现有测试
