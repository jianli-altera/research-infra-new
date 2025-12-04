# How-To: Download Task Files

Download initial templates and golden reference files from benchmark tasks.

## Overview

Each task has associated files:
- **Initial file**: Starting template (`initial_file`)
- **Golden file**: Expected output (`reference_file`)
- **Supplementary files**: Additional data (`supplementary_files`)

## Quick Start

### 1. Get Task Definition

```bash
curl "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/tests/Task_101_7"
```

Returns:
```json
{
  "task_id": "Task_101_7",
  "initial_file": "benchmarks/ten_tests/Task_101_7/template.xlsx",
  "reference_file": "benchmarks/ten_tests/Task_101_7/golden.xlsx",
  "supplementary_files": ["benchmarks/ten_tests/Task_101_7/data.csv"]
}
```

### 2. Download Files

```bash
# Download initial file
curl -o initial.xlsx \
  "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/files/benchmarks/ten_tests/Task_101_7/template.xlsx"

# Download golden file
curl -o golden.xlsx \
  "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/files/benchmarks/ten_tests/Task_101_7/golden.xlsx"
```

## Python Examples

### Simple Download

```python
import httpx
from pathlib import Path

BENCHMARK_URL = "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run"

def download_task_files(task_id: str, output_dir: str = "downloads"):
    output_path = Path(output_dir) / task_id
    output_path.mkdir(parents=True, exist_ok=True)

    with httpx.Client(timeout=60.0) as client:
        # Get task definition
        response = client.get(f"{BENCHMARK_URL}/tests/{task_id}")
        response.raise_for_status()
        task_def = response.json()

        # Download initial file
        if task_def.get("initial_file"):
            file_url = f"{BENCHMARK_URL}/files/{task_def['initial_file']}"
            file_response = client.get(file_url)
            file_response.raise_for_status()
            (output_path / "initial_file.xlsx").write_bytes(file_response.content)

        # Download golden file
        if task_def.get("reference_file"):
            file_url = f"{BENCHMARK_URL}/files/{task_def['reference_file']}"
            file_response = client.get(file_url)
            file_response.raise_for_status()
            (output_path / "golden_file.xlsx").write_bytes(file_response.content)

        # Download supplementary files
        if task_def.get("supplementary_files"):
            for file_path in task_def["supplementary_files"]:
                file_url = f"{BENCHMARK_URL}/files/{file_path}"
                file_response = client.get(file_url)
                file_response.raise_for_status()
                filename = Path(file_path).name
                (output_path / filename).write_bytes(file_response.content)

download_task_files("Task_101_7")
```

### Async Batch Download

```python
import asyncio
import httpx
from pathlib import Path

BENCHMARK_URL = "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run"

async def download_multiple_tasks(task_ids: list[str], output_dir: str = "downloads"):
    async def download_task(client: httpx.AsyncClient, task_id: str):
        try:
            response = await client.get(f"{BENCHMARK_URL}/tests/{task_id}")
            response.raise_for_status()
            task_def = response.json()

            task_dir = Path(output_dir) / task_id
            task_dir.mkdir(parents=True, exist_ok=True)

            downloads = []
            if task_def.get("initial_file"):
                downloads.append((f"{BENCHMARK_URL}/files/{task_def['initial_file']}",
                                task_dir / "initial_file.xlsx"))
            if task_def.get("reference_file"):
                downloads.append((f"{BENCHMARK_URL}/files/{task_def['reference_file']}",
                                task_dir / "golden_file.xlsx"))

            for url, path in downloads:
                file_resp = await client.get(url)
                file_resp.raise_for_status()
                path.write_bytes(file_resp.content)

            return task_id, True
        except Exception as e:
            print(f"Failed {task_id}: {e}")
            return task_id, False

    async with httpx.AsyncClient(timeout=60.0) as client:
        semaphore = asyncio.Semaphore(10)

        async def bounded_download(task_id):
            async with semaphore:
                return await download_task(client, task_id)

        results = await asyncio.gather(*[bounded_download(tid) for tid in task_ids])
        success = sum(1 for _, ok in results if ok)
        print(f"Downloaded {success}/{len(task_ids)} tasks")

asyncio.run(download_multiple_tasks(["Task_101_7", "Task_102_3"]))
```

## Using Ocean SDK

```python
from fundamental_ocean import Ocean

ocean = Ocean()
task_data = ocean.tasks.query(task_id="Task_101_7", download_files=True, output_dir="./downloads")
# Files downloaded to ./downloads/Task_101_7/initial/ and ./downloads/Task_101_7/golden/
```

## Get Tasks by Tags

```bash
curl -X POST "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/tests-by-tags" \
  -H "Content-Type: application/json" -d '{"tags": ["accuracy", "production"]}'
```

```python
# Python
response = httpx.post(f"{BENCHMARK_URL}/tests-by-tags", json={"tags": ["accuracy"]})

# Ocean SDK
ocean = Ocean()
tasks = ocean.tasks.query_many(tags=["accuracy"], limit=50)
```

## API Endpoints

### Task Retrieval

| Endpoint | Description |
|----------|-------------|
| `GET /tests/{task_id}` | Get single task with file paths |
| `GET /tests` | Get all tasks |
| `GET /benchmark/tasks` | Get tasks with pagination/filtering |
| `POST /tests-by-tags` | Get tasks by tags |

### File Download

| Endpoint | Description |
|----------|-------------|
| `GET /files/{file_path}` | Download specific file |
| `GET /export-test/{task_id}` | Export task as zip |
| `POST /export-tests-by-tags` | Export multiple tasks as zip |

## Related Documentation

- [Create and Delete Tasks](create_delete_tasks.md)
- [Check Golden Files](check_golden_files.md)
- [Data Schemas](../data/schemas.md)
