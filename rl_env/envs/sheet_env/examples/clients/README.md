# Sheet Environment SDK - Client Examples

This directory contains runnable examples for the Sheet Environment SDK clients, organized by client type.

## Directory Structure

```
examples/clients/
├── agent/              # AgentClient examples
├── session/            # SheetSessionClient examples
├── benchmark/          # BenchmarkClient examples
├── verification/       # VerificationClient examples
└── workflows/          # Complete end-to-end workflows
```

## Quick Start

All examples are fully functional Python scripts. Each example has configuration constants at the top that you can easily modify:

```python
# Configuration - modify these to use different services
BASE_URL = "https://..."
from getpass import getuser
BEARER_TOKEN = getuser()
TASK_ID = "task-001"
```

To run an example:

```bash
cd rl_env/envs/sheet_env/examples/clients
python agent/basic_execution.py
```

## Workflows

Complete end-to-end examples demonstrating full workflows:

| Example | Description |
|---------|-------------|
| **[basic_code_execution.py](./workflows/basic_code_execution.py)** | Simple workflow: create session, execute code, cleanup |
| **[task_based_workflow.py](./workflows/task_based_workflow.py)** | Fetch task, create session, execute, verify |
| **[complete_task_workflow.py](./workflows/complete_task_workflow.py)** | Full workflow with all steps including annotation |

## AgentClient Examples

Execute JavaScript code in spreadsheet environments:

| Example | Description |
|---------|-------------|
| **[basic_execution.py](./agent/basic_execution.py)** | Basic code execution with session setup |
| **[checkpoint_management.py](./agent/checkpoint_management.py)** | Save and restore checkpoints |
| **[with_validation.py](./agent/with_validation.py)** | Execute code with input validation |

**Configuration options:**
- `AGENT_BASE_URL` - Agent service URL
- `SESSION_BASE_URL` - Session service URL
- `SESSION_ID` - Unique session identifier
- `TIMEOUT_SECONDS` - Execution timeout

## SheetSessionClient Examples

Manage spreadsheet sessions:

| Example | Description |
|---------|-------------|
| **[basic_usage.py](./session/basic_usage.py)** | Create, wait for, and delete sessions |
| **[with_task_file.py](./session/with_task_file.py)** | Load a task file into a session |
| **[batch_management.py](./session/batch_management.py)** | Manage multiple sessions concurrently |

**Configuration options:**
- `SESSION_BASE_URL` - Session service URL
- `SESSION_ID` - Unique session identifier
- `SPREADSHEET_TYPE` - "spreadjs" or "excel"
- `INIT_FILE_URL` - Optional initial file URL
- `NUM_SESSIONS` - Number of sessions for batch example

## BenchmarkClient Examples

Fetch task definitions and files:

| Example | Description |
|---------|-------------|
| **[basic_usage.py](./benchmark/basic_usage.py)** | Fetch task definitions and file URLs |
| **[download_files.py](./benchmark/download_files.py)** | Download task files to local disk |
| **[fetch_multiple.py](./benchmark/fetch_multiple.py)** | Fetch multiple tasks concurrently |

**Configuration options:**
- `BENCHMARK_BASE_URL` - Benchmark service URL
- `TASK_ID` - Task identifier to fetch
- `TASK_ID_START`, `TASK_ID_END` - Range for batch fetch
- `OUTPUT_DIR` - Directory for downloaded files

## VerificationClient Examples

Verify spreadsheet outputs against golden files:

| Example | Description |
|---------|-------------|
| **[basic_usage.py](./verification/basic_usage.py)** | Basic output verification |
| **[with_annotation.py](./verification/with_annotation.py)** | Generate annotated files with differences |
| **[with_checkpoint.py](./verification/with_checkpoint.py)** | Verify checkpoint from agent (in-memory) |
| **[batch.py](./verification/batch.py)** | Verify multiple tasks concurrently |

**Configuration options:**
- `VERIFICATION_BASE_URL` - Verification service URL
- `TASK_ID` - Task to verify against
- `OUTPUT_FILE` - File to verify
- `ANNOTATED_FILE` - Output path for annotated file
- `TASKS_TO_VERIFY` - List of tasks for batch verification

## Common Configuration

All examples use these default service URLs:

```python
SESSION_BASE_URL = "https://fairies-training2--spreadsheet-session-api-session-api.modal.run"
AGENT_BASE_URL = "https://fairies-training2--agent-proxy-agent-proxy-api.modal.run"
BENCHMARK_BASE_URL = "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run"
VERIFICATION_BASE_URL = "https://shortcut-longdev--prod-verification-api-verification-api.modal.run"
from getpass import getuser
BEARER_TOKEN = getuser()
```

To use custom URLs or tokens, simply modify the constants at the top of each example file.

## Prerequisites

Before running these examples:

1. **Install the SDK:**
   ```bash
   pip install git+https://github.com/lyfegame/research-infra.git#subdirectory=rl_env/envs/sheet_env/sheet_env_sdk
   ```

2. **Ensure service access** - You need access to the service URLs configured in the examples

3. **For verification examples** - You'll need valid task IDs and output files

## Customization Tips

### Change task ID
```python
TASK_ID = "task-042"  # Change to your task
```

### Use different session type
```python
SPREADSHEET_TYPE = "excel"  # Instead of "spreadjs"
```

### Save files to different location
```python
OUTPUT_DIR = "/path/to/your/outputs"
CHECKPOINT_FILE = "/path/to/checkpoint.xlsx"
```

### Adjust timeouts
```python
TIMEOUT_SECONDS = 300  # 5 minutes instead of default
```

## Documentation

For detailed API documentation, see:

- [AgentClient Documentation](../../docs/clients/agent_client.md)
- [SheetSessionClient Documentation](../../docs/clients/session_client.md)
- [BenchmarkClient Documentation](../../docs/clients/benchmark_client.md)
- [VerificationClient Documentation](../../docs/clients/verification_client.md)
- [Complete Client Documentation](../../docs/clients/README.md)

## Troubleshooting

### Session not becoming ready
- Increase `TIMEOUT_SECONDS` in session examples
- Check if `INIT_FILE_URL` is accessible
- Verify bearer token is correct

### Code execution timeout
- Increase `TIMEOUT_SECONDS` in agent examples
- Check JavaScript code for infinite loops
- Break work into smaller operations

### Verification fails
- Ensure `OUTPUT_FILE` exists and is valid
- Check `TASK_ID` is correct
- Review annotated file for differences

### HTTP errors
- Verify service URLs are accessible
- Check bearer token is valid
- Check network connectivity
