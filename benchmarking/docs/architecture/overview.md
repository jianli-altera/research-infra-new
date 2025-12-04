# System Architecture Overview

## High-Level Architecture

```
benchmark_ui (Next.js) → REST API → benchmarking (Modal) → Ocean SDK/PostgreSQL
                                    ├─ SDK Runner (HTTP)
                                    ├─ Verification Engine
                                    └─ GCS Storage (/data)
```

## Components

### Frontend: benchmark_ui
- Next.js 15, React 19, TypeScript
- Authentication, test selection, run creation, status polling, manual grading
- Key files: `BenchmarkDashboard.tsx`, `ConsistentUnifiedCard.tsx`, `unified-adapter.ts`
- Flow: User Action → API Call → Adapter → Unified Model → Display

### Backend: benchmarking
- FastAPI, Modal (serverless), Python 3.10+
- Orchestrate SDK execution, verification, storage
- Key files: `service/app.py`, `service/main.py`, `runners/sdk_runner.py`
- Flow: API Request → Spawn Modal Functions → SDK Execution → Verify → Store

## API Connection

**Base URL**: `NEXT_PUBLIC_MODAL_API_BASE_URL`

**Auth**: Bearer token with username in header

**Key V1 Endpoints**:
- `POST /v1/benchmark-runs/` - Create run (by tags or task IDs)
- `GET /v1/benchmark-runs/` - List runs with filters
- `GET /v1/benchmark-runs/{id}` - Full run details
- `GET /v1/benchmark-runs/{id}/{task_id}` - Task execution details
- `DELETE /v1/benchmark-runs/{id}` - Cancel run
- `GET /v1/tasks/` - List tasks
- `POST /v1/tasks/` - Create task
- `GET /v1/repository/pull-requests` - List open PRs

## Data Storage

**Ocean SDK** (Primary):
- `BenchmarkRun` - Run metadata, task_runs mapping
- `Task` - Task definitions with tags, files
- `BenchmarkExecution` - Individual execution records
- `VerificationResult` - Verification scores

**PostgreSQL** (Legacy/auxiliary):
- `benchmark_test_cases` - Test case definitions
- `benchmark_programmatic_scores` - Verification scores
- `benchmark_grading` - Manual grading

**GCS** (`/data` mount):
- `/data/task/{benchmark_run_id}/task_{task_id}_run_{trial}/outputs/` - Output files
- `/data/benchmarks/{task_name}/` - Test case files

## Unified Data Model

The UI uses a unified model for consistent display:

```
UnifiedRun (benchmark run)
  └─ UnifiedGroup[] (grouped by task)
      └─ UnifiedItem[] (individual runs)
          └─ UnifiedVerification[] (verification attempts)
```

**Adapter**: `adaptBenchmarkRun()` converts API response to `UnifiedRun` format

## Execution Mode: SDK Runner

**Purpose**: HTTP-based benchmark execution via shortcut_sdk

**Technology**: `shortcut_sdk.WorkbookClient`

**Characteristics**:
- HTTP-based (no browser automation)
- Creates session via executor API
- Uploads input/supplementary files
- Submits query and polls for completion
- Downloads output Excel file
- ~133 minute timeout per task
- Max 500 concurrent containers
- Async verification spawned after execution

**Output**: `/data/task/{benchmark_run_id}/task_{task_id}_run_{trial}/outputs/`

## Verification System

### Programmatic (Automatic)
1. Load files: input, golden, agent output
2. Identify diff cells (input ≠ golden)
3. Compare agent vs golden for diff cells
4. Calculate score (0-10)
5. Generate colored output
6. Save to PostgreSQL

**Types**: accuracy, placement, root-cause, hardcoding, spreadsheetbench (by tags)

**Tolerance**: 1% relative, 0.001 absolute

### Manual (Human)
1. User clicks "Grade" in UI
2. Form opens with scoring fields
3. User enters scores/comments
4. Saves to PostgreSQL via Next.js API

## UI Data Display Flow

### Initial Load
1. Dashboard fetches run list: `GET /v1/benchmark-runs/`
2. Display cards with basic info and task counts

### View Details
1. User clicks "View Details"
2. Fetch full run: `GET /v1/benchmark-runs/{id}`
3. Adapter transforms to unified format
4. Display hierarchy with verifications

### Polling
- Active runs: UI polls periodically
- Completed: Backend uses cached data

## Workflow Summary

### Execution Flow
1. UI: Select tasks → `POST /v1/benchmark-runs/` → Receive benchmark_run_id
2. Backend: Create BenchmarkRun → Spawn Modal functions
3. Each task: Create BenchmarkExecution → SdkRunner executes → Save output → Spawn verification
4. Verification: Load files → Compare → Generate colored output → Save scores
5. UI: Poll status → Fetch details → Display → Optional manual grading

## Modal Functions

| Function | Purpose | Max Containers | Timeout |
|----------|---------|----------------|---------|
| `DatabaseService` | DB pool | 2-5 | 300s |
| `benchmark_api` | Main API | 10-200 | 1800s |
| `verification_api` | Verification | 5-200 | 1800s |
| `run_benchmark_task` | Execute task | 1-500 | 8000s |
| `run_verification` | Verify output | 1-100 | 3900s |

## Execution States

| Status | Description |
|--------|-------------|
| `NOT_STARTED` | Waiting for slot |
| `AGENT_RUNNING` | SDK runner executing |
| `AGENT_FAILED` | Agent failed |
| `VERIFYING` | Verification in progress |
| `COMPLETED` | All steps successful |
| `VERIFICATION_FAILED` | Verification error |
| `CANCELLED` | Run cancelled |

## Related Documentation

- [../api/ARCHITECTURE.md](../api/ARCHITECTURE.md) - V1 API architecture
- [../task_running/overview.md](../task_running/overview.md) - Execution details
- [../verification/overview.md](../verification/overview.md) - Verification system
- [../data/schemas.md](../data/schemas.md) - Database schemas
