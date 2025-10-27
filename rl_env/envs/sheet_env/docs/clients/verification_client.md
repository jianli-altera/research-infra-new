# VerificationClient

## Table of Contents
- [Overview](#overview)
- [Quick Start](#quick-start)
- [Core Methods](#core-methods)
- [Understanding Scores](#understanding-scores)
- [Common Patterns](#common-patterns)
- [Error Handling](#error-handling)

## Overview

[`VerificationClient`](../../sheet_env_sdk/clients/verification.py) handles programmatic verification of spreadsheet outputs against golden files, providing detailed scoring and feedback.

**Key capabilities:**
- Verify output files against expected results
- Get similarity scores (0.0-1.0)
- Generate annotated files with differences highlighted
- Optional AI-powered summaries

## Quick Start

```python
from sheet_env_sdk.clients.verification import VerificationClient

verification = VerificationClient(
    base_url="https://shortcut-longdev--verification-service-verification-api.modal.run",
    bearer_token="iloveshortcutai"
)

# Verify a file
result = await verification.verify_with_file(
    task_id="task-001",
    file_path="output.xlsx"
)

print(f"Score: {result.score}")
print(f"Success: {result.success}")
print(f"Type: {result.verification_type}")

if result.error:
    print(f"Error: {result.error}")

await verification.close()
```

## Core Methods

### verify_with_file()

Verify output file against golden file. See [implementation](../../sheet_env_sdk/clients/verification.py:98).

```python
result = await verification.verify_with_file(
    task_id: str,                           # Task to verify against
    file_path: Union[str, Path],            # Output file path
    benchmark_id: Optional[str] = None,     # Optional tracking ID
    summarize: bool = False,                # AI summary (slow, expensive)
    annotate_file_path: Optional[Union[str, Path]] = None  # Save annotated file
) -> VerificationResponse
```

Returns [`VerificationResponse`](../../sheet_env_sdk/models.py) with `score`, `success`, `verification_type`, `error`.

**Example:**
```python
# Basic verification
result = await verification.verify_with_file(
    task_id="task-001",
    file_path="output.xlsx"
)
print(f"Score: {result.score}")  # 0.85

# With benchmark tracking
result = await verification.verify_with_file(
    task_id="task-001",
    file_path="output.xlsx",
    benchmark_id="experiment-123"
)

# With annotated output (highlights differences)
result = await verification.verify_with_file(
    task_id="task-001",
    file_path="output.xlsx",
    annotate_file_path="annotated_output.xlsx"
)
print("Check annotated_output.xlsx for differences")

# With AI summary (slow)
result = await verification.verify_with_file(
    task_id="task-001",
    file_path="output.xlsx",
    summarize=True
)
```

### verify_with_bytes()

Verify in-memory file bytes (no disk I/O). See [implementation](../../sheet_env_sdk/clients/verification.py:26).

```python
result = await verification.verify_with_bytes(
    task_id: str,
    file_bytes: bytes,
    benchmark_id: Optional[str] = None,
    summarize: bool = False,
    annotate_file_path: Optional[Union[str, Path]] = None
) -> VerificationResponse
```

**Example:**
```python
# Get checkpoint from agent
from sheet_env_sdk.clients.agent import AgentClient

agent = AgentClient(base_url="...", bearer_token="...")
checkpoint_bytes = await agent.get_checkpoint("tool-call-123")

# Verify without saving to disk
result = await verification.verify_with_bytes(
    task_id="task-001",
    file_bytes=checkpoint_bytes
)

print(f"Score: {result.score}")
```

## Understanding Scores

### Score Ranges

- **1.0**: Perfect match with golden file
- **0.8-0.99**: Very close, minor differences
- **0.5-0.79**: Partial match, significant differences
- **0.0-0.49**: Major differences or failure
- **0.0**: Complete failure or error

### Success Threshold

`success` field indicates whether score meets the threshold (typically `score >= 0.8` or similar, depends on service config).

### Verification Types

- `"cell_by_cell"`: Compares cell values across sheets
- `"formula_aware"`: Considers formulas and calculated values
- `"structure_only"`: Checks sheet structure and layout
- `"error"`: Verification encountered an error

## Common Patterns

### 1. Complete Task Workflow

```python
from sheet_env_sdk.clients.benchmark import BenchmarkClient
from sheet_env_sdk.clients.session import SheetSessionClient
from sheet_env_sdk.clients.agent import AgentClient
from sheet_env_sdk.clients.verification import VerificationClient

# 1. Get task
benchmark = BenchmarkClient(base_url="...", bearer_token="...")
task = await benchmark.get_task_definition("task-001")

# 2. Create session
session_client = SheetSessionClient(base_url="...", bearer_token="...")
init_url = benchmark.get_file_url(task.initial_file)
await session_client.create_session(
    session_id="task-001-solve",
    spreadsheet_type="spreadjs",
    init_file_url=init_url
)
await session_client.wait_for_ready("task-001-solve")

# 3. Execute solution
agent = AgentClient(base_url="...", bearer_token="...")
result = await agent.execute_code(
    code="...",  # Your solution
    tool_call_id="solution-1",
    session_id="task-001-solve"
)

# 4. Get output
output_bytes = await agent.get_checkpoint("solution-1")

# 5. Verify
verification = VerificationClient(base_url="...", bearer_token="...")
verify_result = await verification.verify_with_bytes(
    task_id="task-001",
    file_bytes=output_bytes,
    annotate_file_path="annotated.xlsx"
)

print(f"Score: {verify_result.score}")
print(f"Success: {verify_result.success}")

# 6. Clean up
await session_client.delete_session("task-001-solve")
await benchmark.close()
await session_client.close()
await agent.close()
await verification.close()
```

### 2. Batch Verification

```python
import asyncio

async def verify_task(verification, task_id, file_path):
    try:
        result = await verification.verify_with_file(task_id, file_path)
        return (task_id, result)
    except Exception as e:
        return (task_id, VerificationResponse(
            score=0.0,
            verification_type="error",
            success=False,
            error=str(e)
        ))

# Verify multiple tasks
tasks = [
    ("task-001", "outputs/task-001.xlsx"),
    ("task-002", "outputs/task-002.xlsx"),
    ("task-003", "outputs/task-003.xlsx"),
]

results = await asyncio.gather(*[
    verify_task(verification, tid, fpath)
    for tid, fpath in tasks
])

# Summarize
total_score = sum(r.score for _, r in results)
avg_score = total_score / len(results)
success_count = sum(1 for _, r in results if r.success)

print(f"Average Score: {avg_score:.2f}")
print(f"Success Rate: {success_count}/{len(results)}")

for task_id, result in results:
    print(f"{task_id}: {result.score:.2f} {'✓' if result.success else '✗'}")
```

### 3. Iterative Verification

```python
# Try multiple approaches, pick the best
approaches = [
    ("approach-1", "output_v1.xlsx"),
    ("approach-2", "output_v2.xlsx"),
    ("approach-3", "output_v3.xlsx"),
]

best_score = 0.0
best_approach = None

for name, file_path in approaches:
    result = await verification.verify_with_file(
        task_id="task-001",
        file_path=file_path
    )
    print(f"{name}: {result.score:.2f}")

    if result.score > best_score:
        best_score = result.score
        best_approach = name

print(f"Best: {best_approach} (score: {best_score:.2f})")
```

### 4. Verification with Retry

```python
async def verify_with_retry(verification, task_id, file_path, max_retries=3):
    for attempt in range(max_retries):
        try:
            return await verification.verify_with_file(task_id, file_path)
        except Exception as e:
            if attempt < max_retries - 1:
                wait_time = 2 ** attempt
                print(f"Retry in {wait_time}s...")
                await asyncio.sleep(wait_time)
            else:
                raise

result = await verify_with_retry(verification, "task-001", "output.xlsx")
```

### 5. Benchmark Tracking

```python
# Track multiple runs
benchmark_id = "gpt-4-turbo-run-001"

tasks = ["task-001", "task-002", "task-003"]
results = []

for task_id in tasks:
    result = await verification.verify_with_file(
        task_id=task_id,
        file_path=f"outputs/{task_id}.xlsx",
        benchmark_id=benchmark_id
    )
    results.append((task_id, result))

avg_score = sum(r.score for _, r in results) / len(results)
print(f"Benchmark {benchmark_id}: avg = {avg_score:.2f}")
```

## Error Handling

```python
from sheet_env_sdk.exceptions import VerificationError

try:
    result = await verification.verify_with_file(
        task_id="task-001",
        file_path="output.xlsx"
    )

    if result.error:
        print(f"Verification error: {result.error}")
    elif result.success:
        print(f"Success! Score: {result.score}")
    else:
        print(f"Failed. Score: {result.score}")

except FileNotFoundError:
    print("Output file not found")
except VerificationError as e:
    print(f"Service error: {e}")
except Exception as e:
    print(f"Unexpected error: {e}")
```

## Best Practices

1. **Check file existence** - Ensure files exist before calling `verify_with_file()`
2. **Handle errors** - Check `result.error` field for verification errors
3. **Use verify_with_bytes()** - When working with in-memory data
4. **Save annotated files** - Use `annotate_file_path` to see differences
5. **Use summarize sparingly** - AI summarization is slow and expensive
6. **Track benchmarks** - Use `benchmark_id` to organize runs
7. **Retry on errors** - Implement retry logic for transient failures
8. **Close the client** - Call `await verification.close()` when done

## Related Documentation

- [AgentClient](./agent_client.md) - Generate outputs to verify
- [BenchmarkClient](./benchmark_client.md) - Get task definitions
- [SheetSessionClient](./session_client.md) - Manage sessions
- [Back to Client Docs](./README.md)
