# Architecture Overview

**Last Updated:** 2025-01-20
**Target Audience:** CTOs, Tech Leads, Product Engineers

---

## Executive Summary

The Benchmarking System is a distributed, scalable platform for automated testing of Excel AI agents. It consists of two main components:

1. **Benchmarking Service** - Modal-based backend for executing benchmarks and verification
2. **Benchmark UI** - Next.js frontend for viewing results and manual grading

The system is designed for **high reliability**, **horizontal scalability**, and **fast iteration cycles** for a 30-person AI startup.

---

## System Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         USER LAYER                              │
│  Product Engineers & Researchers                                │
│  └─> Web Browser (benchmark_ui)                                │
└────────────────────────┬────────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────────────┐
│                    PRESENTATION LAYER                            │
│  ┌────────────────────────────────────────────────────────┐    │
│  │  Next.js App (benchmark_ui)                            │    │
│  │  - React 19 + TypeScript                              │    │
│  │  - Radix UI Components                                │    │
│  │  - Tailwind CSS                                       │    │
│  │  - JWT Authentication                                 │    │
│  └────────────────────────────────────────────────────────┘    │
└────────────────────────┬────────────────────────────────────────┘
                         │ REST API (FastAPI)
                         ▼
┌─────────────────────────────────────────────────────────────────┐
│                    APPLICATION LAYER                             │
│  ┌────────────────────────────────────────────────────────┐    │
│  │  Modal Apps (benchmarking service)                     │    │
│  │  ├─> benchmark-service (Main App)                     │    │
│  │  │   ├─> benchmark_api() - FastAPI endpoints         │    │
│  │  │   ├─> run_shortcut() - Browser automation         │    │
│  │  │   ├─> run_longcut() - AWS execution               │    │
│  │  │   ├─> run_unified_verification()                  │    │
│  │  │   ├─> run_programmatic_verification()             │    │
│  │  │   └─> DatabaseService (Centralized DB)            │    │
│  │  └─> verification-api                                 │    │
│  │      └─> verification_api() - Learning endpoints     │    │
│  └────────────────────────────────────────────────────────┘    │
└────────────────────────┬────────────────────────────────────────┘
                         │
        ┌────────────────┼────────────────┐
        ▼                ▼                ▼
┌──────────────┐  ┌──────────────┐  ┌──────────────┐
│ EXECUTION    │  │  STORAGE     │  │  EXTERNAL    │
│              │  │              │  │  SERVICES    │
│ - Playwright │  │ - PostgreSQL │  │ - AWS SQS    │
│ - Browser    │  │ - GCS        │  │ - DynamoDB   │
│   Automation │  │ - Ocean      │  │ - Shortcut   │
│ - Queue Mgmt │  │              │  │   UI         │
└──────────────┘  └──────────────┘  └──────────────┘
```

---

## Core Design Principles

### 1. **Scalability Through Modal**
- **Auto-scaling**: 1-700 containers per function
- **Resource isolation**: Separate functions for different workloads
- **Queue-based throttling**: Max 300 concurrent Playwright instances
- **Fire-and-forget patterns**: Non-blocking verification spawns

### 2. **Reliability Through Redundancy**
- **Dual persistence**: PostgreSQL + Fundamental Ocean
- **Atomic database operations**: Transaction safety
- **Timeout protection**: 6000s for execution, 3900s for verification
- **Error tracking**: Console errors, network traces, execution times

### 3. **Speed Through Parallelization**
- **Stage 1**: Browser automation runs (700 max containers)
- **Stage 2**: Multiple parallel verifications (100 max containers)
- **Programmatic verification**: Async spawn (fire-and-forget)
- **Database pooling**: 2-5 centralized DB containers

### 4. **Maintainability Through Separation**
- **Clear boundaries**: Service layer, runners, verification, deployment
- **Type safety**: Pydantic models throughout
- **Unified interfaces**: Adapter pattern for Shortcut/Longcut
- **Consistent patterns**: FastAPI routes, Modal functions

---

## Key Components

### Backend (benchmarking/)

#### **Service Layer** (`service/`)
- **main.py**: Core orchestration logic (1500+ lines)
- **app.py**: Modal function definitions
- **database.py**: Client interface to PostgreSQL
- **routes/**: FastAPI endpoints
  - `benchmark_routes.py`: Start/query benchmarks
  - `learning_routes.py`: Verification endpoints
  - `test_handler_routes.py`: Test CRUD operations

#### **Execution Layer** (`runners/`)
- **playwright_runner.py**: Browser automation orchestrator
- **browser_utils.py**: File upload, query input, loading detection
- **fetch_cookie.py**: Authentication cookie management

#### **Verification Layer** (`programmatic_verification/`)
- **verification_core.py**: Core scoring pipeline
- **verifier_definitions/**: 7 verification strategies
  - `verifier_accuracy.py`: Default cell-by-cell comparison
  - `verifier_spreadsheetbench.py`: Protocol-based scoring
  - `verifier_root_cause.py`: Error pattern detection
  - And 4 more specialized verifiers
- **verifier_utils/**: 15+ Excel comparison utilities

#### **Infrastructure** (`deployment/`)
- **image.py**: Docker/Modal image definitions
- **secret.py**: Secret management
- **volume.py**: GCS volume mounting

### Frontend (benchmark_ui/)

#### **Pages** (`app/`)
- **page.tsx**: Main dashboard with authentication
- **layout.tsx**: Root layout with providers

#### **Components** (`components/devtools/`)
- **BenchmarkDashboard.tsx**: Central orchestrator
- **ConsistentUnifiedCard.tsx**: Unified display card
- **SimpleGradingForm.tsx**: Manual grading interface
- **CreateTestDialog.tsx**: Test creation modal
- **AgenticAnalysisDisplay.tsx**: AI analysis viewer

#### **API Routes** (`app/api/`)
- **auth/verify-token/**: JWT verification
- **benchmark/grading/**: Grading CRUD operations

---

## Execution Workflows

### Shortcut Workflow (Browser Automation)

```
1. User submits StartBenchmarkRequest
   └─> FastAPI: POST /start-benchmark

2. For each task:
   └─> modal.Function.spawn(run_shortcut, task)

3. Stage 1: Execution (run_shortcut_impl)
   ├─> acquire_playwright_slot()  [Wait if 300 slots full]
   ├─> Load input file from GCS
   ├─> ShortcutRunner.run()
   │   ├─> Navigate to Shortcut UI
   │   ├─> Upload files
   │   ├─> Send task description
   │   ├─> Wait for agent completion
   │   └─> Download output
   ├─> Save result JSON to /data/task/{request_id}/
   ├─> Write to Ocean (BenchmarkExecution)
   ├─> Increment DB counter (stage1_complete)
   └─> release_playwright_slot()

4. Stage 2: Verification (if golden_file present)
   └─> For each verification run (default: 1):
       └─> modal.Function.spawn(run_unified_verification, task, output)

5. Unified Verification (run_unified_verification_impl)
   ├─> Programmatic Verification [Fire-and-forget]
   │   └─> modal.Function.spawn(run_programmatic_verification)
   │       ├─> core_verification() [Pure scoring]
   │       ├─> add_ai_summary_to_result()
   │       └─> save_programmatic_verification()
   │           ├─> Save to PostgreSQL
   │           └─> Save to Ocean
   │
   └─> Agentic Verification [Optional]
       └─> Browser-based semantic validation

6. Results accessible via:
   ├─> GET /benchmarks/{request_id}
   ├─> GET /scores/{request_id}
   └─> benchmark_ui dashboard
```

### Longcut Workflow (AWS Queue)

```
1. User submits StartLongcutBenchmarkRequest
   └─> FastAPI: POST /start-longcut-benchmark

2. For each task:
   └─> modal.Function.spawn(run_longcut, task)

3. AWS Job Submission (run_longcut_impl)
   ├─> Assume AWS role via web identity
   ├─> Send message to SQS queue
   ├─> Create DynamoDB entry (status=QUEUED)
   └─> Poll DynamoDB every 10s until RUNNING/SUCCESS/FAILED

4. AWS Worker (External)
   ├─> Consume SQS message
   ├─> Update DynamoDB (status=RUNNING)
   ├─> Execute agent in Excel environment
   ├─> Save output to GCS: gs://shortcut_bg_task/benchmark_runs/
   └─> Update DynamoDB (status=SUCCESS)

5. Verification (same as Shortcut)
   └─> run_unified_verification_impl()
       ├─> Programmatic verification
       └─> Optional agentic verification
```

---

## Data Flow

```
┌────────────────────────────────────────────────────────────┐
│  INPUT LAYER                                               │
│  - Input File (.xlsx)                                      │
│  - Golden File (.xlsx)                                     │
│  - Task Description                                        │
└────────────┬───────────────────────────────────────────────┘
             ▼
┌────────────────────────────────────────────────────────────┐
│  STAGE 1: EXECUTION                                        │
│  Browser Automation → Shortcut UI → Agent Output          │
│  └─> /data/task/{request_id}/task_{task_id}/outputs/      │
└────────────┬───────────────────────────────────────────────┘
             ▼
┌────────────────────────────────────────────────────────────┐
│  STAGE 2: VERIFICATION                                     │
│  ┌──────────────────────────────────────────────────┐     │
│  │  Programmatic Verification                       │     │
│  │  ├─> WorkbookProxy reads:                       │     │
│  │  │   - Input file (initial state)               │     │
│  │  │   - Golden file (expected output)            │     │
│  │  │   - Agent output (actual output)             │     │
│  │  ├─> Verification strategy (by tags)            │     │
│  │  ├─> Score calculation (0-10)                   │     │
│  │  ├─> AI summary generation                      │     │
│  │  └─> Save to PostgreSQL + Ocean                 │     │
│  └──────────────────────────────────────────────────┘     │
│  ┌──────────────────────────────────────────────────┐     │
│  │  Agentic Verification (Optional)                 │     │
│  │  └─> Browser-based semantic validation          │     │
│  └──────────────────────────────────────────────────┘     │
└────────────┬───────────────────────────────────────────────┘
             ▼
┌────────────────────────────────────────────────────────────┐
│  PERSISTENCE LAYER                                         │
│  ├─> PostgreSQL (benchmark_runs, scores)                  │
│  ├─> Fundamental Ocean (BenchmarkExecution, VerificationResult) │
│  └─> File System (/data/task/{request_id}/)               │
└────────────┬───────────────────────────────────────────────┘
             ▼
┌────────────────────────────────────────────────────────────┐
│  PRESENTATION LAYER                                        │
│  benchmark_ui → Dashboard → Results & Grading             │
└────────────────────────────────────────────────────────────┘
```

---

## Concurrency Control

### Problem
700 max Playwright containers would exhaust browser resources.

### Solution: Modal Queue with Token Management

```python
# Initialization (one-time)
queue = modal.Queue.from_name("playwright-queue")
for i in range(300):
    queue.put(i)  # 300 tokens

# Usage in run_shortcut_impl()
token = acquire_playwright_slot(timeout=300)  # Blocks if all 300 taken
try:
    runner.run(task)
finally:
    release_playwright_slot(token)  # Always release
```

**Benefits:**
- Prevents resource exhaustion
- Graceful degradation under load
- Fair queueing (FIFO)
- Timeout protection (300s)

---

## Scaling Characteristics

| Component | Max Containers | Scaledown | Timeout | Purpose |
|-----------|---------------|-----------|---------|---------|
| `benchmark_api` | 5 | 300s | 300s | FastAPI endpoints |
| `verification_api` | 1 | 300s | 300s | Learning endpoints |
| `run_shortcut` | 700 | 1800s | 6000s | Browser automation |
| `run_longcut` | 200 | 1800s | 3900s | AWS execution |
| `run_unified_verification` | 100 | 1800s | 3900s | Verification orchestrator |
| `run_programmatic_verification` | 100 | 1800s | 3900s | Scoring engine |
| `DatabaseService` | 2-5 | 1800s | 3900s | Centralized DB pool |

**Total Capacity:**
- **700 concurrent benchmark executions** (limited by Playwright queue to 300 active)
- **100 concurrent verifications**
- **1000+ requests/minute** through FastAPI

---

## Technology Stack Summary

### Backend
- **Modal** - Serverless orchestration
- **FastAPI** - REST API framework
- **Playwright** - Browser automation
- **OpenPyxL/Calamine** - Excel file handling
- **PostgreSQL** - Primary database
- **Google Cloud Storage** - File persistence
- **Fundamental Ocean** - Long-term data archive
- **Anthropic Claude** - AI summaries
- **AWS SDK** - SQS/DynamoDB (Longcut)

### Frontend
- **Next.js 15** - React meta-framework
- **React 19** - UI library
- **TypeScript** - Type safety
- **Radix UI** - Headless components
- **Tailwind CSS** - Styling
- **Vercel AI SDK** - AI integration
- **Jose** - JWT verification
- **Zod** - Schema validation

---

## Security & Access Control

### Authentication
- **OAuth-style flow** via Shortcut auth service
- **JWT tokens** with `HS256` algorithm
- **Token verification** on every protected route
- **localStorage** persistence with re-verification

### Authorization
- **Edit access**: Restricted to `@altera.al` email addresses
- **Read access**: All authenticated users
- **API access**: JWT bearer token in Authorization header

### Secrets Management
- **Modal Secrets**: API keys, credentials
- **Environment Variables**: Configuration
- **GCP Service Accounts**: Cloud resource access

---

## Observability

### Logging
- **Modal Dashboard**: Full execution traces
- **Console logs**: All Python print statements
- **Network traces**: HTTP request/response logs
- **Error tracking**: Console errors from browser

### Monitoring
- **Execution times**: Stored in database
- **Completion rates**: stage1_complete, stage2_complete counters
- **Queue depth**: Playwright queue size monitoring
- **Database connections**: Pool utilization

### Debugging
- **File artifacts**: JSON metadata in `/data/task/`
- **Video recordings**: Optional Playwright videos
- **Share links**: Shortcut session URLs
- **Annotated outputs**: Colored diff files

---

## Disaster Recovery

### Data Backup
- **PostgreSQL**: GCP Cloud SQL automated backups
- **Ocean**: Immutable append-only storage
- **GCS**: File versioning enabled

### Failure Handling
- **Timeout protection**: All functions have timeouts
- **Retry logic**: Exponential backoff with tenacity
- **Graceful degradation**: Queue-based throttling
- **Error isolation**: Separate containers prevent cascading failures

### Recovery Procedures
1. **Benchmark re-run**: Idempotent task definitions
2. **Verification re-run**: Can reuse Stage 1 outputs
3. **Database recovery**: Point-in-time restore available
4. **File recovery**: GCS versioning and soft delete

---

## Future Scaling Considerations

### Current Bottlenecks
1. **Playwright queue (300)**: Can increase with more browser resources
2. **Database connections**: Centralized pool limits to ~20 connections
3. **GCS I/O**: Large Excel files may slow down

### Recommended Improvements
1. **Increase Playwright queue to 500** with more Modal GPU instances
2. **Add read replicas** for PostgreSQL (queries)
3. **Implement caching layer** (Redis) for frequently accessed data
4. **Add CDN** for static file downloads
5. **Implement webhook notifications** instead of polling
6. **Add distributed tracing** (OpenTelemetry)

---

## Related Documents

- [02-getting-started.md](./02-getting-started.md) - Quick setup guide
- [03-api-reference.md](./03-api-reference.md) - API endpoint documentation
- [04-development-guide.md](./04-development-guide.md) - Best practices
- [05-troubleshooting.md](./05-troubleshooting.md) - Common issues
- [06-database-schema.md](./06-database-schema.md) - Data models
- [07-verification-system.md](./07-verification-system.md) - Verification pipeline
- [08-frontend-integration.md](./08-frontend-integration.md) - UI integration guide

---

**Questions or Issues?** Contact the infrastructure team or file an issue in the repository.
