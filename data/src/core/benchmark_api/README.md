# Benchmark API Client

Async HTTP client for the Benchmark API. Handles task creation, benchmark execution, result retrieval, and task management.

## Features

- **Async/await**: All operations using `httpx`
- **Automatic retries**: Network errors retry with exponential backoff
- **Concurrency control**: Configurable semaphore limits
- **Error handling**: Custom exceptions with status codes
- **Context manager**: Proper resource cleanup

## Basic Usage

```python
from src.core.benchmark_api.client import BenchmarkAPIClient

async with BenchmarkAPIClient(base_url="https://api.example.com") as client:
    # Create a task
    result = await client.create_task(
        task_id="my_task_01",
        initial_file=open("init.xlsx", "rb").read(),
        user_query="Complete the income statement",
        tags=["financial", "generation"]
    )

    # Start benchmark
    run = await client.start_benchmark(
        task_ids=["my_task_01"],
        repeat_count=1,
        programmatic_only=True
    )

    # Check status
    status = await client.get_run_status(run['run_id'])
```

## Client Initialization

```python
client = BenchmarkAPIClient(
    base_url="https://api.example.com",
    max_concurrent=20,      # Max concurrent requests
    timeout=300             # Request timeout in seconds
)
```

## API Methods

```python
# Create test (minimal)
await client.create_test(task_id="task_123", initial_file=xlsx_bytes, user_query="...")

# Create test (with golden file and attachments)
await client.create_test(
    task_id="task_123",
    initial_file=init_xlsx,
    golden_file=golden_xlsx,
    supplementary_files=[("file.pdf", pdf_bytes)],
    tags=["verified"]
)

# Start benchmark
run = await client.start_benchmark(task_ids=["task1"], repeat_count=5)
run = await client.start_benchmark(filter_tags=["ready"], repeat_count=5, model="claude-3-opus")

# Monitor progress
status = await client.get_run_status(run_id)
details = await client.get_run_details(run_id)

# Query tasks
tasks = await client.get_tasks(filter_tags=["ready"], search="income statement")

# Manage tags
await client.set_test_tags("task_123", ["ready", "verified"])

# Delete tasks
await client.delete_test("task_123")
await client.delete_tasks_batch(["task1", "task2"])
```

## Concurrency

```python
# Limit concurrent requests
client = BenchmarkAPIClient(base_url=url, max_concurrent=10)

async with client:
    # Limited to 10 concurrent
    tasks = [client.create_test(f"task_{i}", xlsx_bytes, "query") for i in range(100)]
    results = await asyncio.gather(*tasks)
```

## Error Handling

```python
from src.core.utils.exceptions import APIError

try:
    result = await client.create_test(...)
except APIError as e:
    print(f"API error: {e}")
    print(f"Status code: {e.status_code}")
```

### Retry Behavior
- **Retries**: 3 attempts for network errors and timeouts
- **Backoff**: Exponential (4s, 8s, 10s max)
- **No retry**: 4xx client errors

## API Endpoints

| Method | Endpoint | Purpose |
|--------|----------|---------|
| POST | /create-test | Create new test task |
| POST | /start-benchmark | Start benchmark run |
| GET | /runs/{run_id}/status | Get run status |
| GET | /runs/{run_id}/details | Get run details |
| GET | /benchmark/tasks | Query tasks |
| PUT | /set-test-tags/{task_id} | Set task tags |
| DELETE | /delete-test/{task_id} | Delete single task |
| POST | /delete-tests-batch | Delete multiple tasks |

## Performance Tips

- **Use batch operations**: `delete_tasks_batch()` instead of loop with `delete_test()`
- **Adjust concurrency**: Set `max_concurrent` based on API limits (5-50)
- **Reuse client**: Use same client instance across operations
