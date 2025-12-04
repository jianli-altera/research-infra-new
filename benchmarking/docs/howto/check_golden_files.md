# How-To: Check Golden File Existence

Validate that golden reference files exist for benchmark tasks.

## Overview

Golden files (`reference_file`) are required for automated verification. This guide shows how to check for missing golden files.

## API Endpoints

Full API documentation: [https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/docs](https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/docs)

### Task Retrieval
- `GET /tests` - Get all test cases
- `GET /tests/{task_id}` - Get specific test case
- `GET /benchmark/tasks` - Get with pagination/filtering
- `POST /tests-by-tags` - Get by tags

### File Access
- `GET /files/{file_path}` - Check file existence (200 if exists, 404 if missing)

## Check Files by Tag

### Python (Sequential)

```python
import requests

API_BASE = "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run"

# Fetch tasks by tags
response = requests.post(f"{API_BASE}/tests-by-tags", data={"tags": ["accuracy", "production"]})
tasks = response.json()

# Check each golden file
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

# Report
print(f"Total tasks: {len(tasks)}")
print(f"Missing golden files: {len(missing)}")
for item in missing:
    print(f"  {item['task_id']}: {item['reason']}")
```

### Python (Parallel)

```python
import asyncio
import aiohttp

API_BASE = "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run"

async def check_file(session, task):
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
        return {"task_id": task["task_id"], "reason": f"error: {str(e)}"}

    return None  # File exists

async def main():
    async with aiohttp.ClientSession() as session:
        # Fetch tasks
        form_data = aiohttp.FormData()
        form_data.add_field("tags", "accuracy")
        form_data.add_field("tags", "production")

        async with session.post(f"{API_BASE}/tests-by-tags", data=form_data) as resp:
            tasks = await resp.json()

        print(f"Checking {len(tasks)} tasks...")

        # Check files in parallel (100 concurrent)
        semaphore = asyncio.Semaphore(100)

        async def bounded_check(task):
            async with semaphore:
                return await check_file(session, task)

        results = await asyncio.gather(*[bounded_check(t) for t in tasks])

        # Filter missing
        missing = [r for r in results if r is not None]

        print(f"\nTotal tasks: {len(tasks)}")
        print(f"Missing golden files: {len(missing)}")
        for item in missing:
            print(f"  {item['task_id']}: {item['reason']}")

asyncio.run(main())
```

## Response Codes

| Code | Meaning |
|------|---------|
| 200 | File exists |
| 404 | File not found |
| 400 | Invalid path |

## Performance Tips

- **Pagination**: Use `GET /benchmark/tasks?page_size=500` for large datasets
- **Concurrency**: Check 50-100 files in parallel
- **Filtering**: Use tags to check specific subsets
- **Caching**: Cache results to avoid redundant checks

## Common Patterns

### Check All Tasks
Replace `/tests-by-tags` with `GET /tests` to check all tasks.

### Export Results
```python
import json

with open("missing_golden_files.json", "w") as f:
    json.dump(missing, f, indent=2)
```

### Filter by Multiple Tags
```python
data={"tags": ["accuracy", "v2", "production"]}  # OR logic
```

## Related Documentation

- [Create and Delete Tasks](create_delete_tasks.md)
- [Task Definitions](../data/task_definitions.md)
- [API Reference](https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/docs)
