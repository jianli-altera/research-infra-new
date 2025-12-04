# Benchmark REST APIs (v1)

RESTful API endpoints for managing benchmark runs, tasks, and repository data. Data sourced from Ocean SDK.

## Benchmark Runs Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/v1/benchmark-runs/` | GET | List runs with pagination, filtering by status/creator/agent_server_url |
| `/v1/benchmark-runs/creators` | GET | List unique run creators |
| `/v1/benchmark-runs/agent-server-urls` | GET | List unique agent server URLs |
| `/v1/benchmark-runs/` | POST | Create run (by tags or task IDs) |
| `/v1/benchmark-runs/{id}` | GET | Get detailed run info (JSON or CSV) |
| `/v1/benchmark-runs/{id}/{task_id}` | GET | Get task execution detail |
| `/v1/benchmark-runs/{id}` | DELETE | Cancel/soft-delete run |

## Tasks Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/v1/tasks` | GET | List tasks with pagination/filtering |
| `/v1/tasks/tags` | GET | List all unique tags |
| `/v1/tasks/by-uuid/{uuid}` | GET | Get task by UUID |
| `/v1/tasks/{task_id}/all` | GET | Get all versions (active + inactive) |
| `/v1/tasks/{task_id}` | GET | Get active task |
| `/v1/tasks` | POST | Create task (multipart/form-data) |
| `/v1/tasks/{task_id}` | PATCH | Update task (multipart/form-data) |
| `/v1/tasks/{task_id}` | DELETE | Soft-delete task |

## Repository Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/v1/repository/pull-requests` | GET | Fetch open PRs from GitHub |

## REST Conventions

**Methods**: GET (read), POST (create), PATCH (update), DELETE (remove)

**Naming**: Plural nouns, lowercase-with-hyphens (`/benchmark-runs`)

**Pagination**: `page` and `page_size` params, 1-indexed, check `has_more` flag

**Status Codes**: 200 (OK), 201 (created), 204 (deleted), 400 (bad request), 401 (unauthorized), 404 (not found), 409 (conflict), 500 (error)

## Examples

### List Benchmark Runs
```bash
curl -H "Authorization: Bearer <token>" \
  "http://localhost:8000/v1/benchmark-runs/?page=1&page_size=50&status=running&created_by=john"
```

### Create Benchmark Run
```bash
# By tags
curl -X POST -H "Authorization: Bearer <token>" -H "Content-Type: application/json" \
  -d '{"agent_server_url": "https://agent.example.com", "tags": ["regression"], "task_repeat_count": 1}' \
  http://localhost:8000/v1/benchmark-runs/

# By task IDs
curl -X POST -H "Authorization: Bearer <token>" -H "Content-Type: application/json" \
  -d '{"agent_server_url": "https://agent.example.com", "task_runs": {"task_1": {"repeat_count": 2}}}' \
  http://localhost:8000/v1/benchmark-runs/
```

### Get Run Details
```bash
# JSON
curl -H "Authorization: Bearer <token>" \
  http://localhost:8000/v1/benchmark-runs/benchmark_20250905_173344_986a1a5c

# CSV
curl -H "Authorization: Bearer <token>" \
  "http://localhost:8000/v1/benchmark-runs/benchmark_20250905_173344_986a1a5c?format=csv" -o benchmark.csv
```

### Get Task Execution
```bash
curl -H "Authorization: Bearer <token>" \
  "http://localhost:8000/v1/benchmark-runs/benchmark_20250905_173344_986a1a5c/task_1?include_verifications=true"
```

### Cancel Run
```bash
curl -X DELETE -H "Authorization: Bearer <token>" \
  http://localhost:8000/v1/benchmark-runs/benchmark_20250905_173344_986a1a5c
```

### List Tasks
```bash
curl -H "Authorization: Bearer <token>" \
  "http://localhost:8000/v1/tasks?page=1&page_size=20&tags=regression"
```

### Create Task
```bash
curl -X POST -H "Authorization: Bearer <token>" \
  -F "task_id=new_task" -F "description=Test" -F "tags=regression" \
  -F "initial_file=@initial.xlsx" -F "golden_file=@golden.xlsx" \
  http://localhost:8000/v1/tasks
```

## Data Source

Ocean SDK provides type-safe access to benchmark data:

```python
from fundamental_ocean import Ocean

with Ocean() as ocean:
    runs = ocean.benchmark_runs.list(status="running", limit=20)
    run = ocean.benchmark_runs.get_by_id("benchmark_20250905_173344_986a1a5c")
```

## Project Structure

```
benchmarking/service/api/v1/
├── models.py           # Pydantic models
├── router.py           # Route aggregation
└── endpoints/
    ├── benchmark_runs/ # Run operations (list, create, detail, delete)
    ├── tasks.py        # Task CRUD
    └── repository.py   # GitHub integration
```

## Authentication

All v1 endpoints require authentication:

```
Authorization: Bearer <jwt_token>
Authorization: ApiKey <api_key>
```

## Related Documentation

- [ARCHITECTURE.md](ARCHITECTURE.md) - Design and implementation details
- [../../README.md](../../README.md) - Benchmarking system overview
