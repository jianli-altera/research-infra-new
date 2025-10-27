# Sheet Environment SDK - Client Documentation

## Overview

The Sheet Environment SDK provides four specialized clients for working with spreadsheet environments:

| Client | Purpose | Documentation |
|--------|---------|---------------|
| **[AgentClient](./agent_client.md)** | Execute JavaScript code, manage checkpoints | [View Docs](./agent_client.md) |
| **[SheetSessionClient](./session_client.md)** | Create and manage spreadsheet sessions | [View Docs](./session_client.md) |
| **[BenchmarkClient](./benchmark_client.md)** | Fetch task definitions and files | [View Docs](./benchmark_client.md) |
| **[VerificationClient](./verification_client.md)** | Verify outputs against golden files | [View Docs](./verification_client.md) |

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

## Quick Start

### 1. Basic Code Execution

```python
from sheet_env_sdk.clients.agent import AgentClient
from sheet_env_sdk.clients.session import SheetSessionClient

# Create session
session = SheetSessionClient(
    base_url="https://fairies-training2--multicut-server-multicut-server.modal.run",
    bearer_token="iloveshortcutai"
)

await session.create_session(
    session_id="my-session",
    spreadsheet_type="spreadjs"
)
await session.wait_for_ready("my-session")

# Execute code
agent = AgentClient(
    base_url="https://fairies-training2--agent-proxy-agent-proxy-api.modal.run",
    bearer_token="iloveshortcutai"
)

result = await agent.execute_code(
    code="""
    async function execute() {
        const sheet = await workbook.getActiveSheet();
        await sheet.getCell('A1').setValue('Hello World');
        return 'success';
    }
    """,
    tool_call_id="task-1",
    session_id="my-session"
)

print(f"Status: {result.content.status}")

# Clean up
await session.delete_session("my-session")
await agent.close()
await session.close()
```

### 2. Task-Based Workflow

```python
from sheet_env_sdk.clients.benchmark import BenchmarkClient
from sheet_env_sdk.clients.verification import VerificationClient

# Fetch task
benchmark = BenchmarkClient(
    base_url="https://shortcut-longdev--benchmark-service-benchmark-api.modal.run",
    bearer_token="iloveshortcutai"
)

task = await benchmark.get_task_definition("task-001")
init_url = benchmark.get_file_url(task.initial_file)

# Create session with task file
await session.create_session(
    session_id="task-session",
    spreadsheet_type="spreadjs",
    init_file_url=init_url
)
await session.wait_for_ready("task-session")

# Execute solution
result = await agent.execute_code(
    code="...",  # Your solution
    tool_call_id="solution-1",
    session_id="task-session"
)

# Get output
output_bytes = await agent.get_checkpoint("solution-1")

# Verify
verification = VerificationClient(
    base_url="https://shortcut-longdev--verification-service-verification-api.modal.run",
    bearer_token="iloveshortcutai"
)

verify_result = await verification.verify_with_bytes(
    task_id="task-001",
    file_bytes=output_bytes
)

print(f"Score: {verify_result.score}")
print(f"Success: {verify_result.success}")

# Clean up
await session.delete_session("task-session")
await benchmark.close()
await verification.close()
```

## Client Details

### [AgentClient](./agent_client.md)

Execute JavaScript code in spreadsheet environments.

**Key methods:**
- `execute_code()` - Run JavaScript code
- `restore_checkpoint()` - Restore previous state
- `get_checkpoint()` - Download checkpoint file
- `post_custom_event()` - Send custom events

**Use cases:**
- Manipulate spreadsheet data
- Execute complex formulas
- Automate spreadsheet workflows
- State management with checkpoints

[View Full Documentation →](./agent_client.md)

### [SheetSessionClient](./session_client.md)

Manage spreadsheet session lifecycle.

**Key methods:**
- `create_session()` - Create new session
- `wait_for_ready()` - Wait for session initialization
- `get_session()` - Get session status
- `delete_session()` - Clean up session
- `get_checkpoint()` - Download current state (SpreadJS only)

**Use cases:**
- Initialize spreadsheet environments
- Load initial files
- Monitor session health
- Resource cleanup

[View Full Documentation →](./session_client.md)

### [BenchmarkClient](./benchmark_client.md)

Access benchmark tasks and files.

**Key methods:**
- `get_task_definition()` - Fetch task details
- `get_file_url()` - Get file URLs

**Use cases:**
- Load benchmark tasks
- Access task files
- Build evaluation pipelines
- Batch task processing

[View Full Documentation →](./benchmark_client.md)

### [VerificationClient](./verification_client.md)

Verify spreadsheet outputs against golden files.

**Key methods:**
- `verify_with_file()` - Verify from file path
- `verify_with_bytes()` - Verify from memory

**Use cases:**
- Validate task completion
- Score agent performance
- Generate difference reports
- Track benchmark results

[View Full Documentation →](./verification_client.md)

## Architecture

```
┌─────────────────────┐
│  Your Application   │
└──────────┬──────────┘
           │
    ┌──────┴──────────────────────┐
    │                              │
    ▼                              ▼
┌───────────────┐          ┌────────────────┐
│ Session       │          │ Agent          │
│ Client        │◄────────►│ Client         │
│               │          │                │
│ • create      │          │ • execute_code │
│ • wait_ready  │          │ • checkpoint   │
│ • delete      │          │ • restore      │
└───────────────┘          └────────────────┘
    │                              │
    │                              │
    ▼                              ▼
┌───────────────┐          ┌────────────────┐
│ Benchmark     │          │ Verification   │
│ Client        │          │ Client         │
│               │          │                │
│ • get_task    │          │ • verify       │
│ • get_file    │          │ • score        │
└───────────────┘          └────────────────┘
```

## Configuration

### Default Service URLs

```python
# Session Service
SESSION_URL = "https://fairies-training2--multicut-server-multicut-server.modal.run"

# Agent Service
AGENT_URL = "https://fairies-training2--agent-proxy-agent-proxy-api.modal.run"

# Benchmark Service
BENCHMARK_URL = "https://shortcut-longdev--benchmark-service-benchmark-api.modal.run"

# Verification Service
VERIFICATION_URL = "https://shortcut-longdev--verification-service-verification-api.modal.run"

# Authentication
BEARER_TOKEN = "iloveshortcutai"
```

### Custom Configuration

```python
# Override defaults
client = AgentClient(
    base_url="https://custom-agent-url.example.com",
    bearer_token="your-custom-token",
    timeout=120.0  # HTTP timeout
)
```

## Common Workflows

### Complete Task Workflow

1. **Fetch task** - Use `BenchmarkClient` to get task definition
2. **Create session** - Use `SheetSessionClient` to initialize environment
3. **Execute solution** - Use `AgentClient` to run code
4. **Get output** - Download checkpoint from agent
5. **Verify** - Use `VerificationClient` to check correctness
6. **Clean up** - Delete session

See [VerificationClient docs](./verification_client.md#common-patterns) for full example.

### Checkpoint Management

1. **Execute code** - Creates checkpoint automatically
2. **Save important states** - Download checkpoints with `get_checkpoint()`
3. **Restore if needed** - Use `restore_checkpoint()` to revert
4. **Branch workflows** - Restore to earlier checkpoint and try different approach

See [AgentClient docs](./agent_client.md#common-patterns) for examples.

### Batch Processing

1. **Fetch tasks** - Load multiple task definitions concurrently
2. **Create sessions** - Initialize multiple sessions in parallel
3. **Execute solutions** - Run agent code for each task
4. **Verify all** - Batch verify outputs
5. **Analyze results** - Aggregate scores and success rates

See [BenchmarkClient](./benchmark_client.md#common-patterns) and [VerificationClient](./verification_client.md#common-patterns) docs for examples.

## Best Practices

1. **Always close clients** - Call `await client.close()` when done
2. **Wait for session ready** - Don't execute code until session is ready
3. **Clean up sessions** - Always delete sessions to free resources
4. **Handle errors** - Wrap operations in try/except blocks
5. **Use unique IDs** - Session IDs and tool_call_ids should be unique
6. **Save checkpoints** - Download important states for recovery
7. **Batch when possible** - Use `asyncio.gather()` for concurrent operations

## Error Handling

All clients use custom exceptions from [`sheet_env_sdk.exceptions`](../../sheet_env_sdk/exceptions.py):

- `SessionError` - Session creation/management failures
- `ExecutionError` - Code execution failures
- `NetworkError` - HTTP/network failures
- `VerificationError` - Verification service failures

```python
from sheet_env_sdk.exceptions import SessionError, ExecutionError, NetworkError

try:
    # Your code here
    pass
except SessionError as e:
    print(f"Session error: {e}")
except ExecutionError as e:
    print(f"Execution error: {e}")
except NetworkError as e:
    print(f"Network error: {e}")
```

## Troubleshooting

### Session not becoming ready
- Increase timeout in `wait_for_ready()`
- Check init_file_url is accessible
- Verify bearer token

### Code execution timeout
- Check JavaScript for infinite loops
- Increase timeout in `execute_code()`
- Break work into smaller operations

### Verification fails
- Ensure output file exists and is valid
- Check task_id is correct
- Review annotated file for differences

### HTTP errors
- Verify service URLs are accessible
- Check bearer token is valid
- Check network connectivity

## Additional Resources

- [Main README](../../README.md) - Overview and examples
- [Source Code](../../sheet_env_sdk/) - Implementation details
- [Models](../../sheet_env_sdk/models.py) - Data structures
- [Exceptions](../../sheet_env_sdk/exceptions.py) - Error types

## Support

For issues or questions:
1. Check the client-specific documentation
2. Review common patterns and examples
3. Check error messages and stack traces
4. Review source code for implementation details
