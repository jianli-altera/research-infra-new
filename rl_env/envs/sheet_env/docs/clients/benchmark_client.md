# BenchmarkClient

## Table of Contents
- [Overview](#overview)
- [Quick Start](#quick-start)
- [Core Methods](#core-methods)
- [Common Patterns](#common-patterns)
- [Error Handling](#error-handling)

## Overview

[`BenchmarkClient`](../../sheet_env_sdk/clients/benchmark.py) handles benchmark service operations for fetching task definitions and accessing task-related files.

**Key capabilities:**
- Fetch task definitions (query, initial file, uploads)
- Get full URLs for task files
- Access benchmark service files

## Quick Start

```python
from sheet_env_sdk.clients.benchmark import BenchmarkClient

benchmark = BenchmarkClient(
    base_url="https://shortcut-longdev--benchmark-service-benchmark-api.modal.run",
    bearer_token="iloveshortcutai"
)

# Get task definition
task = await benchmark.get_task_definition("task-001")

print(f"User Query: {task.user_query}")
print(f"Initial File: {task.initial_file}")
print(f"File Uploads: {task.file_uploads}")

# Get file URL
file_url = benchmark.get_file_url(task.initial_file)
print(f"File URL: {file_url}")

await benchmark.close()
```

## Core Methods

### get_task_definition()

Get task definition from benchmark service. See [implementation](../../sheet_env_sdk/clients/benchmark.py:29).

```python
task = await benchmark.get_task_definition(task_id: str) -> TaskDefinition
```

Returns [`TaskDefinition`](../../sheet_env_sdk/models.py) with `user_query`, `file_uploads`, `initial_file`.

**Example:**
```python
task = await benchmark.get_task_definition("task-001")

print(f"Task: {task.user_query}")
# Output: "Calculate the total revenue for Q1 and add it to cell B5"

print(f"Starting file: {task.initial_file}")
# Output: "tasks/task-001/initial.xlsx"

print(f"Additional files: {task.file_uploads}")
# Output: ["tasks/task-001/data.csv", "tasks/task-001/config.json"]
```

### get_file_url()

Get full URL for a file path (synchronous). See [implementation](../../sheet_env_sdk/clients/benchmark.py:16).

```python
url = benchmark.get_file_url(file_path: str) -> str
```

**Example:**
```python
task = await benchmark.get_task_definition("task-001")

# Get URL for initial file
initial_url = benchmark.get_file_url(task.initial_file)
# Output: "https://.../files/tasks/task-001/initial.xlsx"

# Get URLs for all uploaded files
for file_path in task.file_uploads:
    url = benchmark.get_file_url(file_path)
    print(f"{file_path} -> {url}")

# Leading slashes are automatically stripped
url1 = benchmark.get_file_url("/tasks/task-001/data.xlsx")
url2 = benchmark.get_file_url("tasks/task-001/data.xlsx")
# Both produce the same URL
```

## Common Patterns

### 1. Load Task and Initialize Session

```python
from sheet_env_sdk.clients.benchmark import BenchmarkClient
from sheet_env_sdk.clients.session import SheetSessionClient

# Fetch task
benchmark = BenchmarkClient(base_url="...", bearer_token="...")
task = await benchmark.get_task_definition("task-001")

# Get initial file URL
init_file_url = benchmark.get_file_url(task.initial_file)

# Create session with task file
session_client = SheetSessionClient(base_url="...", bearer_token="...")
session = await session_client.create_session(
    session_id="task-001-session",
    spreadsheet_type="spreadjs",
    init_file_url=init_file_url
)

await session_client.wait_for_ready("task-001-session")
print(f"Ready to work on: {task.user_query}")

await benchmark.close()
await session_client.close()
```

### 2. Download Task Files

```python
import httpx

task = await benchmark.get_task_definition("task-001")

# Download initial file
init_url = benchmark.get_file_url(task.initial_file)
async with httpx.AsyncClient() as client:
    response = await client.get(init_url)
    response.raise_for_status()

    with open("initial.xlsx", "wb") as f:
        f.write(response.content)
    print(f"Downloaded {len(response.content)} bytes")

# Download additional files
for file_path in task.file_uploads:
    file_url = benchmark.get_file_url(file_path)
    response = await client.get(file_url)
    response.raise_for_status()

    filename = file_path.split("/")[-1]
    with open(filename, "wb") as f:
        f.write(response.content)
    print(f"Downloaded {filename}")
```

### 3. Fetch Multiple Tasks Concurrently

```python
import asyncio

async def fetch_task(benchmark: BenchmarkClient, task_id: str):
    try:
        task = await benchmark.get_task_definition(task_id)
        return (task_id, task, None)
    except Exception as e:
        return (task_id, None, str(e))

# Fetch multiple tasks in parallel
task_ids = [f"task-{i:03d}" for i in range(1, 11)]

results = await asyncio.gather(*[
    fetch_task(benchmark, task_id)
    for task_id in task_ids
])

# Separate successful and failed
successful = [(tid, task) for tid, task, err in results if task]
failed = [(tid, err) for tid, _, err in results if err]

print(f"Success: {len(successful)}, Failed: {len(failed)}")
```

### 4. Validate Task Structure

```python
def validate_task(task: TaskDefinition) -> list[str]:
    """Validate task definition and return issues."""
    issues = []

    if not task.user_query or not task.user_query.strip():
        issues.append("Empty user query")

    if not task.initial_file:
        issues.append("No initial file specified")

    if task.initial_file and not task.initial_file.endswith(('.xlsx', '.xls')):
        issues.append(f"Unexpected extension: {task.initial_file}")

    return issues

# Use it
task = await benchmark.get_task_definition("task-001")
issues = validate_task(task)

if issues:
    print("Validation issues:")
    for issue in issues:
        print(f"  - {issue}")
else:
    print("Task is valid")
```

## Error Handling

```python
from sheet_env_sdk.exceptions import NetworkError

try:
    task = await benchmark.get_task_definition("task-001")
    print(f"Task: {task.user_query}")

except NetworkError as e:
    print(f"Task not found or service unavailable: {e}")
except Exception as e:
    print(f"Unexpected error: {e}")
```

## Best Practices

1. **Cache task definitions** - Fetch once and reuse if needed multiple times
2. **Handle missing tasks** - Wrap `get_task_definition()` in try-except for NetworkError
3. **Use get_file_url()** - Don't hardcode base URLs
4. **Validate task data** - Check user_query and initial_file are present
5. **Close the client** - Call `await benchmark.close()` when done
6. **Batch operations** - Fetch multiple tasks concurrently using `asyncio.gather()`

## Integration with Other Clients

### With SessionClient

```python
task = await benchmark.get_task_definition("task-001")
init_url = benchmark.get_file_url(task.initial_file)

session = await session_client.create_session(
    session_id="task-001-work",
    spreadsheet_type="spreadjs",
    init_file_url=init_url
)
```

### With VerificationClient

```python
# After completing task, verify output
from sheet_env_sdk.clients.verification import VerificationClient

verification = VerificationClient(base_url="...", bearer_token="...")

result = await verification.verify_with_file(
    task_id="task-001",  # Same task_id
    file_path="output.xlsx"
)

print(f"Score: {result.score}")
print(f"Success: {result.success}")
```

## Related Documentation

- [SheetSessionClient](./session_client.md) - Create sessions with task files
- [AgentClient](./agent_client.md) - Execute task solutions
- [VerificationClient](./verification_client.md) - Verify task completion
- [Back to Client Docs](./README.md)
