# Task Management

Tasks are the fundamental units of work in benchmark runs. Each task has:
- **Task ID**: Unique identifier (e.g., `task_001`)
- **Initial file**: Starting Excel spreadsheet (`init.xlsx`)
- **Golden file**: Expected output (`golden.xlsx`)
- **Prompt**: Natural language task description (`prompt.txt`)
- **Tags**: Categories for filtering (e.g., `pv_release_v21`, `programmatically_verifiable_tasks`)
- **Supplementary files**: Additional data files (PDFs, Excel)

## Download Tasks by Tag

Download tasks from the benchmark API filtered by tags.

**File**: `data/scripts/api/tasks_download_by_tags.py`

### Basic Usage

```bash
# Download all tasks with a specific tag
uv run -m data.scripts.api.tasks_download_by_tags pv_release_v21

# Download tasks matching ANY of multiple tags (OR logic)
uv run -m data.scripts.api.tasks_download_by_tags tag1 tag2 tag3

# Download tasks matching ALL specified tags (AND logic)
uv run -m data.scripts.api.tasks_download_by_tags --require-all-tags tag1 tag2

# Specify custom output directory
uv run -m data.scripts.api.tasks_download_by_tags --output-dir custom/path pv_release_v21
```

### Parameters

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `tags` | list[str] | Yes | - | One or more tags to filter by |
| `--require-all-tags` | flag | No | False | Require ALL tags (AND). Default is ANY tag (OR) |
| `--output-dir` | Path | No | `local_data/{tags}` | Output directory for downloaded tasks |

### Expected Output

```
[INFO] Downloading tasks with tags: programmatically_verifiable_tasks
[INFO] Tag matching mode: ANY tag (OR)
[INFO] Output directory: local_data/programmatically_verifiable_tasks

[INFO] Fetching page 1...
[INFO]   Found 127 matching tasks on page 1
[INFO] Total tasks found: 127
[INFO] Downloading 127 tasks...

✓ Downloaded task_001
✓ Downloaded task_002
...
============================================================
Download complete!
  Success: 127/127
  Output: /Users/.../local_data/programmatically_verifiable_tasks
============================================================
```

### Output Structure

Downloaded tasks are saved as ZIP archives and automatically extracted:

```
local_data/programmatically_verifiable_tasks/
├── task_001/
│   ├── init.xlsx                   # Initial spreadsheet
│   ├── golden.xlsx                 # Expected output
│   ├── prompt.txt                  # Task description
│   ├── tags.txt                    # Comma-separated tags
│   └── reference_data/             # Supplementary files (if any)
│       ├── data.pdf
│       └── lookup.xlsx
├── task_002/
│   └── ...
```

### Common Issues

**Problem**: "No tasks found matching the specified tags"

**Solution**: Verify tag names in the API:
```bash
# List available tags
curl https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/v1/tags
```

**Problem**: "Connection timeout"

**Solution**: Increase timeout in client (default: 300s):
```python
# Edit data/scripts/api/tasks_download_by_tags.py:131
async with BenchmarkAPIClient(
    base_url=BENCHMARK_API_URL,
    max_concurrent=10,
    timeout=600,  # Increase to 10 minutes
) as client:
```

---

## Upload Tasks

Upload tasks to the benchmark API from a local directory.

**File**: `data/scripts/api/tasks_upload.py`

### Basic Usage

```bash
# Dry run (validate without uploading)
uv run -m data.scripts.api.tasks_upload --dir local_data/pv_v2_1

# Execute upload with custom tag
uv run -m data.scripts.api.tasks_upload --dir local_data/pv_v2_1 --tag pv_release_v21 --execute

# Upload with default tags from tags.txt files
uv run -m data.scripts.api.tasks_upload --dir data/sources/pv_v2_1 --execute
```

### Parameters

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `--dir` | Path | No | `data/sources/pv_v2_1` | Directory containing task folders |
| `--tag` | str | No | None | Tag to use for all tasks (overrides `tags.txt`) |
| `--execute` | flag | No | False | Execute upload (default is dry run) |

### Task Directory Requirements

Each task directory must contain:

```
task_001/
├── init.xlsx                      # REQUIRED: Initial file (exactly one file matching *init*.xlsx)
├── golden.xlsx                    # REQUIRED: Golden file (exactly one file matching *golden*.xlsx)
├── prompt.txt                     # REQUIRED: Task description
├── tags.txt                       # REQUIRED (unless --tag specified): Comma-separated tags
└── reference_data/                # OPTIONAL: Supplementary files
    ├── data.pdf
    └── lookup.xlsx
```

**Tag Format in `tags.txt`**:
```
tag1, tag2, tag3
```

### Expected Output (Dry Run)

```
[INFO] Found 15 task directories
[INFO] Reading task data...
[INFO] Valid tasks: 15
[INFO] Skipped tasks: 0
[INFO] Tasks with attachments: 8

================================================================================
DRY RUN - No tasks will be uploaded
================================================================================

Sample tasks to upload:

task_001:
  Query length: 127 chars
  Tags: pv_release_v21, programmatically_verifiable
  Attachments: data.pdf, lookup.xlsx

...

================================================================================
Total: 15 tasks ready to upload
================================================================================

To upload, run with --execute flag
```

### Expected Output (Upload)

```
================================================================================
UPLOADING TASKS
================================================================================
[INFO] Creating tasks...

================================================================================
UPLOAD COMPLETE
================================================================================
Created: 15
Failed: 0
```

### Supplementary Files

The upload script automatically includes:
- **PDFs**: All `*.pdf` files
- **Excel files**: `*.xlsx` files EXCEPT:
  - Files containing "init" or "golden"
  - Files starting with "output_colored"
  - Temporary files starting with "~$"

### Common Issues

**Problem**: "task_001: No init file found" or "Multiple init files found"

**Solution**: Ensure exactly ONE file matching `*init*.xlsx` exists:
```bash
# Check files
ls task_001/*init*.xlsx

# Fix: Rename to standard name
mv task_001/initial_state.xlsx task_001/init.xlsx
```

**Problem**: "task_001: Missing prompt.txt"

**Solution**: Create prompt file with task description:
```bash
echo "Calculate the sum of column A" > task_001/prompt.txt
```

**Problem**: Upload fails with "Task already exists"

**Solution**: Delete existing task first:
```bash
# Via API (requires authentication)
curl -X DELETE "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/tests/task_001" \
  -H "Authorization: Bearer YOUR_TOKEN"

# Or uncomment deletion in upload script (line 177):
# await client.delete_tasks_batch([task_data["task_id"] for task_data in tasks_to_upload])
```

---

## Add Tags to Existing Tasks

Add tags to tasks that already exist in the benchmark API.

**File**: `data/src/core/benchmark_api/client.py`

### Single Task

```python
import asyncio
from data.src.core.benchmark_api.client import BenchmarkAPIClient
from data.src.core.config import BENCHMARK_API_URL, get_benchmark_api_key

async def add_tag(task_id: str, new_tag: str):
    async with BenchmarkAPIClient(base_url=BENCHMARK_API_URL, auth_token=get_benchmark_api_key()) as client:
        # Get current task to retrieve existing tags
        task = await client.get_task(task_id)
        existing_tags = task.get("tags", [])

        # Add new tag if not already present
        if new_tag not in existing_tags:
            return await client.set_task_tags(task_id, existing_tags + [new_tag])
        return task

# Add a tag to a single task
result = asyncio.run(add_tag("task_001", "new_category"))
```

### Multiple Tasks (Batch)

```python
import asyncio
from data.src.core.benchmark_api.client import BenchmarkAPIClient
from data.src.core.config import BENCHMARK_API_URL, get_benchmark_api_key

async def add_tag_batch(task_ids: list[str], new_tag: str):
    async with BenchmarkAPIClient(base_url=BENCHMARK_API_URL, auth_token=get_benchmark_api_key()) as client:
        # Fetch all tasks to get existing tags
        tasks = await asyncio.gather(*[client.get_task(tid) for tid in task_ids])

        # Build pairs with new tag added to existing tags
        pairs = []
        for task in tasks:
            task_id = task["task_id"]
            existing_tags = task.get("tags", [])
            if new_tag not in existing_tags:
                pairs.append((task_id, existing_tags + [new_tag]))

        if pairs:
            return await client.set_task_tags_batch(pairs)
        return {"updated": 0, "failed": 0, "updated_ids": [], "failed_ids": []}

# Add a tag to multiple tasks
result = asyncio.run(add_tag_batch(["task_001", "task_002", "task_003"], "new_category"))
print(result)
# {"updated": 3, "failed": 0, "updated_ids": ["task_001", "task_002", "task_003"], "failed_ids": []}
```

### Parameters

| Parameter | Type | Description |
|-----------|------|-------------|
| `task_id` | str | Task identifier |
| `new_tag` | str | Tag to add to the task |

### Important Notes

- The underlying API (`set_task_tags`) replaces ALL tags, so the examples above fetch existing tags first and merge them.
- The batch method runs requests concurrently for better performance.
- The API uses "test" terminology internally, but the codebase refers to them as "tasks".

### Replace All Tags

If you need to replace all tags instead of adding:

```python
import asyncio
from data.src.core.benchmark_api.client import BenchmarkAPIClient
from data.src.core.config import BENCHMARK_API_URL, get_benchmark_api_key

async def replace_tags(task_id: str, tags: list[str]):
    async with BenchmarkAPIClient(base_url=BENCHMARK_API_URL, auth_token=get_benchmark_api_key()) as client:
        return await client.set_task_tags(task_id, tags)

# Replace all tags on a task
result = asyncio.run(replace_tags("task_001", ["tag1", "tag2"]))
```

**API Endpoint**: `PUT /set-test-tags/{task_id}`

**Request Body**:
```json
{"tags": ["tag1", "tag2"]}
```

### Common Issues

**Problem**: "Task not found"

**Solution**: Verify the task exists:
```python
async def check_task(task_id: str):
    async with BenchmarkAPIClient(base_url=BENCHMARK_API_URL, auth_token=get_benchmark_api_key()) as client:
        return await client.get_task(task_id)
```

**Problem**: Tags disappeared after update

**Solution**: Use the `add_tag` function above instead of `set_task_tags` directly. The `add_tag` function fetches existing tags and preserves them.
