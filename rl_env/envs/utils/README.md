# Jupyter Notebook Replay System

This directory contains tools for replaying Jupyter notebooks cell by cell through a remote service endpoint. The system consists of a core library (`replay_notebook.py`) and a command-line interface (`replay_cli.py`).

## Overview

The replay system allows you to:

- Parse Jupyter notebook (.ipynb) files and extract cells
- Initialize remote sandbox environments
- Execute notebook cells sequentially via HTTP service endpoints
- Handle cell execution with proper error handling and logging
- Verify execution results against golden outputs

## Files

### `replay_notebook.py` - Core Library

The main library module that provides programmatic access to notebook replay functionality.

#### Key Functions

- **`parse_notebook(notebook_path)`**: Parse .ipynb files and extract cells with metadata
- **`init_sandbox(client, run_id, task_id)`**: Initialize a remote sandbox environment
- **`execute_cell(client, run_id, task_id, cell_content)`**: Execute a single notebook cell
- **`replay_notebook(task_id, instance_id, ...)`**: Main function to replay an entire notebook

#### Configuration

- **Base URL**: `https://fairies--sheet-leader-env`
- **GCS Bucket**: `shortcut_bg_task`
- **Verification API**: `https://shortcut-staging--shortcut-runner-benchmark-api.modal.run`

### `replay_cli.py` - Command Line Interface

A user-friendly CLI tool that wraps the core library functionality.

## Installation & Setup

Ensure you have the required dependencies:

```bash
pip install httpx google-cloud-storage
```

## Usage

### Command Line Interface

#### Basic Usage

```bash
# Replay entire notebook with defaults
uv run python -m rl_env.envs.utils.replay_cli

# Replay with custom task and instance IDs
uv run python -m rl_env.envs.utils.replay_cli --task-id my_task --instance-id my_instance
```

#### Advanced Usage

```bash
# Replay specific cell range (cells 0-5)
uv run python -m rl_env.envs.utils.replay_cli --task-id my_task --instance-id my_instance --start 0 --end 5

# Include markdown cells in replay
uv run python -m rl_env.envs.utils.replay_cli --task-id my_task --instance-id my_instance --include-markdown

# Custom run ID and timeout
uv run python -m rl_env.envs.utils.replay_cli --task-id my_task --instance-id my_instance --run-id custom_run --timeout 600

# Verify the run against golden output
uv run python -m rl_env.envs.utils.replay_cli --task-id my_task --instance-id my_instance --verify

# Use custom notebook file
uv run python -m rl_env.envs.utils.replay_cli --task-id my_task --instance-id my_instance --notebook /path/to/notebook.ipynb
```

#### CLI Arguments

| Argument             | Default                   | Description                                           |
| -------------------- | ------------------------- | ----------------------------------------------------- |
| `--task-id`          | `Task_3`                  | Task identifier                                       |
| `--instance-id`      | `test_imports_1758820801` | Instance identifier                                   |
| `--notebook`         | None                      | Path to .ipynb file (auto-downloaded if not provided) |
| `--run-id`           | Auto-generated            | Custom run identifier                                 |
| `--start`            | `0`                       | Starting cell index (0-based)                         |
| `--end`              | Last cell                 | Ending cell index (inclusive)                         |
| `--include-markdown` | False                     | Include markdown cells in execution                   |
| `--timeout`          | `300`                     | HTTP timeout in seconds                               |
| `--verify`           | False                     | Verify run against golden output                      |

### Python API

```python
from pathlib import Path
from rl_env.envs.utils.replay_notebook import replay_notebook

# Basic replay
run_id = replay_notebook(
    task_id="Task_3",
    instance_id="test_imports_1758820801"
)

# Advanced replay with custom parameters
run_id = replay_notebook(
    task_id="my_task",
    instance_id="my_instance",
    notebook_path=Path("my_notebook.ipynb"),
    run_id="custom_run_id",
    start_cell=0,
    end_cell=10,
    skip_markdown=False,
    timeout=600,
    verify=True
)

if run_id:
    print(f"Replay successful! Run ID: {run_id}")
else:
    print("Replay failed")
```

## Workflow

1. **Notebook Parsing**: The system parses the .ipynb file and extracts all cells with their metadata
2. **Sandbox Initialization**: A remote sandbox environment is initialized with the specified task and run IDs
3. **Cell Execution**: Each cell is executed sequentially via HTTP POST requests
4. **Error Handling**: Failed cells are logged but don't stop the overall execution
5. **Cleanup**: The sandbox is properly terminated after execution
6. **Verification** (optional): Results are verified against golden outputs

## Error Handling

- **Network Errors**: HTTP timeouts and connection issues are caught and reported
- **Cell Execution Errors**: Individual cell failures don't stop the overall replay
- **Parsing Errors**: Invalid notebook files are handled gracefully
- **Sandbox Issues**: Initialization and termination failures are logged

## GCS Integration

The system integrates with Google Cloud Storage for:

- Downloading notebook files if not provided locally
- Storing execution outputs
- Retrieving golden reference files for verification

## Verification

When `--verify` is used, the system:

1. Downloads the execution output from GCS
2. Compares it against the golden reference file
3. Reports verification results via the verification API

## Dependencies

- `httpx`: HTTP client for API requests
- `google-cloud-storage`: GCS integration
- `pathlib`: File path handling
- Standard library modules: `json`, `time`, `argparse`

## Environment Variables

Ensure your environment has proper GCP authentication configured for GCS access.

# How to replay notebook for orchestrators

## Find the task ID for your notebook

In the first cell of your notebook, find `user_query`, and select a segment of it.

Then use the following command to find out the corresponding `task_id` for the user_query, you will need it.

```bash
ocean tasks --filter "user_query LIKE '%{USER_QUERY_SEGMENT}%'" --limit 10 --format json
```

for example, your may know user queries look like `You are a financial analyst supporting an upcoming management review of our financials`, but you don't know what task_id has this user prompts, you can do

```bash
ocean tasks --filter "user_query LIKE '%You are a financial analyst supporting an upcoming management review of our financials%'" --limit 10 --format json
```

## Replay your notebook

once you have your `task_id`, and you have your notebook at hands, you can replay your notebook and get a verification score of the final results.

```bash
uv run python -m rl_env.envs.utils.replay_cli --task-id $TASK_ID \
 --notebook $IPYNB_PATH \
 --verify \
 --start 1
```

if you only want to replay a part of it, you can add `--end N` to play until the `N`th cell.

```bash
uv run python -m rl_env.envs.utils.replay_cli --task-id 62ce1abd_13bd_4589_8abb_186b67881718 \
 --notebook /Users/feitongyang/Altera/longcut/downloads/Task_3/notebook_0199789a-bba0-76e1-8d10-59b09598db30.ipynb \
 --verify \
 --start 1 \
 --end 10
```

## Wait for the results

after your replay, you should see a result of this replay.

## Check your replay notebook

you can download the version of the replay by using

```bash
uv run rl_env/envs/utils/download_notebook.py $TASK_ID $REPLAY_RUN_ID
```
