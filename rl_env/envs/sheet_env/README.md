# Spreadsheet Environment SDK

A standalone Python SDK for interacting with spreadsheet environments through multiple backend services.

## Installation

### From GitHub (Recommended)

```bash
pip install git+https://github.com/lyfegame/research-infra.git#subdirectory=rl_env/envs/sheet_env/sheet_env_sdk
```

### From Local Source

```bash
cd rl_env/envs/sheet_env/sheet_env_sdk
pip install -e .
```

### From PyPI (Coming Soon)

```bash
pip install sheet-env-sdk
```

### Requirements

- Python 3.8+
- `httpx` - Async HTTP client
- `pydantic` - Data validation
- `aiofiles` - Async file operations

## Overview

The SDK provides a unified interface to:

### 1. Session Management
Create and manage spreadsheet sessions

- `setup()` - Initialize session and wait for it to be ready
- `teardown()` - Clean up and terminate the session
- `get_workbook_summary()` - Get current state of the workbook

### 2. Code Execution
Execute JavaScript code on spreadsheets

- `execute_code(code, description)` - Run JavaScript code in the spreadsheet environment
- `restore_checkpoint(checkpoint_id)` - Restore workbook to a previous state
- `get_checkpoint(checkpoint_id)` - Download a checkpoint file as bytes

### 3. Verification
Verify outputs against golden files

- `verify_with_file(task_id, file_path, ...)` - Verify output file against expected results
- `verify_with_bytes(task_id, file_bytes, ...)` - Verify in-memory file bytes against expected results

### 4. Task Integration
Fetch and work with benchmark tasks

- `from_task(task_id, ...)` - Create environment from a benchmark task (class method)
- `get_task_info(task_id)` - Fetch task definition without creating environment (helper function)

## Quick Start

### Basic Usage

```python
import asyncio
from sheet_env_client import SpreadsheetEnv

async def main():
    # Create environment
    async with SpreadsheetEnv(initial_file_path="template.xlsx") as env:
        # Setup session
        await env.setup()
        
        # Execute code
        code = """
        async function execute() {
            const sheet = await workbook.getActiveSheet();
            await sheet.getCell('A1').setValue('Hello World');
            return 'success';
        }
        """
        result = await env.execute_code(code)
        print(result)
        
        # Teardown
        await env.teardown()

asyncio.run(main())
```

### Create from Task

```python
# Automatically fetch task and setup environment
env, task_def = await SpreadsheetEnv.from_task("task-123")
await env.setup()

print(f"Task: {task_def['user_query']}")
# ... work with environment ...

await env.teardown()
await env.close()
```

## Components

### 1. SpreadsheetEnv (Main Class)

High-level environment combining all services.

**Key Methods:**

- `setup()` - Initialize and wait for session to be ready
- `execute_code(code, description)` - Execute JavaScript on spreadsheet
- `get_workbook_summary()` - Get current workbook state
- `restore_checkpoint(checkpoint_id)` - Restore to previous state
- `get_checkpoint(checkpoint_id)` - Download checkpoint file
- `verify_with_file(task_id, file_path, ...)` - Verify output
- `teardown()` - Clean up session

**Class Methods:**

- `from_task(task_id, ...)` - Create environment from benchmark task

### 2. Individual Clients

Lower-level clients for specific services:

- [`AgentClient`](docs/clients/agent_client.md) - Code execution and checkpoint management
- [`SheetSessionClient`](docs/clients/session_client.md) - Session lifecycle management
- [`BenchmarkClient`](docs/clients/benchmark_client.md) - Task definitions and file access
- [`VerificationClient`](docs/clients/verification_client.md) - Output verification against golden files

### 3. Helper Functions

- `get_task_info(task_id)` - Fetch task without creating environment

## Client Documentation

**📚 [Client Documentation Hub](docs/clients/README.md)** - Start here for installation, quick start, and client overview

Individual client docs with detailed API references, usage patterns, and examples:

- **[AgentClient](docs/clients/agent_client.md)** - Execute JavaScript code, manage checkpoints
- **[SheetSessionClient](docs/clients/session_client.md)** - Create and manage sessions
- **[BenchmarkClient](docs/clients/benchmark_client.md)** - Fetch task definitions and files
- **[VerificationClient](docs/clients/verification_client.md)** - Verify outputs against golden files

## Architecture

The client interacts with four backend services:

```
┌─────────────────────┐
│  SpreadsheetEnv     │
│  (Main Interface)   │
└──────────┬──────────┘
           │
    ┌──────┴──────────────────────┐
    │                              │
    ▼                              ▼
┌───────────────┐          ┌────────────────┐
│ Session       │          │ Agent          │
│ Service       │          │ Service        │
│ (Modal)       │◄────────►│ (Modal)        │
└───────────────┘          └────────────────┘
    │                              │
    │                              │
    ▼                              ▼
┌───────────────┐          ┌────────────────┐
│ Benchmark     │          │ Verification   │
│ Service       │          │ Service        │
│ (Modal)       │          │ (Modal)        │
└───────────────┘          └────────────────┘
```

## Common Workflows

### Workflow 1: Basic Spreadsheet Manipulation

```python
async with SpreadsheetEnv(initial_file_path="data.xlsx") as env:
    await env.setup()
    
    # Read data
    result = await env.execute_code("""
        async function execute() {
            const sheet = await workbook.getActiveSheet();
            const value = await sheet.getCell('A1').getValue();
            console.log('Value:', value);
            return value;
        }
    """)
    
    # Write data
    await env.execute_code("""
        async function execute() {
            const sheet = await workbook.getActiveSheet();
            await sheet.getCell('B1').setValue('Updated');
            return 'success';
        }
    """)
    
    await env.teardown()
```

### Workflow 2: Task Execution with Verification

```python
# Fetch task and create environment
env, task = await SpreadsheetEnv.from_task("task-001")
await env.setup()

# Solve the task
solution_code = """
    async function execute() {
        // Your solution here
        return 'completed';
    }
"""
await env.execute_code(solution_code)

# Get output file
checkpoint_id = env.tool_call_sequence[-1]
output_bytes = await env.get_checkpoint(checkpoint_id)

# Save and verify
with open("output.xlsx", "wb") as f:
    f.write(output_bytes)

result = await env.verify_with_file(
    task_id="task-001",
    file_path="output.xlsx"
)

print(f"Score: {result['score']}")
print(f"Success: {result['success']}")

await env.teardown()
await env.close()
```

### Workflow 3: Checkpoint Management

```python
async with SpreadsheetEnv() as env:
    await env.setup()
    
    # Operation 1 (creates checkpoint)
    await env.execute_code("...")
    checkpoint_1 = env.tool_call_sequence[-1]
    
    # Operation 2 (creates checkpoint)
    await env.execute_code("...")
    checkpoint_2 = env.tool_call_sequence[-1]
    
    # Restore to checkpoint 1
    await env.restore_checkpoint(checkpoint_1)
    
    # Continue from checkpoint 1
    await env.execute_code("...")
    
    await env.teardown()
```

## Configuration

### Default Service URLs

```python
DEFAULT_SESSION_URL = "https://fairies-training2--multicut-server-multicut-server.modal.run"
DEFAULT_AGENT_URL = "https://fairies-training2--agent-proxy-agent-proxy-api.modal.run"
DEFAULT_BENCHMARK_URL = "https://shortcut-longdev--benchmark-service-benchmark-api.modal.run"
DEFAULT_VERIFICATION_URL = "https://shortcut-longdev--verification-service-verification-api.modal.run"
DEFAULT_API_URL = "https://pr-403.shortcut.ai"  # Excel
DEFAULT_API_URL = "https://pr-sc-2442.shortcut.ai"  # SpreadJS
ALLOWED_BEARER_TOKEN = "iloveshortcutai"
```

### Custom Configuration

```python
env = SpreadsheetEnv(
    initial_file_path="data.xlsx",
    session_id="custom-session-id",
    timeout_seconds=60,
    session_base_url="https://custom-session.example.com",
    agent_base_url="https://custom-agent.example.com",
    benchmark_base_url="https://custom-benchmark.example.com",
    verification_base_url="https://custom-verification.example.com",
    bearer_token="your-bearer-token",
)
```

## Data Models

### TaskDefinition

```python
class TaskDefinition(TypedDict):
    user_query: str              # Task description
    file_uploads: list[str]      # Additional files
    initial_file: str            # Starting spreadsheet
```

### ClientToolResult

```python
class ClientToolResult(TypedDict):
    content: Dict[str, Any]      # Execution results
    artifact: Optional[Dict[str, Any]]  # Optional artifacts
```

Content structure:
```python
{
    "status": "SUCCESS" | "ERROR",
    "detail": str,               # Details or error message
    "logs": List[str],           # Console logs
    "details": Optional[str],    # Additional details
}
```

### VerificationResponse

```python
class VerificationResponse(BaseModel):
    score: float                 # 0.0 to 1.0
    verification_type: str       # Type of verification
    success: bool                # Overall success
    error: Optional[str]         # Error message if any
```

## Error Handling

The client uses async/await and raises exceptions for HTTP errors. Always use try/except:

```python
try:
    await env.setup(timeout_seconds=120)
    result = await env.execute_code(code)
    
    if result['content']['status'] == 'ERROR':
        print(f"Execution error: {result['content']['detail']}")
        
except httpx.HTTPStatusError as e:
    print(f"HTTP error: {e}")
except asyncio.TimeoutError:
    print("Operation timed out")
except Exception as e:
    print(f"Unexpected error: {e}")
finally:
    await env.teardown()
```

## JavaScript API

When executing code, you have access to the spreadsheet API:

```javascript
async function execute() {
    // Get workbook summary
    const summary = await workbook.getSummary();
    
    // Get active sheet
    const sheet = await workbook.getActiveSheet();
    
    // Read cell
    const value = await sheet.getCell('A1').getValue();
    
    // Write cell
    await sheet.getCell('B1').setValue('Hello');
    
    // Write formula
    await sheet.getCell('C1').setFormula('=SUM(A1:B1)');
    
    // Add chart
    const chart = await sheet.addChart({
        type: 'column',
        dataRange: 'A1:B10',
        position: { row: 12, col: 1 }
    });
    
    // Log to console (appears in logs)
    console.log('Operation completed');
    
    // Return value
    return 'success';
}
```

## Best Practices

1. **Always use async context manager** for automatic cleanup:
   ```python
   async with SpreadsheetEnv(...) as env:
       # Your code here
   ```

2. **Wait for session to be ready** before executing code:
   ```python
   await env.setup(timeout_seconds=120)
   ```

3. **Check execution status** before using results:
   ```python
   result = await env.execute_code(code)
   if result['content']['status'] == 'SUCCESS':
       # Process result
   ```

4. **Track checkpoints** for state management:
   ```python
   important_checkpoint = env.tool_call_sequence[-1]
   # Later: await env.restore_checkpoint(important_checkpoint)
   ```

5. **Use from_task()** when working with benchmark tasks:
   ```python
   env, task = await SpreadsheetEnv.from_task(task_id)
   ```

6. **Save important checkpoints** to files:
   ```python
   checkpoint_bytes = await env.get_checkpoint(checkpoint_id)
   with open("checkpoint.xlsx", "wb") as f:
       f.write(checkpoint_bytes)
   ```

## Development

### Running Tests

From the repository root:

```bash
# Sync dependencies (including dev dependencies)
uv sync --extra dev

# Run all tests
uv run --extra dev pytest rl_env/envs/sheet_env

# Run specific test file
uv run --extra dev pytest rl_env/envs/sheet_env/tests/unit/clients/test_agent_client.py

# Run with coverage
uv run --extra dev pytest rl_env/envs/sheet_env --cov=sheet_env_sdk --cov-report=term-missing
```

## Examples

See `examples.py` for comprehensive examples including:

1. Basic session management
2. Code execution patterns
3. Task-based workflows
4. Verification workflows
5. Checkpoint management
6. Batch operations
7. Error handling
8. Custom configurations

Run examples:
```bash
python examples.py
```

## Troubleshooting

### Session not becoming ready

- Increase `timeout_seconds` in `setup()`
- Check service availability
- Verify bearer token

### Code execution timeout

- Check JavaScript code for infinite loops
- Increase timeout in `execute_code()`
- Verify session is still alive

### Verification fails

- Ensure output file exists and is valid
- Check task_id is correct
- Verify file format matches expected format

### HTTP errors

- Check service URLs are accessible
- Verify bearer token is valid
- Check network connectivity

## Dependencies

- `httpx` - Async HTTP client
- `pydantic` - Data validation
- Python 3.8+ (uses `asyncio`)

## License

See LICENSE file in the repository root.

