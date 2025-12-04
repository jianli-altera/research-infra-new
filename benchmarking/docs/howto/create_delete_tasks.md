# How-To: Create and Delete Tasks

Manage benchmark tasks via the benchmarking API.

## Overview

Tasks are the fundamental units containing:
- User query/instruction
- Input files (templates, reference data)
- Expected output (golden file)
- Metadata (tags, verification settings)

## Creating Tasks

**Endpoint**: `POST /create-test`

**Content-Type**: `multipart/form-data`

### Required Fields

| Field | Type | Description |
|-------|------|-------------|
| `task_id` | string | Unique identifier |
| `user_query` | string | Instruction for agent |

### Optional Fields

| Field | Type | Description |
|-------|------|-------------|
| `initial_file` | file | Input template (.xlsx, .xlsm) |
| `supplementary_files` | file[] | Additional data files |
| `golden_file` | file | Expected output |
| `golden_query` | string | Cell range (e.g., Sheet1!A1:D10) |
| `tags` | string[] | Classification tags |

### Examples

```bash
# Full task with files
curl -X POST "http://localhost:8000/create-test" \
  -F "task_id=sales_analysis_001" \
  -F "user_query=Calculate total sales by region" \
  -F "initial_file=@template.xlsx" \
  -F "golden_file=@expected.xlsx" \
  -F "golden_query=Sheet1!A1:E10" \
  -F "tags=accuracy" \
  -F "tags=production"

# Minimal task (no files)
curl -X POST "http://localhost:8000/create-test" \
  -F "task_id=simple_task" \
  -F "user_query=Verify spreadsheet loads" \
  -F "tags=smoke_test"
```

```python
import requests

files = {
    'initial_file': ('template.xlsx', open('template.xlsx', 'rb')),
    'golden_file': ('golden.xlsx', open('golden.xlsx', 'rb'))
}
data = {
    'task_id': 'sales_analysis_001',
    'user_query': 'Calculate total sales by region',
    'golden_query': 'Sheet1!A1:E10',
    'tags': ['accuracy', 'production']
}

response = requests.post('http://localhost:8000/create-test', files=files, data=data)
print(response.json() if response.status_code == 200 else response.text)
```

## Deleting Tasks

### Method 1: Delete Single Task

**Endpoint**: `DELETE /delete-test/{task_id}`

Deletes database record and all associated files.

```bash
curl -X DELETE "http://localhost:8000/delete-test/sales_analysis_001"
```

```python
response = requests.delete(f'http://localhost:8000/delete-test/{task_id}')
print(response.json() if response.status_code == 200 else response.text)
```

### Method 2: Batch Delete by Task IDs

**Endpoint**: `POST /delete-tests-batch`

```bash
curl -X POST "http://localhost:8000/delete-tests-batch" \
  -H "Content-Type: application/json" \
  -d '{"task_ids": ["task_001", "task_002", "task_003"]}'
```

```python
response = requests.post('http://localhost:8000/delete-tests-batch',
                        json={'task_ids': ['task_001', 'task_002']})
print(f"Deleted {response.json()['deleted_count']} tasks")
```

### Method 3: Batch Delete by Tags

**Endpoint**: `DELETE /delete-tests-by-tags`

```bash
# Delete tasks with ANY of these tags
curl -X DELETE "http://localhost:8000/delete-tests-by-tags" \
  -F "tags=experimental" -F "tags=deprecated" -F "require_all=false"

# Delete tasks with ALL of these tags
curl -X DELETE "http://localhost:8000/delete-tests-by-tags" \
  -F "tags=accuracy" -F "tags=v1" -F "require_all=true"
```

```python
response = requests.delete('http://localhost:8000/delete-tests-by-tags',
                          data={'tags': ['experimental'], 'require_all': False})
print(f"Deleted {response.json()['deleted_count']} tasks")
```

**Parameters**: `tags` (required), `require_all` (default: false)

## File Structure

### Test Case Files
```
/data/benchmarks/ten_tests/{task_id}/
├── template.xlsx    # Initial file
├── golden.xlsx      # Golden reference
└── data.csv         # Supplementary files
```

### Execution Files (created during runs)
```
/data/task/{benchmark_run_id}/task_{task_id}_run_1/
├── outputs/result.xlsx
└── verifications/summary.json
```

Note: `/delete-test` only removes `/data/benchmarks/ten_tests/` files.

## Related Documentation

- [Edit Task Tags](edit_task_tags.md) - Managing task tags
- [Download Task Files](download_task_files.md) - Downloading task files
- [Data Schemas](../data/schemas.md) - Complete database schema
