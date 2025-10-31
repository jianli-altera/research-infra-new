# How-To: Check Golden File Existence

Validate that golden reference files exist for benchmark tasks at scale.

## Overview

Golden files (`reference_file` in database) are required for automated verification. This guide shows how to check which tasks have missing golden files.

## Available API Endpoints

Full API documentation: [https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/docs](https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/docs)

### Test Case Retrieval
- `GET /tests` - Get all test cases
- `GET /tests/{task_id}` - Get specific test case
- `GET /benchmark/tasks` - Get test cases with pagination/filtering
- `POST /tests-by-tags` - Get tests matching tags

### File Access
- `GET /files/{file_path}` - Serve files from storage (returns 200 if exists, 404 if missing)

### Utilities
- `GET /tags` - Get all available tags
- `GET /health` - Health check endpoint

### Complete Endpoint List
See full API reference at `/docs` endpoint for all benchmark runs, results, and management operations.

## Atomic Operations

### 1. Fetch Tasks by Tags
```http
POST /tests-by-tags
Content-Type: multipart/form-data

tags=accuracy
tags=production
```

**Returns**: Array of task objects with `reference_file` field

### 2. Check File Existence
```http
GET /files/{reference_file_path}
```

**Response Codes**:
- `200` - File exists
- `404` - File missing
- `400` - Invalid path

## Example: Check Golden Files by Tag

### Python Script (Sequential)

```python
import requests

API_BASE = "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run"

# 1. Fetch tasks by tags
response = requests.post(
    f"{API_BASE}/tests-by-tags",
    data={"tags": ["accuracy", "production"]}
)
tasks = response.json()

# 2. Check each golden file
missing = []
for task in tasks:
    reference_file = task.get("reference_file")

    if not reference_file:
        missing.append({"task_id": task["task_id"], "reason": "no_reference_file"})
        continue

    # Check if file exists
    file_response = requests.get(f"{API_BASE}/files{reference_file}")

    if file_response.status_code == 404:
        missing.append({
            "task_id": task["task_id"],
            "reference_file": reference_file,
            "reason": "file_not_found"
        })

# 3. Report results
print(f"Total tasks: {len(tasks)}")
print(f"Missing golden files: {len(missing)}")
for item in missing:
    print(f"  {item['task_id']}: {item['reason']}")
```

### Python Script (Parallel - For Scale)

```python
import asyncio
import aiohttp

API_BASE = "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run"

async def check_file(session, task):
    """Check if golden file exists for a task"""
    reference_file = task.get("reference_file")

    if not reference_file:
        return {"task_id": task["task_id"], "reason": "no_reference_file"}

    try:
        async with session.get(f"{API_BASE}/files{reference_file}") as resp:
            if resp.status == 404:
                return {
                    "task_id": task["task_id"],
                    "reference_file": reference_file,
                    "reason": "file_not_found"
                }
    except Exception as e:
        return {
            "task_id": task["task_id"],
            "reference_file": reference_file,
            "reason": f"error: {str(e)}"
        }

    return None  # File exists

async def main():
    # 1. Fetch tasks by tags
    async with aiohttp.ClientSession() as session:
        form_data = aiohttp.FormData()
        form_data.add_field("tags", "accuracy")
        form_data.add_field("tags", "production")

        async with session.post(f"{API_BASE}/tests-by-tags", data=form_data) as resp:
            tasks = await resp.json()

        print(f"Checking {len(tasks)} tasks...")

        # 2. Check files in parallel (100 concurrent)
        semaphore = asyncio.Semaphore(100)

        async def bounded_check(task):
            async with semaphore:
                return await check_file(session, task)

        results = await asyncio.gather(*[bounded_check(t) for t in tasks])

        # 3. Filter missing files
        missing = [r for r in results if r is not None]

        print(f"\nTotal tasks: {len(tasks)}")
        print(f"Missing golden files: {len(missing)}")
        for item in missing:
            print(f"  {item['task_id']}: {item['reason']}")

if __name__ == "__main__":
    asyncio.run(main())
```

## Key Fields

| Field | Description |
|-------|-------------|
| `task_id` | Unique task identifier |
| `reference_file` | Path to golden file (e.g., `/ten_tests/Task_101_7/golden.xlsx`) |
| `initial_file` | Path to input template |
| `tags` | Classification tags |

## Response Codes

| Code | Meaning |
|------|---------|
| 200 | File exists and accessible |
| 404 | File not found |
| 400 | Invalid file path or type |

## Performance Tips

- **Pagination**: Use `GET /benchmark/tasks?page_size=500` for large datasets
- **Concurrency**: Check 50-100 files in parallel to maximize throughput
- **Filtering**: Use tags to check specific subsets (e.g., production tasks only)
- **Caching**: Cache results to avoid redundant checks

## Common Patterns

### Check All Tasks
Replace `/tests-by-tags` with `GET /tests` to check all tasks in system.

### Export Results
```python
import json

with open("missing_golden_files.json", "w") as f:
    json.dump(missing, f, indent=2)
```

### Filter by Multiple Tags
```python
data={"tags": ["accuracy", "v2", "production"]}
# Returns tasks with ANY of these tags (OR logic)
```

## Related Documentation

- [Create and Delete Tasks](create_delete_tasks.md) - Managing test cases
- [Task Definitions](../data/task_definitions.md) - Task data model
- [API Reference](https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/docs) - Complete endpoint documentation
