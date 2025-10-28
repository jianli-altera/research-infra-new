# User Guide

> 📍 **Part of:** Guides
> **See also:** [Quick Start](quickstart.md) | [API Reference](api_reference.md) | [Examples](../examples/clients/) | [INDEX](INDEX.md)

---

## Overview

The Sheet Environment SDK provides a Python interface for interacting with spreadsheet sessions through four backend services:

- **Session Service** - Manages spreadsheet sessions
- **Agent Service** - Executes JavaScript code
- **Benchmark Service** - Provides task definitions
- **Verification Service** - Verifies outputs against golden files

## Installation

```bash
# From source
cd rl_env/envs/sheet_env
pip install -e .

# Install with dev dependencies
pip install -e ".[dev]"
```

## Configuration

### Environment Variables

Create a `.env` file:

```bash
SHEET_ENV_BEARER_TOKEN=iloveshortcutai
SHEET_ENV_SESSION_URL=https://session.example.com
SHEET_ENV_AGENT_URL=https://agent.example.com
SHEET_ENV_BENCHMARK_URL=https://benchmark.example.com
SHEET_ENV_VERIFICATION_URL=https://verification.example.com
SHEET_ENV_DEFAULT_TIMEOUT=60.0
```

Configuration is automatically loaded:

```python
from sheet_env_sdk import SpreadsheetEnv

# Uses environment variables
env = SpreadsheetEnv(initial_file_path="data.xlsx")
```

### Using Config Object

```python
from sheet_env_sdk import SpreadsheetEnv, Config

config = Config(
    bearer_token="custom-token",
    session_url="https://custom-session.example.com",
    default_timeout=120.0,
    max_retries=5
)

env = SpreadsheetEnv(initial_file_path="data.xlsx", config=config)
```

### Sandbox Infrastructure Configuration

Control sandbox lifetime, CPU, and memory allocation:

```python
from sheet_env_sdk import SpreadsheetEnv, Config

# Method 1: Via Config object
config = Config(
    sandbox_timeout=24 * 60 * 60,  # 24 hours (default: 12 hours)
    sandbox_cpu=4,                  # 4 CPU cores (default: 3)
    sandbox_memory=4096,           # 4GB RAM (default: 2048 MB)
)
env = SpreadsheetEnv(initial_file_path="data.xlsx", config=config)

# Method 2: Via environment variables
# Set SHEET_ENV_SANDBOX_TIMEOUT=86400
# Set SHEET_ENV_SANDBOX_CPU=4
# Set SHEET_ENV_SANDBOX_MEMORY=4096
env = SpreadsheetEnv(initial_file_path="data.xlsx")  # Auto-loads from env vars
```

See [example_custom_sandbox_config.py](../examples/example_custom_sandbox_config.py) for a complete example.

## Core Workflows

### 1. Basic Session Management

```python
import asyncio
from sheet_env_sdk import SpreadsheetEnv

async def basic_usage():
    # Create environment
    async with SpreadsheetEnv(initial_file_path="template.xlsx") as env:
        # Start session and wait for readiness
        success = await env.setup(timeout_seconds=120, poll_seconds=5)
        if not success:
            print("Session failed to start")
            return

        # Execute operations
        result = await env.execute_code("""
            async function execute() {
                const sheet = await workbook.getActiveSheet();
                await sheet.getCell('A1').setValue('Hello');
                return 'success';
            }
        """)

        if result.is_success:
            print("Code executed successfully")
            print(f"Logs: {result.content.logs}")

        # Stop session
        await env.teardown()

asyncio.run(basic_usage())
```

### 2. Working with Tasks

```python
async def task_workflow():
    # Create environment from task ID
    env, task_def = await SpreadsheetEnv.from_task("Task_3")

    print(f"Task: {task_def.user_query}")
    print(f"Files: {task_def.file_uploads}")
    print(f"Initial: {task_def.initial_file}")

    # Setup
    await env.setup()

    # Solve task
    solution = """
    async function execute() {
        const sheet = await workbook.getActiveSheet();
        // Your solution logic
        return 'completed';
    }
    """
    result = await env.execute_code(solution)

    # Get output
    checkpoint_id = env.tool_call_sequence[-1]
    output_bytes = await env.get_checkpoint(checkpoint_id)

    # Verify
    verification = await env.verify_with_bytes(
        task_id="Task_3",
        file_bytes=output_bytes
    )

    print(f"Score: {verification['score']:.2%}")
    print(f"Success: {verification['success']}")

    # Cleanup
    await env.teardown()
    await env.close()
```

### 3. Checkpoint Management

```python
async def checkpoint_workflow():
    async with SpreadsheetEnv(initial_file_path="data.xlsx") as env:
        await env.setup()

        # Operation 1
        await env.execute_code("/* code 1 */")
        checkpoint_1 = env.tool_call_sequence[-1]

        # Operation 2
        await env.execute_code("/* code 2 */")
        checkpoint_2 = env.tool_call_sequence[-1]

        # Operation 3
        await env.execute_code("/* code 3 */")

        # Restore to checkpoint 1
        result = await env.restore_checkpoint(checkpoint_1)
        if result.is_success:
            print("Restored to checkpoint 1")

        # Continue from checkpoint 1
        await env.execute_code("/* new code */")

        # Download checkpoint file
        file_bytes = await env.get_checkpoint(checkpoint_2)
        with open("checkpoint_2.xlsx", "wb") as f:
            f.write(file_bytes)

        await env.teardown()
```

### 4. Reading and Writing Data

```python
async def data_operations():
    async with SpreadsheetEnv(initial_file_path="data.xlsx") as env:
        await env.setup()

        # Read data
        read_code = """
        async function execute() {
            const sheet = await workbook.getActiveSheet();
            const a1 = await sheet.getCell('A1').getValue();
            const b1 = await sheet.getCell('B1').getValue();
            console.log('A1:', a1, 'B1:', b1);
            return { a1, b1 };
        }
        """
        result = await env.execute_code(read_code)
        print(f"Logs: {result.content.logs}")

        # Write data
        write_code = """
        async function execute() {
            const sheet = await workbook.getActiveSheet();
            await sheet.getCell('C1').setValue(100);
            await sheet.getCell('D1').setFormula('=C1*2');
            return 'written';
        }
        """
        await env.execute_code(write_code)

        # Verify changes
        summary = await env.get_workbook_summary()
        print(summary)

        await env.teardown()
```

### 5. Verification Workflows

```python
async def verification_workflow():
    async with SpreadsheetEnv(initial_file_path="task.xlsx") as env:
        await env.setup()

        # Execute solution
        await env.execute_code("/* solution code */")

        # Verify with bytes (no file needed)
        checkpoint_bytes = await env.get_checkpoint(env.tool_call_sequence[-1])
        result = await env.verify_with_bytes(
            task_id="Task_3",
            file_bytes=checkpoint_bytes,
            benchmark_id="benchmark_123",  # Optional tracking
            summarize=True  # Generate AI summary (expensive)
        )

        print(f"Score: {result['score']}")
        print(f"Success: {result['success']}")
        if result.get('summary'):
            print(f"Summary: {result['summary']}")

        # Or verify with file
        with open("output.xlsx", "wb") as f:
            f.write(checkpoint_bytes)

        result2 = await env.verify_with_file(
            task_id="Task_3",
            file_path="output.xlsx",
            annotate_file_path="annotated_output.xlsx"  # Save annotated version
        )

        await env.teardown()
```

## Error Handling

```python
from sheet_env_sdk.exceptions import (
    SheetEnvError,
    NetworkError,
    SessionError,
    ExecutionError,
    TimeoutError
)

async def error_handling():
    try:
        async with SpreadsheetEnv(initial_file_path="data.xlsx") as env:
            # May raise SessionError
            await env.setup(timeout_seconds=60)

            # Returns ClientToolResult with error status (doesn't raise)
            result = await env.execute_code("invalid code")

            if not result.is_success:
                print(f"Execution failed: {result.content.detail}")

            await env.teardown()

    except TimeoutError as e:
        print(f"Timeout error: {e}")
        print("Consider increasing timeout or optimizing code")
    except SessionError as e:
        print(f"Session error: {e}")
    except ExecutionError as e:
        print(f"Execution error: {e}")
    except NetworkError as e:
        print(f"Network error: {e}")
    except SheetEnvError as e:
        print(f"General error: {e}")
```

## Advanced Features

### Non-Blocking Execution

For parallel operations or custom polling, use `submit_code()` + `get_result()`:

```python
async with SpreadsheetEnv(initial_file_path="data.xlsx") as env:
    await env.setup()

    # Submit multiple operations without waiting
    tid1 = await env.submit_code("/* task 1 */")
    tid2 = await env.submit_code("/* task 2 */")
    tid3 = await env.submit_code("/* task 3 */")

    # Do other work...
    await process_something_else()

    # Wait for all results
    results = await asyncio.gather(
        env.get_result(tid1),
        env.get_result(tid2),
        env.get_result(tid3)
    )
```

See [async_execution.py](../examples/example_async_execution.py) for complete examples.

### Custom Timeouts

```python
async with SpreadsheetEnv(initial_file_path="large_file.xlsx") as env:
    # Longer timeout for large files
    await env.setup(timeout_seconds=300)

    # Custom execution timeout
    result = await env.execute_code(
        code="/* long running code */",
        timeout=600  # 10 minutes
    )
```

### Session Pinning

```python
# Pin session to specific VM
await env.setup(
    vm_id="vm-123",
    timeout_seconds=120
)
```

### Proxy vs Direct Mode

```python
# Using proxy (default, recommended)
env = SpreadsheetEnv(initial_file_path="data.xlsx", use_proxy=True)

# Direct connection (advanced)
env = SpreadsheetEnv(initial_file_path="data.xlsx", use_proxy=False)
```

### Excel vs SpreadJS

```python
# SpreadJS (default)
env = SpreadsheetEnv(
    initial_file_path="data.xlsx",
    spreadsheet_type="spreadjs"
)

# Excel
env = SpreadsheetEnv(
    initial_file_path="data.xlsx",
    spreadsheet_type="excel"
)
```

## Best Practices

### 1. Always Use Context Manager

```python
# ✓ Good - automatic cleanup
async with SpreadsheetEnv(initial_file_path="data.xlsx") as env:
    await env.setup()
    # ... work ...
    await env.teardown()

# ✗ Bad - manual cleanup required
env = SpreadsheetEnv(initial_file_path="data.xlsx")
await env.setup()
# ... work ...
await env.teardown()
await env.close()  # Easy to forget!
```

### 2. Check Execution Results

```python
result = await env.execute_code(code)

# ✓ Check status
if result.is_success:
    print("Success!")
else:
    print(f"Failed: {result.content.detail}")

# ✓ Check logs
if result.content.logs:
    print(f"Logs: {result.content.logs}")
```

### 3. Track Checkpoints

```python
# ✓ Good - track important checkpoints
await env.execute_code("/* setup code */")
initial_checkpoint = env.tool_call_sequence[-1]

await env.execute_code("/* operation 1 */")
await env.execute_code("/* operation 2 */")

# Can restore to initial state
await env.restore_checkpoint(initial_checkpoint)
```

### 4. Wait for Session Ready

```python
# ✓ Good - wait for ready state
success = await env.setup(timeout_seconds=120)
if not success:
    raise SessionError("Session not ready")

# ✗ Bad - skip waiting
await env.setup(timeout_seconds=0)  # Don't do this!
```

### 5. Handle Long Operations

```python
# ✓ Good - increase timeout for long operations
result = await env.execute_code(
    code="/* complex calculation */",
    timeout=600  # 10 minutes
)

# ✗ Bad - default timeout may be too short
result = await env.execute_code("/* complex calculation */")
```

## Troubleshooting

### Session Not Ready

**Problem**: `setup()` returns False or times out

**Solutions**:
- Increase `timeout_seconds` parameter
- Check service availability
- Verify bearer token is correct
- Check network connectivity

```python
# Try longer timeout
await env.setup(timeout_seconds=300, poll_seconds=10)
```

### Code Execution Timeout

**Problem**: `execute_code()` times out

**Solutions**:
- Check JavaScript code for infinite loops
- Increase timeout parameter
- Verify session is still alive

```python
# Check session
session = await env.get_session()
if not session:
    print("Session is dead")

# Increase timeout
result = await env.execute_code(code, timeout=600)
```

### Verification Fails

**Problem**: `verify_with_file()` returns low score

**Solutions**:
- Check output file is valid
- Verify task_id is correct
- Get annotated file to see differences

```python
result = await env.verify_with_file(
    task_id="Task_3",
    file_path="output.xlsx",
    annotate_file_path="debug_annotated.xlsx"  # See what's different
)
```

### Network Errors

**Problem**: NetworkError exceptions

**Solutions**:
- Check service URLs are accessible
- Verify bearer token
- Check firewall/proxy settings
- SDK automatically retries with exponential backoff

```python
# Configure retry behavior
config = Config(
    bearer_token="token",
    max_retries=5,
    retry_min_wait=1.0,
    retry_max_wait=30.0
)
```

## Testing

Run the test suite:

```bash
# All tests
pytest tests/

# Specific test file
pytest tests/unit/test_env.py

# With coverage
pytest tests/ --cov=sheet_env_sdk --cov-report=term
```

## Next Steps

- Check the [API Reference](api_reference.md) for detailed method documentation
- See the [Quick Start Guide](quickstart.md) for basic examples
