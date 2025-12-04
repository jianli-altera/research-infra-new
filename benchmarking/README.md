# Benchmarking Service

Modal-based benchmarking service for evaluating spreadsheet AI agents through automated testing and verification.

## Quick Start

### Deployment

```bash
# From repository root
./benchmarking/service/deploy_dev.sh

# Options:
# --app: Deploy only main benchmark app (skips verification API and Playwright queue)
```

**Environment Configuration**: Create `/benchmarking/.env`:

```bash
# Modal app names
SHORTCUT_RUNNER_APP_NAME=benchmark-service-yourname
VERIFICATION_APP_NAME=verification-api-yourname
```

Defaults to `longdev` Modal environment. Override with `MODAL_ENV` before running.

## Overview

Orchestrates end-to-end benchmark testing: runs tasks via SDK automation, validates outputs against golden files, scores with programmatic and AI-based evaluation.

## Core Features

- **Automated Task Execution**: HTTP-based automation via shortcut_sdk
- **Dual Verification**: Programmatic (cell-by-cell comparison) + AI-based (semantic understanding)
- **SDK Runner**: Modal-based runs for quick iteration

## Directory Structure

### `service/` - Core Service Logic
- `main.py`: Modal entry with key functions (run_benchmark_task, run_verification, benchmark_api)
- `routes/`: API endpoints for benchmarks, visualization, test handling
- `db/database.py`: PostgreSQL integration
- `agents/`: AI agents for diff analysis and summaries

### `runners/` - SDK Automation
- `sdk_runner.py`: HTTP-based runner using shortcut_sdk.WorkbookClient
- `fetch_cookie.py`: Authentication cookie management
- `browser_utils.py`: Helper utilities

### `programmatic_verification/` - Automated Scoring
- `verifier_definitions/`: Verification strategies (accuracy, spreadsheetbench, fallback)
- `verifier_utils/`: Excel comparison utilities
- `run_task_verifier.py`: Main verifier entry point

### `deployment/` - Modal Configuration
- `image.py`: Container image definitions
- `secret.py`: Secret management
- `volume.py`: GCS volume mounting

### `type/` - Data Models
- `event.py`: Core types (TaskDefinition, ScoreDataPoint, ShortcutRunnerResult)

### `cli/` - Command-Line Tools
- `external_benchmark_example.py`: Run external benchmarks
- `summarize_eval_example.py`: Generate summaries
- `tag_manager.py`: Manage task tags

## Workflow

### Execution Flow

1. **Task Submission**: Client submits TaskDefinition with description, files, and golden reference
2. **Stage 1 - Agent Run**: SDK runner executes via HTTP (no browser), saves output to `/data/task/{request_id}/task_{task_id}/outputs/`
3. **Stage 2 - Verification**: Multiple verification runs compare output vs golden
   - Programmatic: Cell-by-cell accuracy (0-10 scale)
   - AI: Semantic correctness evaluation
4. **Scoring & Storage**: Results saved to PostgreSQL, accessible via FastAPI endpoints

### Verification Modes

- **Default**: Both programmatic + AI verification
- **`programmatic_only=True`**: Skip AI verification, faster execution
- **Golden Diff**: Optional diff description to guide AI scoring

## Setup

```bash
# Install dependencies
uv pip install -e .

# Deploy to Modal
modal deploy service/main.py
```

### Environment Variables
Create `.env`:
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
    task_id="test_001_run_0",
    task_description="Calculate average sales",
    spreadsheet_template_file="/data/tasks/test_001/input.xlsx",
    golden_file="/data/tasks/test_001/golden.xlsx",
    tags=["accuracy"]
)

modal run service.main::run_benchmark_task --task-definition task
```

## Key Concepts

- **Request ID**: Unique identifier for benchmark run (can contain multiple tasks)
- **Task ID**: Specific task with run number suffix (e.g., `task_001_run_0`)
- **Golden File**: Reference output for verification
- **Verification Runs**: Multiple independent attempts to reduce variance
- **Modal Queue**: Rate-limits concurrent SDK instances (default: 500)

## API Endpoints

FastAPI server at `benchmark_api()`:
- `GET /v1/benchmark-runs` - List all runs
- `GET /v1/benchmark-runs/{id}` - Get run details
- `GET /v1/tasks` - List tasks
- `POST /v1/tasks` - Create task
- `GET /v1/repository/pull-requests` - List open PRs

## Authentication

Two methods:

**1. JWT Token** - For web UI:
```
Authorization: Bearer <jwt-token>
```

**2. API Key** - For scripts:
```
Authorization: ApiKey <api-key>
```

### Setup

Create Modal secret `benchmark-api-key` with two keys:

| Key | Value | Generate |
|-----|-------|----------|
| `BENCHMARK_API_KEY` | Secure string | `openssl rand -hex 32` |
| `JWT_SECRET_BACKEND_AUTH` | Copy from auth service | Must match JWT signing secret |

Add to `benchmark_ui/.env.local`:
```bash
JWT_SECRET_BACKEND_AUTH=<same-value-as-modal-secret>
```

### Verification

```bash
# Check Modal secret
# Visit https://modal.com/secrets/shortcut/longdev/benchmark-api-key

# Test with API key
curl -X GET "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/v1/benchmark-runs?limit=1" \
  -H "Authorization: ApiKey YOUR_API_KEY"
```

## Querying Results

Use REST API for programmatic access:

```bash
# List runs
curl -X GET "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/v1/benchmark-runs?limit=10" \
  -H "Authorization: ApiKey YOUR_API_KEY"

# Get specific run
curl -X GET "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/v1/benchmark-runs/benchmark_20250122" \
  -H "Authorization: ApiKey YOUR_API_KEY"
```

**API Documentation**: See [docs/api/README.md](docs/api/README.md) or [service/api/v1/endpoints/](service/api/v1/endpoints/)

## Related Documentation

- [docs/](docs/) - Complete documentation
- [docs/api/](docs/api/) - API reference
- [docs/architecture/](docs/architecture/) - System architecture
- [docs/verification/](docs/verification/) - Verification system
- [docs/howto/](docs/howto/) - How-to guides
