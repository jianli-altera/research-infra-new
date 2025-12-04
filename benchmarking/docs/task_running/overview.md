# Task Running Overview

The benchmarking system executes tasks using the SDK Runner on Modal, with verification handled separately.

## Entry Points

| Component | Function | Location |
|-----------|----------|----------|
| Task Execution | `run_benchmark_task_impl()` | `service/run_benchmark_task.py` |
| Verification | `run_verification_impl()` | `service/verifier.py` |
| SDK Runner | `SdkRunner.run()` | `runners/sdk_runner.py` |

Modal functions are defined in `service/app.py`.

## Execution Flow

1. **Create Execution** → Ocean database entry with `NOT_STARTED` status
2. **Acquire Slot** → `BenchmarkRunSemaphore` controls concurrency per benchmark run
3. **Run Agent** → `SdkRunner` uses `shortcut_sdk.WorkbookClient` for HTTP-based execution
4. **Update Results** → Save output files, conversation history, share links to Ocean
5. **Verify** → Spawn parallel Modal functions for programmatic verification
6. **Complete** → Mark execution as `COMPLETED` or `VERIFICATION_FAILED`

## Key Components

### SdkRunner (`runners/sdk_runner.py`)

HTTP-based runner using `shortcut_sdk.WorkbookClient`:
- Creates session via executor API
- Uploads input/supplementary files
- Submits query and polls for completion
- Downloads output Excel file
- Returns `ShortcutRunnerResult` with success, output path, conversation, share link

### Concurrency Control (`service/concurrency_control.py`)

`BenchmarkRunSemaphore` limits concurrent tasks per benchmark run:
- Uses Modal distributed Dict for cross-container coordination
- Configurable via `max_concurrent_sessions` in benchmark run metadata
- Auto-cleanup of expired/crashed slots
- Async context manager: `async with semaphore:`

### Verification (`service/verifier.py`)

Programmatic verification after agent execution:
- Compares output against reference files
- Supports multiple verification types (accuracy, spreadsheet benchmark)
- Saves results to Ocean as `VerificationResult` records
- Triggers Kraken analysis when benchmark completes

## Output Structure

```
/data/task/{benchmark_run_id}/task_{task_id}_run_{trial}/outputs/
└── output_YYYYMMDD_HHMMSS.xlsx
```

## Execution States

| Status | Description |
|--------|-------------|
| `NOT_STARTED` | Execution created, waiting for slot |
| `AGENT_RUNNING` | SDK runner executing query |
| `AGENT_FAILED` | Agent execution failed |
| `VERIFYING` | Verification in progress |
| `COMPLETED` | All steps successful |
| `VERIFICATION_FAILED` | Verification encountered error |
| `CANCELLED` | Benchmark run was cancelled |

## Configuration

**Task execution** (`run_benchmark_task` in `app.py`):
- Timeout: 8000s (~133 minutes)
- Max containers: 500
- Secrets: anthropic, gcs, executor

**Verification** (`run_verification` in `app.py`):
- Timeout: 3900s (65 minutes)
- Max containers: 100

## File References

- `service/run_benchmark_task.py` - Main execution logic
- `service/app.py` - Modal function definitions
- `runners/sdk_runner.py` - SDK-based runner
- `service/verifier.py` - Verification logic
- `service/concurrency_control.py` - Distributed semaphore
- `service/utils.py` - Status updates, Ocean integration
