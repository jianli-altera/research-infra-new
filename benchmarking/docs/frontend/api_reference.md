# API Reference

Quick reference for all API endpoints between frontend and backend.

## Base URL

`NEXT_PUBLIC_MODAL_API_BASE_URL` from frontend config

Example: `https://shortcut-longdev--benchmark-service-prod-benchmark-api.modal.run`

## Benchmark Operations

### GET /runs-light
**Purpose**: List recent benchmark runs (lightweight, DB-only)
**Params**: `hours` (query, default: 48)
**Response**: Array of run metadata
**Frontend**: `app/page.tsx:fetchRuns()`

### GET /runs/{run_id}
**Purpose**: Get full run details including files
**Response**: Complete run data with outputs, logs, screenshots
**Frontend**: `components/devtools/BenchmarkRunsList.tsx`

### GET /runs/{run_id}/status
**Purpose**: Check completion status
**Response**: `{ status, progress, completed_steps, total_steps }`

### GET /runs/{run_id}/programmatic-scores
**Purpose**: Get verification scores
**Response**: Array of score objects with averages
**Frontend**: `app/page.tsx`

### GET /runs/{benchmark_id}/longcut-details
**Purpose**: Get Longcut multi-task sequence data
**Response**: Task sequence with timings and results
**Frontend**: `app/page.tsx`

### POST /start-benchmark
**Purpose**: Start new benchmark run
**Auth**: Required (Bearer token)
**Body**: `{ tests, tags, target_url, model, num_verification_runs, ... }`
**Response**: `{ request_id, spawned, failed, total_runs }`
**Frontend**: `BenchmarkDashboard.tsx:startBenchmark()`
**Backend**: `benchmark_routes.py:1448-1703`

### POST /start-longcut
**Purpose**: Start Longcut benchmark
**Auth**: Required
**Body**: `{ longcut_name, target_url, model, ... }`
**Frontend**: `BenchmarkDashboard.tsx:startLongcut()`

### POST /cancel_benchmark/{run_id}
**Purpose**: Cancel running benchmark
**Auth**: Required
**Response**: `{ status: "cancelled" }`

## Test Management

### GET /benchmark/tasks
**Purpose**: Fetch test cases with pagination
**Params**: `offset`, `limit`, `search`, `tags` (all optional)
**Response**: `{ tasks: [...], total, offset, limit }`
**Frontend**: `app/page.tsx`
**Backend**: `test_handler_routes.py`

### GET /tags
**Purpose**: Get all available test tags
**Response**: `{ tags: [...] }`
**Frontend**: `app/page.tsx`

### POST /create-test
**Purpose**: Create new test case
**Auth**: Required
**Body**: `{ name, description, instructions, tags, verification_criteria }`

### PUT /update-test/{task_id}
**Purpose**: Update test case
**Auth**: Required
**Body**: Same as create-test

### DELETE /delete-test/{task_id}
**Purpose**: Delete test case
**Auth**: Required

## Visualization

### GET /runs/{benchmark_id}/task-details-csv
**Purpose**: Download CSV report
**Response**: CSV file with task details
**Frontend**: `app/page.tsx` (export button)
**Backend**: `visualization_routes.py`

## Verification (Separate API)

### POST /learning/verify
**Purpose**: Run verification on output
**Body**: `{ output_file, task_id, benchmark_id, summarize, verification_type }`
**Response**: `{ verification_id, score, passed, details }`
**Backend**: `learning_routes.py`

### POST /learning/verify-with-file
**Purpose**: Verification with file upload
**Body**: multipart/form-data
**Response**: Same as /learning/verify

## Helper Endpoints

### GET /health
**Purpose**: Health check with DB stats
**Response**: `{ status, database: { pool_size, available_connections }, uptime_seconds }`

### GET /files/{file_path:path}
**Purpose**: Serve files (webm, json, xlsx, pdf, logs)
**Response**: File content with appropriate Content-Type
**Frontend**: `BenchmarkRunsList.tsx` (file downloads)

## Grading

### GET /grading
**Purpose**: Fetch grading data (bulk or single)
**Params**: `benchmark_id` (required), `task_id`, `run_number`, `tester_name` (optional - if all provided, returns single grading)
**Response**: `{ exists, grading }` or `{ benchmark_id, gradings: {...} }`
**Frontend**: `ConsistentUnifiedCard.tsx`
**Backend**: `grading_routes.py`

### POST /grading
**Purpose**: Save human grading (UPSERT)
**Body**: `{ environment, tester_name, benchmark_id, task_id, run_number, tabs_graded, accuracy_*, format_*, tags }`
**Response**: `{ success, item_id, wasUpdate }`
**Backend**: `grading_routes.py`

## Frontend Internal APIs

These run in Next.js (not Modal):

### POST /api/auth/verify-token
**Purpose**: Verify JWT token
**Body**: `{ token }`
**Response**: `{ valid, user }` or 401
**File**: `benchmark_ui/app/api/auth/verify-token/route.ts`

## Authentication

All protected endpoints expect:
```
Authorization: Bearer {username}
```

Where username is extracted from email on frontend:
- Frontend: `userEmail.split('@')[0]`
- Backend: Validates and logs for audit

## Response Codes

- **200**: Success
- **400**: Bad request (invalid params)
- **401**: Unauthorized (missing/invalid token)
- **404**: Resource not found
- **422**: Validation error (Pydantic)
- **500**: Server error

## Error Format

```json
{
  "detail": "Error message here"
}
```

Validation errors include field details:
```json
{
  "detail": [
    {
      "loc": ["body", "tests"],
      "msg": "field required",
      "type": "value_error.missing"
    }
  ]
}
```

## Request Flow Examples

### Start Benchmark → Check Status → View Results

1. `POST /start-benchmark` with test config
2. Poll `GET /runs-light` for status updates
3. When complete, `GET /runs/{run_id}` for full details
4. `GET /runs/{run_id}/programmatic-scores` for verification

### Browse Tests → Run Selection → Execute

1. `GET /benchmark/tasks?limit=50` for test list
2. `GET /tags` for filtering options
3. User selects tests in UI
4. `POST /start-benchmark` with selected test IDs

### Grade Results → Save to DB

1. User views run in UI
2. Assigns grade with accuracy/format scores
3. `POST /grading` saves to PostgreSQL via benchmark service

## File Access Pattern

Backend serves files from GCS mount at `/data`:
- Agent outputs: `/data/outputs/{run_id}/`
- Logs: `/data/logs/{run_id}/`
- Screenshots: `/data/screenshots/{run_id}/`
- Recordings: `/data/recordings/{run_id}/`

Frontend accesses via `/files/{relative_path}` endpoint.

## Key Implementation Files

| Component | File | Lines |
|-----------|------|-------|
| Benchmark Routes | `benchmarking/service/routes/benchmark_routes.py` | 74KB |
| Test Handler Routes | `benchmarking/service/routes/test_handler_routes.py` | 31KB |
| Verification Routes | `benchmarking/service/routes/learning_routes.py` | 13KB |
| Visualization Routes | `benchmarking/service/routes/visualization_routes.py` | 10KB |
| Frontend Dashboard | `benchmark_ui/components/devtools/BenchmarkDashboard.tsx` | - |
| Frontend Data Loading | `benchmark_ui/app/page.tsx` | - |
| Grading Routes | `benchmarking/service/routes/grading_routes.py` | - |

## Finding Endpoint Implementation

To locate backend implementation:
```bash
cd benchmarking/service/routes
grep -r "def start_benchmark" .
grep -r "@router.post" benchmark_routes.py
```

To find frontend usage:
```bash
cd benchmark_ui
grep -r "start-benchmark" .
grep -r "MODAL_API_BASE_URL" .
```
