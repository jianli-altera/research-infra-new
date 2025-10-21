# Frontend-Backend Connection Architecture

## Overview

The benchmark system connects a Next.js frontend (`benchmark_ui/`) to a FastAPI backend (`benchmarking/`) deployed on Modal.

**Connection Method**: REST API using native `fetch()` calls with JSON payloads.

## Architecture Flow

```
Next.js Frontend (benchmark_ui)
    │
    ├─→ fetch() + Bearer token
    │   └─→ Modal FastAPI (benchmarking)
    │       ├─→ Benchmark API (main operations)
    │       └─→ Verification API (scoring)
    │
    └─→ Internal API routes (/api/*)
        └─→ PostgreSQL (GCP) - grading storage
```

## Key Components

### Frontend (benchmark_ui)
- **Framework**: Next.js 14+ with TypeScript
- **HTTP Client**: Native `fetch()` API (no axios)
- **Main Files**:
  - `lib/env.ts` - Environment variable configuration
  - `app/page.tsx` - Dashboard data fetching
  - `components/devtools/BenchmarkDashboard.tsx` - User actions
  - `app/api/benchmark/grading/route.ts` - PostgreSQL bridge

### Backend (benchmarking)
- **Framework**: FastAPI (Python 3.10+)
- **Deployment**: Modal serverless
- **Two Separate Apps**:
  1. **Benchmark API** - Main operations (10-20 containers)
  2. **Verification API** - Scoring (5-50 containers)
- **Main Files**:
  - `service/app.py` - Modal deployment config
  - `service/main.py` - FastAPI app factory + CORS
  - `service/routes/benchmark_routes.py` - Main API endpoints
  - `service/routes/test_handler_routes.py` - Test CRUD
  - `service/routes/learning_routes.py` - Verification

## Configuration

### Environment Variables (Frontend)

**File**: `benchmark_ui/lib/env.ts`

```
NEXT_PUBLIC_MODAL_API_BASE_URL  // Modal backend URL
GCP_DB_HOST                      // PostgreSQL host
JWT_SECRET_BACKEND_AUTH          // JWT verification
```

### CORS Setup (Backend)

**File**: `benchmarking/service/main.py:136-173`

Allows requests from:
- localhost:3000, localhost:3001 (dev)
- *.shortcut.ai domains
- *.vercel.app domains

## Authentication Flow

1. User logs in via Shortcut Auth URL
2. Frontend receives JWT token
3. Username extracted from email: `user@example.com` → `user`
4. Bearer token sent in header: `Authorization: Bearer user`
5. Backend logs username for audit trail

**Implementation**: `benchmark_ui/components/devtools/BenchmarkDashboard.tsx`

## Request Patterns

### Starting a Benchmark

**Flow**:
1. User clicks "Start Benchmark" in dashboard
2. Frontend sends POST to `/start-benchmark` with:
   - `tests`: Map of task_id → repeat count
   - `target_url`: Agent URL to test
   - `model`: Claude model name
   - Authorization header with username
3. Backend validates request
4. Spawns Modal functions for each test (parallel execution)
5. Returns `request_id` and list of spawned runs
6. Frontend polls `/runs-light` for status updates

**Frontend**: `BenchmarkDashboard.tsx:startBenchmark()`
**Backend**: `benchmark_routes.py:1448-1703`

### Fetching Run Data

**Flow**:
1. Dashboard loads, calls `/runs-light?hours=48`
2. Backend queries database (no file reads)
3. Returns lightweight run metadata
4. User clicks on run → calls `/runs/{run_id}`
5. Backend reads files from GCS and enriches data
6. Frontend displays full run details

**Frontend**: `app/page.tsx:fetchRuns()`
**Backend**: `benchmark_routes.py`

### Grading Storage

**Flow**:
1. User grades a benchmark run
2. Frontend sends POST to `/api/benchmark/grading` (Next.js route)
3. Next.js route connects directly to PostgreSQL
4. UPSERT grading data
5. Returns success response

**Why separate?**: Grading data is independent from benchmark execution and needs separate persistence.

**Frontend**: Next.js API route
**Database**: PostgreSQL on GCP

## Concurrency Model

### Backend
- **Max Concurrent Playwright**: 300 sessions (token-based queue)
- **Per-container limit**: 100 concurrent requests
- **Auto-scaling**: 10-20 containers for benchmark API, 5-50 for verification
- **Timeout**: 30 minutes per request

### Frontend
- **Parallel fetches**: Multiple independent fetch calls in single render
- **No caching**: `cache: 'no-store'` for dynamic data
- **Polling**: Dashboard polls `/runs-light` every few seconds during active runs

## Error Handling

### Backend Errors
- Returns standard HTTP status codes (200, 400, 401, 404, 500)
- JSON response with `detail` field for error messages
- Validation errors include field-level details

### Frontend Handling
- Catches network errors
- Logs to console
- Returns null/empty array on failure
- No user-facing error messages (currently)

## Data Storage

### GCS (Google Cloud Storage)
- **Mount point**: `/data` on Modal containers
- **Stores**: Agent outputs, logs, screenshots, recordings
- **Access**: Backend serves files via `/files/{path}` endpoint

### PostgreSQL (via Frontend)
- **Purpose**: Human grading data only
- **Connection**: Direct from Next.js API routes
- **Not used by**: Modal backend

### Database (via Backend)
- **Purpose**: Benchmark run metadata, task definitions, tags
- **Connection**: Backend database pool (separate service)
- **Not detailed**: Connection managed outside these docs

## Scaling Behavior

### Backend Auto-scaling
- **Trigger**: Input queue depth reaches 30 per container
- **Scale up**: Adds containers up to max (20 for benchmark, 50 for verification)
- **Scale down**: After 600s idle (benchmark) or 300s (verification)
- **Container lifecycle**: 15 minute idle timeout

### Frontend Deployment
- **Platform**: Vercel
- **Scaling**: Automatic based on traffic
- **Branches**: main → production, PRs → preview deploys

## Key URLs

### Backend (Modal)
- Dev: `https://shortcut-longdev--benchmark-service-dev-benchmark-api.modal.run`
- Prod: `https://shortcut-longdev--benchmark-service-prod-benchmark-api.modal.run`

### Frontend (Vercel)
- Production: `https://benchmark.shortcut.ai`
- Staging: `https://staging.tryshortcut.ai`

## Development Setup

### Frontend
```bash
cd benchmark_ui
pnpm install
cp .env.example .env.local
# Edit .env.local with Modal URL
pnpm dev  # localhost:3000
```

### Backend
```bash
cd benchmarking
modal serve service/app.py  # Hot reload
# Note generated URL for .env.local
```

## Common Patterns for Agents

### Finding API endpoint implementations
- Search `benchmarking/service/routes/` for route definitions
- Each router file contains related endpoints
- Look for `@router.get`, `@router.post`, etc.

### Understanding frontend data flow
- `app/page.tsx` - Initial data loading
- `components/devtools/BenchmarkDashboard.tsx` - User actions
- Check `fetch()` calls with `MODAL_API_BASE_URL`

### Tracing authentication
- Frontend: `BenchmarkDashboard.tsx` - Header construction
- Backend: Route functions with `authorization: Optional[str] = Header(None)`

### Adding new endpoints
1. Add route to appropriate router in `service/routes/`
2. Update CORS if new frontend domain needed
3. Redeploy backend: `modal deploy service/app.py`
4. Frontend automatically picks up (no rebuild needed)
