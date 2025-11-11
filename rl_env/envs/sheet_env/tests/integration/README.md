# Integration Tests

These tests verify the SDK works with real Modal services.

## Setup

1. Set required environment variable:
   ```bash
   export SHEET_ENV_BEARER_TOKEN="your-token"
   ```

2. (Optional) Set test task ID:
   ```bash
   export TEST_TASK_ID="Task_1"
   ```

## Running Tests

```bash
# From sheet_env directory
cd rl_env/envs/sheet_env

# Run all integration tests
pytest tests/integration -v -m integration

# Run specific test
pytest tests/integration/test_smoke.py::test_smoke_session_lifecycle -v -s

# Run with output visible
pytest tests/integration -v -s -m integration
```

## Important Notes

- **Not run in CI**: These tests are slow and require credentials
- **Run manually**: Before releases or when making major changes
- **Cost money**: Create real Modal VMs
- **Always clean up**: Tests delete sessions in `finally` blocks
- **Use unique IDs**: Each test gets a unique session ID

## What These Tests Cover

Integration tests fill gaps that unit tests can't:

1. **Real API validation**: Verify SDK works with actual Modal services
2. **Authentication**: Validate bearer token authentication works
3. **Timing**: Test actual session startup latency (not mocked)
4. **Real errors**: See how SDK handles actual service failures

## Test Coverage

- `test_smoke.py` - Smoke tests (2 tests)
  - Session lifecycle (create, use, delete)
  - Basic code execution with real VM

- `test_benchmark_file_upload.py` - File upload integration (SDK-based)
  - Complete benchmark task workflow
  - File download from benchmark service
  - File upload to session using new endpoint
  - Query execution with uploaded files
  - Checkpoint download

- `benchmark_runner_example.py` - Standalone example (pure httpx)
  - Same workflow as test, but without SDK
  - Can be run directly as a script
  - Useful for manual testing and debugging

These are minimal by design. Unit tests cover the logic; integration tests just verify reality matches our mocks.

## Examples

### Run Benchmark Task Test

```bash
# Set environment variables
export SHEET_ENV_BEARER_TOKEN="your-token"
export SHEET_ENV_SESSION_URL="https://api.example.com"
export SHEET_ENV_BENCHMARK_URL="https://benchmark.example.com"
export SHEET_ENV_API_URL="https://pr-sc-2442.shortcut.ai"
export TEST_TASK_ID="shortcut_challenge_1"

# Run the integration test
pytest tests/integration/test_benchmark_file_upload.py -v -s

# Or run the standalone example
python tests/integration/benchmark_runner_example.py
```

### Manual Benchmark Runner

The `benchmark_runner_example.py` can be run directly to test file upload functionality:

```bash
# Configure via environment
export SESSION_API_URL="https://api.example.com"
export BENCHMARK_URL="https://benchmark.example.com"
export SPREADJS_URL="https://pr-sc-2442.shortcut.ai"
export TASK_ID="shortcut_challenge_1"

# Run standalone
python tests/integration/benchmark_runner_example.py
```

This demonstrates:
1. Downloading benchmark task files
2. Uploading them to session via new `/upload_file` endpoint
3. Getting `file://` URLs
4. Using those URLs in queries
5. Complete end-to-end workflow
