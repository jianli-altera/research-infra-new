# Benchmarking Service

Modal-based benchmarking service for evaluating spreadsheet AI agents through automated testing and verification.

## Quick Start

### Deployment

Use the `deploy_dev.sh` script to deploy the benchmarking service to Modal:

```bash
# From the repository root
./benchmarking/service/deploy_dev.sh
```

The script will deploy both the benchmark API and verification API, then initialize the Playwright queue.

**Options:**
- `--app`: Deploy only the main benchmark app (skips verification API and Playwright queue initialization)

**Environment Configuration:**

Create a `.env` file in the `/benchmarking` directory to customize deployment settings:

```bash
# /benchmarking/.env

# Name for the benchmark service Modal app (default: benchmark-service)
SHORTCUT_RUNNER_APP_NAME=benchmark-service-yourname

# Name for the verification API Modal app (default: verification-api)
VERIFICATION_APP_NAME=verification-api-yourname
```

The script defaults to deploying to the `longdev` Modal environment. You can override this by setting `MODAL_ENV` before running the script.

## Overview

This service orchestrates end-to-end benchmark testing of AI agents working with spreadsheets. It runs tasks via Playwright automation, validates outputs against golden files, and scores performance using both programmatic and AI-based evaluation.

## Core Features

- **Automated Task Execution**: Browser automation via Playwright to run spreadsheet tasks
- **Two-Stage Workflow**:
  - Stage 1: Agent performs the task
  - Stage 2: Multiple verification runs validate output quality
- **Dual Verification**: Programmatic scoring (cell-by-cell comparison) + AI-based evaluation (semantic understanding)
- **Multi-Platform Support**:
  - **Shortcut**: Modal-based runs for quick iteration
  - **Longcut**: AWS-based runs for production workloads

## Directory Structure

### `service/` - Core Service Logic
- **`main.py`**: Modal entry point with key functions:
  - `run_shortcut()` - Execute benchmark task with agent
  - `run_longcut()` - AWS-based task execution
  - `run_verification()` - Verify outputs against golden files
  - `benchmark_api()` - FastAPI endpoints for results/management
- `routes/` - API endpoints for benchmarks, visualization, and test handling
- `database.py` - PostgreSQL integration for storing scores and metadata
- `agents/` - AI agents for analyzing diffs and generating summaries

### `runners/` - Playwright Automation
- `playwright_runner.py` - Main runner that drives browser automation
- `fetch_cookie.py` - Authentication cookie management
- `browser_utils.py` - Helper utilities for browser interactions

### `programmatic_verification/` - Automated Scoring
- `verifier_definitions/` - Different verification strategies:
  - `verifier_accuracy.py` - Cell-by-cell accuracy comparison
  - `verifier_spreadsheetbench.py` - SpreadsheetBench protocol
  - `fallback_verifier.py` - Generic fallback verification
- `verifier_utils/` - Excel comparison utilities (formulas, ranges, cells)
- `run_task_verifier.py` - Main entry point for running verifiers

### `deployment/` - Modal Configuration
- `image.py` - Container image definitions (base + Playwright)
- `secret.py` - Secret management (API keys, credentials)
- `volume.py` - GCS volume mounting for persistent storage

### `type/` - Data Models
- `event.py` - Core types:
  - `TaskDefinition` - Single benchmark task specification
  - `LongcutRunDefinition` - Multi-turn AWS workflow
  - `ScoreDataPoint` - Verification results
  - `ShortcutRunnerResult` - Task execution results

### `cli/` - Command-Line Tools
- `external_benchmark_example.py` - Run external benchmarks
- `summarize_eval_example.py` - Generate evaluation summaries
- `tag_manager.py` - Manage task tags

## How It Works

### Benchmark Execution Flow

1. **Task Submission**: Client submits `TaskDefinition` with task description, files, and golden reference
2. **Stage 1 - Agent Run**:
   - `run_shortcut()` or `run_longcut()` spawns Modal container
   - Playwright runner opens browser, loads files, sends task to agent
   - Agent works on spreadsheet, output saved to `/data/task/{request_id}/task_{task_id}/outputs/`
3. **Stage 2 - Verification** (spawned in parallel):
   - Multiple verification runs compare output vs golden file
   - Programmatic verification: Cell-by-cell accuracy scoring (0-10 scale)
   - AI verification: Agent evaluates semantic correctness and provides reasoning
4. **Scoring & Storage**:
   - Scores saved to PostgreSQL database
   - Results accessible via FastAPI endpoints
   - Videos, traces, and metadata stored in GCS volume

### Verification Modes

- **Default**: Both programmatic + AI verification
- **`programmatic_only=True`**: Skip AI verification, faster execution
- **Golden Diff**: Optional diff description to guide AI scoring

## Setup

### Prerequisites
```bash
# Install dependencies
uv pip install -e .

# Deploy to Modal
modal deploy service/main.py
```

### Environment Variables
Create `.env` with:
```
SHORTCUT_RUNNER_APP_NAME=benchmark-service
SHORTCUT_URL=https://dev.tryshortcut.ai
GCP_CREDENTIALS_JSON=<credentials>
ANTHROPIC_API_KEY=<key>
```

### Running Benchmarks

```python
from benchmarking.service.type.event import TaskDefinition

task = TaskDefinition(
    request_id="benchmark_run_123",
    original_task_id="test_001",
    task_description="Calculate average sales by region",
    task_id="test_001_run_0",
    trial_number=0,
    num_verification_runs=3,
    spreadsheet_template_file="/data/tasks/test_001/input.xlsx",
    reference_data_files=[],
    model="claude-sonnet-4-20250514",
    tags=["accuracy"],
    golden_file="/data/tasks/test_001/golden.xlsx",
)

# Via Modal CLI
modal run service.main::run_shortcut --task-definition task
```

## Key Concepts

- **Request ID**: Unique identifier for a benchmark run (can contain multiple tasks)
- **Task ID**: Specific task identifier with run number suffix (e.g., `task_001_run_0`)
- **Golden File**: Reference output for verification
- **Verification Runs**: Multiple independent verification attempts to reduce variance
- **Modal Queue**: Rate-limits concurrent Playwright instances (default: 300)

## API Endpoints

FastAPI server at `benchmark_api()` provides:
- `GET /benchmarks` - List all benchmark runs
- `GET /benchmarks/{request_id}` - Get specific run details
- `GET /scores/{request_id}` - Fetch verification scores
- `POST /visualize` - Generate diff visualizations

## Authentication

The Benchmark API supports two authentication methods for secure access to benchmark data and operations.

### Authentication Methods

**1. JWT Token** - For web UI and authenticated users
```
Authorization: Bearer <jwt-token>
```

**2. API Key** - For scripts and programmatic access
```
Authorization: ApiKey <api-key>
```

### Setup Guide

#### Backend Configuration (Modal Secret)

Create a Modal secret named `benchmark-api-key` with two keys:

| Key | Value | How to Generate |
|-----|-------|-----------------|
| `BENCHMARK_API_KEY` | Any secure string | `openssl rand -hex 32` |
| `JWT_SECRET_BACKEND_AUTH` | Copy from your auth service | Must match your JWT signing secret |

**Setup via Modal Dashboard:**
```
https://modal.com/secrets/shortcut/longdev/benchmark-api-key
```

**Important Rules:**
1. **One secret with two keys** - Don't create separate secrets
2. **JWT secret must match** - Same value in Modal, frontend, and auth service
3. **Never commit secrets** - `.env.local` is in `.gitignore`

#### Frontend Configuration

Add to `benchmark_ui/.env.local`:
```bash
JWT_SECRET_BACKEND_AUTH=<same-value-as-modal-secret>
```

The JWT secret must be identical in both Modal and frontend for token validation to work.

### Verification

```bash
# Check Modal secret has both keys
# Go to https://modal.com/secrets/shortcut/longdev/benchmark-api-key

# Check frontend has JWT secret
cat benchmark_ui/.env.local | grep JWT_SECRET_BACKEND_AUTH

# Test with API key
curl -X GET "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/v1/benchmark-runs?limit=1" \
  -H "Authorization: ApiKey YOUR_API_KEY"

# Test without auth (should return 401)
curl -X GET "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/v1/benchmark-runs?limit=1"
```

### Troubleshooting

**401 "Authentication required"**
- Missing Authorization header
- Check header format: `Bearer <token>` or `ApiKey <key>`

**401 "Invalid token"**
- JWT_SECRET_BACKEND_AUTH mismatch between frontend and backend
- Token expired

**401 "Invalid API key"**
- API key doesn't match Modal secret value

**"JWT_SECRET_BACKEND_AUTH not configured"**
- Add the key to Modal secret `benchmark-api-key`
- Redeploy: `modal deploy service/main.py`

## Querying Benchmark Results

Use the Benchmarking REST API for programmatic access:

**REST API Endpoints** (`/v1/benchmark-runs`):
- `GET /v1/benchmark-runs` - List all benchmark runs with pagination
- `GET /v1/benchmark-runs/{benchmark_run_id}` - Get detailed run information
- Supports filtering, pagination, and CSV export

**Authentication Required**: All API endpoints require authentication via API key or JWT token (see Authentication section above).

Example with API key:
```bash
# List benchmark runs
curl -X GET "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/v1/benchmark-runs?limit=10" \
  -H "Authorization: ApiKey YOUR_API_KEY"

# Get specific run details
curl -X GET "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/v1/benchmark-runs/benchmark_20250122" \
  -H "Authorization: ApiKey YOUR_API_KEY"
```

**API Documentation**: See [benchmark_runs.py](service/api/v1/endpoints/benchmark_runs.py) for full endpoint details
