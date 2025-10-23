# Tasks and Benchmark Runs API Reference

Reference for `TaskQueries` and `BenchmarkRunQueries` classes.

## TaskQueries

**File**: [tasks.py](../../db/tasks.py)
**Implementation**: [tasks.py:11-394](../../db/tasks.py#L11-L394)

### Methods

#### query()
```python
tasks = ocean.tasks.query(
    split="train",
    source="longcut",
    limit=100
)
```

#### query_by_tags()
```python
tasks = ocean.tasks.query_by_tags(
    tags=["spreadsheet", "pivot"],
    require_all=True,  # AND logic
    limit=50
)
```

#### get()
```python
task = ocean.tasks.get("Task_35")
```

### File Downloads
```python
tasks = ocean.tasks.query(
    task_id="Task_35",
    download_files=True,
    output_dir="./task_files/"
)
```

## BenchmarkRunQueries

**File**: [benchmark_runs.py](../../db/benchmark_runs.py)

### Methods

#### get_status()
```python
run = ocean.benchmark_runs.get_status("benchmark_123")
print(f"Status: {run.status}, Progress: {run.completion_percentage}%")
```

#### list()
```python
runs = ocean.benchmark_runs.list(
    status="running",
    limit=20
)
```

#### create()
```python
from fundamental_ocean.models import BenchmarkRun

run = BenchmarkRun(
    benchmark_run_id="benchmark_20250101_120000_abc12345",
    benchmark_type="longcut",
    task_runs={},
    agent_commit_id="abc123"
)
ocean.benchmark_runs.create(run)
```

## Related Documentation

- [Database Module Overview](./README.md)
- [Executions API](./executions.md)
- [Database Schema](./database-schema.md)
