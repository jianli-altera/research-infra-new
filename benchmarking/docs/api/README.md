# Benchmark Run REST APIs (v1)

RESTful API endpoints for managing benchmark runs. Data sourced from Ocean SDK.

## Quick Reference

### Endpoints

**GET /v1/benchmark-runs**
- List benchmark runs with pagination
- Query params: `page`, `page_size`, `status`
- Returns: Paginated list with completion stats

**GET /v1/benchmark-runs/{benchmarkRunId}**
- Get detailed run information
- Query param: `format` (json or csv)
- Returns: Full run details or CSV download with execution status per execution_id

## REST Conventions

**HTTP Methods**
- `GET` - Read/retrieve resources
- `POST` - Create new resources (future)
- `DELETE` - Remove resources (future)

**URL Naming**
- Plural nouns for collections (`/benchmark-runs`)
- Lowercase with hyphens (`/benchmark-runs`, not `/benchmarkRuns`)
- Path parameters for IDs (`/benchmark-runs/{benchmarkRunId}`)

**Pagination**
- Use `page` and `page_size` query parameters
- Page numbers are 1-indexed
- Check `has_more` flag for additional pages

**Status Codes**
- `200 OK` - Success
- `404 Not Found` - Resource doesn't exist
- `500 Internal Server Error` - Server error

## Examples

### List Benchmark Runs

```bash
# Get first page
curl http://localhost:8000/v1/benchmark-runs

# Get second page with 50 items
curl http://localhost:8000/v1/benchmark-runs?page=2&page_size=50

# Filter by status
curl http://localhost:8000/v1/benchmark-runs?status=running
```

**Response:**
```json
{
  "runs": [
    {
      "benchmark_run_id": "benchmark_20250905_173344_986a1a5c",
      "status": "completed",
      "created_at": "2025-09-05T17:33:44.000Z",
      "updated_at": "2025-09-05T18:15:22.000Z",
      "agent_commit_id": "abc123def456",
      "description": "Weekly benchmark run",
      "completion_percentage": 95.5,
      "execution_summary": {
        "total_tasks": 100,
        "completed_tasks": 95,
        "failed_tasks": 5
      }
    }
  ],
  "total": 150,
  "page": 1,
  "page_size": 20,
  "has_more": true
}
```

### Get Benchmark Run Details

```bash
# Get JSON details
curl http://localhost:8000/v1/benchmark-runs/benchmark_20250905_173344_986a1a5c

# Download as CSV (includes execution-level status data)
curl http://localhost:8000/v1/benchmark-runs/benchmark_20250905_173344_986a1a5c?format=csv -o benchmark.csv
```

**CSV Format:**
The CSV contains execution-level data with these columns:
- `benchmark_run_id` - The benchmark run identifier
- `task_id` - Task identifier (extracted from execution_id when possible)
- `task_repeat_count` - Number of times task is repeated (empty for execution rows)
- `execution_id` - Unique execution identifier
- `status` - Execution status (e.g., "completed", "agent_running", "failed")
- `created_at` - Benchmark run creation timestamp
- `updated_at` - Benchmark run last update timestamp
- `agent_commit_id` - Git commit ID of the agent used

**Response (JSON):**
```json
{
  "benchmark_run_id": "benchmark_20250905_173344_986a1a5c",
  "status": "completed",
  "created_at": "2025-09-05T17:33:44.000Z",
  "updated_at": "2025-09-05T18:15:22.000Z",
  "agent_commit_id": "abc123def456",
  "task_runs": {
    "Task_35_run_1": {
      "status": "completed",
      "execution_id": "exec_123",
      "trial_number": 1
    }
  },
  "completion_percentage": 95.5,
  "execution_summary": {
    "total_tasks": 100,
    "completed_tasks": 95,
    "failed_tasks": 5
  }
}
```

## Data Source

All endpoints read from Ocean data lake via Ocean SDK:

```python
from fundamental_ocean import Ocean

with Ocean() as ocean:
    # List runs
    runs = ocean.benchmark_runs.list(
        status="running",
        limit=20,
        offset=0
    )

    # Get specific run
    run = ocean.benchmark_runs.get_by_id("benchmark_20250905_173344_986a1a5c")
```

Benefits:
- Type-safe Pydantic models
- Connection pooling
- Consistent data models across training/benchmarking/APIs

## Project Structure

```
benchmarking/service/api/v1/
├── models.py                # Shared Pydantic models
├── router.py                # Route aggregation
└── endpoints/
    └── benchmark_runs.py    # Benchmark run operations
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for implementation details.

## Adding New Endpoints

1. Create endpoint file in `endpoints/`
2. Add Pydantic models to `models.py` (if needed)
3. Register in `router.py`

Example:
```python
# endpoints/tasks.py
from fastapi import APIRouter
from benchmarking.service.api.v1.models import TaskListResponse

router = APIRouter()

@router.get("", response_model=TaskListResponse)
async def list_tasks():
    """List all tasks."""
    pass
```

```python
# router.py
from benchmarking.service.api.v1.endpoints import benchmark_runs, tasks

v1_router.include_router(tasks.router, prefix="/tasks", tags=["tasks"])
```

Route available at `/v1/tasks`

## Future Enhancements

Potential additions:
- Additional filters (date ranges, agent commit ID, tags)
- Sorting by different fields
- Aggregate statistics endpoints
- WebSocket support for live updates
- Bulk operations

## Related Documentation

- **Architecture**: [ARCHITECTURE.md](ARCHITECTURE.md) - Design principles and patterns
- **Main Docs**: [../../README.md](../../README.md) - Benchmarking system overview
- **Frontend Integration**: [../frontend/api_reference.md](../frontend/api_reference.md) - Legacy API endpoints
