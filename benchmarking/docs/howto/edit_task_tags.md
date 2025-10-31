# How-To: Edit Task Tags

A practical guide for managing tags on benchmark tasks.

## Overview

Tags are labels that help categorize and organize benchmark tasks. They enable:
- **Classification**: Group tasks by type (e.g., `accuracy`, `production`, `experimental`)
- **Filtering**: Query tasks by tags for targeted operations
- **Batch Operations**: Delete, export, or analyze specific task subsets
- **Organization**: Track task versions, difficulty levels, or feature areas

Each task can have multiple tags stored as a list of strings. Tags are automatically sanitized to ensure consistency.

## Prerequisites

- Access to the benchmarking service API (typically `https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run`)
- The `task_id` of the task you want to edit
- Basic understanding of REST APIs

## Editing Tags via API

### Endpoint Overview

**Endpoint**: `PUT /set-test-tags/{task_id}`

**Content-Type**: `application/json`

This endpoint **completely replaces** all tags for a task. To add or remove individual tags, you must:
1. Fetch the current tags
2. Modify the list locally
3. Send the updated list back

### Request Format

```json
{
  "tags": ["tag1", "tag2", "tag3"]
}
```

### Tag Sanitization Rules

The backend automatically sanitizes tags:
- Converted to lowercase
- Spaces replaced with underscores
- Hyphens replaced with underscores
- Leading/trailing whitespace trimmed
- Empty tags removed

**Example transformations**:
- `"Production Ready"` → `"production_ready"`
- `"v2-accuracy"` → `"v2_accuracy"`
- `"  Test  "` → `"test"`

### Example: Replace All Tags (cURL)

```bash
# Replace tags for a specific task
curl -X PUT "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/set-test-tags/sales_analysis_001" \
  -H "Content-Type: application/json" \
  -d '{
    "tags": ["accuracy", "production", "v2"]
  }'
```

**Response** (200 OK):
```json
{
  "success": true,
  "task": {
    "task_id": "sales_analysis_001",
    "tags": ["accuracy", "production", "v2"],
    "user_query": "Calculate the total sales by region...",
    ...
  }
}
```

### Example: Clear All Tags (cURL)

```bash
# Remove all tags from a task
curl -X PUT "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/set-test-tags/sales_analysis_001" \
  -H "Content-Type: application/json" \
  -d '{
    "tags": []
  }'
```

### Example: Replace Tags (Python)

```python
import requests

API_BASE = "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run"

def set_task_tags(task_id: str, tags: list[str]):
    """Replace all tags for a task"""
    response = requests.put(
        f"{API_BASE}/set-test-tags/{task_id}",
        json={"tags": tags}
    )

    if response.status_code == 200:
        result = response.json()
        print(f"Updated tags for {task_id}: {result['task']['tags']}")
        return result
    elif response.status_code == 404:
        print(f"Task not found: {task_id}")
    else:
        print(f"Error: {response.text}")

    return None

# Usage examples
set_task_tags("sales_analysis_001", ["accuracy", "production", "v2"])
set_task_tags("Task_101_7", ["experimental"])
set_task_tags("old_task", [])  # Clear all tags
```

### Example: Add Tags (Keep Existing)

Since the endpoint replaces all tags, you must fetch current tags first:

```python
import requests

API_BASE = "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run"

def add_tags(task_id: str, new_tags: list[str]):
    """Add tags while preserving existing ones"""
    # 1. Fetch current task
    response = requests.get(f"{API_BASE}/tests/{task_id}")
    if response.status_code != 200:
        print(f"Task not found: {task_id}")
        return None

    task = response.json()
    current_tags = task.get("tags", [])

    # 2. Merge tags (avoid duplicates)
    updated_tags = list(set(current_tags + new_tags))

    # 3. Update tags
    response = requests.put(
        f"{API_BASE}/set-test-tags/{task_id}",
        json={"tags": updated_tags}
    )

    if response.status_code == 200:
        result = response.json()
        print(f"Updated tags: {result['task']['tags']}")
        return result

    print(f"Error: {response.text}")
    return None

# Usage
add_tags("sales_analysis_001", ["v3", "updated"])
```

### Example: Remove Specific Tags

```python
import requests

API_BASE = "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run"

def remove_tags(task_id: str, tags_to_remove: list[str]):
    """Remove specific tags while keeping others"""
    # 1. Fetch current task
    response = requests.get(f"{API_BASE}/tests/{task_id}")
    if response.status_code != 200:
        print(f"Task not found: {task_id}")
        return None

    task = response.json()
    current_tags = task.get("tags", [])

    # 2. Filter out unwanted tags
    updated_tags = [tag for tag in current_tags if tag not in tags_to_remove]

    # 3. Update tags
    response = requests.put(
        f"{API_BASE}/set-test-tags/{task_id}",
        json={"tags": updated_tags}
    )

    if response.status_code == 200:
        result = response.json()
        print(f"Updated tags: {result['task']['tags']}")
        return result

    print(f"Error: {response.text}")
    return None

# Usage
remove_tags("sales_analysis_001", ["experimental", "deprecated"])
```

## Batch Tag Editing (Frontend UI)

For editing tags on multiple tasks at once, the benchmarking UI provides a batch editing interface at `/tasks`:

**Features**:
- **Add Tags**: Add tags to multiple tasks (preserves existing tags)
- **Replace Tags**: Rename a tag across multiple tasks
- **Remove Tags**: Remove specific tags from multiple tasks
- **Visual Preview**: See existing tags and occurrence counts
- **Validation**: Prevents invalid tag names and empty tag sets

**Tag Validation Rules** (Frontend):
- No leading/trailing whitespace
- No commas or semicolons
- Maximum 50 characters
- Cannot be empty or whitespace-only

**Access**: Select tasks in the UI and click "Edit Tags" to open the batch editor.

## Common Workflows

### Workflow 1: Migrate Tasks from v1 to v2

```python
import requests

API_BASE = "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run"

# 1. Get all tasks with v1 tag
response = requests.post(
    f"{API_BASE}/tests-by-tags",
    data={"tags": ["v1"]}
)
v1_tasks = response.json()

# 2. Replace v1 tag with v2
for task in v1_tasks:
    current_tags = task.get("tags", [])
    updated_tags = [("v2" if tag == "v1" else tag) for tag in current_tags]

    requests.put(
        f"{API_BASE}/set-test-tags/{task['task_id']}",
        json={"tags": updated_tags}
    )

print(f"Migrated {len(v1_tasks)} tasks from v1 to v2")
```

### Workflow 2: Add Production Tag to Accuracy Tasks

```python
import requests

API_BASE = "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run"

# Get all accuracy tasks
response = requests.post(
    f"{API_BASE}/tests-by-tags",
    data={"tags": ["accuracy"]}
)
tasks = response.json()

# Add production tag
for task in tasks:
    current_tags = task.get("tags", [])
    if "production" not in current_tags:
        updated_tags = current_tags + ["production"]

        requests.put(
            f"{API_BASE}/set-test-tags/{task['task_id']}",
            json={"tags": updated_tags}
        )

print(f"Added 'production' tag to {len(tasks)} accuracy tasks")
```

### Performance Tips

- **Batch Operations**: Use the frontend UI for editing multiple tasks
- **Fetch Once**: Get all tags upfront to avoid repeated API calls
- **Parallel Updates**: Use async requests when updating many tasks
- **Validation**: Check tags locally before sending to API

## Related Documentation

- [Create and Delete Tasks](create_delete_tasks.md) - Creating tasks with initial tags
- [Check Golden Files](check_golden_files.md) - Filtering tasks by tags
- [Task Definitions](../data/task_definitions.md) - Task data model and schema
- [API Reference](https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/docs) - Complete endpoint documentation
