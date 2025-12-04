# Data Management Overview

The benchmarking system uses a **three-tier storage architecture** for different access patterns:

## Storage Layers

### 1. PostgreSQL (`service/db/database.py`)
**Purpose**: Operational data, fast queries, task management

**Tables** (see [schemas.md](schemas.md) for full definitions):
- [`benchmark_test_cases`](schemas.md#benchmark_test_cases) - Task definitions, golden files, verification scripts
- [`benchmark_programmatic_scores`](schemas.md#benchmark_programmatic_scores) - Verification results (0-10 scores)
- [`benchmark_runs`](schemas.md#benchmark_runs) - Progress tracking with atomic counters

**Access**: Via `BenchmarkDatabase()` class using Modal RPC

### 2. Ocean Database (`fundamental_ocean` SDK)
**Purpose**: Analytics warehouse, cross-benchmark analysis, trace storage

**Models**:
- `Task` - Task definitions for universal access
- `BenchmarkExecution` - Complete execution with embedded `AgentTrace` (conversation history)
- `VerificationResult` - Scores attached to executions

**Access**: Via `Ocean()` context manager

### 3. GCS Volume (`/data/`)
**Purpose**: Large files (spreadsheets, videos, network traces)

**Mounted at**: `/data/` in all Modal containers
**Bucket**: `shortcut_bg_task` on Google Cloud Storage

## File Organization

```
/data/
├── task/{request_id}/              # Benchmark runs
│   ├── metadata.json               # Run configuration
│   ├── task_{task_id}.json         # Task def + modal_url
│   ├── task_{task_id}_result.json  # ShortcutRunnerResult
│   └── task_{task_id}/             # Execution directory
│       ├── outputs/*.xlsx          # Agent outputs
│       ├── video/*.webm            # Recordings
│       ├── verifications/          # Verification results
│       └── done                    # Completion marker
│
└── tasks/{task_id}/                # Task templates
    ├── input.xlsx
    └── golden.xlsx
```

## Data Flow

### Stage 1: Execution
1. Create directory structure on GCS
2. Run Playwright → save outputs, video, network trace
3. Write `task_{task_id}_result.json` to GCS
4. Write `BenchmarkExecution` (with `AgentTrace`) to Ocean
5. Update `benchmark_runs.completed_stage1++` in PostgreSQL

### Stage 2: Verification (if `golden_file` provided)
1. Spawn N parallel verification runs via Modal
2. Each run: load workbooks → run verifier → calculate score
3. Save score to PostgreSQL (`programmatic_scores`)
4. Write `VerificationResult` to Ocean (attached to execution)
5. Update `benchmark_runs.completed_programmatic++`
6. Save `verifications/summary.json` to GCS
7. Create `done` file marker

## Key Concepts

**Request ID**: Unique benchmark run identifier (e.g., `benchmark_20250115_103000_abc123`)
- Groups multiple task executions
- Used as directory name

**Task ID**: Individual task identifier with trial suffix (e.g., `spreadsheet_basic_001_run_0`)
- Base task ID + `_run_{trial_number}`
- Allows multiple trials of same task

**Completion Status**: Check by file existence
- No result file → "running"
- Has result file, no `done` → "verifying"
- Has `done` file → "completed"

## Traces & Debug Info

**Conversation Traces**: Stored in Ocean `BenchmarkExecution.agent_traces[0].message_history`
- Full conversation including tool calls and responses

**Network Traces**: In `ShortcutRunnerResult.network_trace` (GCS)
- All HTTP requests/responses during execution

**Videos**: At `task_{task_id}/video/recording.webm`
- Playwright screen recordings

**Modal URLs**: In task JSON files
- Link to Modal function logs for debugging

**Annotated Outputs**: Referenced in `programmatic_scores.annotated_output_file`
- Excel files with highlighted differences vs golden

## Query Patterns

**Get scores** (fast):
```python
db = BenchmarkDatabase()
scores = await db.get_programmatic_scores(run_id=request_id)
```

**Get execution with traces** (analytics):
```python
with Ocean() as ocean:
    execution = ocean.executions.get(execution_id=exec_id)
    # Get the first agent trace (executions can have multiple traces)
    if execution.agent_traces:
        conversation = execution.agent_traces[0].message_history
```

**Check completion** (fastest):
```python
is_complete = os.path.exists(f"/data/task/{request_id}/task_{task_id}/done")
```

## Storage Decision Rules

| Data Type | PostgreSQL | Ocean | GCS |
|-----------|-----------|--------|-----|
| Task definitions | ✅ | ✅ | ❌ |
| Scores | ✅ | ✅ | ❌ |
| Conversation traces | ❌ | ✅ | ❌ |
| Output files | ❌ | ❌ | ✅ |
| Videos | ❌ | ❌ | ✅ |
| Network traces | ❌ | ❌ | ✅ |

**Write order** (for consistency):
1. GCS files (source of truth)
2. Ocean records (references GCS paths)
3. PostgreSQL counters (atomic updates)

**Read strategy**:
- Recent runs (<48h): PostgreSQL
- Historical analysis: Ocean
- File access: Direct GCS paths

## Important Files

**Database schemas**: [schemas.md](schemas.md) - PostgreSQL table definitions
**Database internals**: [database_internals.md](database_internals.md) - Connection pooling, Modal RPC, error handling
**Core models**: `service/type/event.py` - `TaskDefinition`, `ScoreDataPoint`, `ShortcutRunnerResult`
**Database client**: `service/db/database.py` - `BenchmarkDatabase` class
**Database service**: `service/db/database_service.py` - `DatabaseServiceImpl` class (Modal RPC handler)
**Verification**: `service/verifier.py` - `run_verification_impl()`
**Verifier implementations**: `data/src/core/verification/` - Accuracy, placement, hardcodes verifiers
**File storage**: `deployment/volume.py` - GCS mount configuration
