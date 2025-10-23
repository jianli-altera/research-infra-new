# v1 API Architecture

Scalable, maintainable API structure with clear separation between endpoints, models, and routing.

## Directory Structure

```
api/v1/
├── models.py                    # Shared Pydantic models
├── router.py                    # Route aggregation
└── endpoints/
    ├── benchmark_runs.py        # Benchmark run operations
    ├── tasks.py                 # Task management (future)
    ├── executions.py            # Execution queries (future)
    └── verifications.py         # Verification operations (future)
```

## Design Principles

### Single Responsibility
One file per resource:
- `benchmark_runs.py` → All benchmark run operations
- `tasks.py` → All task operations
- `executions.py` → All execution operations

### Clear Separation

**models.py**: Pydantic models
- Request/response bodies
- Validation logic

**endpoints/*.py**: Route handlers
- Business logic
- Ocean SDK interactions
- Helper functions

**router.py**: Route aggregation
- Combines endpoint routers
- Applies /v1 prefix
- Single import for main app

### REST Conventions

Standard HTTP methods:
- **GET** - Read/retrieve
- **POST** - Create
- **PUT** - Update/replace
- **PATCH** - Partial update
- **DELETE** - Remove

## Adding New Endpoints

**Step 1**: Create endpoint file

```python
# endpoints/tasks.py
from fastapi import APIRouter
from benchmarking.service.api.v1.models import TaskListResponse, TaskDetail

router = APIRouter()

@router.get("", response_model=TaskListResponse)
async def list_tasks():
    """List all tasks."""
    pass

@router.get("/{task_id}", response_model=TaskDetail)
async def get_task(task_id: str):
    """Get task details."""
    pass
```

**Step 2**: Add models (if needed)

```python
# models.py
class TaskListResponse(BaseModel):
    tasks: List[TaskDetail]
    total: int
    page: int
```

**Step 3**: Register in router

```python
# router.py
from benchmarking.service.api.v1.endpoints import benchmark_runs, tasks

v1_router.include_router(tasks.router, prefix="/tasks", tags=["tasks"])
```

Endpoint now available at `/v1/tasks`

## Benefits

**Scalability**
- Files stay focused (~200-400 lines)
- Add endpoints without modifying existing files
- Clear organization as API grows

**Maintainability**
- One file per resource (easy to locate code)
- Helper functions grouped with endpoints
- Clear dependencies

**Testability**
- Test endpoint files independently
- Mock Ocean SDK at endpoint level
- Validate models separately

**Documentation**
- FastAPI auto-generates OpenAPI docs
- Clear docstrings per endpoint
- Tags group related endpoints

**Team Collaboration**
- Work on different endpoint files in parallel
- Minimal merge conflicts
- Clear resource ownership

## Example: Adding POST Endpoint

```python
# endpoints/benchmark_runs.py

@router.post("", status_code=201, response_model=BenchmarkRunDetail)
async def create_benchmark_run(request: CreateBenchmarkRunRequest):
    """
    Create a new benchmark run.

    Returns 201 Created with Location header.
    """
    with Ocean() as ocean:
        run_id = generate_benchmark_run_id()
        run = ocean.benchmark_runs.create(...)
        return run
```

No changes needed in `router.py` or `main.py` - route automatically available.

## Scaling Example

**Current (1 resource)**:
```
api/v1/
├── router.py               # 25 lines
└── endpoints/
    └── benchmark_runs.py   # 300 lines - 5 endpoints
```

**Future (4 resources)**:
```
api/v1/
├── router.py               # 35 lines
└── endpoints/
    ├── benchmark_runs.py   # 300 lines - 5 endpoints
    ├── tasks.py            # 200 lines - 3 endpoints
    ├── executions.py       # 250 lines - 4 endpoints
    └── verifications.py    # 180 lines - 3 endpoints
```

Total: 965 lines in 4 focused files (vs 1 massive 965-line file)

## Best Practices

**DO**
- Keep endpoint files under 400 lines
- Use helper functions for complex logic
- Document with REST conventions
- Return appropriate status codes (200, 201, 404, etc.)
- Use Ocean SDK exclusively for data access

**DON'T**
- Mix multiple resources in one file
- Put business logic in router.py
- Use direct database queries (use Ocean SDK)
- Forget to register new routers in router.py
- Create circular imports

## Implementation Status

Supported endpoints:
- ✅ GET /v1/benchmark-runs (implemented)
- ✅ GET /v1/benchmark-runs/{id} (implemented)
- ⏳ POST /v1/benchmark-runs (ready to add)
- ⏳ DELETE /v1/benchmark-runs/{id} (ready to add)

Add implementations to `endpoints/benchmark_runs.py` - structure is ready.
