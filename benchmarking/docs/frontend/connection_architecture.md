# Frontend-Backend Connection Architecture

## Overview

Next.js frontend (`benchmark_ui/`) connects to FastAPI backend (`benchmarking/`) on Modal via REST API using native `fetch()`.

```
Next.js Frontend → fetch() + Bearer token → Modal FastAPI
```

## Key Components

### Frontend (benchmark_ui)
- Next.js 14+, TypeScript
- Native `fetch()` (no axios)
- Files: `lib/env.ts`, `app/page.tsx`, `components/devtools/BenchmarkDashboard.tsx`

### Backend (benchmarking)
- FastAPI, Python 3.10+, Modal serverless
- Two apps: Benchmark API (10-20 containers), Verification API (5-50 containers)
- Files: `service/app.py`, `service/main.py`, `service/routes/`

## Configuration

### Environment (Frontend)
`benchmark_ui/lib/env.ts`:
- `NEXT_PUBLIC_MODAL_API_BASE_URL` - Modal backend URL
- `GCP_DB_HOST` - PostgreSQL host
- `JWT_SECRET_BACKEND_AUTH` - JWT verification

### CORS (Backend)
`benchmarking/service/main.py:136-173` allows: localhost:3000/3001, *.shortcut.ai, *.vercel.app

## Authentication

1. User logs in via Shortcut Auth
2. Frontend receives JWT token
3. Username extracted from email: `user@example.com` → `user`
4. Header: `Authorization: Bearer user`
5. Backend logs username for audit

## Request Patterns

### Starting Benchmark
1. User clicks "Start Benchmark"
2. Frontend: POST to `/start-benchmark` with tests, target_url, model, auth header
3. Backend validates, spawns Modal functions
4. Returns request_id and spawned runs
5. Frontend polls `/runs-light` for status

### Fetching Run Data
1. Dashboard calls `/runs-light?hours=48` (lightweight)
2. User clicks run → calls `/runs/{run_id}` (full details with GCS files)
3. Frontend displays

### Grading Storage
1. User grades run
2. Frontend: POST to `/grading` (Modal backend)
3. Backend: Database service → asyncpg → PostgreSQL
4. UPSERT grading data

## Concurrency

### Backend
- Max 300 Playwright sessions (token queue)
- 100 concurrent requests per container
- Auto-scaling: 10-20 benchmark, 5-50 verification
- 30 min timeout per request

### Frontend
- Parallel fetches
- No caching (`cache: 'no-store'`)
- Polling for active runs

## Error Handling

### Backend
- HTTP status codes (200, 400, 401, 404, 500)
- JSON response with `detail` field

### Frontend
- Catches network errors
- Logs to console
- Returns null/empty on failure

## Data Storage

### GCS
- Mount: `/data` on Modal containers
- Stores: outputs, logs, recordings
- Access: `/files/{path}` endpoint

### Database
- Purpose: Run metadata, tasks, tags, grading
- Connection: Modal database service with asyncpg pool
- Architecture: Routes → Client → Implementation

## Scaling

### Backend Auto-scaling
- Trigger: 30 requests per container queued
- Scale up: Add containers (max 20 benchmark, 50 verification)
- Scale down: After 600s (benchmark) or 300s (verification) idle
- Container timeout: 15 min idle

### Frontend (Vercel)
- Automatic based on traffic
- main → production, PRs → preview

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

## Common Patterns

**Finding API implementations**: Search `benchmarking/service/routes/` for `@router.get`, `@router.post`

**Understanding data flow**: Check `app/page.tsx` (data loading), `BenchmarkDashboard.tsx` (user actions), `fetch()` calls with `MODAL_API_BASE_URL`

**Tracing auth**: Frontend (`BenchmarkDashboard.tsx` header construction), Backend (route functions with `authorization: Optional[str] = Header(None)`)

**Adding endpoints**: Add route to `service/routes/`, update CORS if needed, redeploy (`modal deploy service/app.py`)
