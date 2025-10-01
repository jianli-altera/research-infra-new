# Orchestrator Replay

A comprehensive tool for managing orchestrator replay sessions, running notebook replays, and downloading artifacts. Available as both a Python library and a CLI tool.

## Table of Contents

- [Installation](#installation)
- [CLI Usage](#cli-usage)
  - [Session Management](#session-management)
  - [Running Notebooks](#running-notebooks)
  - [Downloading Artifacts](#downloading-artifacts)
- [Library Usage](#library-usage)
- [Architecture](#architecture)
- [Examples](#examples)

## Installation

Install using uv (from the workspace root):

```bash
uv pip install -e tools/
```

This will install the `orch-replay` CLI command and make the library available for import.

## CLI Usage

The CLI is organized into three main subcommands:

### Session Management

Start, stop, and monitor replay sessions without running notebooks. Useful when session initialization takes a long time.

**Understanding Sessions:**

- A session is uniquely identified by combining `task_id` and `run_id`
- Session ID format: `{task_id}_{run_id}`
- Sessions persist until explicitly stopped or timeout

#### Start a Session

```bash
# Start with auto-generated run ID
orch-replay session start <task_id>

# Start with custom run ID
orch-replay session start <task_id> --run-id my_custom_run

# Adjust timeout
orch-replay session start <task_id> --timeout 600
```

**Example:**

```bash
orch-replay session start 62ce1abd_13bd_4589_8abb_186b67881718
# Output will show: Session ID: 62ce1abd_13bd_4589_8abb_186b67881718_session_...
```

#### Check Session Status

```bash
orch-replay session status <task_id> <run_id>
```

**Example:**

```bash
orch-replay session status 62ce1abd_13bd_4589_8abb_186b67881718 my_run_id
# Shows: exists, is_setup, cells_executed, etc.
```

#### Stop a Session

```bash
orch-replay session stop <task_id> <run_id>
```

**Example:**

```bash
orch-replay session stop 62ce1abd_13bd_4589_8abb_186b67881718 session_62ce1abd_13bd_4589_8abb_186b67881718_1759220000
```

### Running Notebooks

Replay notebooks with flexible session management.

```bash
orch-replay run notebook <task_id> <notebook_path> [OPTIONS]
```

**Options:**

- `--run-id TEXT`: Custom run ID (auto-generated if not provided)
- `--start INTEGER`: Starting cell index, 0-based (default: 0)
- `--end INTEGER`: Ending cell index, inclusive (default: last cell)
- `--include-markdown`: Include markdown cells in execution (default: skip)
- `--timeout INTEGER`: HTTP timeout in seconds (default: 300)
- `--use-existing-session`: Use existing session (skip init and cleanup)
- `--no-cleanup`: Don't cleanup session after completion (keep it alive)

**Session Management Modes:**

| Mode                         | Flags                    | Use Case                           |
| ---------------------------- | ------------------------ | ---------------------------------- |
| **One-off replay** (default) | None                     | Quick replay, auto cleanup         |
| **Use existing session**     | `--use-existing-session` | Fast iteration on existing session |
| **Keep session alive**       | `--no-cleanup`           | Start session, keep for future use |

**Examples:**

```bash
# One-off replay (default) - creates session, runs, cleans up
orch-replay run notebook my_task ./notebook.ipynb

# Use existing session for fast iteration
orch-replay session start my_task --run-id my_run
orch-replay run notebook my_task ./notebook.ipynb --run-id my_run --use-existing-session
orch-replay run notebook my_task ./another.ipynb --run-id my_run --use-existing-session
orch-replay session stop my_task my_run

# Start session and keep it alive for future use
orch-replay run notebook my_task ./notebook.ipynb --no-cleanup --run-id my_run
# Session is still active, can be reused or stopped later
orch-replay session status my_task my_run
orch-replay session stop my_task my_run

# Replay specific cell range
orch-replay run notebook 62ce1abd ./notebook.ipynb --start 1 --end 10

# Verify results after replay
orch-replay run verify 62ce1abd replay_run_id_123
```

### Verifying Results

Verify a completed notebook run against golden output.

```bash
orch-replay run verify <task_id> <run_id> [OPTIONS]
```

**Options:**

- `--wait-seconds INTEGER`: Max seconds to wait for verification (default: 100)

**Example:**

```bash
# After running a notebook
orch-replay run notebook my_task ./notebook.ipynb --run-id my_run

# Verify the results
orch-replay run verify my_task my_run

# With longer wait time
orch-replay run verify my_task my_run --wait-seconds 200
```

### Downloading Artifacts

Download notebook files and run files from Modal volumes and GCS.

This command downloads both:

1. Notebooks from Modal volumes
2. Run files from GCS (Initial.xlsx, golden_Final.xlsx, output.xlsx)

```bash
orch-replay artifact download <task_id> <run_id> [OPTIONS]
```

**Options:**

- `--output-dir PATH`: Output directory for downloads (default: `./downloads`)

**Example:**

```bash
# Download to default ./downloads directory
# This will download notebooks AND run files (Excel files for verification)
orch-replay artifact download 62ce1abd_13bd_4589_8abb_186b67881718 replay_123456

# Download to custom directory
orch-replay artifact download my_task my_run --output-dir ./my_artifacts
```

**What gets downloaded:**

- Notebooks: `./downloads/{task_id}/{run_id}/notebooks/`
- Run files: `./downloads/runs/{run_id}/` (Initial.xlsx, golden_Final.xlsx, output.xlsx)

### Getting Help

```bash
# General help
orch-replay --help

# Help for specific subcommands
orch-replay session --help
orch-replay run --help
orch-replay artifact --help

# Help for specific commands
orch-replay session start --help
orch-replay session status --help
orch-replay run notebook --help
```

## Library Usage

The library can be imported and used programmatically in Python:

### Session Management

```python
import httpx
from orchestrator_replay import (
    init_sandbox,
    cleanup_sandbox,
    execute_cell,
    get_sandbox_status,
    get_session_id
)

# Get the session ID from task_id and run_id
task_id = "my_task"
run_id = "my_run"
session_id = get_session_id(task_id, run_id)
print(f"Session ID: {session_id}")  # Output: my_task_my_run

# Initialize a sandbox
with httpx.Client(timeout=300) as client:
    result = init_sandbox(client, run_id=run_id, task_id=task_id)

    if result["success"]:
        print(f"Sandbox initialized! Session: {result['session_id']}")

        # Check session status
        status = get_sandbox_status(client, run_id=run_id, task_id=task_id)
        print(f"Cells executed: {status['cells_executed']}")

        # Execute a cell
        cell_result = execute_cell(
            client,
            run_id=run_id,
            task_id=task_id,
            cell_content="print('Hello, world!')"
        )

        # Cleanup
        output_file = cleanup_sandbox(client, run_id=run_id, task_id=task_id)
```

### Notebook Replay

```python
from pathlib import Path
from orchestrator_replay import replay_notebook

# One-off replay (default) - creates session, runs, cleans up
run_id = replay_notebook(
    task_id="my_task",
    run_id="my_run_123",
    notebook_path=Path("./notebook.ipynb")
)

# Use existing session for fast iteration
run_id = replay_notebook(
    task_id="my_task",
    run_id="my_run_123",
    notebook_path=Path("./notebook.ipynb"),
    init_session=False,      # Don't create new session
    cleanup_session=False     # Don't cleanup after
)

# Start session and keep it alive
run_id = replay_notebook(
    task_id="my_task",
    run_id="my_run_123",
    notebook_path=Path("./notebook.ipynb"),
    init_session=True,        # Create new session
    cleanup_session=False     # But keep it alive
)

# Advanced replay with all options
run_id = replay_notebook(
    task_id="my_task",
    run_id="my_run_123",
    notebook_path=Path("./notebook.ipynb"),
    start_cell=1,
    end_cell=10,
    skip_markdown=False,
    timeout=600,
    init_session=True,        # Session lifecycle control
    cleanup_session=True
)

if run_id:
    print(f"Replay successful! Run ID: {run_id}")

    # Verify results separately
    from orchestrator_replay import verify_run
    verify_run(f"rlenv/test/{task_id}/{run_id}/output.xlsx", task_id)
else:
    print("Replay failed")
```

### Parsing Notebooks

```python
from pathlib import Path
from orchestrator_replay import parse_notebook

# Parse notebook and get cells
cells = parse_notebook(Path("./notebook.ipynb"))

for cell in cells:
    print(f"Cell {cell['index']}: {cell['cell_type']}")
    print(f"Content: {cell['content'][:100]}...")
```

### Downloading Artifacts

```python
from orchestrator_replay import download_notebook, download_run_files

# Download notebooks from Modal volumes
notebook_path = download_notebook(
    task_id="my_task",
    run_id="my_run",
    local_dir="./downloads"
)
print(f"Notebooks downloaded to: {notebook_path}")

# Download run files from GCS (Initial.xlsx, golden_Final.xlsx, output.xlsx)
run_files_path = download_run_files(
    run_id="my_run",
    task_id="my_task",
    root="./downloads"
)
print(f"Run files downloaded to: {run_files_path}")
```

## Architecture

The library is structured for clean separation between library code and CLI:

```
tools/orchestrator_replay/
├── __init__.py              # Library exports
├── session.py               # Session management (init, cleanup, execute)
├── notebook.py              # Notebook parsing and replay logic
├── artifact.py              # Artifact downloads (Modal volumes + GCS)
├── README.md                # This file
└── cli/                     # CLI-only code
    ├── __init__.py
    ├── __main__.py          # Entry point for python -m
    └── commands.py          # Typer CLI commands
```

**Design Principles:**

- **Library-first**: Core functionality is in library modules, not in CLI
- **Clean separation**: CLI code is isolated in the `cli/` directory
- **Dual-use**: Can be used as both a library and a CLI tool
- **Type hints**: Full type annotations for better IDE support
- **Composable**: Functions can be composed for custom workflows

## Examples

### Complete Workflow Examples

**One-off Quick Replay:**

```bash
# 1. Find your task ID (using ocean CLI)
ocean tasks --filter "user_query LIKE '%financial analyst%'" --limit 10 --format json

# 2. Download artifacts (notebooks + run files)
orch-replay artifact download Task_3 test_imports_1758820801

# 3. One-off replay (auto creates and cleans up session)
orch-replay run notebook 62ce1abd \
  ./downloads/Task_3/test_imports_1758820801/notebooks/main.ipynb \
  --start 1 --run-id my_run

# 4. Verify the results
orch-replay run verify 62ce1abd my_run

# 5. Download the replay results
orch-replay artifact download 62ce1abd replay_123456
```

**Fast Iteration with Reusable Session:**

```bash
# 1. Start a session once (takes time)
orch-replay session start my_task --run-id dev_session

# 2. Iterate quickly - run multiple times on same session
orch-replay run notebook my_task ./notebook_v1.ipynb \
  --run-id dev_session --use-existing-session

orch-replay run notebook my_task ./notebook_v2.ipynb \
  --run-id dev_session --use-existing-session --start 5

orch-replay run notebook my_task ./notebook_v3.ipynb \
  --run-id dev_session --use-existing-session

# 3. Check session status
orch-replay session status my_task dev_session

# 4. Clean up when done
orch-replay session stop my_task dev_session
```

**Debugging Workflow:**

```bash
# 1. Start session and run partial notebook
orch-replay run notebook my_task ./debug.ipynb \
  --no-cleanup --run-id debug_001 --start 0 --end 5

# 2. Session is still active - check status
orch-replay session status my_task debug_001

# 3. Continue from where you left off
orch-replay run notebook my_task ./debug.ipynb \
  --run-id debug_001 --use-existing-session --start 6 --end 10

# 4. Stop when done
orch-replay session stop my_task debug_001
```

### Library Workflow Examples

**Fast Iteration Pattern:**

```python
from pathlib import Path
from orchestrator_replay import replay_notebook, get_session_id

task_id = "my_task"
run_id = "dev_session_001"
session_id = get_session_id(task_id, run_id)

# Start session once
print(f"Starting session: {session_id}")
replay_notebook(
    task_id=task_id,
    run_id=run_id,
    notebook_path=Path("./setup.ipynb"),
    init_session=True,      # Create session
    cleanup_session=False   # Keep it alive
)

# Iterate quickly - reuse session
for notebook in ["test_v1.ipynb", "test_v2.ipynb", "test_v3.ipynb"]:
    print(f"Running {notebook} on session {session_id}")
    replay_notebook(
        task_id=task_id,
        run_id=run_id,
        notebook_path=Path(notebook),
        init_session=False,     # Use existing
        cleanup_session=False   # Keep alive
    )

# Cleanup when done
import httpx
from orchestrator_replay import cleanup_sandbox

with httpx.Client(timeout=300) as client:
    cleanup_sandbox(client, run_id, task_id)
```

**Custom Cell Execution:**

```python
from pathlib import Path
import httpx
from orchestrator_replay import (
    init_sandbox,
    cleanup_sandbox,
    execute_cell,
    parse_notebook,
    get_session_id
)

# Custom workflow: parse notebook and execute cells with custom logic
task_id = "my_task"
run_id = "my_run_123"
notebook_path = Path("./notebook.ipynb")

cells = parse_notebook(notebook_path)

with httpx.Client(timeout=300) as client:
    # Initialize sandbox
    init_result = init_sandbox(client, run_id, task_id)
    print(f"Session: {init_result['session_id']}")

    if init_result["success"]:
        # Execute only code cells that don't contain "skip"
        for cell in cells:
            if cell["cell_type"] == "code" and "skip" not in cell["content"]:
                result = execute_cell(
                    client,
                    run_id,
                    task_id,
                    cell["content"]
                )
                print(f"Cell {cell['index']}: {result['success']}")

        # Cleanup
        cleanup_sandbox(client, run_id, task_id)
```

## Configuration

### Environment Variables

Ensure your environment has proper GCP authentication configured for GCS access:

```bash
export GOOGLE_APPLICATION_CREDENTIALS=/path/to/credentials.json
```

### Service Endpoints

The library connects to:

- **Sandbox API**: `https://fairies-training2--test-app-*.modal.run`
- **Verification API**: `https://shortcut-staging--shortcut-runner-benchmark-api.modal.run`

### GCS Configuration

- **Bucket**: `shortcut_bg_task`
- **Task Prefix**: `benchmarks/ten_tests`
- **Results Path**: `rlenv/test/{task_id}/{run_id}/`

### Download Locations

When using `orch-replay artifact download`:

- Notebooks: `{output_dir}/{task_id}/{run_id}/notebooks/`
- Run files: `{output_dir}/runs/{run_id}/` (contains Initial.xlsx, golden_Final.xlsx, output.xlsx)

## Troubleshooting

### Session Timeout

If sessions are timing out, increase the timeout:

```bash
orch-replay run notebook my_task ./notebook.ipynb --timeout 600
```

### Verification Failures

If verification fails, ensure:

1. The output file was generated successfully
2. The task has a golden reference file
3. GCS credentials are properly configured

### Import Errors

If you get import errors, make sure you've installed the package:

```bash
uv pip install -e tools/
```

## Future Enhancements

Planned features:

- Session expiration and auto-stop
- Interactive replay mode (step-by-step)
- Progress bars for long-running replays
- Session listing and management
- Artifact filtering and selective downloads

## Contributing

When adding new features:

1. Add core logic to library modules (`session.py`, `notebook.py`, `artifact.py`)
2. Add CLI commands to `cli/commands.py`
3. Update `__init__.py` exports
4. Add tests and documentation
5. Keep library and CLI code separate
