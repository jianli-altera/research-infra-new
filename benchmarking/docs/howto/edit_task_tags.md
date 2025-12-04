# How-To: Edit Task Tags

Manage tags on benchmark tasks.

## Overview

Tags categorize and organize tasks, enabling filtering, batch operations, and organization. Each task can have multiple tags (stored as strings).

## Editing Tags via API

**Endpoint**: `PUT /set-test-tags/{task_id}`

**Content-Type**: `application/json`

**Note**: This endpoint **replaces** all tags. To add/remove individual tags, fetch current tags first, modify locally, then send back.

### Request Format
```json
{"tags": ["tag1", "tag2", "tag3"]}
```

### Tag Sanitization

Tags are automatically sanitized:
- Lowercase conversion
- Spaces/hyphens → underscores
- Trim whitespace
- Empty tags removed

Examples: `"Production Ready"` → `"production_ready"`, `"v2-accuracy"` → `"v2_accuracy"`

### Examples

```bash
# Replace all tags
curl -X PUT "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/set-test-tags/task_001" \
  -H "Content-Type: application/json" \
  -d '{"tags": ["accuracy", "production", "v2"]}'

# Clear all tags
curl -X PUT "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/set-test-tags/task_001" \
  -H "Content-Type: application/json" \
  -d '{"tags": []}'
```

```python
import requests

API_BASE = "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run"

def set_task_tags(task_id: str, tags: list[str]):
    response = requests.put(f"{API_BASE}/set-test-tags/{task_id}", json={"tags": tags})
    if response.status_code == 200:
        print(f"Updated tags: {response.json()['task']['tags']}")
    else:
        print(f"Error: {response.text}")

set_task_tags("task_001", ["accuracy", "production"])
```

### Add Tags (Preserve Existing)

```python
def add_tags(task_id: str, new_tags: list[str]):
    # Fetch current task
    response = requests.get(f"{API_BASE}/tests/{task_id}")
    if response.status_code != 200:
        print(f"Task not found: {task_id}")
        return

    task = response.json()
    current_tags = task.get("tags", [])

    # Merge tags (avoid duplicates)
    updated_tags = list(set(current_tags + new_tags))

    # Update
    response = requests.put(f"{API_BASE}/set-test-tags/{task_id}", json={"tags": updated_tags})
    if response.status_code == 200:
        print(f"Updated tags: {response.json()['task']['tags']}")

add_tags("task_001", ["v3", "updated"])
```

### Remove Specific Tags

```python
def remove_tags(task_id: str, tags_to_remove: list[str]):
    # Fetch current task
    response = requests.get(f"{API_BASE}/tests/{task_id}")
    if response.status_code != 200:
        return

    task = response.json()
    current_tags = task.get("tags", [])

    # Filter out unwanted tags
    updated_tags = [tag for tag in current_tags if tag not in tags_to_remove]

    # Update
    response = requests.put(f"{API_BASE}/set-test-tags/{task_id}", json={"tags": updated_tags})
    if response.status_code == 200:
        print(f"Updated tags: {response.json()['task']['tags']}")

remove_tags("task_001", ["experimental", "deprecated"])
```

## Batch Tag Editing (Frontend UI)

The benchmarking UI at `/tasks` provides batch editing:
- Add tags to multiple tasks
- Replace tags across multiple tasks
- Remove specific tags
- Visual preview with occurrence counts
- Validation (no commas/semicolons, max 50 chars)

## Common Workflows

### Migrate Tasks from v1 to v2

```python
# Get all v1 tasks
response = requests.post(f"{API_BASE}/tests-by-tags", data={"tags": ["v1"]})
v1_tasks = response.json()

# Replace v1 with v2
for task in v1_tasks:
    current_tags = task.get("tags", [])
    updated_tags = [("v2" if tag == "v1" else tag) for tag in current_tags]
    requests.put(f"{API_BASE}/set-test-tags/{task['task_id']}", json={"tags": updated_tags})

print(f"Migrated {len(v1_tasks)} tasks")
```

### Add Production Tag to Accuracy Tasks

```python
response = requests.post(f"{API_BASE}/tests-by-tags", data={"tags": ["accuracy"]})
tasks = response.json()

for task in tasks:
    current_tags = task.get("tags", [])
    if "production" not in current_tags:
        updated_tags = current_tags + ["production"]
        requests.put(f"{API_BASE}/set-test-tags/{task['task_id']}", json={"tags": updated_tags})

print(f"Added 'production' tag to {len(tasks)} tasks")
```

## Performance Tips

- Use frontend UI for batch operations
- Fetch all tags upfront to avoid repeated API calls
- Use async requests for updating many tasks
- Validate tags locally before sending

## Related Documentation

- [Create and Delete Tasks](create_delete_tasks.md)
- [Check Golden Files](check_golden_files.md)
- [Task Definitions](../data/task_definitions.md)
