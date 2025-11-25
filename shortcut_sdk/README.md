# Shortcut Python SDK

Python SDK for Shortcut query verification and load testing. Based on the JavaScript load testing framework, this library provides a simple, pip-installable interface for running concurrent query verification tests.

## Features

- **Session Management**: Create, upload files, run queries, and download results
- **Query Execution**: Run queries and wait for completion with polling
- **Load Testing**: Run concurrent query verification tests with configurable tasks
- **Verification**: Integrate with external verification API for result scoring
- **File Operations**: Upload and download Excel files to/from sessions
- **CLI Tool**: Command-line interface for easy load testing
- **Context Manager**: Automatic cleanup with Python context managers

## Installation

### Using pip

```bash
cd shortcut_sdk
pip install .

# Or in editable mode for development
pip install -e ".[dev]"
```

### Using uv (recommended)

```bash
cd shortcut_sdk
uv sync

# Or for development with all extras
uv sync --all-extras
```

## Quick Start

### Basic Usage

```python
from shortcut_sdk import WorkbookClient

# Connect to server and run a query
with WorkbookClient("http://localhost:3000") as client:
    # Upload a file
    client.upload_file("input.xlsx")

    # Run a query
    result = client.run_query("Calculate the sum of column A")
    query_id = result["queryId"]

    # Wait for completion
    query_data = client.wait_for_query_completion(query_id, verbose=True)

    # Download the result
    client.download_file("output.xlsx")
```

### Load Testing

Run concurrent query verification tests from Python:

```python
import os
import time
from shortcut_sdk.load_test import run_load_test, print_load_test_summary

# Set API key for authentication (optional but recommended)
api_key = os.getenv("BENCHMARK_API_KEY")

# Run 20 concurrent tests
start = time.time()
results = run_load_test(
    base_url="http://localhost:3000",
    benchmark_api_url="https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run",
    verification_api_url="https://shortcut-longdev--prod-verification-api-verification-api.modal.run",
    count=20,
    task_ids=["type_1", "Agios_FY22_FY29_Cash_Burn"],
    agent_run_timeout=300,
    data_dir="downloads",
    api_key=api_key  # Pass API key for authentication
)
duration = time.time() - start

# Print summary
print_load_test_summary(results, duration, "downloads")
```

### CLI Usage

The SDK includes a command-line tool for load testing:

```bash
# Run with defaults (20 tests, all tasks)
shortcut-load-test

# Run 10 tests with specific tasks
shortcut-load-test --count 10 --tasks type_1,type_2,type_3

# Custom agent URL and timeout
shortcut-load-test --agent-url http://localhost:2024 --agent-run-timeout 600

# Save results to custom directory
shortcut-load-test --data-dir ./test-results

# Don't save files
shortcut-load-test --no-save

# Using environment variables
BASE_URL=https://your-server.modal.host shortcut-load-test --count 5
```

### Environment Variables

- `BASE_URL`: Server URL to test against (default: `http://localhost:3000`)
- `BENCHMARK_API_URL`: Benchmark service URL
- `VERIFICATION_API_URL`: Verification service URL
- `BENCHMARK_API_KEY`: API key for authenticating with benchmark API (optional)

## Authentication

The SDK supports authentication for accessing protected benchmark API endpoints.

### Getting an API Key

Fetch the API key from Modal secrets:

> **Note**: The API key is stored in Modal's `shortcut` workspace under the `longdev` environment. The `--env longdev` flag specifies which Modal environment to use when fetching the secret. Make sure you have access to the shortcut workspace before running these commands.

```bash
# Fetch and export the API key
export BENCHMARK_API_KEY=$(modal run --env longdev --quiet scripts/fetch_modal_secret.py --secret-name benchmark-api-key --key BENCHMARK_API_KEY)

# Or store in a file for reuse
modal run --env longdev --quiet scripts/fetch_modal_secret.py --secret-name benchmark-api-key --key BENCHMARK_API_KEY > .api_key
export BENCHMARK_API_KEY=$(cat .api_key)
```

### Using Authentication in Code

All SDK functions that interact with the benchmark API accept an optional `api_key` parameter:

```python
import os
from shortcut_sdk.utils import fetch_task_config, download_file
from shortcut_sdk.tools.task_runner import run_task
from shortcut_sdk.tools.load_test import run_load_test

# Get API key from environment
api_key = os.getenv("BENCHMARK_API_KEY")

# Fetch task configuration with authentication
task_config = fetch_task_config(
    benchmark_api_url="https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run",
    task_id="type_1",
    api_key=api_key
)

# Download files with authentication
file_path = download_file(
    url="https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/files/...",
    api_key=api_key
)

# Run tasks with authentication
result = run_task(
    client_config=config,
    benchmark_api_url="https://...",
    task_id="type_1",
    api_key=api_key
)

# Load testing with authentication
results = run_load_test(
    base_url="http://localhost:3000",
    benchmark_api_url="https://...",
    verification_api_url="https://...",
    api_key=api_key
)
```

### Authentication Methods

The SDK supports two authentication methods:

1. **JWT Tokens**: `Authorization: Bearer {token}` (for tokens starting with "ey")
2. **API Keys**: `Authorization: ApiKey {key}` (for all other keys)

The SDK automatically detects which format to use based on the key prefix.

### CLI Authentication

When using the CLI tool, set the environment variable:

```bash
# Set the API key
export BENCHMARK_API_KEY=$(modal run --env longdev --quiet scripts/fetch_modal_secret.py --secret-name benchmark-api-key --key BENCHMARK_API_KEY)

# Run load tests with authentication
shortcut-load-test --count 10
```

## API Reference

### WorkbookClient

Main client for interacting with the Shortcut API.

```python
from shortcut_sdk import WorkbookClient

# Create client
client = WorkbookClient("http://localhost:3000")

# Or use as context manager (recommended)
with WorkbookClient("http://localhost:3000") as client:
    # ... use client
    pass
```

#### Methods

- `upload_file(file_path: str) -> Dict[str, Any]`: Upload a file to the session
- `download_file(dest_path: str) -> str`: Download the session's file
- `run_query(query: str, agent_url: Optional[str] = None) -> Dict[str, Any]`: Start a query
- `get_query_status(query_id: str) -> Dict[str, Any]`: Get query status
- `wait_for_query_completion(query_id: str, max_wait_seconds: int = 300, poll_interval: float = 1.0, verbose: bool = False) -> Dict[str, Any]`: Wait for query to complete
- `execute(code: str) -> Any`: Execute JavaScript code (Phase 1 escape hatch)
- `close()`: Close the session and cleanup

### Load Testing

```python
from shortcut_sdk.load_test import run_load_test, print_load_test_summary, LoadTestResult
```

#### run_load_test()

Run concurrent query verification tests.

**Parameters:**
- `base_url` (str): Base URL of the API server
- `benchmark_api_url` (str): URL of the benchmark API
- `verification_api_url` (str): URL of the verification API
- `count` (int): Number of concurrent tests to run (default: 20)
- `task_ids` (Optional[List[str]]): List of task IDs to test (default: all available)
- `agent_run_timeout` (int): Maximum time for query completion in seconds (default: 300)
- `data_dir` (Optional[str]): Directory to save test data (default: None)
- `agent_url` (Optional[str]): Custom agent URL (default: None)
- `max_workers` (Optional[int]): Maximum concurrent workers (default: None)
- `api_key` (Optional[str]): API key for authenticating with benchmark API (default: None)

**Returns:** `List[LoadTestResult]`

#### LoadTestResult

Result from a single load test with the following attributes:
- `test_num`: Test number
- `task_id`: Task ID
- `success`: Whether the test succeeded
- `verified`: Whether the result was verified
- `score`: Verification score (if available)
- `session_id`: Session ID
- `query_id`: Query ID
- `duration_ms`: Query duration in milliseconds
- `test_dir`: Directory where test data was saved
- `error`: Error message (if failed)

### Utilities

```python
from shortcut_sdk.utils import download_file, verify_result, fetch_task_config, AVAILABLE_TASK_IDS
```

- `download_file(url: str, dest_path: Optional[str] = None, api_key: Optional[str] = None) -> str`: Download a file from URL with optional authentication
- `verify_result(verification_api_url: str, task_id: str, output_file_path: str) -> Dict[str, Any]`: Verify result with API
- `fetch_task_config(benchmark_api_url: str, task_id: str, api_key: Optional[str] = None) -> Dict[str, Any]`: Fetch task configuration with optional authentication
- `AVAILABLE_TASK_IDS`: List of available task IDs for testing

## Available Task IDs

- `type_1` - Score: 10
- `Agios_FY22_FY29_Cash_Burn` - Score: 9.45, Benchmark: 789s
- `Agios_Trading_Analysis` - Score: 8-10, Benchmark: 200s
- `BS_only_30min_3_Statements_Model` - Score: 7.84-8.58, Benchmark: 360-435s
- `Bond_Refi` - Score: 7.12-7.28, Benchmark: 300-400s
- `Basic_Returns_Calc` - Score: 3.45, Benchmark: ~400s
- `Bonds_CallsPuts_simple` - Score: 1.69, Benchmark: ~300s
- `ATCF_Sale_Ratio1_Real_Estate_Investment_Analysis` - Score: 5.6-7.6, Benchmark: 450s

## Testing

```bash
# Run tests
uv run pytest -v

# Run with coverage
uv run pytest --cov=shortcut_sdk --cov-report=term-missing
```

## Development

```bash
# Install with dev dependencies
uv sync --all-extras

# Or with pip
pip install -e ".[dev]"

# Format code
black shortcut_sdk/

# Lint and format
ruff check shortcut_sdk/
ruff format shortcut_sdk/

# Type check
mypy shortcut_sdk/

# Run tests with coverage
pytest
```

## Architecture

### Phase 1: Direct HTTP Client

This SDK is Phase 1 of the Shortcut Python SDK, providing:

1. **Direct HTTP interface** to the Shortcut API
2. **Session management** for file upload/download and query execution
3. **Load testing framework** for concurrent verification tests
4. **JavaScript execution** as an escape hatch for advanced operations

### Advantages

- ✓ Complete flexibility
- ✓ Simple to understand and debug
- ✓ Direct control over all operations
- ✓ Ready for production load testing

### Future Phases

Phase 2 will add a Pythonic wrapper with:
- Type hints and IDE autocomplete
- Lazy evaluation for better performance
- High-level abstractions for common operations
- While maintaining Phase 1 as an escape hatch

## Examples

See the `examples/` directory for more usage examples:

- `basic_usage.py`: Basic session and query operations
- `load_test_example.py`: Custom load testing scenarios

## License

MIT

## Support

For issues and questions, please contact the Shortcut team.
