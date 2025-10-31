# How-To: Download Initial and Golden Files from Task Definitions

A practical guide for downloading task files (initial templates and golden reference files) from the benchmarking system.

## Overview

Each benchmark task can have associated files:
- **Initial file**: The starting template/spreadsheet provided to the agent (stored in `initial_file` field)
- **Golden/reference file**: The expected output used for verification (stored in `reference_file` field)
- **Supplementary files**: Additional data files uploaded with the task (stored in `supplementary_files` field)

This guide covers various methods to download these files from task definitions.

## Prerequisites

- Access to the benchmarking service API (typically `https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run`)
- Task ID of the task you want to download files from
- (Optional) Bearer token for authentication if required

## Getting Task Definitions

Before downloading files, you need to retrieve the task definition. There are several ways to get task definitions:

### 1. Get Single Task by ID
**Endpoint**: `GET /tests/{task_id}`

```bash
curl "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/tests/Task_101_7"
```

### 2. Get All Tasks
**Endpoint**: `GET /tests`

```bash
curl "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/tests"
```

Returns array of all test cases in the database.

### 3. Get Tasks with Pagination and Filtering
**Endpoint**: `GET /benchmark/tasks`

```bash
# Get first page with default page size (500)
curl "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/benchmark/tasks?page=1&page_size=50"

# Filter by tags
curl "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/benchmark/tasks?tags=accuracy&tags=production"

# Search by keyword
curl "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/benchmark/tasks?search=sales"
```

**Python Example**:
```python
import httpx

# Get tasks with filters
params = {
    "page": 1,
    "page_size": 50,
    "tags": ["accuracy"],
    "search": "sales"
}
response = httpx.get(f"{BENCHMARK_URL}/benchmark/tasks", params=params)
data = response.json()

print(f"Total tasks: {data['total']}")
print(f"Pages: {data['pages']}")
for task in data['tasks']:
    print(f"- {task['task_id']}: {task['user_query']}")
```

### 4. Get Tasks by Tags (POST)
**Endpoint**: `POST /tests-by-tags`

```bash
# Get tasks with ANY of these tags
curl -X POST \
  "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/tests-by-tags" \
  -H "Content-Type: application/json" \
  -d '{"tags": ["accuracy", "production"]}'
```

**Python Example**:
```python
response = httpx.post(
    f"{BENCHMARK_URL}/tests-by-tags",
    json={"tags": ["accuracy", "production"]}
)
tasks = response.json()
```

### 5. Using Ocean SDK
```python
from fundamental_ocean import Ocean

ocean = Ocean()

# Get single task
task = ocean.tasks.query(task_id="Task_101_7")

# Query multiple tasks (with filters, pagination, etc.)
tasks = ocean.tasks.query_many(tags=["accuracy"], limit=50)
```

For more details on task management, see [Create and Delete Tasks](create_delete_tasks.md).

## Quick Start: Download Files via API

### Step 1: Get Task Definition

Retrieve the task definition using one of the methods above. Here's the simplest approach:

```bash
curl "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/tests/Task_101_7"
```

**Example Response**:
```json
{
  "task_id": "Task_101_7",
  "user_query": "Create a sales summary by region",
  "initial_file": "benchmarks/ten_tests/Task_101_7/template.xlsx",
  "reference_file": "benchmarks/ten_tests/Task_101_7/golden.xlsx",
  "supplementary_files": ["benchmarks/ten_tests/Task_101_7/data.csv"],
  "golden_query": "Sheet1!A1:D10",
  "tags": ["accuracy", "production"]
}
```

### Step 2: Download Files

Use the file paths from the task definition with the `/files/` endpoint.

**Endpoint**: `GET /files/{file_path}`

```bash
# Download initial file
curl -o initial.xlsx \
  "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/files/benchmarks/ten_tests/Task_101_7/template.xlsx"

# Download golden/reference file
curl -o golden.xlsx \
  "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/files/benchmarks/ten_tests/Task_101_7/golden.xlsx"

# Download supplementary file
curl -o data.csv \
  "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/files/benchmarks/ten_tests/Task_101_7/data.csv"
```

## Method 1: Using Python with httpx/requests

### Simple Download Script

```python
import httpx
from pathlib import Path

# Configuration
BENCHMARK_URL = "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run"
TASK_ID = "Task_101_7"

def download_task_files(task_id: str, output_dir: str = "downloads"):
    """Download all files associated with a task."""

    # Create output directory
    output_path = Path(output_dir) / task_id
    output_path.mkdir(parents=True, exist_ok=True)

    with httpx.Client(timeout=60.0) as client:
        # Step 1: Get task definition
        task_url = f"{BENCHMARK_URL}/tests/{task_id}"
        response = client.get(task_url)
        response.raise_for_status()
        task_def = response.json()

        print(f"Task: {task_id}")
        print(f"Query: {task_def['user_query']}")

        # Step 2: Download initial file
        if task_def.get("initial_file"):
            file_url = f"{BENCHMARK_URL}/files/{task_def['initial_file']}"
            print(f"\nDownloading initial file...")
            file_response = client.get(file_url)
            file_response.raise_for_status()

            initial_path = output_path / "initial_file.xlsx"
            initial_path.write_bytes(file_response.content)
            print(f"✓ Saved to: {initial_path}")

        # Step 3: Download golden/reference file
        if task_def.get("reference_file"):
            file_url = f"{BENCHMARK_URL}/files/{task_def['reference_file']}"
            print(f"\nDownloading golden/reference file...")
            file_response = client.get(file_url)
            file_response.raise_for_status()

            golden_path = output_path / "golden_file.xlsx"
            golden_path.write_bytes(file_response.content)
            print(f"✓ Saved to: {golden_path}")

        # Step 4: Download supplementary files
        if task_def.get("supplementary_files"):
            print(f"\nDownloading {len(task_def['supplementary_files'])} supplementary files...")
            for i, file_path in enumerate(task_def["supplementary_files"], 1):
                file_url = f"{BENCHMARK_URL}/files/{file_path}"
                file_response = client.get(file_url)
                file_response.raise_for_status()

                filename = Path(file_path).name
                supp_path = output_path / filename
                supp_path.write_bytes(file_response.content)
                print(f"✓ Saved supplementary file {i}: {supp_path}")

        print(f"\n✅ All files downloaded to: {output_path}")

# Run
download_task_files(TASK_ID)
```

### Async Version with Better Error Handling

```python
import asyncio
import httpx
from pathlib import Path
from typing import Optional

BENCHMARK_URL = "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run"

async def download_file(
    client: httpx.AsyncClient,
    url: str,
    output_path: Path,
    bearer_token: Optional[str] = None
) -> None:
    """Download a single file with optional authentication."""
    headers = {}
    if bearer_token:
        headers["Authorization"] = f"Bearer {bearer_token}"

    try:
        response = await client.get(url, headers=headers)
        response.raise_for_status()

        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(response.content)
        print(f"✓ Downloaded: {output_path} ({len(response.content):,} bytes)")
    except httpx.HTTPStatusError as e:
        print(f"✗ Failed to download {url}: {e.response.status_code}")
        raise
    except Exception as e:
        print(f"✗ Error downloading {url}: {e}")
        raise

async def download_task_files_async(
    task_id: str,
    output_dir: str = "downloads",
    bearer_token: Optional[str] = None
):
    """Download all files for a task asynchronously."""

    output_path = Path(output_dir) / task_id

    async with httpx.AsyncClient(timeout=60.0) as client:
        # Get task definition
        headers = {}
        if bearer_token:
            headers["Authorization"] = f"Bearer {bearer_token}"

        task_url = f"{BENCHMARK_URL}/tests/{task_id}"
        response = await client.get(task_url, headers=headers)
        response.raise_for_status()
        task_def = response.json()

        print(f"\nTask: {task_id}")
        print(f"Query: {task_def['user_query']}\n")

        # Prepare download tasks
        download_tasks = []

        # Initial file
        if task_def.get("initial_file"):
            url = f"{BENCHMARK_URL}/files/{task_def['initial_file']}"
            path = output_path / "initial_file.xlsx"
            download_tasks.append(download_file(client, url, path, bearer_token))

        # Golden/reference file
        if task_def.get("reference_file"):
            url = f"{BENCHMARK_URL}/files/{task_def['reference_file']}"
            path = output_path / "golden_file.xlsx"
            download_tasks.append(download_file(client, url, path, bearer_token))

        # Supplementary files
        if task_def.get("supplementary_files"):
            for file_path in task_def["supplementary_files"]:
                url = f"{BENCHMARK_URL}/files/{file_path}"
                filename = Path(file_path).name
                path = output_path / filename
                download_tasks.append(download_file(client, url, path, bearer_token))

        # Download all files concurrently
        if download_tasks:
            await asyncio.gather(*download_tasks)
            print(f"\n✅ All files downloaded to: {output_path}")
        else:
            print("⚠ No files found for this task")

# Run
asyncio.run(download_task_files_async("Task_101_7"))
```

## Method 2: Using the Ocean SDK

The Fundamental Ocean SDK provides a convenient interface for downloading task files.

### Basic Usage

```python
from fundamental_ocean import Ocean

# Initialize Ocean client
ocean = Ocean()

# Download files for a specific task
task_data = ocean.tasks.query(
    task_id="Task_101_7",
    download_files=True,
    output_dir="./downloads"
)

# Files are automatically downloaded to:
# ./downloads/Task_101_7/initial/  (initial file)
# ./downloads/Task_101_7/golden/   (golden/reference file)
```

### What Happens Behind the Scenes

The Ocean SDK:
1. Queries the task from the database
2. Retrieves `initial_file` and `reference_file` paths
3. Downloads files from GCS (Google Cloud Storage)
4. Organizes files into `initial/` and `golden/` subdirectories
5. Returns file paths in the response

**Example Response**:
```python
{
    'task_id': 'Task_101_7',
    'user_query': 'Create a sales summary by region',
    'initial_file': 'benchmarks/ten_tests/Task_101_7/template.xlsx',
    'reference_file': 'benchmarks/ten_tests/Task_101_7/golden.xlsx',
    'downloaded_files': {
        'initial': './downloads/Task_101_7/initial/template.xlsx',
        'golden': './downloads/Task_101_7/golden/golden.xlsx'
    }
}
```

## Method 4: Batch Download Multiple Tasks

Download files for multiple tasks at once:

```python
import asyncio
import httpx
from pathlib import Path

BENCHMARK_URL = "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run"

async def download_multiple_tasks(task_ids: list[str], output_dir: str = "downloads"):
    """Download files for multiple tasks concurrently."""

    async def download_single_task(client: httpx.AsyncClient, task_id: str):
        try:
            # Get task definition
            task_url = f"{BENCHMARK_URL}/tests/{task_id}"
            response = await client.get(task_url)
            response.raise_for_status()
            task_def = response.json()

            # Create task directory
            task_dir = Path(output_dir) / task_id
            task_dir.mkdir(parents=True, exist_ok=True)

            # Download files
            downloads = []

            if task_def.get("initial_file"):
                url = f"{BENCHMARK_URL}/files/{task_def['initial_file']}"
                path = task_dir / "initial_file.xlsx"
                downloads.append((url, path))

            if task_def.get("reference_file"):
                url = f"{BENCHMARK_URL}/files/{task_def['reference_file']}"
                path = task_dir / "golden_file.xlsx"
                downloads.append((url, path))

            # Download all files for this task
            for url, path in downloads:
                file_response = await client.get(url)
                file_response.raise_for_status()
                path.write_bytes(file_response.content)

            print(f"✓ Downloaded files for: {task_id}")
            return task_id, True

        except Exception as e:
            print(f"✗ Failed to download {task_id}: {e}")
            return task_id, False

    async with httpx.AsyncClient(timeout=60.0) as client:
        # Download all tasks concurrently (with semaphore to limit concurrency)
        semaphore = asyncio.Semaphore(10)  # Max 10 concurrent downloads

        async def download_with_limit(task_id):
            async with semaphore:
                return await download_single_task(client, task_id)

        results = await asyncio.gather(*[download_with_limit(tid) for tid in task_ids])

        success_count = sum(1 for _, success in results if success)
        print(f"\n✅ Successfully downloaded {success_count}/{len(task_ids)} tasks")

# Usage
task_ids = ["Task_101_7", "Task_102_3", "Task_103_1"]
asyncio.run(download_multiple_tasks(task_ids))
```

## Related Documentation

- [Create and Delete Tasks](create_delete_tasks.md) - Managing task lifecycle
- [Check Golden Files](check_golden_files.md) - Verifying golden file integrity
- [Example Code](../../rl_env/envs/sheet_env/examples/example_download_task_files.py) - Complete working examples
- [Data Schemas](../data/schemas.md) - Database schema for `benchmark_test_cases` table

## API Reference Summary

### Task Definition Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/tests/{task_id}` | GET | Get single task definition with file paths |
| `/tests` | GET | Get all tasks (no pagination) |
| `/benchmark/tasks` | GET | Get tasks with pagination, filtering, and search |
| `/tests-by-tags` | POST | Get tasks matching specific tags |

### File Download Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/files/{file_path}` | GET | Download a specific file by path |
| `/export-test/{task_id}` | GET | Export single task as zip file |
| `/export-tests-by-tags` | POST | Export multiple tasks by tags as zip |

## Examples Repository

For more comprehensive examples, see:
- `rl_env/envs/sheet_env/examples/example_download_task_files.py`
- `benchmarking/programmatic_verification/tests/download_benchmark_run_tasks.py`
- `fundamental-ocean/fundamental_ocean/utils/file_downloader.py`
