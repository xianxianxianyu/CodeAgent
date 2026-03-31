# Task 3：Execution Runner 增强

## 主体

扩展 `src/orchestrator/core/runner.py` — 支持 verify 命令执行、重试逻辑、精确 git diff 跟踪。

## 依赖

- M2 Task 5（ExecutionRunner 基础版）
- M3 Task 0（VerifyResult schema）

## 任务

### 3.1 新增 `run_verify` 方法

```python
from orchestrator.schemas.execution import VerifyResult

class ExecutionRunner:
    def run_verify(self, run_id: str, command: str, timeout: int = 30) -> VerifyResult:
        """执行验证命令（测试、lint 等）。"""
        import subprocess
        import time

        start = time.time()
        try:
            result = subprocess.run(
                command,
                shell=True,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=self._project_root
            )
            duration = time.time() - start

            status = "passed" if result.returncode == 0 else "failed"
            output = result.stdout + result.stderr

            verify_result = VerifyResult(
                command=command,
                status=status,
                output=output[:2000],  # 限制输出长度
                duration_seconds=round(duration, 2)
            )

            self._artifact.write_json(
                run_id,
                f"verify/{command.replace(' ', '_')[:50]}.json",
                verify_result.model_dump()
            )

            return verify_result

        except subprocess.TimeoutExpired:
            duration = time.time() - start
            return VerifyResult(
                command=command,
                status="failed",
                output=f"Timeout after {timeout}s",
                duration_seconds=round(duration, 2)
            )
```

### 3.2 重试逻辑

```python
def run_task_with_retry(
    self,
    run_id: str,
    task_id: str,
    agent_id: str,
    prompt: str,
    max_retries: int = 2
) -> ExecutionResult:
    """带重试的 task 执行。"""
    last_error = None

    for attempt in range(max_retries + 1):
        try:
            result = self.run_task(run_id, task_id, agent_id, prompt)

            if result.status == "completed":
                return result

            if attempt < max_retries:
                prompt = self._build_retry_prompt(prompt, result.summary)

        except Exception as e:
            last_error = e
            if attempt < max_retries:
                prompt = self._build_error_retry_prompt(prompt, str(e))
            else:
                raise

    if last_error:
        raise last_error

    return result

def _build_retry_prompt(self, original: str, previous_output: str) -> str:
    return f"""{original}

## 上次执行输出
{previous_output}

请基于上次输出继续完成任务。"""

def _build_error_retry_prompt(self, original: str, error: str) -> str:
    return f"""{original}

## 上次执行失败
错误：{error}

请重新尝试。"""
```

### 3.3 精确 git diff 跟踪

```python
def capture_git_diff(self, run_id: str, label: str = "before") -> str:
    """捕获当前 git diff。"""
    import subprocess

    try:
        result = subprocess.run(
            ["git", "diff", "HEAD"],
            capture_output=True,
            text=True,
            cwd=self._project_root
        )

        diff_content = result.stdout
        self._artifact.write(run_id, f"diffs/{label}.diff", diff_content)
        return diff_content

    except Exception:
        return ""

def get_phase_changes(self, run_id: str, phase_id: str) -> dict:
    """获取 phase 执行前后的代码变更。"""
    before_diff = self._artifact.read(run_id, f"diffs/phase_{phase_id}_before.diff")
    after_diff = self._artifact.read(run_id, f"diffs/phase_{phase_id}_after.diff")

    return {
        "before": before_diff,
        "after": after_diff,
        "changed_files": self._extract_changed_files(after_diff)
    }

def _extract_changed_files(self, diff: str) -> list[str]:
    """从 diff 中提取变更文件列表。"""
    import re
    files = set()
    for line in diff.split("\n"):
        if line.startswith("diff --git"):
            match = re.search(r"b/(.+)$", line)
            if match:
                files.add(match.group(1))
    return sorted(files)
```

### 3.4 扩展 `run_task` 支持 diff 捕获

```python
def run_task(
    self,
    run_id: str,
    task_id: str,
    agent_id: str,
    prompt: str,
    capture_diff: bool = False
) -> ExecutionResult:
    """执行单个 task。"""
    if capture_diff:
        self.capture_git_diff(run_id, f"task_{task_id}_before")

    # 原有执行逻辑
    result = self._execute_with_adapter(run_id, task_id, agent_id, prompt)

    if capture_diff:
        self.capture_git_diff(run_id, f"task_{task_id}_after")

    return result
```

## 方向

- verify 命令在独立子进程中执行，不影响主流程
- 重试逻辑可选，默认不启用（避免浪费 token）
- git diff 捕获轻量级，仅在需要时启用
- 所有增强功能向后兼容，不破坏现有 M1/M2 流程

## 参考开源项目

| 项目 | 参考点 | 文件 |
|------|--------|------|
| OpenHands | 命令执行和重试 | `openhands/runtime/client/runtime.py:234-289` |
| Aider | Git diff 跟踪 | `aider/coders/base_coder.py:get_diffs` |

## 验收条件

- [ ] `run_verify` 能执行测试命令并返回 VerifyResult
- [ ] verify 超时时返回 failed 状态，不抛异常
- [ ] `run_task_with_retry` 最多重试 2 次
- [ ] `capture_git_diff` 能捕获当前 diff 并写入 diffs/ 目录
- [ ] `get_phase_changes` 能提取 phase 前后的变更文件列表
- [ ] 所有增强功能不破坏现有 M1/M2 测试
- [ ] 单元测试覆盖率 > 90%，测试文件：`tests/unit/test_runner_enhanced.py`
