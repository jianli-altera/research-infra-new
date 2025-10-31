# How-To: Create and Delete Tasks

A practical guide for managing benchmark tasks in the benchmarking system.

## Overview

Tasks (also called "test cases") are the fundamental units of the benchmarking system. Each task contains:
- A user query/instruction for the agent
- Input files (spreadsheet templates, reference data)
- Expected output (golden file) for verification
- Metadata (tags, verification settings)

This guide covers how to create and delete tasks using the benchmarking API.

## Prerequisites

- Access to the benchmarking service API (typically `https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run`)
- Files prepared for upload (initial spreadsheet, golden reference, supplementary data)
- Basic understanding of REST APIs

## Creating Tasks

### Using the API Endpoint

**Endpoint**: `POST /create-test`

**Content-Type**: `multipart/form-data`

#### Required Fields

| Field | Type | Description |
|-------|------|-------------|
| `task_id` | string | Unique identifier for the task (e.g., `Task_101_7`, `sales_analysis_001`) |
| `user_query` | string | The instruction/prompt for the agent |

#### Optional Fields

| Field | Type | Description |
|-------|------|-------------|
| `initial_file` | file | Input spreadsheet template (`.xlsx`, `.xlsm`) |
| `supplementary_files` | file[] | Additional data files (CSVs, etc.) - can upload multiple |
| `golden_file` | file | Expected output file for verification |
| `golden_query` | string | Cell range to verify (e.g., `Sheet1!A1:D10`) |
| `tags` | string[] | Classification tags (e.g., `["accuracy", "production"]`) |

### Example: Using cURL

```bash
curl -X POST "http://localhost:8000/create-test" \
  -F "task_id=sales_analysis_001" \
  -F "user_query=Calculate the total sales by region and create a summary table" \
  -F "initial_file=@/path/to/template.xlsx" \
  -F "golden_file=@/path/to/expected_output.xlsx" \
  -F "golden_query=Sheet1!A1:E10" \
  -F "tags=accuracy" \
  -F "tags=production" \
  -F "supplementary_files=@/path/to/data.csv"
```

### Example: Using Python

```python
import requests

# Prepare form data
files = {
    'initial_file': ('template.xlsx', open('/path/to/template.xlsx', 'rb')),
    'golden_file': ('golden.xlsx', open('/path/to/golden.xlsx', 'rb')),
    'supplementary_files': ('data.csv', open('/path/to/data.csv', 'rb')),
}

data = {
    'task_id': 'sales_analysis_001',
    'user_query': 'Calculate the total sales by region and create a summary table',
    'golden_query': 'Sheet1!A1:E10',
    'tags': ['accuracy', 'production']
}

response = requests.post(
    'http://localhost:8000/create-test',
    files=files,
    data=data
)

if response.status_code == 200:
    print(f"Task created successfully: {response.json()}")
else:
    print(f"Error: {response.text}")
```

### Example: Minimal Task (No Files)

```bash
curl -X POST "http://localhost:8000/create-test" \
  -F "task_id=simple_task_001" \
  -F "user_query=Open the spreadsheet and verify it loads correctly" \
  -F "tags=smoke_test"
```

### What Happens During Creation

1. **File Storage**: Files are saved to `/data/benchmarks/ten_tests/{task_id}/`
   ```
   /data/benchmarks/ten_tests/sales_analysis_001/
   ├── template.xlsx        # Initial file
   ├── golden.xlsx          # Golden reference
   └── data.csv             # Supplementary file
   ```

2. **Database Record**: Task metadata is inserted into the `benchmark_test_cases` table:
   ```sql
   INSERT INTO benchmark_test_cases
   (task_id, user_query, initial_file, reference_file, golden_query, tags, ...)
   VALUES ('sales_analysis_001', 'Calculate the total...', '/data/benchmarks/...', ...)
   ```

3. **Response**: Returns task metadata including:
   - `task_id`
   - File paths
   - Tags
   - Timestamps

## Deleting Tasks

There are three ways to delete tasks, depending on your needs.

### Method 1: Delete a Single Task

**Endpoint**: `DELETE /delete-test/{task_id}`

This deletes both the database record and all associated files.

#### Using cURL

```bash
curl -X DELETE "http://localhost:8000/delete-test/sales_analysis_001"
```

#### Using Python

```python
import requests

task_id = 'sales_analysis_001'
response = requests.delete(f'http://localhost:8000/delete-test/{task_id}')

if response.status_code == 200:
    result = response.json()
    print(f"Deleted: {result['deleted_task_id']}")
else:
    print(f"Error: {response.text}")
```

#### What Gets Deleted

1. **Files**: Entire task directory removed
   ```
   /data/benchmarks/ten_tests/sales_analysis_001/  # ← Deleted recursively
   ```

2. **Database**: Record removed from `benchmark_test_cases` table
   ```sql
   DELETE FROM benchmark_test_cases WHERE task_id = 'sales_analysis_001'
   ```

### Method 2: Batch Delete by Task IDs

**Endpoint**: `POST /delete-tests-batch`

Delete multiple tasks at once by providing a list of task IDs.

#### Using cURL

```bash
curl -X POST "http://localhost:8000/delete-tests-batch" \
  -H "Content-Type: application/json" \
  -d '{
    "task_ids": [
      "sales_analysis_001",
      "sales_analysis_002",
      "sales_analysis_003"
    ]
  }'
```

#### Using Python

```python
import requests

task_ids = [
    'sales_analysis_001',
    'sales_analysis_002',
    'sales_analysis_003'
]

response = requests.post(
    'http://localhost:8000/delete-tests-batch',
    json={'task_ids': task_ids}
)

if response.status_code == 200:
    result = response.json()
    print(f"Deleted {result['deleted_count']} tasks")
    print(f"Deleted IDs: {result['deleted_ids']}")
else:
    print(f"Error: {response.text}")
```

#### Response Format

```json
{
  "success": true,
  "deleted_count": 3,
  "deleted_ids": [
    "sales_analysis_001",
    "sales_analysis_002",
    "sales_analysis_003"
  ],
  "not_found": []
}
```

### Method 3: Batch Delete by Tags

**Endpoint**: `DELETE /delete-tests-by-tags`

Delete all tasks that have specific tags. Useful for cleaning up test data or removing entire categories of tasks.

#### Using cURL (Delete tasks with ANY of the tags)

```bash
curl -X DELETE "http://localhost:8000/delete-tests-by-tags" \
  -F "tags=experimental" \
  -F "tags=deprecated" \
  -F "require_all=false"
```

#### Using cURL (Delete tasks with ALL of the tags)

```bash
curl -X DELETE "http://localhost:8000/delete-tests-by-tags" \
  -F "tags=accuracy" \
  -F "tags=v1" \
  -F "require_all=true"
```

#### Using Python

```python
import requests

# Delete tasks with ANY of these tags
response = requests.delete(
    'http://localhost:8000/delete-tests-by-tags',
    data={
        'tags': ['experimental', 'deprecated'],
        'require_all': False
    }
)

# Or delete tasks with ALL of these tags
response = requests.delete(
    'http://localhost:8000/delete-tests-by-tags',
    data={
        'tags': ['accuracy', 'v1'],
        'require_all': True
    }
)

if response.status_code == 200:
    result = response.json()
    print(f"Deleted {result['deleted_count']} tasks")
    print(f"Deleted IDs: {result['deleted_ids']}")
```

#### Parameters

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `tags` | string[] | required | List of tags to match |
| `require_all` | boolean | false | If true, task must have ALL tags. If false, task needs ANY tag. |

## Task File Structure

Understanding where files are stored helps with debugging and manual operations.

### Test Case Files (Created by `/create-test`)

```
/data/benchmarks/ten_tests/{task_id}/
├── template.xlsx           # Initial file (if provided)
├── golden.xlsx             # Golden reference (if provided)
├── data.csv                # Supplementary file 1 (if provided)
└── reference.csv           # Supplementary file 2 (if provided)
```

### Execution Files (Created during benchmark runs)

```
/data/task/{benchmark_run_id}/
├── metadata.json                                # Run configuration
├── task_{task_id}_run_1.json                    # Task definition
├── task_{task_id}_run_1_result.json             # Execution result
└── task_{task_id}_run_1/                        # Execution directory
    ├── outputs/
    │   └── result.xlsx                          # Agent output
    ├── video/
    │   └── recording.webm                       # Video recording
    └── verifications/
        └── summary.json                         # Verification results
```

**Note**: Deleting a task via `/delete-test` only removes files from `/data/benchmarks/ten_tests/`. Execution files in `/data/task/` are managed separately by benchmark runs.

## Database Operations

### What's Stored in the Database

Tasks are stored in the `benchmark_test_cases` table with the following key fields:

| Field | Description |
|-------|-------------|
| `task_id` | Primary key, unique identifier |
| `user_query` | Agent instruction |
| `initial_file` | Path to input spreadsheet |
| `reference_file` | Path to golden output |
| `golden_query` | Cell range for verification |
| `golden_diff` | AI description of expected differences |
| `golden_query_hash` | Hash for deduplication |
| `extracted_ranges` | Parsed cell ranges (JSONB) |
| `verifiers_dict` | Verification configuration (JSONB) |
| `supplementary_files` | Additional files list (JSONB) |
| `tags` | Classification tags (JSONB) |
| `created_at` | Creation timestamp |
| `updated_at` | Last modification timestamp |

### Querying Tasks

While this guide focuses on creation/deletion, here's how to query tasks:

```python
# Get a specific task
task = await db.get_test_case('sales_analysis_001')

# Search with pagination and filters
tasks = await db.get_test_cases_paginated(
    page=1,
    page_size=50,
    tags=['accuracy'],      # Filter by tags (OR mode)
    search='sales'          # Search in task_id, user_query, tags
)

# Get all unique tags
all_tags = await db.get_all_tags()
```
