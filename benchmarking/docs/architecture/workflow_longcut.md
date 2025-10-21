# Longcut Benchmark Workflow

End-to-end flow for Longcut benchmarks (AWS + Excel Desktop).

## Overview

**Purpose**: Production benchmarking with native Excel behavior

**Duration**: 5-15 minutes per task (variable, depends on worker availability)

**Environment**: AWS EC2 (Windows) + Excel Desktop, orchestrated via SQS/DynamoDB

**Output Location**: `/data/benchmark_runs/{benchmark_id}/{task_id}/{run_id}/`

## Workflow Phases

### 1. Create Run (UI)

**User Actions**:
- Opens "Create New Run" dialog
- Selects test cases
- Configures Longcut parameters:
  - API URL (e.g., `https://api.longcut.aws/process`)
  - Task type (e.g., `"spreadsheet"`)
  - Trial count
- Clicks "Start Longcut Benchmark"

**API Call**: `POST /longcut-run` with `{ tasks, taskType, agentUrl }`

**Response**: `{ benchmark_id, spawned_runs }`

### 2. Backend Request Handling

**Endpoint**: `POST /start-longcut` in `service/routes/benchmark_routes.py`

**Processing**:
1. Generate unique `benchmark_id` (with "longcut_" prefix)
2. Query PostgreSQL for test case data (including multi-turn definitions)
3. Create directory: `/data/benchmark_runs/{benchmark_id}/`
4. Save metadata.json
5. Insert record in `benchmark_runs` table (type: "longcut")
6. For each test × trial count:
   - Create `LongcutRunDefinition` with turns array (multi-turn support)
   - Spawn Modal function: `run_longcut.spawn(longcut_def)`
   - Store function ID in database metadata
7. Return `benchmark_id` and spawned run list

**Result**: N Modal functions running in parallel (each will submit AWS jobs)

### 3. Task Execution (Backend)

**Function**: `run_longcut_impl()` in `service/main.py`

**Stage 1: AWS Job Submission**

**AWS Authentication**:
1. Get `MODAL_IDENTITY_TOKEN` from environment
2. Assume IAM role: `arn:aws:iam::411731113094:role/longcut-zweihander-modal-runner`
3. Receive temporary AWS credentials (access key, secret key, session token)

**Create Run Directory**:
- Create: `/data/benchmark_runs/{benchmark_id}/{task_id}/{run_id}/`
- Save run definition JSON

**Send SQS Message**:
- Queue: `longcut-zweihander-sqs.fifo` (FIFO for ordered processing)
- Message body: `{ turns: [{ prompt, files }, ...] }` (supports multi-turn)
- Message attributes: `initial_sheet`, `be_id`, `task_id`, `api_url`
- MessageGroupId: `run_id` (ensures ordering)
- MessageDeduplicationId: `run_id + timestamp` (prevents duplicates)

**Create DynamoDB Entry**:
- Table: `longcut-zweihander-jobs`
- Item: `{ job_id: run_id, status: "QUEUED", created_at, benchmark_id, task_id }`

**Stage 2: Status Polling**

**Poll DynamoDB Every 10 Seconds**:
1. Query for job status by `job_id`
2. Log status changes: `QUEUED` → `DEQUEUED` → `RUNNING` → `SUCCESS/FAILED/CRASHED`
3. On terminal state:
   - **SUCCESS**: Save metadata with elapsed time, proceed to verification
   - **FAILED/CRASHED**: Save error metadata, write to Ocean, raise exception

**EC2 Worker Processing** (AWS side, not Modal):
1. Worker polls SQS queue
2. Receives job with turns and files
3. Opens Excel Desktop
4. Loads initial sheet
5. For each turn:
   - Sends prompt + files to agent API
   - Receives Excel operations (cell updates, formatting, etc.)
   - Applies operations to open workbook
   - Maintains state between turns
6. Saves final output to S3
7. Copies output to GCS: `{run_dir}/output.xlsx`
8. Updates DynamoDB status to `SUCCESS`

**Stage 3: Verification** (Async)

**If golden file exists**:
1. Wait for output file to appear on GCS (max 30 seconds)
2. Spawn N verification runs in parallel
3. Each verification same as Shortcut (programmatic comparison)
4. **Don't wait** - Modal function returns immediately
5. Verifications complete asynchronously, save to database

**Completion**:
- Write `BenchmarkExecution` to Ocean database
- Modal function completes (verifications still running in background)

### 4. Status Polling (UI)

**Same as Shortcut**: Poll `/runs-light?hours=24` every 5 seconds

**Backend Response**:
- Database query returns all runs (Shortcut + Longcut mixed)
- Type detection: `benchmark_id` prefix or `benchmark_type` field
- Returns counts: total, completed, failed

**UI Behavior**:
- Display run cards with basic info
- Show task counts (may lag due to async verification)
- Stop polling when all tasks have results

### 5. View Details (UI)

**Trigger**: User clicks "View Details" on a longcut run

**API Calls** (parallel):
- `GET /runs/{benchmark_id}` - Basic run data
- `GET /runs/{benchmark_id}/longcut-details` - Task group breakdown
- `GET /runs/{benchmark_id}/programmatic-scores` - Verification scores

**Backend Processing** (`GET /runs/{benchmark_id}/longcut-details`):
1. Load metadata from `/data/benchmark_runs/{benchmark_id}/metadata.json`
2. Scan directory structure to find all task dirs
3. For each task_id:
   - Find all run_id subdirectories
   - Load `metadata.json` (status, elapsed_ms, error)
   - Find verifications in subdirectories
   - Aggregate into task group
4. Return `{ task_groups: [...] }` with full hierarchy

**Data Transformation** (`unified-adapter.ts`):
- `adaptLongcutRun()` converts to `UnifiedRun`
- Maps `task_groups` to `UnifiedGroup[]`
- Each run becomes `UnifiedItem`
- Normalizes state values (`SUCCESS` → success, `FAILED` → failed)

### 6. Display Results (UI)

**Component**: `ConsistentUnifiedCard.tsx` (same as Shortcut)

**Display Hierarchy**:
```
Run Card
  ├─ Header: benchmark_id, timestamp, api_url
  ├─ Summary: Total tasks, completed, failed counts
  └─ Task Groups (collapsible)
      ├─ Group Name: Task name
      ├─ Group Stats: X/Y successful
      └─ Individual Items (run_1, run_2, run_3...)
          ├─ Status Badge (SUCCESS/FAILED/CRASHED)
          ├─ Elapsed Time
          ├─ Output File Link (Excel download)
          └─ Verifications (expandable)
              ├─ Score Badge (0-10, color-coded)
              ├─ Colored Output Link (visual diff)
              └─ "Grade" Button
```

**Differences from Shortcut Display**:
- No video link (not recorded)
- No share link (no web UI)
- Shows API URL instead of target URL
- Status values: `SUCCESS/FAILED/CRASHED` instead of `completed/error`

### 7. Manual Grading (UI)

**Identical to Shortcut**: Same form, same PostgreSQL storage via Next.js API route.

See [workflow_shortcut.md](workflow_shortcut.md#7-manual-grading-ui) for details.

## Multi-Turn Conversations

Longcut supports multiple conversation turns in a single task:

**Turn Definition**:
```
turns: [
  { prompt: "Create pivot table", files: ["initial.xlsx"] },
  { prompt: "Add chart showing sales", files: [] },
  { prompt: "Format chart blue", files: [] }
]
```

**Processing**:
- Single SQS message contains all turns
- EC2 worker processes sequentially
- Excel session stays open between turns (state preserved)
- Final output reflects all turn results

**Use Cases**:
- Complex multi-step workflows
- Iterative refinement
- Conversation-based testing

## Key Differences from Shortcut

| Aspect | Shortcut | Longcut |
|--------|----------|---------|
| **Execution** | Modal + Playwright | AWS EC2 + Excel Desktop |
| **Start Time** | Immediate (queue) | Variable (worker availability) |
| **Observability** | High (video, logs) | Limited (DynamoDB status) |
| **Multi-turn** | ❌ Single query | ✅ Turn array |
| **Verification** | Blocks until complete | Spawns async, returns immediately |
| **State Values** | completed/error | SUCCESS/FAILED/CRASHED |
| **Output Path** | `/data/task/` | `/data/benchmark_runs/` |
| **Cost** | ~$0.05-0.50/task | ~$0.50-3.00/task |

## AWS Infrastructure

**SQS**: `longcut-zweihander-sqs.fifo` (FIFO, workers poll)
**DynamoDB**: `longcut-zweihander-jobs` (tracks status)
**IAM Role**: `longcut-zweihander-modal-runner` (SQS/DynamoDB/S3 access)
**EC2**: Windows Server 2022 + Excel Desktop 2021, auto-scaling

## Error Handling

**Failures**: Worker unavailable (auto-scaling recovers), agent timeout (FAILED), Excel crash (CRASHED), network errors (SQS retries)
**Recovery**: No automatic retry, manual re-submit required

## Key Characteristics

**Concurrency**: EC2 worker fleet size
**Observability**: Limited (DynamoDB status only)
**Reliability**: DynamoDB authoritative, Modal polls terminal state
**Cost**: ~$0.50-3.00/task
**Typical Timeline**: Request → Spawn (1s) → Queue (3s) → Worker pickup (30s) → Processing (1-5min/job) → Complete (~12min) → Async verifications

## Related Documentation

- [overview.md](overview.md) - System architecture
- [workflow_shortcut.md](workflow_shortcut.md) - Shortcut comparison
- [../task_running/longcut_details.md](../task_running/longcut_details.md) - Execution internals
- [../verification/overview.md](../verification/overview.md) - Verification system
