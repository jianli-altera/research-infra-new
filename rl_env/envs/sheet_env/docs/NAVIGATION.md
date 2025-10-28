# Quick Navigation for AI Agents

> This is a lightweight lookup table for AI assistants. Humans should use [INDEX.md](INDEX.md) instead.

## Source Code Locations

| Component | File Path | Class/Function |
|-----------|-----------|----------------|
| Main environment | `sheet_env_sdk/env.py` | `SpreadsheetEnv` |
| Agent client | `sheet_env_sdk/clients/agent_client.py` | `AgentClient` |
| Session client | `sheet_env_sdk/clients/session_client.py` | `SheetSessionClient` |
| Benchmark client | `sheet_env_sdk/clients/benchmark_client.py` | `BenchmarkClient` |
| Verification client | `sheet_env_sdk/clients/verification_client.py` | `VerificationClient` |
| Models | `sheet_env_sdk/models.py` | Pydantic models |
| Config | `sheet_env_sdk/config.py` | `Config` class |
| Exceptions | `sheet_env_sdk/exceptions.py` | Error types |

## Documentation Locations

| Topic | File Path |
|-------|-----------|
| Getting started | `docs/quickstart.md` |
| Complete guide | `docs/user_guide.md` |
| API reference | `docs/api_reference.md` |
| Client APIs | `docs/clients/*.md` |
| Testing | `docs/TESTING.md` |
| Design decisions | `docs/contributing/design-decisions/` |

## Example Locations

| Use Case | File Path |
|----------|-----------|
| Basic execution | `examples/clients/workflows/basic_code_execution.py` |
| Task workflow | `examples/clients/workflows/task_based_workflow.py` |
| Complete workflow | `examples/clients/workflows/complete_task_workflow.py` |
| Checkpoint management | `examples/clients/agent/checkpoint_management.py` |
| Batch tasks | `examples/clients/benchmark/fetch_multiple.py` |
| Verification | `examples/clients/verification/basic_usage.py` |

## Common Patterns

### Create and use environment
**See:** `docs/quickstart.md`, `examples/clients/workflows/basic_code_execution.py`

```python
async with SpreadsheetEnv(initial_file_path="file.xlsx") as env:
    await env.setup()
    result = await env.execute_code(code)
    await env.teardown()
```

### Execute code
**See:** `docs/user_guide.md#reading-and-writing-data`, `sheet_env_sdk/env.py:execute_code`

```python
result = await env.execute_code("""
    async function execute() {
        const sheet = await workbook.getActiveSheet();
        await sheet.getCell('A1').setValue('Hello');
        return 'success';
    }
""")
```

### Work with tasks
**See:** `docs/user_guide.md#working-with-tasks`, `examples/clients/workflows/task_based_workflow.py`

```python
env, task = await SpreadsheetEnv.from_task("task-001")
await env.setup()
# ... solve task ...
await env.teardown()
```

### Verify outputs
**See:** `docs/user_guide.md#verification-workflows`, `sheet_env_sdk/env.py:verify_with_bytes`

```python
checkpoint_bytes = await env.get_checkpoint(env.tool_call_sequence[-1])
result = await env.verify_with_bytes("task-001", checkpoint_bytes)
```

## Troubleshooting Locations

| Error/Issue | See |
|-------------|-----|
| SessionError | `docs/user_guide.md#session-not-ready` |
| ExecutionError | `docs/user_guide.md#code-execution-timeout` |
| VerificationError | `docs/user_guide.md#verification-fails` |
| NetworkError | `docs/user_guide.md#network-errors` |
| Session not ready | `docs/user_guide.md#session-not-ready` |
| Code timeout | `docs/user_guide.md#code-execution-timeout` |
| Verification fails | `docs/user_guide.md#verification-fails` |

## Quick Reference

### Installation
```bash
pip install git+https://github.com/lyfegame/research-infra.git#subdirectory=rl_env/envs/sheet_env/sheet_env_sdk
```

### Main Methods
- `SpreadsheetEnv.setup()` - Initialize session
- `SpreadsheetEnv.execute_code(code)` - Run JavaScript
- `SpreadsheetEnv.get_checkpoint(id)` - Download checkpoint
- `SpreadsheetEnv.restore_checkpoint(id)` - Restore state
- `SpreadsheetEnv.verify_with_bytes(task_id, bytes)` - Verify output
- `SpreadsheetEnv.teardown()` - Clean up session
- `SpreadsheetEnv.from_task(task_id)` - Create from task (class method)

### File Structure
```
rl_env/envs/sheet_env/
├── README.md                  # Overview
├── docs/
│   ├── INDEX.md              # Navigation hub
│   ├── NAVIGATION.md         # This file
│   ├── quickstart.md         # Getting started
│   ├── user_guide.md         # Complete guide
│   ├── api_reference.md      # API docs
│   ├── clients/              # Client docs
│   └── contributing/
│       └── design-decisions/ # Design docs
├── sheet_env_sdk/            # Source code
│   ├── env.py               # Main class
│   ├── clients/             # Client classes
│   ├── models.py            # Data models
│   ├── config.py            # Configuration
│   └── exceptions.py        # Errors
├── examples/                 # Working examples
│   └── clients/
│       ├── workflows/       # Complete workflows
│       ├── agent/           # Agent examples
│       ├── benchmark/       # Benchmark examples
│       └── verification/    # Verification examples
└── tests/                   # Tests
    ├── unit/               # Unit tests
    └── integration/        # Integration tests
```
