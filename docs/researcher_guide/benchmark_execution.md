# Benchmark Execution

Benchmark runs execute tasks against an agent and collect outputs, traces, and verification scores.

## Start a Benchmark Run

Start a benchmark run with specified tags, target URL, and configuration.

**File**: `data/scripts/api/runs_start.py`

### Basic Usage

```bash
# Edit the script to configure parameters
# File: data/scripts/api/runs_start.py

# Configuration (lines 77-82)
TARGET_URL = "https://dev.tryshortcut.ai/?apiUrl=https://712.preview.fundamentalresearch.ai&useInterrupt=false"
REPEAT_COUNT = 4
TAGS = ["ssb_verified"]
MAX_CONCURRENT_SESSIONS = None  # Set to integer (e.g., 5) or None for unlimited

# Run the script
uv run -m data.scripts.api.runs_start
```

### Parameters (Edit in Script)

| Variable | Type | Required | Default | Description |
|----------|------|----------|---------|-------------|
| `TARGET_URL` | str | Yes | - | Base URL for benchmark execution |
| `REPEAT_COUNT` | int | No | 1 | Number of runs per task |
| `TAGS` | list[str] | Yes | - | Tags to filter which tasks to run |
| `MAX_CONCURRENT_SESSIONS` | int\|None | No | None | Limit concurrent sessions (None = unlimited) |

### Using the SDK Directly

```python
import asyncio
from data.src.core.benchmark_api.client import BenchmarkAPIClient
from data.src.core.benchmark_api.helpers import start_benchmark_run
from data.src.core.config import BENCHMARK_API_URL, DEFAULT_MODEL, SIMPLE_ACTION_AGENT_MODE

async def start_run():
    async with BenchmarkAPIClient(base_url=BENCHMARK_API_URL, auth_token="peter") as client:
        run_id = await start_benchmark_run(
            client=client,
            tags=["ssb_verified"],
            model=DEFAULT_MODEL,
            agent_mode=SIMPLE_ACTION_AGENT_MODE,
            target_url="https://dev.tryshortcut.ai",
            repeat_count=4,
            max_concurrent_sessions=None,
        )
        print(f"Started benchmark run: {run_id}")
        return run_id

run_id = asyncio.run(start_run())
```

### Expected Output

```
================================================================================
STARTING BENCHMARK RUN
================================================================================
Tags: ssb_verified
Target URL: https://dev.tryshortcut.ai/?apiUrl=https://712.preview.fundamentalresearch.ai
Repeat count: 4
Max concurrent sessions: unlimited
Auth user: peter
================================================================================
✓ Benchmark run started: benchmark_20251125_123456_abc123
================================================================================

Run ID: benchmark_20251125_123456_abc123

To monitor progress, use:
  uv run -m data.scripts.api.runs_download_outputs --run-id benchmark_20251125_123456_abc123
```

### Advanced: Start with Task IDs

You can also start a run with specific task IDs instead of tags:

```python
async def start_run_with_tasks():
    async with BenchmarkAPIClient(base_url=BENCHMARK_API_URL, auth_token="peter") as client:
        run_id = await start_benchmark_run(
            client=client,
            task_ids_dict={"task_001": 1, "task_002": 1, "task_003": 1},  # task_id: repeat_count
            model=DEFAULT_MODEL,
            agent_mode=SIMPLE_ACTION_AGENT_MODE,
            target_url="https://dev.tryshortcut.ai",
            repeat_count=1,  # This becomes default if not specified in task_ids_dict
        )
        return run_id
```

---

## Monitor Run Progress

Poll a benchmark run until it completes or stalls.

**File**: `data/src/core/utils/monitor.py`

### Basic Usage

```python
import asyncio
from data.src.core.benchmark_api.client import BenchmarkAPIClient
from data.src.core.utils.monitor import wait_for_run_completion
from data.src.core.config import BENCHMARK_API_URL

async def monitor_run(run_id: str):
    """Monitor a benchmark run until completion."""
    async with BenchmarkAPIClient(base_url=BENCHMARK_API_URL, auth_token="peter") as client:
        result = await wait_for_run_completion(
            run_id=run_id,
            api_client=client,
            poll_interval=30,  # Check every 30 seconds
        )
        print(f"Run completed: {result['status']}")
        print(f"Completed: {result['completed']}/{result['total']}")
        return result

# Usage
run_id = "benchmark_20251125_123456_abc123"
result = asyncio.run(monitor_run(run_id))
```

### Parameters

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `run_id` | str | Yes | - | Benchmark run identifier |
| `poll_interval` | int | No | 30 | Seconds between status checks |
| `api_client` | BenchmarkAPIClient | No | None | API client (creates one if not provided) |
| `warmup_seconds` | int | No | 420 | Time before checking for stalls (7 min) |
| `stall_timeout_seconds` | int | No | 240 | Time without progress before terminating (4 min) |
| `callback` | Callable | No | None | Optional callback function for progress updates |

### Expected Output

```
[INFO] Waiting for run benchmark_20251125_123456_abc123 to complete
[INFO] Poll interval: 30s
[INFO] Stall detection: 420s warmup, 240s timeout
[INFO] Run benchmark_20251125_123456_abc123: running - 5/50 completed | Warmup: 390s remaining
[INFO] Run benchmark_20251125_123456_abc123: running - 15/50 completed | Warmup: 360s remaining
[INFO] Run benchmark_20251125_123456_abc123: running - 30/50 completed | No progress for 45s (stall at 240s)
[INFO] Run benchmark_20251125_123456_abc123: running - 48/50 completed | No progress for 120s (stall at 240s)
[INFO] Run benchmark_20251125_123456_abc123: completed - 50/50 completed | No progress for 0s (stall at 240s)
[INFO] Run benchmark_20251125_123456_abc123 finished with status: completed
```

### With Progress Callback

```python
async def monitor_with_callback(run_id: str):
    """Monitor run with custom progress callback."""

    def progress_callback(status: dict):
        """Called on each poll with current status."""
        completed = status['completed']
        total = status['total']
        percentage = (completed / total * 100) if total > 0 else 0
        print(f"Progress: {completed}/{total} ({percentage:.1f}%)")

    async with BenchmarkAPIClient(base_url=BENCHMARK_API_URL, auth_token="peter") as client:
        result = await wait_for_run_completion(
            run_id=run_id,
            api_client=client,
            poll_interval=30,
            callback=progress_callback,
        )
        return result
```

### Check Status Without Waiting

If you just want to check the current status without polling:

```python
from data.src.core.utils.monitor import get_run_status

async def check_status(run_id: str):
    """Get current status of a run."""
    status = await get_run_status(run_id)
    return status

# Returns:
# {
#     "run_id": "benchmark_20251125_123456_abc123",
#     "status": "running",  # running, completed, failed, pending
#     "completed": 30,
#     "failed": 2,
#     "total": 50,
#     "current_task": "task_045",
#     "errors": []
# }
```

### Complete Example: Start and Monitor

```python
import asyncio
from data.src.core.benchmark_api.client import BenchmarkAPIClient
from data.src.core.benchmark_api.helpers import start_benchmark_run
from data.src.core.utils.monitor import wait_for_run_completion
from data.src.core.config import BENCHMARK_API_URL, DEFAULT_MODEL, SIMPLE_ACTION_AGENT_MODE

async def run_benchmark_end_to_end():
    """Start a benchmark run and wait for completion."""
    async with BenchmarkAPIClient(base_url=BENCHMARK_API_URL, auth_token="peter") as client:
        # Start the run
        print("Starting benchmark run...")
        run_id = await start_benchmark_run(
            client=client,
            tags=["ssb_verified"],
            model=DEFAULT_MODEL,
            agent_mode=SIMPLE_ACTION_AGENT_MODE,
            target_url="https://dev.tryshortcut.ai",
            repeat_count=4,
        )
        print(f"✓ Started: {run_id}")

        # Monitor until completion
        print("\nMonitoring progress...")
        result = await wait_for_run_completion(
            run_id=run_id,
            api_client=client,
            poll_interval=30,
        )

        print(f"\n✓ Run completed!")
        print(f"  Status: {result['status']}")
        print(f"  Completed: {result['completed']}/{result['total']}")
        print(f"  Failed: {result.get('failed', 0)}")

        return run_id

# Run it
run_id = asyncio.run(run_benchmark_end_to_end())
```

---

## Download Run Outputs

Download all execution outputs (agent Excel files, traces, videos) for a benchmark run.

**File**: `data/scripts/api/runs_download_outputs.py`

### Basic Usage

```python
# Edit the script to configure run ID and output directory
# File: data/scripts/api/runs_download_outputs.py

# Configuration (lines 38-39)
RUN_ID = "benchmark_20251116_053255_4cb2fc4b"
OUTPUT_DIR = "local_data/ssb_verified_1116"

# Run the script
uv run -m data.scripts.api.runs_download_outputs
```

### Parameters (Edit in Script)

| Variable | Type | Required | Description |
|----------|------|----------|-------------|
| `RUN_ID` | str | Yes | Benchmark run identifier (format: `benchmark_YYYYMMDD_HHMMSS_hash`) |
| `OUTPUT_DIR` | str | Yes | Local directory to save outputs |

### Step-by-Step Example

```python
# Step 1: Find your benchmark run ID
# Option A: From benchmark UI
# https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/runs

# Option B: Via API
curl "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/v1/benchmark-runs?limit=10"

# Step 2: Edit the script
nano data/scripts/api/runs_download_outputs.py

# Update lines 38-39:
RUN_ID = "benchmark_20251116_053255_4cb2fc4b"  # Your run ID
OUTPUT_DIR = "local_data/my_run_outputs"       # Your output directory

# Step 3: Run download
uv run -m data.scripts.api.runs_download_outputs
```

### Expected Output

```
[INFO] Downloading outputs for run: benchmark_20251116_053255_4cb2fc4b
[INFO] Output directory: local_data/my_run_outputs
[INFO] Fetching run details...
[INFO] Found 50 executions in run
[INFO] Downloading batch outputs...
[INFO] Progress: 10/50 (20%)
[INFO] Progress: 25/50 (50%)
[INFO] Progress: 50/50 (100%)
[INFO] Download complete. Outputs saved to: local_data/my_run_outputs
```

### Output Structure

```
local_data/my_run_outputs/
├── {hash}_run_{timestamp}_{task_id}_0/
│   ├── outputs/
│   │   ├── agent_output.xlsx        # Agent's final Excel file
│   │   └── metadata.json            # Execution metadata
│   ├── traces/
│   │   ├── agent_trace.json         # Full conversation trace
│   │   └── tool_calls.json          # Tool usage log
│   ├── videos/                      # If recording enabled
│   │   └── session_recording.mp4
│   └── verification/
│       ├── programmatic_result.json
│       └── ai_verification.json
├── {hash}_run_{timestamp}_{task_id}_1/  # Second trial
└── ...
```

### Authentication

The download script uses a hardcoded token on line 26:

```python
async with BenchmarkAPIClient(base_url=BENCHMARK_API_URL, auth_token="peter") as client:
```

**For production use**, replace with proper authentication:

```python
import os
auth_token = os.getenv("BENCHMARK_API_TOKEN")
async with BenchmarkAPIClient(base_url=BENCHMARK_API_URL, auth_token=auth_token) as client:
```

### Common Issues

**Problem**: "Run not found: benchmark_..."

**Solution**: Verify run ID exists:
```bash
curl "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/runs/benchmark_20251116_053255_4cb2fc4b/status"
```

**Problem**: "403 Forbidden"

**Solution**: Update `auth_token` with valid credentials (see Authentication section above).

**Problem**: Download hangs or times out

**Solution**: The script uses a 300s timeout. For large runs, increase timeout in `BenchmarkAPIClient` initialization:
```python
async with BenchmarkAPIClient(
    base_url=BENCHMARK_API_URL,
    auth_token="peter",
    timeout=1800  # 30 minutes
) as client:
```

---

## Get Scores

Retrieve verification scores for a benchmark run.

**API Method**: `BenchmarkAPIClient.get_programmatic_scores()`

**File**: `data/src/core/benchmark_api/client.py:287`

### Basic Usage

```python
import asyncio
from data.src.core.benchmark_api.client import BenchmarkAPIClient
from data.src.core.config import BENCHMARK_API_URL

async def get_scores(run_id: str):
    """Get programmatic verification scores for a run."""
    async with BenchmarkAPIClient(base_url=BENCHMARK_API_URL) as client:
        scores = await client.get_programmatic_scores(run_id)
        return scores

# Run
run_id = "benchmark_20251116_053255_4cb2fc4b"
scores = asyncio.run(get_scores(run_id))
print(scores)
```

### Response Format

```json
{
  "programmatic_scores": [
    {
      "task_id": "task_001",
      "score": 10.0,
      "verification_runs": 3,
      "avg_score": 10.0,
      "min_score": 10.0,
      "max_score": 10.0
    },
    {
      "task_id": "task_002",
      "score": 8.5,
      "verification_runs": 3,
      "avg_score": 8.5,
      "min_score": 7.0,
      "max_score": 10.0
    }
  ]
}
```

### Complete Example Script

Create a new script for score analysis:

```python
# File: data/scripts/api/analyze_scores.py
"""Analyze scores for a benchmark run."""

import asyncio
from data.src.core.benchmark_api.client import BenchmarkAPIClient
from data.src.core.config import BENCHMARK_API_URL

async def analyze_run_scores(run_id: str):
    """Fetch and analyze scores for a benchmark run."""
    async with BenchmarkAPIClient(base_url=BENCHMARK_API_URL) as client:
        # Get scores
        result = await client.get_programmatic_scores(run_id)
        scores = result["programmatic_scores"]

        # Analysis
        total_tasks = len(scores)
        perfect_scores = sum(1 for s in scores if s["score"] == 10.0)
        passing_scores = sum(1 for s in scores if s["score"] >= 8.0)
        avg_score = sum(s["score"] for s in scores) / total_tasks if total_tasks > 0 else 0

        print(f"Run ID: {run_id}")
        print(f"Total tasks: {total_tasks}")
        print(f"Average score: {avg_score:.2f}")
        print(f"Perfect scores (10.0): {perfect_scores} ({perfect_scores/total_tasks*100:.1f}%)")
        print(f"Passing scores (≥8.0): {passing_scores} ({passing_scores/total_tasks*100:.1f}%)")

        # Show low-scoring tasks
        print("\nLow-scoring tasks (<8.0):")
        low_scores = sorted([s for s in scores if s["score"] < 8.0], key=lambda x: x["score"])
        for s in low_scores[:10]:  # Top 10 worst
            print(f"  {s['task_id']}: {s['score']:.1f}")

        return scores

if __name__ == "__main__":
    RUN_ID = "benchmark_20251116_053255_4cb2fc4b"
    asyncio.run(analyze_run_scores(RUN_ID))
```

**Run the script**:
```bash
uv run -m data.scripts.api.analyze_scores
```

**Expected Output**:
```
Run ID: benchmark_20251116_053255_4cb2fc4b
Total tasks: 127
Average score: 9.23
Perfect scores (10.0): 98 (77.2%)
Passing scores (≥8.0): 115 (90.6%)

Low-scoring tasks (<8.0):
  task_045: 3.5
  task_089: 5.0
  task_123: 6.5
```

### Get Task-Level Details

For detailed execution information including traces and verifications:

```python
async def get_task_detail(run_id: str, task_id: str):
    """Get detailed execution info for a specific task."""
    async with BenchmarkAPIClient(base_url=BENCHMARK_API_URL) as client:
        detail = await client.get_task_execution_detail(
            benchmark_run_id=run_id,
            task_id=task_id,
            include_trace=True,           # Include agent conversation
            include_verifications=True    # Include all verification results
        )
        return detail

# Usage
detail = asyncio.run(get_task_detail(
    run_id="benchmark_20251116_053255_4cb2fc4b",
    task_id="task_001"
))
```

**Response includes**:
- `execution_id`: Unique execution identifier
- `avg_verification_score`: Average across all verification runs
- `agent_trace`: Full conversation history with the agent
- `verifications`: List of all verification attempts with scores and reasons

### Common Issues

**Problem**: "KeyError: 'programmatic_scores'"

**Solution**: Check if run has completed verification:
```python
# Check run status first
status = await client.get_run_status(run_id)
print(f"Completed: {status['completed']}/{status['total']}")
```

Scores are only available after verification completes.

**Problem**: "Empty scores list"

**Solution**: Verify tasks in run have programmatic verification enabled. Check run configuration:
```python
run_details = await client.get_run(run_id)
print(f"Programmatic only: {run_details.get('programmatic_only', False)}")
```
