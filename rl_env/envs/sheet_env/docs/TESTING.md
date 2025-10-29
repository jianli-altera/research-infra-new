# Testing Guide

Quick guide for running tests in the sheet_env SDK.

## Test Structure

```
tests/
├── unit/              # Fast tests with mocked HTTP (124 tests)
│   ├── base/          # Config, models
│   ├── clients/       # All client classes
│   └── sheet_env/     # Core SDK functionality
│
└── integration/       # Slow tests with real services (3 tests)
    ├── conftest.py    # Integration test fixtures
    ├── test_smoke.py  # Essential smoke tests
    └── README.md      # Integration test docs
```

## Quick Start

### Run Unit Tests (Fast, Always Do This)

```bash
cd rl_env/envs/sheet_env

# Run all unit tests with coverage
pytest tests/unit -v

# See coverage report
pytest tests/unit --cov=sheet_env_sdk --cov-report=html
open htmlcov/index.html

# Run specific test
pytest tests/unit/clients/test_agent_client.py -v
```

**Result**: ~30 seconds, 124 tests, ~70% coverage

### Run Integration Tests (Slow, Manual Only)

```bash
# 1. Set credentials
export SHEET_ENV_BEARER_TOKEN="your-token"
export TEST_TASK_ID="Test_0001"  # optional

# 2. Run smoke tests
pytest tests/integration -v -s -m integration

# 3. Run specific smoke test
pytest tests/integration/test_smoke.py::test_smoke_session_lifecycle -v -s
```

**Result**: ~5 minutes, 3 tests, verifies real Modal APIs work

**Note**: Integration tests are NOT run in CI (slow, need credentials, cost money)

## What's Tested

### Unit Tests (124 tests) ✅

**Coverage**: All client methods, workflows, error handling

- Session lifecycle (create, poll, wait, delete)
- Code execution (success, errors, timeouts, retries)
- Checkpoint operations (get, restore)
- Task fetching (get_task_definition, file URLs)
- Verification (with bytes, with file)
- Full workflows (from_task, setup, teardown)
- Error handling (network, timeout, execution errors)
- Configuration (env vars, validation)

### Integration Tests (3 tests) ✅

**Coverage**: Real API validation only (logic tested in unit tests)

- **test_smoke_session_lifecycle**: Create, verify, delete real session
- **test_smoke_code_execution**: Execute code, get checkpoint
- **test_smoke_task_workflow**: Fetch task, create env, setup

**Philosophy**: Unit tests cover logic, integration tests just verify reality matches mocks

## CI/CD

### What Runs Automatically

✅ **On every PR**: Unit tests only (fast, no credentials needed)
✅ **Coverage tracking**: Uploaded to Codecov
✅ **Multiple Python versions**: 3.9, 3.10, 3.11

### What Runs Manually

❌ **Integration tests**: Run manually before releases
❌ **Performance tests**: Not implemented (add if needed)

## Test Configuration

### pyproject.toml

```toml
[tool.pytest.ini_options]
markers = [
    "integration: tests that hit real services",
    "smoke: quick smoke tests",
]
addopts = [
    "-m", "not integration",  # Skip integration by default
    "--cov=sheet_env_sdk",
    "--cov-report=term-missing",
]
```

### Running Options

```bash
# Default: unit tests only
pytest

# Include integration tests
pytest -m ""

# Only integration tests
pytest -m integration

# Only smoke tests
pytest -m smoke

# Verbose with output
pytest -v -s

# Stop on first failure
pytest -x

# Run in parallel (if installed pytest-xdist)
pytest -n auto
```

## Coverage Goals

**Current**: ~70% (124 unit tests)
**Target**: 70%+ (good enough for internal SDK)

**Coverage by module**:
- `clients/`: ~80% (excellent)
- `v0/`: ~70% (good)
- `config.py`: ~75% (good)
- `models.py`: ~65% (acceptable)

**Not covered** (by design):
- Exception `__repr__` methods
- Type checking blocks (`if TYPE_CHECKING:`)
- Unreachable code paths

## When to Run Tests

### Before Committing
```bash
pytest tests/unit -v  # Fast, always run
```

### Before Creating PR
```bash
pytest tests/unit --cov=sheet_env_sdk  # Check coverage
```

### Before Release
```bash
# 1. Run unit tests
pytest tests/unit -v

# 2. Run integration tests
export SHEET_ENV_BEARER_TOKEN="..."
pytest tests/integration -v -s -m integration

# 3. Verify coverage
pytest tests/unit --cov=sheet_env_sdk --cov-report=html
```

## Troubleshooting

### Integration Tests Fail

**Problem**: `Integration tests require SHEET_ENV_BEARER_TOKEN`
**Solution**: Set the environment variable
```bash
export SHEET_ENV_BEARER_TOKEN="your-token"
```

**Problem**: Test times out
**Solution**: Increase timeout or check Modal services
```bash
pytest tests/integration -v --timeout=300  # 5 min timeout
```

**Problem**: Session not cleaned up
**Solution**: Tests have `finally` blocks, but verify manually:
```bash
# Check for leftover sessions with "test-integration-" prefix
```

### Unit Tests Fail

**Problem**: `ModuleNotFoundError: No module named 'sheet_env_sdk'`
**Solution**: Install in editable mode
```bash
cd rl_env/envs/sheet_env
pip install -e ".[dev]"
```

**Problem**: Tests pass locally but fail in CI
**Solution**: Check Python version, dependencies
```bash
python --version  # Should be 3.9+
pip list | grep pytest
```

## Adding New Tests

### Adding Unit Test

```python
# tests/unit/clients/test_my_feature.py
import pytest
import respx
from httpx import Response

@pytest.mark.asyncio
@respx.mock
async def test_my_feature():
    """Test description."""
    # Mock HTTP response
    respx.get("https://test.com/api").mock(
        return_value=Response(200, json={"status": "ok"})
    )

    # Test code
    result = await client.my_method()
    assert result["status"] == "ok"
```

### Adding Integration Test

```python
# tests/integration/test_my_feature.py
import pytest

@pytest.mark.integration
@pytest.mark.timeout(120)
async def test_my_feature(spreadsheet_env):
    """Test description."""
    await spreadsheet_env.setup()
    # Test code
    # Cleanup happens automatically via fixture
```

## Best Practices

✅ **Do**:
- Run unit tests before committing
- Use descriptive test names
- Test both success and error paths
- Use fixtures for common setup
- Clean up resources in integration tests

❌ **Don't**:
- Commit integration tests without cleanup
- Hard-code credentials in tests
- Write integration tests for logic (use unit tests)
- Run integration tests in CI (too slow)
- Skip writing tests for new features

## Questions?

- **How do I see coverage?** `pytest tests/unit --cov=sheet_env_sdk --cov-report=html`
- **Why skip integration tests in CI?** Slow, need credentials, cost money
- **How often to run integration tests?** Before releases or major changes
- **What's a good coverage %?** 70%+ is excellent for an internal SDK
- **Should I add more tests?** Only if finding bugs or adding features

---

**Summary**:
- Unit tests (124) = Fast, always run, cover logic
- Integration tests (3) = Slow, manual, verify APIs
- Coverage ~70% = Good enough
- CI/CD = Automated unit tests only
