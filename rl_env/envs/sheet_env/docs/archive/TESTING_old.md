# Testing Strategy

**Quick Links:** [Design](./DESIGN.md) | [Implementation Plan](./PLAN.md) | [Directory Structure](./STRUCTURE.md)

---

## Two Types of Tests

### 1. Unit Tests (Mock HTTP) - Run Always
**Purpose:** Fast feedback, no dependencies
**Tool:** `respx` to mock httpx calls
**Run:** On every commit, in CI

### 2. Integration Tests (Real Services) - Run Manually
**Purpose:** Verify SDK works with actual APIs
**Tool:** Real HTTP calls to your services
**Run:** Manually before releases, not in CI

---

## Unit Tests (Mocked)

### What to Mock
- All HTTP requests
- No real sessions created
- No real VMs spun up

### Example
```python
# tests/test_clients.py
import pytest
import respx
from httpx import Response
from sheet_env_sdk import BenchmarkClient

@respx.mock
async def test_get_task():
    """Test BenchmarkClient with mocked HTTP"""
    respx.get("https://benchmark-api/tasks/task-123").mock(
        return_value=Response(200, json={
            "user_query": "Test task",
            "initial_file": "test.xlsx",
            "file_uploads": []
        })
    )

    client = BenchmarkClient(base_url="https://benchmark-api", token="test")
    task = await client.get_task("task-123")

    assert task.user_query == "Test task"
    # ✅ Fast (milliseconds)
    # ✅ No real API call
    # ✅ No auth needed
```

### Run Unit Tests
```bash
pytest tests/unit -v

# Fast, should complete in < 5 seconds
```

---

## Integration Tests (Real Services)

### What NOT to Mock
- HTTP calls - use real endpoints
- Sessions - create real sessions (and clean up!)
- Authentication - use real tokens

### Example
```python
# tests/integration/test_clients_integration.py
import pytest
import os

@pytest.mark.integration  # Mark as integration test
async def test_benchmark_client_real():
    """Test BenchmarkClient against real API"""
    # Load real config from env
    benchmark_url = os.getenv("SHEET_ENV_BENCHMARK_URL")
    token = os.getenv("SHEET_ENV_BEARER_TOKEN")

    if not benchmark_url or not token:
        pytest.skip("Integration test requires real credentials")

    client = BenchmarkClient(base_url=benchmark_url, token=token)

    # Use a known test task ID
    task = await client.get_task("test-task-001")

    assert task.user_query
    assert task.initial_file
    # ✅ Tests real API
    # ✅ Catches API changes
    # ✅ Validates auth works

@pytest.mark.integration
async def test_session_lifecycle_real():
    """Test creating and deleting real session"""
    session_url = os.getenv("SHEET_ENV_SESSION_URL")
    token = os.getenv("SHEET_ENV_BEARER_TOKEN")

    if not session_url or not token:
        pytest.skip("Integration test requires real credentials")

    client = SheetSessionClient(base_url=session_url, token=token)

    session_id = f"test-integration-{uuid.uuid4().hex[:8]}"

    try:
        # Create real session
        response = await client.create_session(
            session_id=session_id,
            spreadsheet_type="spreadjs",
        )
        assert response["session_id"] == session_id

        # Get session
        session = await client.get_session(session_id)
        assert session is not None

    finally:
        # ALWAYS clean up
        await client.delete_session(session_id)
        await client.close()

    # ✅ Tests real session creation
    # ✅ Verifies VM allocation works
    # ✅ Cleans up resources
```

### Run Integration Tests
```bash
# Set credentials first
export SHEET_ENV_SESSION_URL="https://..."
export SHEET_ENV_BEARER_TOKEN="..."

# Run only integration tests
pytest tests/integration -v -m integration

# Slower, might take 30-60 seconds
```

---

## Test Directory Structure

```
tests/
├── unit/                           # Fast, mocked tests
│   ├── test_config.py              # Config validation
│   ├── test_exceptions.py          # Exception hierarchy
│   ├── test_clients.py             # Mocked HTTP calls
│   └── test_env.py                 # Environment lifecycle
│
└── integration/                    # Slow, real API tests
    ├── conftest.py                 # Shared fixtures for integration
    ├── test_clients_integration.py # Real HTTP calls
    ├── test_env_integration.py     # Full workflow with real services
    └── README.md                   # How to run integration tests
```

---

## Configuration for pytest

### pyproject.toml
```toml
[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]
markers = [
    "integration: tests that hit real services (run manually)",
]

# By default, skip integration tests
addopts = "-v -m 'not integration'"
```

### Why This Works
```bash
# Default: runs only unit tests (fast)
pytest

# Explicit: run integration tests
pytest -m integration

# Run everything
pytest -m ""
```

---

## CI/CD Strategy

### GitHub Actions (Basic)
```yaml
# .github/workflows/test.yml
name: Tests

on: [push, pull_request]

jobs:
  unit-tests:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - uses: actions/setup-python@v4
        with:
          python-version: "3.11"

      - name: Install dependencies
        run: |
          pip install -e ".[dev]"

      - name: Run unit tests
        run: |
          pytest tests/unit -v
          # Fast, no secrets needed
```

### Integration Tests - Manual Only
**Don't run in CI because:**
- ❌ Slow (30-60 seconds)
- ❌ Requires real credentials (security risk)
- ❌ Creates real resources (costs money)
- ❌ Can be flaky (network issues, service availability)

**When to run:**
- ✅ Before releases
- ✅ After major changes to client code
- ✅ When API contracts change
- ✅ Manually on your machine

---

## Best Practices

### 1. Always Clean Up in Integration Tests
```python
@pytest.mark.integration
async def test_session():
    session_id = f"test-{uuid.uuid4().hex[:8]}"
    client = SheetSessionClient(...)

    try:
        # Test code here
        await client.create_session(session_id, ...)

    finally:
        # ALWAYS clean up, even if test fails
        await client.delete_session(session_id)
        await client.close()
```

### 2. Use Test-Specific Resource Names
```python
# Good: clearly a test resource
session_id = f"test-integration-{uuid.uuid4().hex[:8]}"

# Bad: might be confused with real resource
session_id = f"session-{uuid.uuid4().hex[:8]}"
```

### 3. Skip If Credentials Missing
```python
@pytest.mark.integration
async def test_real_api():
    if not os.getenv("SHEET_ENV_BEARER_TOKEN"):
        pytest.skip("Integration test requires credentials")

    # Test code
```

### 4. Use Timeouts
```python
@pytest.mark.integration
@pytest.mark.timeout(120)  # 2 minute timeout
async def test_long_operation():
    # Test code
```

### 5. Don't Commit Credentials
```bash
# tests/integration/.env.example
SHEET_ENV_SESSION_URL=https://...
SHEET_ENV_BEARER_TOKEN=your-token-here

# tests/integration/.env (gitignored)
SHEET_ENV_SESSION_URL=https://actual-url
SHEET_ENV_BEARER_TOKEN=actual-token
```

---

## Shared Fixtures for Integration Tests

### tests/integration/conftest.py
```python
import pytest
import os
from sheet_env_sdk import Config, SheetSessionClient, BenchmarkClient

@pytest.fixture(scope="session")
def integration_config():
    """Load config from env vars for integration tests"""
    return Config(
        session_url=os.getenv("SHEET_ENV_SESSION_URL", ""),
        agent_url=os.getenv("SHEET_ENV_AGENT_URL", ""),
        benchmark_url=os.getenv("SHEET_ENV_BENCHMARK_URL", ""),
        verification_url=os.getenv("SHEET_ENV_VERIFICATION_URL", ""),
        bearer_token=os.getenv("SHEET_ENV_BEARER_TOKEN", ""),
    )

@pytest.fixture
async def benchmark_client(integration_config):
    """Real BenchmarkClient for integration tests"""
    if not integration_config.bearer_token:
        pytest.skip("Integration test requires credentials")

    client = BenchmarkClient(
        base_url=integration_config.benchmark_url,
        token=integration_config.bearer_token,
    )
    yield client
    await client.close()

@pytest.fixture
async def session_client(integration_config):
    """Real SheetSessionClient for integration tests"""
    if not integration_config.bearer_token:
        pytest.skip("Integration test requires credentials")

    client = SheetSessionClient(
        base_url=integration_config.session_url,
        token=integration_config.bearer_token,
    )
    yield client
    await client.close()
```

---

## Test Coverage Goals

### Unit Tests
- **Target:** 60-70% code coverage
- **Focus:** Critical paths, error handling, edge cases
- **Don't need:** 100% coverage, every branch

### Integration Tests
- **Target:** 5-10 key workflows
- **Focus:** Happy path with real services
- **Don't need:** Every edge case (unit tests cover that)

### Key Workflows to Integration Test
1. ✅ Fetch task from benchmark
2. ✅ Create and delete session
3. ✅ Execute code in session
4. ✅ Verify output file
5. ✅ Full workflow: task → session → execute → verify

---

## Running Tests - Quick Reference

```bash
# Unit tests (fast, always run these)
pytest tests/unit -v

# Integration tests (slow, run before release)
export SHEET_ENV_BEARER_TOKEN=...
pytest tests/integration -v -m integration

# All tests
pytest -m ""

# With coverage
pytest tests/unit --cov=sheet_env_sdk --cov-report=html

# Single test file
pytest tests/unit/test_clients.py -v

# Single test function
pytest tests/unit/test_clients.py::test_benchmark_client -v
```

---

## Integration Test README

### tests/integration/README.md
```markdown
# Integration Tests

These tests hit real services and require credentials.

## Setup

1. Copy `.env.example` to `.env`
2. Fill in real credentials
3. Load env vars: `source .env` or use direnv

## Run

```bash
pytest tests/integration -v -m integration
```

## Important

- These tests create real resources
- Always clean up (use try/finally)
- Don't run in CI
- Run manually before releases
```

---

## Summary

| Aspect | Unit Tests | Integration Tests |
|--------|-----------|-------------------|
| **HTTP** | Mocked with respx | Real calls |
| **Speed** | Fast (< 5s) | Slow (30-60s) |
| **Run When** | Every commit, CI | Manually, before release |
| **Credentials** | Not needed | Required |
| **Resources** | None created | Real sessions/VMs |
| **Coverage** | 60-70% | Key workflows |
| **Flakiness** | Very stable | Can be flaky |
| **Purpose** | Fast feedback | Verify real APIs |

---

## Bottom Line

**Unit tests** = Your safety net for daily development (mocked, fast)
**Integration tests** = Your confidence check before release (real, slow)

**Ratio:** 80% unit tests, 20% integration tests

**Philosophy:** Test logic with mocks, test integration manually.
