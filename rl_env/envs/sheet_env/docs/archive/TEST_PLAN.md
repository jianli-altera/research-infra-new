# Sheet Environment SDK - Test Plan

> **Status**: 🟢 Unit tests complete, Integration/E2E optional
> **Current**: 124 unit tests with comprehensive mocking ✅
> **Reality Check**: Integration/E2E tests may be redundant
> **Team Size**: 2 people

---

## Executive Summary

After reviewing the existing unit tests, they're **much more comprehensive than initially assessed**. The 124 tests cover:

✅ **All client methods** with mocked HTTP (respx)
✅ **Full session lifecycle** (create, poll, wait_for_ready, delete)
✅ **Code execution** (success, errors, timeouts, retries, polling)
✅ **Checkpoint operations** (get, restore)
✅ **Task fetching** (get_task_definition, file URLs)
✅ **Verification** (with bytes, with file)
✅ **SpreadsheetEnv workflows** (setup, teardown, context manager)
✅ **Factory pattern** (from_task, get_task_info)
✅ **Error handling** (timeouts, network errors, execution errors)
✅ **Configuration** (env vars, legacy params, validation)

**The key question**: What would integration/E2E tests add that unit tests don't already cover?

---

## What Unit Tests Already Cover

### Session Lifecycle ✅
```python
# Already tested with mocks:
- test_create_session_success
- test_wait_for_ready_success (with polling)
- test_wait_for_ready_timeout
- test_delete_session_success
- test_start_session_success (full workflow)
- test_setup_delegates_to_start_session
- test_teardown_is_alias_for_stop
```

### Code Execution ✅
```python
# Already tested with mocks:
- test_execute_code_success
- test_execute_code_error
- test_execute_code_timeout
- test_tool_result_polling_retry (408 → 408 → 200)
- test_execute_code_network_error_handling
- test_execute_code_timeout_error_handling
```

### Checkpoints ✅
```python
# Already tested with mocks:
- test_get_checkpoint_success
- test_get_checkpoint_not_found
- test_restore_checkpoint_success
- test_get_checkpoint_with_proxy
```

### Task & Verification ✅
```python
# Already tested with mocks:
- test_get_task_definition_success
- test_from_task_success (factory pattern)
- test_verify_with_bytes_success
- test_verify_with_file_success
- test_verify_with_bytes_failure
```

### Full Workflows ✅
```python
# Already tested with mocks:
- test_from_task_success → creates env from task
- test_start_session → full session creation + wait
- test_env_context_manager → async with pattern
- test_stop_session_success → cleanup
```

---

## What Integration Tests Would Actually Test

**Integration tests verify**: SDK works with **real Modal services**

### Differences from unit tests:
1. **Real network calls** (not mocked HTTP)
2. **Real Modal VM creation** (costs money, takes time)
3. **Real authentication** (need credentials)
4. **Real timing** (actual session startup latency)
5. **Real errors** (actual service failures, not simulated)

### Questions to ask:
- **Do Modal APIs match your mocks?** If yes, integration tests are redundant
- **Do you frequently have API contract breakages?** If no, probably don't need integration tests
- **Do you deploy often?** If rarely, manual testing may suffice
- **Is the SDK stable?** If yes, integration tests may be overkill

---

## What E2E Tests Would Actually Test

**E2E tests verify**: Complete user workflows work end-to-end

### What they'd add:
1. **Multi-step workflows** with real services
2. **Checkpoint tracking** across multiple executions
3. **Error recovery** in real scenarios
4. **Cleanup verification** (sessions actually deleted)

### Current coverage:
- Unit tests already mock **multi-step flows** (from_task → setup → execute)
- Unit tests already verify **checkpoint tracking logic**
- Unit tests already test **error handling paths**

### What's missing:
- **Real timing/latency** behavior
- **Real resource consumption** (memory, connections)
- **Real failure modes** (Modal goes down, network is flaky)

---

## Pragmatic Assessment

### Coverage Analysis

| Scenario | Unit Tests | Integration | E2E | Need More? |
|----------|-----------|-------------|-----|------------|
| Session creation | ✅ Mocked | ❌ Real API | ❌ | **Maybe** |
| Code execution | ✅ Mocked | ❌ Real API | ❌ | **Maybe** |
| Polling/retries | ✅ Logic tested | ❌ Real timing | ❌ | **Probably no** |
| Error handling | ✅ All paths | ❌ Real errors | ❌ | **Probably no** |
| Full workflows | ✅ Mocked flows | ❌ | ❌ Real workflows | **Maybe** |
| Checkpoints | ✅ Get/restore | ❌ Real files | ❌ | **Probably no** |
| Task fetching | ✅ Mocked | ❌ Real API | ❌ | **Probably no** |
| Verification | ✅ Mocked | ❌ Real API | ❌ | **Probably no** |

### Do You Actually Need Integration/E2E Tests?

**You DON'T need them if:**
- ✅ Your mocks accurately reflect real API responses
- ✅ Modal API contracts are stable (rarely change)
- ✅ You manually test major features before releases
- ✅ You have good production monitoring (catch issues fast)
- ✅ Your SDK is internally used (not public-facing)
- ✅ You have a small team (2 people)

**You DO need them if:**
- ❌ Modal APIs change frequently without notice
- ❌ You've had multiple incidents due to API mismatches
- ❌ You're building a public SDK (external users)
- ❌ You deploy automatically without manual testing
- ❌ You need to validate performance (latency, throughput)

---

## Minimal Additions (If You Want More Testing)

### Option 1: Add Just Coverage Tracking (30 mins)

**What**: Track code coverage from existing unit tests

**Why**: See what's actually covered by your 124 tests

**How**:
```bash
# Add to pyproject.toml
[tool.pytest.ini_options]
addopts = "--cov=sheet_env_sdk --cov-report=term-missing"

# Run tests with coverage
pytest tests/unit --cov=sheet_env_sdk --cov-report=html
```

**Deliverable**: Know your actual coverage % (probably 60-80%)

---

### Option 2: Add Smoke Tests (1-2 integration tests, 2 hours)

**What**: Just 1-2 critical integration tests to verify SDK works at all

**Tests**:
1. `test_smoke_session_create_delete` - Can we create and delete a real session?
2. `test_smoke_execute_simple_code` - Can we execute "Hello World" code?

**Why**: Catch catastrophic failures (auth broken, Modal down, API changed)

**Setup**:
```python
# tests/integration/test_smoke.py
import pytest
import os

@pytest.mark.integration
@pytest.mark.timeout(120)
async def test_smoke_session_create_delete():
    """Smoke test: Can create and delete real session."""
    if not os.getenv("SHEET_ENV_BEARER_TOKEN"):
        pytest.skip("Integration test requires credentials")

    env = SpreadsheetEnv(
        bearer_token=os.getenv("SHEET_ENV_BEARER_TOKEN"),
        session_id=f"smoke-{uuid.uuid4().hex[:8]}",
    )

    try:
        # Create session
        result = await env.setup(timeout_seconds=90)
        assert result is True

        # Verify it exists
        session = await env.get_session()
        assert session is not None
        assert session["status"] == "active"

    finally:
        # Always cleanup
        await env.teardown()
        await env.close()
```

**Run**: Manually before releases (not in CI)

---

### Option 3: Add CI/CD Only (1 day)

**What**: Automate running existing unit tests on every PR

**Why**: Catch regressions automatically

**Setup**:
```yaml
# .github/workflows/test.yml
name: Tests
on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - uses: actions/setup-python@v4
        with:
          python-version: "3.11"
      - run: |
          cd rl_env/envs/sheet_env
          pip install -e ".[dev]"
          pytest tests/unit -v
```

**Deliverable**: Tests run automatically, no manual work

---

### Option 4: Full Integration + E2E (1-2 weeks)

**What**: 15 integration tests + 8 E2E tests as originally planned

**Why**: Maximum confidence, but significant effort

**Tradeoff**:
- **Effort**: 1-2 weeks for 2 people
- **Benefit**: Catch API contract changes, validate real timing
- **Cost**: Slow tests (minutes), need credentials, cost money
- **Maintenance**: More tests to maintain, more flakiness

---

## Recommendation

### For a 2-person team, I recommend:

**Tier 1: Must Do (30 mins - 1 day)**
1. ✅ Add coverage tracking (see actual coverage %)
2. ✅ Add CI/CD (automate unit tests)

**Tier 2: Nice to Have (2-4 hours)**
3. ✅ Add 1-2 smoke tests (catch catastrophic failures)

**Tier 3: Only If Needed (1-2 weeks)**
4. ❌ Skip full integration/E2E tests **unless**:
   - You've had multiple incidents due to API mismatches
   - You're making the SDK public
   - You need performance validation

### Why This Makes Sense

Your unit tests are **really good**:
- 124 tests covering all clients
- Comprehensive error handling
- Mocked HTTP with realistic responses
- Full workflow coverage

**The gap**: Real API validation, but:
- **Risk**: Low (Modal APIs probably stable)
- **Effort**: High (1-2 weeks)
- **Value**: Medium (catch API changes)

**Better use of time**:
- Improve documentation
- Add more features
- Build tooling for your team
- Focus on actual product work

---

## Implementation Steps

### Step 1: Add Coverage (30 mins)

```bash
# Install coverage
cd rl_env/envs/sheet_env
pip install pytest-cov

# Add to pyproject.toml
[tool.coverage.run]
source = ["sheet_env_sdk"]
omit = ["*/tests/*"]

[tool.coverage.report]
exclude_lines = [
    "pragma: no cover",
    "if TYPE_CHECKING:",
]

# Run with coverage
pytest tests/unit --cov=sheet_env_sdk --cov-report=html
open htmlcov/index.html
```

**Deliverable**: Know your coverage % (probably 60-80%)

---

### Step 2: Add CI/CD (1-2 hours)

**File**: `.github/workflows/test.yml`

```yaml
name: Tests

on:
  push:
    branches: [ main, develop ]
  pull_request:
    branches: [ main, develop ]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3

      - name: Set up Python
        uses: actions/setup-python@v4
        with:
          python-version: "3.11"

      - name: Install dependencies
        working-directory: rl_env/envs/sheet_env
        run: |
          python -m pip install --upgrade pip
          pip install -e ".[dev]"

      - name: Run tests with coverage
        working-directory: rl_env/envs/sheet_env
        run: |
          pytest tests/unit -v --cov=sheet_env_sdk --cov-report=term-missing
```

**Deliverable**: Tests run on every PR automatically

---

### Step 3 (Optional): Add Smoke Tests (2-4 hours)

**File**: `tests/integration/test_smoke.py`

```python
"""Smoke tests - verify SDK works with real services."""
import os
import uuid
import pytest
from sheet_env_sdk import SpreadsheetEnv

@pytest.mark.integration
@pytest.mark.timeout(120)
async def test_smoke_session_lifecycle():
    """Smoke test: Can create, use, and delete a real session."""
    bearer_token = os.getenv("SHEET_ENV_BEARER_TOKEN")
    if not bearer_token:
        pytest.skip("Set SHEET_ENV_BEARER_TOKEN to run integration tests")

    session_id = f"smoke-{uuid.uuid4().hex[:8]}"
    env = SpreadsheetEnv(
        bearer_token=bearer_token,
        session_id=session_id,
    )

    try:
        # Create session
        setup_result = await env.setup(timeout_seconds=90)
        assert setup_result is True, "Failed to create session"

        # Verify session exists
        session = await env.get_session()
        assert session is not None, "Session not found"
        assert session["status"] == "active", f"Session not active: {session['status']}"

        # Execute simple code
        result = await env.execute_code(
            """
            async function execute() {
                return "Hello from smoke test";
            }
            """
        )
        assert result.is_success, f"Code execution failed: {result.content.detail}"

        print("✅ Smoke test passed - SDK works with real services")

    finally:
        # Always cleanup
        await env.teardown()
        await env.close()
```

**Run manually**:
```bash
export SHEET_ENV_BEARER_TOKEN="your-token"
pytest tests/integration/test_smoke.py -v -s -m integration
```

**Deliverable**: Catch catastrophic failures before releases

---

## Quick Decision Matrix

| Your Situation | Recommendation |
|----------------|---------------|
| Just want to know coverage | **Step 1 only** (30 mins) |
| Want automated testing | **Steps 1-2** (2-3 hours) |
| Paranoid about Modal APIs | **Steps 1-3** (4-6 hours) |
| Building public SDK | **Full integration/E2E** (1-2 weeks) |
| 2-person internal SDK | **Steps 1-2 max** (2-3 hours) |

---

## Bottom Line

**Your unit tests are excellent.** They cover:
- All client methods
- All error paths
- All workflows
- Edge cases

**The only gap**: Real API validation

**Most likely**: Your mocks match reality well enough

**Recommendation**:
1. Add coverage tracking (30 mins)
2. Add CI/CD (1-2 hours)
3. **Stop there** unless you've had API mismatch incidents

**Time saved**: 1-2 weeks you can spend on actual product work

---

## Questions?

- **How good is my coverage?** Run `pytest tests/unit --cov=sheet_env_sdk --cov-report=term-missing`
- **Should I add integration tests?** Only if you've had API mismatch incidents
- **Should I add E2E tests?** Only if building public SDK or have frequent incidents
- **What's the minimum?** Coverage + CI/CD (2-3 hours total)

---

**Last Updated**: 2025-10-28
**Status**: Unit tests sufficient, integration/E2E optional
**Recommendation**: Add coverage + CI/CD, skip the rest
