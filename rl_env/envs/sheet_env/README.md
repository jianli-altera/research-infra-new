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
pip install git+https://github.com/lyfegame/research-infra.git#subdirectory=rl_env/envs/sheet_env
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
DEFAULT_SESSION_URL = "https://fairies-training2--spreadsheet-session-api-session-api.modal.run"
DEFAULT_AGENT_URL = "https://fairies-training2--agent-proxy-agent-proxy-api.modal.run"
DEFAULT_BENCHMARK_URL = "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run"
DEFAULT_VERIFICATION_URL = "https://shortcut-longdev--prod-verification-api-verification-api.modal.run"
DEFAULT_API_URL = "https://pr-403.shortcut.ai"  # Excel
DEFAULT_API_URL = "https://pr-sc-2442.shortcut.ai"  # SpreadJS
from getpass import getuser
ALLOWED_BEARER_TOKEN = getuser()
```

### Custom Configuration

```python
from sheet_env_sdk.config import Config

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

See [example_custom_sandbox_config.py](examples/example_custom_sandbox_config.py) for a complete example.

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
