# API Reference

**Last Updated:** 2025-01-20
**Base URL:** `https://shortcut-longdev--benchmark-service-benchmark-api.modal.run`

---

## Table of Contents

1. [Authentication](#authentication)
2. [Benchmark Management](#benchmark-management)
3. [Test Management](#test-management)
4. [Verification & Grading](#verification--grading)
5. [Utilities](#utilities)
6. [Error Handling](#error-handling)

---

## Authentication

All API requests (except `/health`) require authentication via JWT token.

### Headers

```http
Authorization: Bearer <jwt_token>
```

### Token Format

JWT payload:
```json
{
  "sub": "user-id",
  "email": "user@altera.al",
  "name": "User Name",
  "aud": "longcut-backend",
  "exp": 1234567890
}
```

---

## Benchmark Management

### Start Shortcut Benchmark

Start a new benchmark run with browser automation.

**Endpoint:** `POST /start-benchmark`

**Request Body:**
```json
{
  "request_id": "benchmark_2025_01_20_001",
  "test_ids": ["test_001", "test_002"],
  "num_runs": 3,
  "num_verification_runs": 2,
  "programmatic_only": false
}
```

**Parameters:**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `request_id` | string | Yes | Unique identifier for this benchmark run |
| `test_ids` | array[string] | Yes | List of test case IDs to run |
| `num_runs` | integer | No | Number of times to run each test (default: 1) |
| `num_verification_runs` | integer | No | Number of verification attempts per run (default: 1) |
| `programmatic_only` | boolean | No | Skip agentic verification (default: false) |

**Response:**
```json
{
  "benchmark_id": "benchmark_2025_01_20_001",
  "status": "started",
  "total_tasks": 6,
  "message": "Benchmark started successfully"
}
```

**Status Codes:**
- `200 OK` - Benchmark started
- `400 Bad Request` - Invalid request body
- `401 Unauthorized` - Missing or invalid token
- `500 Internal Server Error` - Server error

---

### Start Longcut Benchmark

Start a new benchmark run with AWS queue execution.

**Endpoint:** `POST /start-longcut-benchmark`

**Request Body:**
```json
{
  "benchmark_id": "longcut_2025_01_20_001",
  "test_ids": ["test_001"],
  "num_runs": 1,
  "num_verification_runs": 1,
  "programmatic_only": false
}
```

**Parameters:** Same as Start Shortcut Benchmark

**Response:**
```json
{
  "benchmark_id": "longcut_2025_01_20_001",
  "status": "started",
  "total_tasks": 1
}
```

---

### Get Benchmark Status

Retrieve status of a specific benchmark run.

**Endpoint:** `GET /benchmarks/{benchmark_id}`

**Path Parameters:**

| Parameter | Type | Description |
|-----------|------|-------------|
| `benchmark_id` | string | Unique benchmark run identifier |

**Response:**
```json
{
  "benchmark_id": "benchmark_2025_01_20_001",
  "status": "running",
  "stage1_complete": 3,
  "stage1_failed": 0,
  "stage2_complete": 2,
  "total_tasks": 6,
  "created_at": "2025-01-20T10:00:00Z",
  "updated_at": "2025-01-20T10:05:00Z"
}
```

**Status Values:**
- `running` - Benchmark in progress
- `completed` - All tasks completed
- `failed` - Benchmark failed
- `partial` - Some tasks completed, some failed

---

### List Recent Benchmarks

Retrieve recent benchmark runs.

**Endpoint:** `GET /runs-light`

**Query Parameters:**

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `hours` | integer | 12 | Fetch runs from last N hours |

**Example Request:**
```http
GET /runs-light?hours=24
```

**Response:**
```json
{
  "runs": [
    {
      "benchmark_id": "benchmark_2025_01_20_001",
      "status": "completed",
      "total_tasks": 6,
      "stage1_complete": 6,
      "stage2_complete": 6,
      "created_at": "2025-01-20T10:00:00Z"
    }
  ]
}
```

---

### Get Benchmark Details

Retrieve full details of a benchmark run including all tasks and verifications.

**Endpoint:** `GET /runs/{benchmark_id}`

**Response:**
```json
{
  "benchmark_id": "benchmark_2025_01_20_001",
  "status": "completed",
  "total_tasks": 6,
  "created_at": "2025-01-20T10:00:00Z",
  "tasks": [
    {
      "task_id": "test_001_run_1",
      "status": "completed",
      "execution_time_ms": 120000,
      "output_file": "gs://path/to/output.xlsx",
      "share_link": "https://shortcut.ai/session/123",
      "verification_results": [
        {
          "verification_id": "ver_001",
          "score": 8.5,
          "verification_type": "accuracy",
          "execution_time_ms": 30000
        }
      ]
    }
  ]
}
```

---

### Get Longcut Task Groups

Retrieve task groups for a Longcut benchmark.

**Endpoint:** `GET /runs/{benchmark_id}/longcut-details`

**Response:**
```json
{
  "task_groups": [
    {
      "task_id": "test_001",
      "runs": [
        {
          "run_id": "run_001",
          "status": "SUCCESS",
          "output_file": "gs://path/to/output.xlsx",
          "verifications": [
            {
              "verification_id": "ver_001",
              "score": 9.0
            }
          ]
        }
      ]
    }
  ]
}
```

---

### Get Programmatic Scores

Retrieve automated verification scores for a benchmark.

**Endpoint:** `GET /runs/{benchmark_id}/programmatic-scores`

**Response:**
```json
{
  "programmatic_scores": [
    {
      "task_id": "test_001_run_1",
      "score": 8.5,
      "verification_type": "accuracy",
      "golden_reason": "Output matches expected format with 85% accuracy. Cell contents are correct but some formatting differs.",
      "annotated_output_file": "gs://path/to/annotated_output.xlsx",
      "execution_time_ms": 30000,
      "created_at": "2025-01-20T10:05:00Z"
    }
  ]
}
```

---

## Test Management

### List Tests

Retrieve paginated list of test cases.

**Endpoint:** `GET /benchmark/tasks`

**Query Parameters:**

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `page` | integer | 1 | Page number (1-indexed) |
| `page_size` | integer | 100 | Items per page (max: 1000) |
| `tags` | string | - | Comma-separated tags to filter by |
| `search` | string | - | Search term for task description/ID |

**Example Request:**
```http
GET /benchmark/tasks?page=1&page_size=50&tags=spreadsheet_benchmark&search=income
```

**Response:**
```json
{
  "pagination": {
    "page": 1,
    "page_size": 50,
    "has_next": true,
    "has_prev": false,
    "total_count": 150
  },
  "tests": [
    {
      "test_id": "test_001",
      "task_description": "Create a simple income statement",
      "spreadsheet_template_file": "gs://path/to/init.xlsx",
      "golden_file": "gs://path/to/golden.xlsx",
      "golden_diff": "Expected: Income statement with revenue, expenses, and net income",
      "tags": ["spreadsheet_benchmark"],
      "created_at": "2025-01-15T09:00:00Z",
      "updated_at": "2025-01-15T09:00:00Z"
    }
  ]
}
```

---

### Get Test Details

Retrieve details of a specific test case.

**Endpoint:** `GET /tests/{test_id}`

**Response:**
```json
{
  "test_id": "test_001",
  "task_description": "Create a simple income statement",
  "spreadsheet_template_file": "gs://path/to/init.xlsx",
  "golden_file": "gs://path/to/golden.xlsx",
  "reference_data_files": [
    "gs://path/to/data1.csv",
    "gs://path/to/data2.csv"
  ],
  "golden_diff": "Expected changes description",
  "tags": ["spreadsheet_benchmark"],
  "created_at": "2025-01-15T09:00:00Z",
  "updated_at": "2025-01-15T09:00:00Z"
}
```

---

### Create Test

Create a new test case.

**Endpoint:** `POST /tests`

**Request Body:**
```json
{
  "test_id": "test_new_001",
  "task_description": "Your task description",
  "spreadsheet_template_file": "gs://path/to/init.xlsx",
  "golden_file": "gs://path/to/golden.xlsx",
  "reference_data_files": [],
  "golden_diff": "Expected changes",
  "tags": ["spreadsheet_benchmark"]
}
```

**Response:**
```json
{
  "test_id": "test_new_001",
  "status": "created",
  "message": "Test created successfully"
}
```

**Status Codes:**
- `201 Created` - Test created
- `400 Bad Request` - Invalid data
- `409 Conflict` - Test ID already exists

---

### Update Test

Update an existing test case.

**Endpoint:** `PUT /tests/{test_id}`

**Request Body:**
```json
{
  "task_description": "Updated description",
  "golden_diff": "Updated expected changes",
  "tags": ["spreadsheet_benchmark", "updated"]
}
```

**Response:**
```json
{
  "test_id": "test_001",
  "status": "updated",
  "message": "Test updated successfully"
}
```

---

### Delete Test

Delete a test case.

**Endpoint:** `DELETE /tests/{test_id}`

**Response:**
```json
{
  "test_id": "test_001",
  "status": "deleted",
  "message": "Test deleted successfully"
}
```

**Status Codes:**
- `200 OK` - Test deleted
- `404 Not Found` - Test not found
- `403 Forbidden` - Not authorized to delete

---

### Get Available Tags

Retrieve all available tags.

**Endpoint:** `GET /tags`

**Response:**
```json
{
  "tags": [
    "spreadsheet_benchmark",
    "root_cause",
    "placement",
    "overwriting",
    "hardcodes",
    "accuracy"
  ]
}
```

---

## Verification & Grading

### Run Verification (Learning Endpoint)

Run verification on uploaded files.

**Endpoint:** `POST /verify`

**Request Body (multipart/form-data):**
```
input_file: <file>
golden_file: <file>
agent_output_file: <file>
verification_type: "accuracy"
golden_diff: "Expected changes"
```

**Response:**
```json
{
  "score": 8.5,
  "verification_type": "accuracy",
  "reason": "Verification details",
  "execution_time_ms": 30000
}
```

---

### Run Verification with File Paths

Run verification using file paths instead of uploads.

**Endpoint:** `POST /verify-with-file`

**Request Body:**
```json
{
  "input_file": "gs://path/to/input.xlsx",
  "golden_file": "gs://path/to/golden.xlsx",
  "agent_output_file": "gs://path/to/output.xlsx",
  "verification_type": "accuracy",
  "golden_diff": "Expected changes"
}
```

**Response:** Same as `/verify`

---

### Get Grading Records

Retrieve manual grading records.

**Endpoint:** `GET /api/benchmark/grading`

**Query Parameters:**

| Parameter | Type | Description |
|-----------|------|-------------|
| `benchmark_id` | string | Filter by benchmark ID |
| `task_id` | string | Filter by task ID |
| `run_number` | integer | Filter by run number |
| `tester_name` | string | Filter by tester email |

**Example Requests:**

```http
# Get all gradings for a benchmark
GET /api/benchmark/grading?benchmark_id=benchmark_2025_01_20_001

# Get grading for specific task
GET /api/benchmark/grading?benchmark_id=benchmark_2025_01_20_001&task_id=test_001&run_number=1&tester_name=user@altera.al
```

**Response (single record):**
```json
{
  "item_id": 123,
  "benchmark_id": "benchmark_2025_01_20_001",
  "task_id": "test_001",
  "run_number": 1,
  "tester_name": "user@altera.al",
  "tags": ["spreadsheet_benchmark"],
  "tabs_graded": 1,
  "accuracy_completeness_score": 8.5,
  "accuracy_cell_contents_score": 9.0,
  "accuracy_cell_placement_score": 8.0,
  "accuracy_comments": "Good overall accuracy",
  "format_column_widths_score": 7.5,
  "format_alignment_score": 8.0,
  "format_decimal_places_score": 9.0,
  "format_colors_score": 6.0,
  "format_negative_numbers_score": 8.5,
  "format_thousands_separator_score": 9.0,
  "format_comments": "Formatting mostly correct",
  "created_at": "2025-01-20T10:00:00Z",
  "updated_at": "2025-01-20T10:00:00Z"
}
```

**Response (bulk - benchmark only):**
```json
{
  "test_001_run_1": {
    "item_id": 123,
    "accuracy_completeness_score": 8.5,
    ...
  },
  "test_002_run_1": {
    "item_id": 124,
    "accuracy_completeness_score": 7.0,
    ...
  }
}
```

---

### Save Grading

Save or update a grading record.

**Endpoint:** `POST /api/benchmark/grading`

**Request Body:**
```json
{
  "benchmark_id": "benchmark_2025_01_20_001",
  "task_id": "test_001",
  "run_number": 1,
  "tester_name": "user@altera.al",
  "tags": ["spreadsheet_benchmark"],
  "tabs_graded": 1,
  "accuracy_completeness_score": 8.5,
  "accuracy_cell_contents_score": 9.0,
  "accuracy_cell_placement_score": 8.0,
  "accuracy_comments": "Good overall accuracy",
  "format_column_widths_score": 7.5,
  "format_alignment_score": 8.0,
  "format_decimal_places_score": 9.0,
  "format_colors_score": 6.0,
  "format_negative_numbers_score": 8.5,
  "format_thousands_separator_score": 9.0,
  "format_comments": "Formatting mostly correct"
}
```

**Response:**
```json
{
  "success": true,
  "item_id": 123,
  "wasUpdate": false,
  "message": "Grading saved successfully"
}
```

**Status Codes:**
- `200 OK` - Grading saved/updated
- `400 Bad Request` - Invalid data
- `401 Unauthorized` - Not authenticated

---

## Utilities

### Health Check

Check API health status.

**Endpoint:** `GET /health`

**Response:**
```json
{
  "status": "ok",
  "timestamp": "2025-01-20T10:00:00Z"
}
```

---

### System Status

Get system status and metrics.

**Endpoint:** `GET /status`

**Response:**
```json
{
  "status": "operational",
  "queue_depth": 45,
  "active_runs": 120,
  "database_connections": 8,
  "uptime_seconds": 86400
}
```

---

## Error Handling

### Standard Error Response

All errors follow this format:

```json
{
  "error": "Error Type",
  "message": "Detailed error message",
  "status_code": 400,
  "request_id": "req_abc123"
}
```

### Common Error Codes

| Code | Error Type | Description |
|------|------------|-------------|
| 400 | Bad Request | Invalid request parameters or body |
| 401 | Unauthorized | Missing or invalid authentication token |
| 403 | Forbidden | Insufficient permissions |
| 404 | Not Found | Resource not found |
| 409 | Conflict | Resource already exists |
| 422 | Unprocessable Entity | Validation error |
| 429 | Too Many Requests | Rate limit exceeded |
| 500 | Internal Server Error | Server error |
| 503 | Service Unavailable | Service temporarily unavailable |

### Error Examples

**Missing Authentication:**
```json
{
  "error": "Unauthorized",
  "message": "Authorization header missing",
  "status_code": 401
}
```

**Invalid Request Body:**
```json
{
  "error": "Bad Request",
  "message": "Invalid JSON: 'test_ids' field is required",
  "status_code": 400
}
```

**Resource Not Found:**
```json
{
  "error": "Not Found",
  "message": "Benchmark 'invalid_id' not found",
  "status_code": 404
}
```

**Rate Limit Exceeded:**
```json
{
  "error": "Too Many Requests",
  "message": "Rate limit exceeded. Please try again in 60 seconds.",
  "status_code": 429,
  "retry_after": 60
}
```

---

## Rate Limits

| Endpoint | Rate Limit | Window |
|----------|------------|--------|
| `/start-benchmark` | 100 requests | 1 hour |
| `/benchmarks/*` | 1000 requests | 1 hour |
| `/tests/*` | 500 requests | 1 hour |
| `/verify` | 100 requests | 1 hour |
| `/health` | Unlimited | - |

**Rate Limit Headers:**
```http
X-RateLimit-Limit: 100
X-RateLimit-Remaining: 95
X-RateLimit-Reset: 1640000000
```

---

## Webhooks (Future)

**Coming Soon:** Webhook support for benchmark completion notifications.

**Planned Endpoints:**
- `POST /webhooks` - Register webhook
- `DELETE /webhooks/{webhook_id}` - Unregister webhook

**Events:**
- `benchmark.started`
- `benchmark.stage1_complete`
- `benchmark.stage2_complete`
- `benchmark.failed`

---

## SDK Examples

### Python

```python
import requests

class BenchmarkClient:
    def __init__(self, api_url: str, token: str):
        self.api_url = api_url
        self.headers = {"Authorization": f"Bearer {token}"}

    def start_benchmark(self, request_id: str, test_ids: list[str], num_runs: int = 1):
        response = requests.post(
            f"{self.api_url}/start-benchmark",
            json={
                "request_id": request_id,
                "test_ids": test_ids,
                "num_runs": num_runs,
            },
            headers=self.headers,
        )
        response.raise_for_status()
        return response.json()

    def get_status(self, benchmark_id: str):
        response = requests.get(
            f"{self.api_url}/benchmarks/{benchmark_id}",
            headers=self.headers,
        )
        response.raise_for_status()
        return response.json()

# Usage
client = BenchmarkClient(
    api_url="https://shortcut-longdev--benchmark-service-benchmark-api.modal.run",
    token="your-jwt-token",
)

result = client.start_benchmark("test_run", ["test_001", "test_002"])
print(result)
```

### JavaScript/TypeScript

```typescript
class BenchmarkClient {
  constructor(
    private apiUrl: string,
    private token: string
  ) {}

  async startBenchmark(
    requestId: string,
    testIds: string[],
    numRuns: number = 1
  ) {
    const response = await fetch(`${this.apiUrl}/start-benchmark`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${this.token}`,
      },
      body: JSON.stringify({
        request_id: requestId,
        test_ids: testIds,
        num_runs: numRuns,
      }),
    });

    if (!response.ok) {
      throw new Error(`HTTP ${response.status}: ${await response.text()}`);
    }

    return await response.json();
  }

  async getStatus(benchmarkId: string) {
    const response = await fetch(
      `${this.apiUrl}/benchmarks/${benchmarkId}`,
      {
        headers: { Authorization: `Bearer ${this.token}` },
      }
    );

    if (!response.ok) {
      throw new Error(`HTTP ${response.status}: ${await response.text()}`);
    }

    return await response.json();
  }
}

// Usage
const client = new BenchmarkClient(
  "https://shortcut-longdev--benchmark-service-benchmark-api.modal.run",
  "your-jwt-token"
);

const result = await client.startBenchmark("test_run", ["test_001"]);
console.log(result);
```

---

## Postman Collection

**Coming Soon:** Official Postman collection for easy API testing.

---

## Related Documents

- [01-architecture-overview.md](./01-architecture-overview.md) - System architecture
- [04-development-guide.md](./04-development-guide.md) - Development best practices
- [05-troubleshooting.md](./05-troubleshooting.md) - Troubleshooting guide

---

**Questions?** Contact the infrastructure team or file an issue.
