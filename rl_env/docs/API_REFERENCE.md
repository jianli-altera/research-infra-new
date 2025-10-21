# RL_ENV API Reference

> **Last Updated**: 2025-10-20
> **Version**: 1.0

## Table of Contents

1. [Sheet Environment API](#sheet-environment-api)
2. [Client Components](#client-components)
3. [Orchestrator Environment API](#orchestrator-environment-api)
4. [Agent Tool Patch API](#agent-tool-patch-api)
5. [Data Models](#data-models)
6. [Error Handling](#error-handling)

---

## Sheet Environment API

### SpreadsheetEnv

**Location**: `rl_env/envs/sheet_env/sheet_env_client.py:463-979`

The main facade class providing a unified interface for spreadsheet agent interaction.

#### Constructor

```python
def __init__(
    self,
    initial_file_path: Optional[str] = None,
    session_id: Optional[str] = None,
    timeout_seconds: int = 30,
    session_base_url: str = DEFAULT_SESSION_URL,
    agent_base_url: str = DEFAULT_AGENT_URL,
    benchmark_base_url: str = DEFAULT_BENCHMARK_URL,
    verification_base_url: str = DEFAULT_VERIFICATION_URL,
    bearer_token: Optional[str] = ALLOWED_BEARER_TOKEN,
)
```

**Parameters**:
- `initial_file_path` (str, optional): Path to initial spreadsheet file
- `session_id` (str, optional): Custom session identifier (auto-generated if None)
- `timeout_seconds` (int): Default HTTP timeout (default: 30)
- `session_base_url` (str): Session management service URL
- `agent_base_url` (str): Agent proxy service URL
- `benchmark_base_url` (str): Benchmark service URL
- `verification_base_url` (str): Verification service URL
- `bearer_token` (str, optional): Authentication token

**Example**:
```python
from rl_env.envs.sheet_env import SpreadsheetEnv

# Basic initialization
env = SpreadsheetEnv(initial_file_path="input.xlsx")

# Custom configuration
env = SpreadsheetEnv(
    initial_file_path="input.xlsx",
    session_id="my-custom-session",
    timeout_seconds=60
)
```

---

#### Factory Method: from_task

```python
@classmethod
async def from_task(
    cls,
    task_id: str,
    **options
) -> tuple["SpreadsheetEnv", TaskDefinition]
```

**Purpose**: Load task definition from benchmark service and create configured environment.

**Parameters**:
- `task_id` (str): Task identifier (e.g., "Task_3")
- `**options`: Additional SpreadsheetEnv constructor arguments

**Returns**:
- `tuple[SpreadsheetEnv, TaskDefinition]`: Environment instance and task metadata

**Example**:
```python
# Load task and create environment
env, task_def = await SpreadsheetEnv.from_task("Task_3")

print(f"Task: {task_def['user_query']}")
print(f"Initial file: {task_def['initial_file']}")

await env.setup()
```

**TaskDefinition Structure**:
```python
{
    "user_query": str,           # Task description
    "initial_file": str,         # GCS path to input file
    "file_uploads": List[str],   # Additional reference files
    "tags": List[str],           # Task tags for classification
}
```

---

#### setup

```python
async def setup(
    self,
    timeout_seconds: int = 120,
    poll_seconds: int = 5,
    vm_id: Optional[str] = None,
    api_url: Optional[str] = None,
    agent_url: Optional[str] = None,
) -> bool
```

**Purpose**: Initialize spreadsheet session and wait for VM readiness.

**Parameters**:
- `timeout_seconds` (int): Maximum wait time (default: 120)
- `poll_seconds` (int): Initial polling interval (default: 5, exponential backoff)
- `vm_id` (str, optional): Pre-allocated VM identifier
- `api_url` (str, optional): Custom frontend API URL
- `agent_url` (str, optional): Custom agent service URL

**Returns**:
- `bool`: True if session ready, False if timeout

**Behavior**:
1. Creates session via `POST /sessions`
2. Polls session status with exponential backoff
3. Checks: `status == "active"` AND `is_alive == True`
4. Returns False after timeout_seconds

**Example**:
```python
env = SpreadsheetEnv(initial_file_path="input.xlsx")

# Basic setup with defaults
success = await env.setup()
if not success:
    raise RuntimeError("Session setup failed")

# Custom timeout and VM
success = await env.setup(
    timeout_seconds=300,
    vm_id="vm-12345"
)
```

**Session Status Structure**:
```python
{
    "status": "active" | "pending" | "error",
    "is_alive": bool,
    "vm_id": str,
    "last_lease": str,  # ISO timestamp
}
```

---

#### execute_code

```python
async def execute_code(
    self,
    code: str,
    description: Optional[str] = None,
) -> ClientToolResult
```

**Purpose**: Execute JavaScript code on spreadsheet and return result.

**Parameters**:
- `code` (str): JavaScript code to execute
- `description` (str, optional): Human-readable action description

**Returns**:
- `ClientToolResult`: Execution result with status, logs, and details

**Behavior**:
1. Generates unique `tool_call_id`
2. Appends to `tool_call_sequence` for checkpoint tracking
3. Posts execution event to agent proxy
4. Polls for result with 300s timeout
5. Returns result

**Example**:
```python
# Execute code
code = """
async function execute() {
    const sheet = context.workbook.worksheets.getActiveWorksheet();
    const range = sheet.getRange("A1");
    range.values = [["Hello, World!"]];
    return "Success";
}
"""

result = await env.execute_code(
    code=code,
    description="Writing to cell A1"
)

print(result["content"]["status"])    # "success" | "error"
print(result["content"]["logs"])      # Console output
print(result["content"]["details"])   # Return value
```

**ClientToolResult Structure**:
```python
{
    "content": {
        "status": "success" | "error",
        "logs": str,          # Console logs
        "details": str,       # Return value or error message
    },
    "artifact": Optional[dict]  # Additional metadata
}
```

---

#### get_checkpoint

```python
async def get_checkpoint(
    self,
    checkpoint_id: str,
) -> bytes
```

**Purpose**: Download spreadsheet state from a checkpoint.

**Parameters**:
- `checkpoint_id` (str): Tool call ID (from `tool_call_sequence`)

**Returns**:
- `bytes`: Excel file bytes (XLSX format)

**Example**:
```python
# Execute code
result = await env.execute_code(code)

# Get current state
checkpoint_id = env.tool_call_sequence[-1]
output_bytes = await env.get_checkpoint(checkpoint_id)

# Save to file
with open("output.xlsx", "wb") as f:
    f.write(output_bytes)

# Or get earlier checkpoint
first_checkpoint = env.tool_call_sequence[0]
initial_output = await env.get_checkpoint(first_checkpoint)
```

---

#### restore_checkpoint

```python
async def restore_checkpoint(
    self,
    checkpoint_id: str,
) -> ClientToolResult
```

**Purpose**: Restore spreadsheet to earlier checkpoint state.

**Parameters**:
- `checkpoint_id` (str): Tool call ID to restore to

**Returns**:
- `ClientToolResult`: Restoration result

**Example**:
```python
# Execute multiple operations
await env.execute_code(code1)  # checkpoint 0
await env.execute_code(code2)  # checkpoint 1
await env.execute_code(code3)  # checkpoint 2

# Restore to checkpoint 0
checkpoint_0 = env.tool_call_sequence[0]
await env.restore_checkpoint(checkpoint_0)

# Continue from checkpoint 0
await env.execute_code(code4)  # checkpoint 3 (branches from 0)
```

**Use Cases**:
- Fault recovery
- A/B testing different approaches
- Time-travel debugging

---

#### reset_session

```python
async def reset_session(self) -> ClientToolResult
```

**Purpose**: Reset session to initial state (checkpoint 0).

**Returns**:
- `ClientToolResult`: Reset result

**Example**:
```python
# Execute multiple operations
await env.execute_code(code1)
await env.execute_code(code2)

# Reset to initial state
await env.reset_session()

# Start fresh
await env.execute_code(code3)
```

---

#### verify_with_bytes

```python
async def verify_with_bytes(
    self,
    task_id: str,
    file_bytes: bytes,
    benchmark_id: Optional[str] = None,
    summarize: bool = False,
    annotate_file_path: Optional[str] = None,
) -> VerificationResponse
```

**Purpose**: Verify spreadsheet output against golden file.

**Parameters**:
- `task_id` (str): Task identifier
- `file_bytes` (bytes): Output file to verify
- `benchmark_id` (str, optional): Benchmark run identifier
- `summarize` (bool): Include AI summary (default: False)
- `annotate_file_path` (str, optional): Path to save annotated comparison

**Returns**:
- `VerificationResponse`: Verification result with score

**Example**:
```python
# Execute solution
result = await env.execute_code(solution_code)

# Get output
checkpoint_id = env.tool_call_sequence[-1]
output_bytes = await env.get_checkpoint(checkpoint_id)

# Verify
verification = await env.verify_with_bytes(
    task_id="Task_3",
    file_bytes=output_bytes,
    benchmark_id="run_001",
    summarize=True
)

print(f"Success: {verification['success']}")
print(f"Score: {verification['score']}")
print(f"Type: {verification['verification_type']}")
print(f"Reasoning: {verification.get('reasoning', 'N/A')}")
```

**VerificationResponse Structure**:
```python
{
    "success": bool,
    "score": float,              # 0.0 to 10.0
    "verification_type": str,    # "accuracy" | "spreadsheet_benchmark" | ...
    "annotated_file": Optional[str],   # Path to colored comparison
    "reasoning": Optional[str],        # AI summary (if summarize=True)
}
```

---

#### verify_with_file

```python
async def verify_with_file(
    self,
    task_id: str,
    file_path: str,
    benchmark_id: Optional[str] = None,
    summarize: bool = False,
    annotate_file_path: Optional[str] = None,
) -> VerificationResponse
```

**Purpose**: Verify spreadsheet output from file path (async file loading wrapper).

**Parameters**: Same as `verify_with_bytes` but `file_path` instead of `file_bytes`

**Example**:
```python
# Save output
checkpoint_id = env.tool_call_sequence[-1]
output_bytes = await env.get_checkpoint(checkpoint_id)
with open("output.xlsx", "wb") as f:
    f.write(output_bytes)

# Verify from file
verification = await env.verify_with_file(
    task_id="Task_3",
    file_path="output.xlsx",
    summarize=True
)
```

---

#### get_workbook_summary

```python
async def get_workbook_summary(self) -> ClientToolResult
```

**Purpose**: Get current workbook state summary (sheets, ranges, values).

**Returns**:
- `ClientToolResult`: Workbook summary

**Example**:
```python
summary = await env.get_workbook_summary()
print(summary["content"]["details"])
# {
#   "sheets": ["Sheet1", "Sheet2"],
#   "activeSheet": "Sheet1",
#   "ranges": {...}
# }
```

---

#### teardown / stop_session

```python
async def teardown(self) -> None
async def stop_session(self) -> None
```

**Purpose**: Cleanup session and release resources.

**Example**:
```python
try:
    await env.setup()
    await env.execute_code(code)
finally:
    await env.teardown()
```

---

#### Properties

```python
@property
def tool_call_sequence(self) -> List[str]
```

**Purpose**: Access checkpoint history for state management.

**Example**:
```python
# View execution history
print(f"Checkpoints: {env.tool_call_sequence}")
# ["call_code_abc123", "call_code_def456", "call_code_ghi789"]

# Get latest checkpoint
latest = env.tool_call_sequence[-1]
output_bytes = await env.get_checkpoint(latest)
```

---

## Client Components

### BaseHTTPClient

**Location**: `sheet_env_client.py:68-107`

Base class for all HTTP clients with common functionality.

#### Methods

```python
async def _get(
    self,
    endpoint: str,
    params: Optional[dict] = None
) -> dict
```

**Purpose**: Perform GET request.

---

```python
async def _post(
    self,
    endpoint: str,
    json_data: Optional[dict] = None,
    files: Optional[dict] = None,
    data: Optional[dict] = None,
) -> dict
```

**Purpose**: Perform POST request (supports JSON and multipart).

---

```python
async def _delete(
    self,
    endpoint: str
) -> dict
```

**Purpose**: Perform DELETE request.

---

### SheetSessionClient

**Location**: `sheet_env_client.py:397-457`

Manages spreadsheet session lifecycle.

#### create_session

```python
async def create_session(
    self,
    session_id: str,
    spreadsheet_type: str,
    init_file_url: str,
    vm_id: Optional[str] = None,
    api_url: Optional[str] = None,
    agent_url: Optional[str] = None,
) -> dict
```

**Parameters**:
- `session_id`: Unique identifier
- `spreadsheet_type`: "excel" | "google_sheets"
- `init_file_url`: GCS path to initial file
- `vm_id`: Pre-allocated VM
- `api_url`: Frontend API URL
- `agent_url`: Agent service URL

**Returns**:
```python
{
    "session_id": str,
    "status": "pending",
}
```

---

#### get_session

```python
async def get_session(
    self,
    session_id: str
) -> dict
```

**Returns**:
```python
{
    "session_id": str,
    "status": "active" | "pending" | "error",
    "is_alive": bool,
    "vm_id": str,
    "last_lease": str,
}
```

---

#### delete_session

```python
async def delete_session(
    self,
    session_id: str
) -> dict
```

**Returns**:
```python
{
    "success": bool,
}
```

---

### AgentClient

**Location**: `sheet_env_client.py:263-391`

Manages code execution and checkpoints.

#### execute_code

```python
async def execute_code(
    self,
    code: str,
    tool_call_id: str,
    session_id: str,
    description: Optional[str] = None,
) -> ClientToolResult
```

**Parameters**:
- `code`: JavaScript to execute
- `tool_call_id`: Unique execution identifier
- `session_id`: Target session
- `description`: Action description

**Returns**: `ClientToolResult`

---

#### restore_checkpoint

```python
async def restore_checkpoint(
    self,
    tool_call_id: str,
    checkpoint_id: str,
    session_id: str,
) -> ClientToolResult
```

**Parameters**:
- `tool_call_id`: New execution identifier
- `checkpoint_id`: Target checkpoint to restore
- `session_id`: Target session

---

#### get_checkpoint

```python
async def get_checkpoint(
    self,
    checkpoint_id: str,
) -> bytes
```

**Returns**: Excel file bytes

---

### BenchmarkClient

**Location**: `sheet_env_client.py:112-137`

Loads task definitions from benchmark service.

#### get_task_definition

```python
async def get_task_definition(
    self,
    task_id: str
) -> TaskDefinition
```

**Returns**:
```python
{
    "user_query": str,
    "initial_file": str,
    "file_uploads": List[str],
    "tags": List[str],
}
```

---

### VerificationClient

**Location**: `sheet_env_client.py:143-257`

Validates agent output against golden files.

#### verify_with_bytes

```python
async def verify_with_bytes(
    self,
    task_id: str,
    file_bytes: bytes,
    benchmark_id: Optional[str] = None,
    summarize: bool = False,
    annotate_file_path: Optional[str] = None,
) -> VerificationResponse
```

---

#### verify_with_file

```python
async def verify_with_file(
    self,
    task_id: str,
    file_path: str,
    benchmark_id: Optional[str] = None,
    summarize: bool = False,
    annotate_file_path: Optional[str] = None,
) -> VerificationResponse
```

---

## Orchestrator Environment API

### Modal Endpoints

**App**: `sheet_leader_env`

**File**: `rl_env/envs/orchestrator_env/incremental_leader_agent_modal.py`

---

#### init_sandbox

```python
@app.function(image=image, timeout=600)
@modal.fastapi_endpoint(method="POST")
async def init_sandbox(
    request: SandboxInitRequest
) -> dict
```

**Purpose**: Create Modal sandbox with Jupyter kernel.

**Request**:
```python
{
    "instance_id": str,          # Experiment identifier
    "run_id": str,               # Run identifier
    "notebook_id": str,          # Notebook name (usually "main")
    "task_id": str,              # Task identifier
    "model_endpoint": Optional[str],
    "truncation_strategy": Optional[str],
    "max_tokens": Optional[int],
    "num_cpus": Optional[float],
}
```

**Response**:
```python
{
    "status": "success" | "error",
    "sandbox_id": str,
    "rpc_url": str,              # Kernel manager tunnel URL
    "first_cell_code": str,      # Initialization code
    "first_cell_output": str,    # Initialization output
    "error": Optional[str],
}
```

**Example**:
```python
import httpx

response = await httpx.post(
    "https://fairies-training2--sheet-leader-env-init-sandbox.modal.run",
    json={
        "instance_id": "exp_1",
        "run_id": "run_001",
        "notebook_id": "main",
        "task_id": "Task_3"
    }
)

result = response.json()
rpc_url = result["rpc_url"]
```

---

#### execute_cell

```python
@app.function(image=image, timeout=300)
@modal.fastapi_endpoint(method="POST")
async def execute_cell(
    request: CellExecutionRequest
) -> CellExecutionResponse
```

**Purpose**: Execute Python code in sandbox.

**Request**:
```python
{
    "instance_id": str,
    "run_id": str,
    "notebook_id": str,
    "cell_content": str,         # Python code
}
```

**Response**:
```python
{
    "success": bool,
    "cell_index": int,           # Cell number in notebook
    "stdout": str,               # Standard output
    "stderr": str,               # Standard error
    "terminated": bool,          # Kernel termination flag
    "error": Optional[str],      # Error message
    "git_changes": List[str],    # Modified files
}
```

**Example**:
```python
response = await httpx.post(
    "https://fairies-training2--sheet-leader-env-execute-cell.modal.run",
    json={
        "instance_id": "exp_1",
        "run_id": "run_001",
        "notebook_id": "main",
        "cell_content": "print('Hello, world!')"
    }
)

result = response.json()
print(result["stdout"])  # "Hello, world!\n"
```

---

#### sandbox_status

```python
@app.function(image=image)
@modal.fastapi_endpoint(method="GET")
async def sandbox_status(
    instance_id: str,
    run_id: str,
    notebook_id: str
) -> SandboxStatusResponse
```

**Purpose**: Query sandbox and notebook state.

**Response**:
```python
{
    "exists": bool,
    "is_setup": bool,
    "cells_executed": int,
    "instance_id": str,
    "run_id": str,
    "notebook_id": str,
}
```

**Example**:
```python
response = await httpx.get(
    "https://fairies-training2--sheet-leader-env-sandbox-status.modal.run",
    params={
        "instance_id": "exp_1",
        "run_id": "run_001",
        "notebook_id": "main"
    }
)

status = response.json()
print(f"Cells executed: {status['cells_executed']}")
```

---

#### get_solution_patch

```python
@app.function(image=image)
@modal.fastapi_endpoint(method="POST")
async def get_solution_patch(
    request: SandboxTerminateRequest
) -> dict
```

**Purpose**: Extract Git diff of solution changes.

**Request**:
```python
{
    "instance_id": str,
    "run_id": str,
    "notebook_id": str,
}
```

**Response**:
```python
{
    "success": bool,
    "patch": str,                # Git diff output
    "error": Optional[str],
}
```

**Example**:
```python
response = await httpx.post(
    "https://fairies-training2--sheet-leader-env-get-solution-patch.modal.run",
    json={
        "instance_id": "exp_1",
        "run_id": "run_001",
        "notebook_id": "main"
    }
)

patch = response.json()["patch"]
print(patch)
# diff --git a/solution.py b/solution.py
# + new_line = "added code"
```

---

### Kernel Manager API

**File**: `rl_env/envs/orchestrator_env/kernel_manager.py`

FastAPI service running inside Modal sandbox.

---

#### POST /create

```python
{
    "notebook_id": str
}
```

**Response**:
```python
{
    "notebook_id": str,
    "status": "created"
}
```

---

#### POST /exec

```python
{
    "notebook_id": str,
    "code": str
}
```

**Response**:
```python
{
    "cell_index": int,
    "stdout": str,
    "stderr": str,
    "error": Optional[str],
    "git_changes": List[str]
}
```

---

#### GET /notebook/{notebook_id}

**Response**:
```python
{
    "notebook_id": str,
    "cells": [
        {
            "cell_type": "code",
            "source": str,
            "outputs": [...]
        },
        ...
    ]
}
```

---

#### GET /health

**Response**:
```python
{
    "status": "ok"
}
```

---

## Agent Tool Patch API

### execute_code_tool

**File**: `rl_env/agent_tool_patch/execute_code.py`

LangGraph-compatible tool for code execution.

```python
from rl_env.agent_tool_patch.execute_code import execute_code_tool
from langgraph.prebuilt import create_react_agent

tools = [execute_code_tool]
agent = create_react_agent(model=llm, tools=tools)
```

**Tool Schema**:
```python
{
    "name": "execute_code",
    "description": "Execute JavaScript code on spreadsheet",
    "parameters": {
        "description": str,  # Action description (gerund-based)
        "code": str,         # JavaScript code
        "tool_call_id": str, # Auto-injected
    }
}
```

**Configuration Injection**:
```python
config = {"configurable": {"spreadsheet_env": env}}
result = agent.invoke({"messages": [...]}, config=config)
```

---

## Data Models

### ClientToolResult

```python
from typing import TypedDict

class ClientToolResult(TypedDict):
    content: dict
    artifact: Optional[dict]
```

**Content Structure**:
```python
{
    "status": "success" | "error",
    "logs": str,
    "details": str,
}
```

---

### TaskDefinition

```python
from typing import TypedDict, List

class TaskDefinition(TypedDict):
    user_query: str
    initial_file: str
    file_uploads: List[str]
    tags: List[str]
```

---

### VerificationResponse

```python
from typing import TypedDict, Optional

class VerificationResponse(TypedDict):
    success: bool
    score: float
    verification_type: str
    annotated_file: Optional[str]
    reasoning: Optional[str]
```

---

### SandboxInitRequest

```python
from pydantic import BaseModel

class SandboxInitRequest(BaseModel):
    instance_id: str
    run_id: str
    notebook_id: str
    task_id: str
    model_endpoint: Optional[str] = None
    truncation_strategy: Optional[str] = None
    max_tokens: Optional[int] = None
    num_cpus: Optional[float] = None
```

---

### CellExecutionRequest

```python
class CellExecutionRequest(BaseModel):
    instance_id: str
    run_id: str
    notebook_id: str
    cell_content: str
```

---

### CellExecutionResponse

```python
class CellExecutionResponse(BaseModel):
    success: bool
    cell_index: int
    stdout: str
    stderr: str
    terminated: bool
    error: Optional[str]
    git_changes: List[str]
```

---

## Error Handling

### Common Errors

#### Session Timeout

```python
try:
    success = await env.setup(timeout_seconds=120)
    if not success:
        raise TimeoutError("Session setup timed out")
except TimeoutError:
    # Retry with longer timeout or different VM
    pass
```

---

#### Execution Failure

```python
result = await env.execute_code(code)

if result["content"]["status"] == "error":
    error_msg = result["content"]["details"]
    print(f"Execution failed: {error_msg}")
    # Handle error (retry, fallback, etc.)
```

---

#### Verification Failure

```python
verification = await env.verify_with_bytes(task_id, file_bytes)

if not verification["success"]:
    print(f"Verification failed")
    print(f"Score: {verification['score']}")
    # Low score indicates incorrect output
```

---

### HTTP Exceptions

All HTTP errors raise `httpx.HTTPStatusError`:

```python
import httpx

try:
    result = await env.execute_code(code)
except httpx.HTTPStatusError as e:
    print(f"HTTP {e.response.status_code}: {e.response.text}")
except httpx.TimeoutException:
    print("Request timed out")
except httpx.NetworkError:
    print("Network error occurred")
```

---

### Modal Sandbox Errors

```python
# Sandbox doesn't exist
{
    "error": "Sandbox not found in registry",
    "exists": False
}

# Kernel health check failed
{
    "error": "Failed to connect to kernel manager after 30 attempts",
    "sandbox_id": "sb-xyz"
}

# Execution timeout
{
    "success": False,
    "error": "Cell execution timed out after 600 seconds"
}
```

---

## Best Practices

### 1. Always Use Context Managers

```python
async def run_task():
    env = SpreadsheetEnv(initial_file_path="input.xlsx")
    try:
        await env.setup()
        result = await env.execute_code(code)
        return result
    finally:
        await env.teardown()
```

---

### 2. Check Setup Success

```python
env = SpreadsheetEnv(initial_file_path="input.xlsx")
success = await env.setup(timeout_seconds=180)

if not success:
    raise RuntimeError("Failed to initialize session")
```

---

### 3. Track Checkpoint History

```python
# Before modifying sequence
initial_checkpoints = env.tool_call_sequence.copy()

# Execute
await env.execute_code(code)

# Access new checkpoint
new_checkpoint = env.tool_call_sequence[-1]
```

---

### 4. Handle Verification Scores

```python
verification = await env.verify_with_bytes(task_id, file_bytes)

if verification["score"] < 8.0:
    print("Warning: Low verification score")
    if verification.get("reasoning"):
        print(f"Reason: {verification['reasoning']}")
```

---

### 5. Use Factory Pattern for Tasks

```python
# Recommended
env, task_def = await SpreadsheetEnv.from_task("Task_3")

# Instead of manual setup
benchmark_client = BenchmarkClient(...)
task_def = await benchmark_client.get_task_definition("Task_3")
env = SpreadsheetEnv(initial_file_path=task_def["initial_file"])
```

---

## Next Steps

- **[Architecture Guide](ARCHITECTURE.md)** - System design overview
- **[Quick Start Guide](QUICK_START.md)** - Get started quickly
- **[Deployment Guide](DEPLOYMENT.md)** - Production deployment
- **[Examples](../envs/sheet_env/examples/)** - Code samples

---

**Questions?** Contact the Engineering Infrastructure team or open an issue in GitHub.
