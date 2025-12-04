# v1 API Architecture

Scalable, maintainable API structure with clear separation between endpoints, models, and routing.

## Directory Structure

```
api/v1/
├── models.py                    # Shared Pydantic models
├── router.py                    # Route aggregation
└── endpoints/
    ├── benchmark_runs/          # Benchmark run operations
    │   ├── list.py              # List runs with filters
    │   ├── create.py            # Create new benchmark runs
    │   ├── detail.py            # Get run details
    │   ├── task_detail.py       # Get task execution details
    │   └── delete.py            # Cancel/delete runs
    ├── tasks.py                 # Task CRUD operations
    └── repository.py            # GitHub repository endpoints
```

## Design Principles

### Single Responsibility
One file/module per resource:
- `benchmark_runs/` → All benchmark run operations (split into focused files)
- `tasks.py` → All task CRUD operations
- `repository.py` → GitHub repository operations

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

**Step 1**: Create endpoint file in the appropriate location

```python
# endpoints/new_resource.py
from fastapi import APIRouter, Depends
from benchmarking.service.api.v1.models import NewResourceResponse
from benchmarking.service.utils.authorization import authorize

router = APIRouter()

@router.get("", response_model=NewResourceResponse)
async def list_resources(username: str = Depends(authorize)):
    """List all resources."""
    pass
```

**Step 2**: Add models (if needed)

```python
# models.py
class NewResourceResponse(BaseModel):
    resources: List[ResourceDetail]
    page: int
    page_size: int
    has_more: bool
```

**Step 3**: Register in router

```python
# router.py
from benchmarking.service.api.v1.endpoints import new_resource

v1_router.include_router(new_resource.router, prefix="/new-resources", tags=["new-resources"])
```

Endpoint now available at `/v1/new-resources`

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

## Current Structure

```
api/v1/
├── router.py                    # Route aggregation
├── models.py                    # Shared Pydantic models
└── endpoints/
    ├── benchmark_runs/          # 7 endpoints across 5 files
    │   ├── list.py              # GET / and /creators and /agent-server-urls
    │   ├── create.py            # POST /
    │   ├── detail.py            # GET /{id}
    │   ├── task_detail.py       # GET /{id}/{task_id}
    │   └── delete.py            # DELETE /{id}
    ├── tasks.py                 # 8 endpoints (CRUD + tags + versions)
    └── repository.py            # 1 endpoint (pull-requests)
```

Total: 16 v1 endpoints across focused, maintainable files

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

### Benchmark Runs
- ✅ GET /v1/benchmark-runs/ (list with filters)
- ✅ GET /v1/benchmark-runs/creators (list creators)
- ✅ GET /v1/benchmark-runs/agent-server-urls (list agent URLs)
- ✅ POST /v1/benchmark-runs/ (create by tags or task IDs)
- ✅ GET /v1/benchmark-runs/{id} (detail with CSV export)
- ✅ GET /v1/benchmark-runs/{id}/{task_id} (task execution detail)
- ✅ DELETE /v1/benchmark-runs/{id} (cancel/soft-delete)

### Tasks
- ✅ GET /v1/tasks (list with pagination and tag filter)
- ✅ GET /v1/tasks/tags (list all tags)
- ✅ GET /v1/tasks/by-uuid/{uuid} (get by UUID)
- ✅ GET /v1/tasks/{id}/all (get all versions)
- ✅ GET /v1/tasks/{id} (get active task)
- ✅ POST /v1/tasks (create with file upload)
- ✅ PATCH /v1/tasks/{id} (update)
- ✅ DELETE /v1/tasks/{id} (soft-delete)

### Repository
- ✅ GET /v1/repository/pull-requests (list open PRs)
