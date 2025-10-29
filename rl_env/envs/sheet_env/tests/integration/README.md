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

These are minimal by design. Unit tests cover the logic; integration tests just verify reality matches our mocks.
