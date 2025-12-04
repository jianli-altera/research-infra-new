# API Reference

Quick reference for all API endpoints between frontend and backend.

## Base URL

`NEXT_PUBLIC_MODAL_API_BASE_URL` from frontend config

Example: `https://shortcut-longdev--benchmark-service-prod-benchmark-api.modal.run`

---

## V1 REST API

The modern, versioned REST API. See [../api/README.md](../api/README.md) for full documentation.

### Benchmark Runs (`/v1/benchmark-runs`)

| Method | Endpoint | Purpose |
|--------|----------|---------|
| GET | `/v1/benchmark-runs/` | List runs with pagination and filters |
| GET | `/v1/benchmark-runs/creators` | List unique creators |
| GET | `/v1/benchmark-runs/agent-server-urls` | List unique agent server URLs |
| POST | `/v1/benchmark-runs/` | Create new benchmark run |
| GET | `/v1/benchmark-runs/{id}` | Get run details (supports CSV export) |
| GET | `/v1/benchmark-runs/{id}/{task_id}` | Get task execution details |
| DELETE | `/v1/benchmark-runs/{id}` | Cancel/soft-delete run |

### Tasks (`/v1/tasks`)

| Method | Endpoint | Purpose |
|--------|----------|---------|
| GET | `/v1/tasks` | List tasks with pagination |
| GET | `/v1/tasks/tags` | List all unique tags |
| GET | `/v1/tasks/by-uuid/{uuid}` | Get task by UUID |
| GET | `/v1/tasks/{id}/all` | Get all versions of a task |
| GET | `/v1/tasks/{id}` | Get active task by ID |
| POST | `/v1/tasks` | Create task (multipart form) |
| PATCH | `/v1/tasks/{id}` | Update task |
| DELETE | `/v1/tasks/{id}` | Soft-delete task |

### Repository (`/v1/repository`)

| Method | Endpoint | Purpose |
|--------|----------|---------|
| GET | `/v1/repository/pull-requests` | List open PRs from GitHub |

---

## Legacy API

Historical endpoints maintained for backward compatibility.

### Test Management (Legacy)

| Method | Endpoint | Purpose |
|--------|----------|---------|
| GET | `/benchmark/tasks` | Fetch test cases with pagination |
| GET | `/tests` | Get all test cases |
| GET | `/tests/{task_id}` | Get test case by ID |
| GET | `/tags` | Get all available tags |
| POST | `/create-test` | Create new test case (multipart) |
| PUT | `/update-test/{task_id}` | Update test case |
| DELETE | `/delete-test/{task_id}` | Delete test case |
| POST | `/delete-tests-batch` | Batch delete test cases |
| PUT | `/set-test-tags/{task_id}` | Set tags on test case |
| POST | `/tests-by-tags` | Get test cases by tags |
| DELETE | `/delete-tests-by-tags` | Delete tests by tags |
| GET | `/export-test/{task_id}` | Export test as ZIP |
| POST | `/export-tests-by-tags` | Export tests by tags as ZIP |

### Visualization (Legacy)

| Method | Endpoint | Purpose |
|--------|----------|---------|
| GET | `/modal-function-details` | Get Modal function statistics |
| GET | `/modal-function-details/stream` | SSE stream of Modal stats |
| GET | `/modal-url` | Get Modal app URL |

### Verification (Separate API)

| Method | Endpoint | Purpose |
|--------|----------|---------|
| POST | `/learning/register-benchmark` | Register external benchmark |
| POST | `/learning/verify` | Run verification on output |
| POST | `/learning/verify-with-file` | Verification with file upload |

### Helper Endpoints

| Method | Endpoint | Purpose |
|--------|----------|---------|
| GET | `/health` | Health check with DB stats |
| GET | `/files/{file_path:path}` | Serve files (webm, json, xlsx, pdf) |

---

## Authentication

All protected endpoints expect:
```
Authorization: Bearer <jwt_token>
# or
Authorization: ApiKey <api_key>
```

## Response Codes

| Code | Meaning |
|------|---------|
| 200 | Success |
| 201 | Resource created |
| 204 | Successful deletion |
| 400 | Bad request (invalid params) |
| 401 | Unauthorized (missing/invalid token) |
| 404 | Resource not found |
| 409 | Resource already exists |
| 422 | Validation error (Pydantic) |
| 500 | Server error |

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

## File Access Pattern

Backend serves files from GCS mount at `/data`:
- Task files: `/data/tasks/{task_id}/`
- Agent outputs: `/data/outputs/{run_id}/`

Frontend accesses via `/files/{relative_path}` endpoint.

## Key Implementation Files

| Component | File |
|-----------|------|
| V1 API Router | `benchmarking/service/api/v1/router.py` |
| V1 Models | `benchmarking/service/api/v1/models.py` |
| Benchmark Run Endpoints | `benchmarking/service/api/v1/endpoints/benchmark_runs/` |
| Task Endpoints | `benchmarking/service/api/v1/endpoints/tasks.py` |
| Repository Endpoints | `benchmarking/service/api/v1/endpoints/repository.py` |
| Test Handler Routes (Legacy) | `benchmarking/service/routes/test_handler_routes.py` |
| Verification Routes (Legacy) | `benchmarking/service/routes/learning_routes.py` |
| Visualization Routes (Legacy) | `benchmarking/service/routes/visualization_routes.py` |
| Helper Routes (Legacy) | `benchmarking/service/routes/helper_routes.py` |
