# System Architecture Overview

## High-Level Architecture

```
benchmark_ui (Next.js Frontend)
    ↓ REST API (fetch)
benchmarking (Modal Backend)
    ↓
├─ Playwright (Shortcut) or AWS SQS/DynamoDB (Longcut)
├─ Programmatic Verification Engine
└─ GCS Storage (/data mount)
    ↓
PostgreSQL (test cases, runs, scores, grading)
```

## Components

### Frontend: benchmark_ui
- Next.js 15, React 19, TypeScript
- Authentication, test selection, run creation, status polling, manual grading
- Key files: `BenchmarkDashboard.tsx`, `ConsistentUnifiedCard.tsx`, `unified-adapter.ts`
- Flow: User Action → API Call → Adapter → Unified Model → Display

### Backend: benchmarking
- FastAPI, Modal (serverless), Python 3.10+
- Orchestrate execution, run Playwright/AWS, verification, storage
- Key files: `service/app.py`, `service/main.py`, `routes/benchmark_routes.py`
- Flow: API Request → Spawn Functions → Execute → Verify → Store

## API Connection

**Base URL**: `NEXT_PUBLIC_MODAL_API_BASE_URL` (e.g., `https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run`)

**Auth**: Bearer token with username in header (`Authorization: Bearer username`)

**Key Endpoints**:
- `POST /run` - Start Shortcut benchmark
- `POST /longcut-run` - Start Longcut benchmark
- `GET /runs-light?hours=N` - List recent runs (lightweight, database only)
- `GET /runs/{id}` - Full run details (includes filesystem reads)
- `GET /runs/{id}/programmatic-scores` - Verification scores
- `GET /runs/{id}/longcut-details` - Longcut task breakdown
- `POST /cancel_benchmark/{id}` - Cancel run
- `POST /learning/verify` - Trigger verification

## Data Storage

**PostgreSQL**: benchmark_test_cases, benchmark_runs, benchmark_programmatic_scores (backend); benchmark_grading (frontend via Next.js)

See [../data/schemas.md](../data/schemas.md) for complete database schema definitions.

**GCS** (`/data` mount):
- `/data/task/{request_id}/task_{task_id}/` - Shortcut outputs, videos, verifications
- `/data/benchmark_runs/{benchmark_id}/{task_id}/{run_id}/` - Longcut outputs, metadata
- `/data/benchmarks/{task_name}/` - Test case files (initial, golden)

## Unified Data Model

The UI uses a **unified data model** to handle both Shortcut and Longcut runs with a single display component.

**Hierarchy**:
```
UnifiedRun (benchmark run)
  └─ UnifiedGroup[] (grouped by task)
      └─ UnifiedItem[] (individual runs, e.g., task_123_run_1, task_123_run_2)
          └─ UnifiedVerification[] (verification attempts)
```

**Type Detection**: Adapter detects run type by checking for `benchmark_id` (Longcut) vs `run_id` (Shortcut), or by inspecting structure.

**Key Fields**:
- `UnifiedRun`: id, type ('shortcut'|'longcut'), created_at, target_url/api_url, groups
- `UnifiedGroup`: id (base task_id), name, items
- `UnifiedItem`: id (task_id_run_N), run_number, success, state, verifications
- `UnifiedVerification`: id, score (0-10), state, programmatic (bool)

**Adapters**:
- `adaptShortcutRun()` - Converts `BenchmarkRun` to `UnifiedRun`
- `adaptLongcutRun()` - Converts `LongcutBenchmarkRunHttp` to `UnifiedRun`

## Benchmark Types

### Shortcut (Modal + Playwright)

**Purpose**: Fast iteration, rich debugging

**Characteristics**:
- Immediate execution (queue limit: 300 concurrent browsers)
- Browser automation with Chromium
- Video recordings, console logs, network traces
- Single-turn conversations only
- 45-minute timeout per task
- Verification included in execution flow

**Output**: `/data/task/{request_id}/task_{task_id}/`

### Longcut (AWS + Excel Desktop)

**Purpose**: Production benchmarking, native Excel behavior

**Characteristics**:
- Variable start time (depends on EC2 worker availability)
- Native Excel Desktop on Windows
- Multi-turn conversation support
- Limited observability (DynamoDB status only)
- Verification spawned async (doesn't block)

**Output**: `/data/benchmark_runs/{benchmark_id}/{task_id}/{run_id}/`

## Verification System

### Programmatic Verification (Automatic)

**Process**:
1. Load three files: input, golden, agent output
2. Identify "diff cells" (cells where input ≠ golden)
3. Compare agent output vs golden for diff cells only
4. Calculate score (0-10) based on match percentage
5. Generate colored output (green borders = expected changes, red/yellow = mistakes)
6. Save score to PostgreSQL `programmatic_scores` table

**Types**: accuracy, placement, root-cause, hardcoding, spreadsheetbench (determined by task tags)

**Numeric Tolerance**: 1% relative, 0.001 absolute

### Manual Verification (Human Grading)

**Process**:
1. User clicks "Grade" button in UI
2. Form opens with accuracy/format scoring fields
3. User enters scores (0-10) and comments
4. Saves to PostgreSQL `benchmark_grading` table via Next.js API route

**Storage**: Separate from programmatic scores, used for qualitative evaluation

## UI Data Display Flow

### Initial Load

1. **Dashboard loads**: Fetches lightweight run list
   - `GET /runs-light?hours=24` → Returns array of runs with counts only
   - No file reads, database query only (fast)

2. **Display run cards**: Shows basic info
   - Run ID, timestamp, model/URL
   - Task counts (total, completed, failed)
   - Status badges

### View Details

1. **User clicks "View Details"**: Fetches full run data
   - `GET /runs/{id}` → Returns complete run with all task data (includes file reads)
   - `GET /runs/{id}/programmatic-scores` → Returns verification scores
   - For Longcut: `GET /runs/{id}/longcut-details` → Returns task groups

2. **Adapter transforms data**: Converts to unified format
   - Groups tasks by base name (removes `_run_N` suffix)
   - Associates programmatic scores with items
   - Normalizes state values

3. **Display hierarchy**: Expands into nested structure
   ```
   Run Card
     ├─ Run-level info (ID, timestamp, URL, model)
     └─ Task Groups (collapsible)
         └─ Individual Runs (e.g., run_1, run_2, run_3)
             ├─ Success/failure badge
             ├─ Output file link
             ├─ Video link (Shortcut only)
             ├─ Share link (Shortcut only)
             └─ Verifications
                 ├─ Programmatic score badge (0-10)
                 ├─ Colored output link
                 └─ "Grade" button
   ```

### Manual Grading

1. **User clicks "Grade"**: Opens grading form
   - Displays test case reference file link
   - Displays agent output file link
   - Form fields: accuracy scores, format scores, comments

2. **User submits**: Saves to database
   - `POST /api/benchmark/grading` → Next.js API route
   - UPSERT to PostgreSQL `benchmark_grading` table
   - No backend (Modal) involvement

3. **Display updates**: Shows saved grades alongside programmatic scores

### Polling Strategy

**During Active Runs**:
- UI polls `/runs-light` every 5 seconds
- Detects completion when all tasks have results
- Updates badges and counts in real-time

**After Completion**:
- Backend caches completed runs in memory
- UI stops polling, maintains loaded state

## Workflow Summary

### Shortcut Flow
1. UI: Select tests → POST `/run` → Receive request_id
2. Backend: Spawn Modal functions → Playwright automation → Verification → Store
3. UI: Poll status → Fetch full details → Display → Manual grading

### Longcut Flow
1. UI: Select tests → POST `/longcut-run` → Receive benchmark_id
2. Backend: Spawn Modal functions → AWS SQS → Poll DynamoDB → Spawn verification → Store
3. UI: Poll status → Fetch longcut details → Display → Manual grading

See [workflow_shortcut.md](workflow_shortcut.md) and [workflow_longcut.md](workflow_longcut.md) for detailed flows.

## Finding Code

**Frontend**: Search `benchmark_ui/` for `fetch(` + `MODAL_API_URL` (API calls), check `ConsistentUnifiedCard.tsx` (display), `unified-adapter.ts` (transformation)

**Backend**: Search `service/routes/` for `@router` (endpoints), check `service/main.py` (execution), `programmatic_verification/verifier.py` (verification)

**Data models**: `type/event.py` (backend), `lib/types/unified-types.ts` (frontend)

## Related Documentation

- [../frontend/connection_architecture.md](../frontend/connection_architecture.md) - Detailed API integration
- [../task_running/overview.md](../task_running/overview.md) - Execution details
- [../verification/overview.md](../verification/overview.md) - Verification system
- [workflow_shortcut.md](workflow_shortcut.md) - Shortcut benchmark flow
- [workflow_longcut.md](workflow_longcut.md) - Longcut benchmark flow
