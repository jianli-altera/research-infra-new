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

**[basic_code_execution.py](../../examples/clients/workflows/basic_code_execution.py)** - Demonstrates the simplest workflow:
- Create a spreadsheet session
- Execute JavaScript code to write "Hello World" to a cell
- Check execution status
- Clean up resources

### 2. Task-Based Workflow

**[task_based_workflow.py](../../examples/clients/workflows/task_based_workflow.py)** - Demonstrates a complete task workflow:
- Fetch a task definition from the benchmark service
- Create a session with the task's initial file
- Execute solution code
- Get the output checkpoint
- Verify the output against the golden file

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

All examples use these default service URLs and bearer token. These are configurable constants at the top of each example file.

### Custom Configuration

To use custom service URLs or tokens, simply modify the configuration constants at the top of any example file.

## Common Workflows

### Complete Task Workflow

1. **Fetch task** - Use `BenchmarkClient` to get task definition
2. **Create session** - Use `SheetSessionClient` to initialize environment
3. **Execute solution** - Use `AgentClient` to run code
4. **Get output** - Download checkpoint from agent
5. **Verify** - Use `VerificationClient` to check correctness
6. **Clean up** - Delete session

See [complete_task_workflow.py](../../examples/clients/workflows/complete_task_workflow.py) for a full runnable example.

### Checkpoint Management

1. **Execute code** - Creates checkpoint automatically
2. **Save important states** - Download checkpoints with `get_checkpoint()`
3. **Restore if needed** - Use `restore_checkpoint()` to revert
4. **Branch workflows** - Restore to earlier checkpoint and try different approach

See [checkpoint_management.py](../../examples/clients/agent/checkpoint_management.py) for a runnable example.

### Batch Processing

1. **Fetch tasks** - Load multiple task definitions concurrently
2. **Create sessions** - Initialize multiple sessions in parallel
3. **Execute solutions** - Run agent code for each task
4. **Verify all** - Batch verify outputs
5. **Analyze results** - Aggregate scores and success rates

See [fetch_multiple.py](../../examples/clients/benchmark/fetch_multiple.py) and [batch.py](../../examples/clients/verification/batch.py) for runnable examples.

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
- `ExecutionError` - Code execution failures (timeout, runtime errors)
- `NetworkError` - HTTP/network failures
- `VerificationError` - Verification service failures

See individual client documentation for specific error handling patterns.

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
