# Spreadsheet Environment SDK

> 📍 **You are here:** Main README
> **Next steps:** [Quick Start](docs/quickstart.md) | [Full Documentation](docs/INDEX.md)

A standalone Python SDK for interacting with spreadsheet environments through multiple backend services.

## 📍 Where to Find Things

- **Getting Started**: README.md → [docs/quickstart.md](docs/quickstart.md) → [docs/user_guide.md](docs/user_guide.md)
- **API Reference**: [docs/api_reference.md](docs/api_reference.md) + [docs/clients/](docs/clients/)
- **Examples**: [examples/clients/](examples/clients/) (organized by client type)
- **Design Docs**: [docs/contributing/design-decisions/](docs/contributing/design-decisions/)
- **Tests**: [tests/unit/](tests/unit/) and [tests/integration/](tests/integration/)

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

**Requirements:** Python 3.8+, httpx, pydantic, aiofiles

## Quick Start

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

**Next:** See [Quick Start Guide](docs/quickstart.md) for more examples.

## Key Features

- **Session Management** - Create and manage spreadsheet sessions
- **Code Execution** - Execute JavaScript code on spreadsheets
- **Task Integration** - Work with benchmark tasks
- **Verification** - Verify outputs against golden files
- **Checkpoint Management** - Save and restore spreadsheet states

## Architecture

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

## Documentation

- **[Quick Start](docs/quickstart.md)** - Get started in 5 minutes
- **[User Guide](docs/user_guide.md)** - Complete usage guide with examples
- **[API Reference](docs/api_reference.md)** - Full API documentation
- **[Client APIs](docs/clients/)** - Individual client documentation
  - [AgentClient](docs/clients/agent-client.md) - Code execution and checkpoints
  - [SheetSessionClient](docs/clients/session-client.md) - Session management
  - [BenchmarkClient](docs/clients/benchmark-client.md) - Task definitions
  - [VerificationClient](docs/clients/verification-client.md) - Output verification

## Examples

See [examples/clients/](examples/clients/) for working examples:

- **[Basic Code Execution](examples/clients/workflows/basic_code_execution.py)** - Simplest workflow
- **[Task-Based Workflow](examples/clients/workflows/task_based_workflow.py)** - Working with benchmark tasks
- **[Complete Task Workflow](examples/clients/workflows/complete_task_workflow.py)** - Full task lifecycle with verification

## Development

### Running Tests

```bash
# Sync dependencies
uv sync --extra dev

# Run all tests
uv run --extra dev pytest rl_env/envs/sheet_env

# Run with coverage
uv run --extra dev pytest rl_env/envs/sheet_env --cov=sheet_env_sdk --cov-report=term-missing
```

See [TESTING.md](docs/TESTING.md) for more details.

## Common Workflows

### Work with Benchmark Tasks

```python
# Fetch task and create environment
env, task = await SpreadsheetEnv.from_task("task-001")
await env.setup()

# Solve the task
await env.execute_code(solution_code)

# Verify output
checkpoint_bytes = await env.get_checkpoint(env.tool_call_sequence[-1])
result = await env.verify_with_bytes("task-001", checkpoint_bytes)

print(f"Score: {result['score']}, Success: {result['success']}")

await env.teardown()
await env.close()
```

See [User Guide](docs/user_guide.md) for more workflows.

## Troubleshooting

See [User Guide - Troubleshooting](docs/user_guide.md#troubleshooting) for common issues and solutions.

## Contributing

See [Design Decisions](docs/contributing/design-decisions/) to understand the architecture and design philosophy.

## License

See LICENSE file in the repository root.
