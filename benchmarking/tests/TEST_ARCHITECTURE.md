# Test Architecture for Benchmarking System

**Date:** 2025-01-20
**Status:** Approved
**Owner:** Test Automation Engineering

---

## Executive Summary

This document defines the comprehensive test architecture for the Benchmarking System. Current test coverage is estimated at **~10-20%**. This architecture aims to achieve **70%+ coverage** for business-critical paths within 12 weeks.

### Current State vs. Target

| Component | Current Coverage | Target Coverage | Priority |
|-----------|-----------------|-----------------|----------|
| Verifiers | ~10% | 85% | 🔴 Critical |
| API Routes | ~20% | 80% | 🔴 Critical |
| Core Orchestration | ~5% | 70% | 🔴 Critical |
| Browser Automation | ~0% | 60% | 🟡 High |
| Database Layer | ~0% | 75% | 🟡 High |
| Frontend | ~0% | 70% | 🟡 Medium |
| Utilities | ~15% | 80% | 🟢 Low |

---

## Table of Contents

1. [Testing Strategy](#testing-strategy)
2. [Test Pyramid](#test-pyramid)
3. [Directory Structure](#directory-structure)
4. [Unit Testing](#unit-testing)
5. [Integration Testing](#integration-testing)
6. [End-to-End Testing](#end-to-end-testing)
7. [Test Infrastructure](#test-infrastructure)
8. [CI/CD Integration](#cicd-integration)
9. [Implementation Roadmap](#implementation-roadmap)

---

## Testing Strategy

### Guiding Principles

1. **Fast Feedback** - Unit tests run in <5 seconds, integration in <30 seconds
2. **Reliability First** - Tests must be deterministic and reproducible
3. **Isolation** - Tests don't depend on external services (use mocks/stubs)
4. **Production Parity** - Integration tests mirror production behavior
5. **Maintainability** - Clear test structure, good naming, minimal duplication

### Testing Goals

- **Prevent Regressions** - Catch breaking changes before production
- **Enable Refactoring** - Safely improve code with confidence
- **Document Behavior** - Tests serve as living documentation
- **Improve Quality** - Reduce production incidents by 50%
- **Speed Development** - Faster iteration with automated validation

---

## Test Pyramid

```
                    ┌─────────────────┐
                    │   E2E Tests     │  ~5% of tests
                    │   (10-20 tests) │  Full workflows
                    └─────────────────┘
                           ▲
                    ┌─────────────────┐
                    │ Integration     │  ~25% of tests
                    │ Tests           │  Component interactions
                    │ (100-150 tests) │
                    └─────────────────┘
                           ▲
                    ┌─────────────────┐
                    │  Unit Tests     │  ~70% of tests
                    │  (400-500 tests)│  Individual functions
                    └─────────────────┘
```

### Distribution by Component

| Component | Unit | Integration | E2E | Total |
|-----------|------|-------------|-----|-------|
| Verification | 150 | 35 | 5 | 190 |
| API Routes | 80 | 40 | 3 | 123 |
| Core Orchestration | 100 | 30 | 5 | 135 |
| Browser Automation | 40 | 20 | 3 | 63 |
| Database | 50 | 15 | 2 | 67 |
| Frontend | 120 | 20 | 2 | 142 |
| **Total** | **540** | **160** | **20** | **720** |

---

## Directory Structure

```
benchmarking/tests/
├── README.md                    # This file
├── conftest.py                  # Shared pytest configuration
├── pytest.ini                   # Pytest settings
│
├── unit/                        # Unit tests (70% of tests)
│   ├── conftest.py
│   ├── verifiers/
│   │   ├── test_accuracy_verifier.py
│   │   ├── test_spreadsheetbench_verifier.py
│   │   ├── test_root_cause_verifier.py
│   │   ├── test_placement_verifier.py
│   │   ├── test_overwriting_verifier.py
│   │   ├── test_hardcodes_verifier.py
│   │   └── test_fallback_verifier.py
│   ├── verifier_utils/
│   │   ├── test_compare_cell_utils.py
│   │   ├── test_compare_formula_equivalence.py
│   │   ├── test_excel_address_utils.py
│   │   └── test_workbook_proxy.py
│   ├── routes/
│   │   ├── test_benchmark_routes.py
│   │   ├── test_learning_routes.py
│   │   ├── test_test_handler_routes.py
│   │   └── test_visualization_routes.py
│   ├── service/
│   │   ├── test_database_service.py
│   │   ├── test_main_orchestration.py
│   │   └── test_utils.py
│   └── runners/
│       ├── test_playwright_runner.py
│       └── test_browser_utils.py
│
├── integration/                 # Integration tests (25% of tests)
│   ├── conftest.py
│   ├── verification/
│   │   ├── test_verification_pipeline.py
│   │   └── test_verifier_integration.py
│   ├── api/
│   │   ├── test_api_integration.py
│   │   └── test_auth_integration.py
│   ├── database/
│   │   ├── test_database_integration.py
│   │   └── test_transaction_handling.py
│   └── modal/
│       ├── test_modal_functions.py
│       └── test_queue_management.py
│
├── e2e/                         # End-to-end tests (5% of tests)
│   ├── conftest.py
│   ├── test_full_benchmark_workflow.py
│   ├── test_shortcut_execution.py
│   ├── test_longcut_execution.py
│   └── test_concurrent_benchmarks.py
│
├── contract/                    # Contract tests
│   ├── test_api_contracts.py
│   ├── test_database_schema.py
│   └── test_pydantic_models.py
│
├── performance/                 # Performance tests
│   ├── test_load.py
│   ├── test_queue_stress.py
│   └── test_verification_performance.py
│
├── fixtures/                    # Test fixtures and factories
│   ├── __init__.py
│   ├── workbook_fixtures.py
│   ├── modal_fixtures.py
│   ├── database_fixtures.py
│   ├── api_fixtures.py
│   └── excel_fixtures.py
│
├── data/                        # Test data
│   ├── excel_files/
│   │   ├── blank.xlsx
│   │   ├── simple_data.xlsx
│   │   ├── with_formulas.xlsx
│   │   └── complex_spreadsheet.xlsx
│   ├── json/
│   │   ├── test_definitions.json
│   │   └── expected_results.json
│   └── scripts/
│       ├── generate_test_data.py
│       └── upload_to_gcs.py
│
└── utils/                       # Test utilities
    ├── __init__.py
    ├── assertions.py
    ├── api_client.py
    ├── mock_helpers.py
    └── wait_helpers.py
```

---

## Unit Testing

### 1. Verification System Tests

**Priority:** 🔴 Critical
**Location:** `tests/unit/verifiers/`

#### Example: Accuracy Verifier Test

```python
# tests/unit/verifiers/test_accuracy_verifier.py
import pytest
from programmatic_verification.verifier_definitions.verifier_accuracy import verify_accuracy
from tests.fixtures.workbook_fixtures import create_mock_workbook

class TestAccuracyVerifier:
    """Test suite for accuracy verification strategy."""

    def test_perfect_match_returns_10(self):
        """When agent output matches golden exactly, score should be 10.0."""
        # Arrange
        input_wb = create_mock_workbook({"Sheet1": {"A1": 100}})
        golden_wb = create_mock_workbook({"Sheet1": {"A1": 200}})
        agent_wb = create_mock_workbook({"Sheet1": {"A1": 200}})

        # Act
        score, reason = verify_accuracy(input_wb, golden_wb, agent_wb, "")

        # Assert
        assert score == 10.0
        assert "perfect" in reason.lower() or "match" in reason.lower()

    def test_partial_match_returns_proportional_score(self):
        """Score should be proportional to percentage of matching cells."""
        # Arrange
        input_wb = create_mock_workbook({"Sheet1": {}})
        golden_wb = create_mock_workbook({
            "Sheet1": {"A1": 100, "A2": 200, "A3": 300}
        })
        agent_wb = create_mock_workbook({
            "Sheet1": {"A1": 100, "A2": 201, "A3": 300}
        })

        # Act
        score, reason = verify_accuracy(input_wb, golden_wb, agent_wb, "")

        # Assert
        assert 6.0 <= score <= 7.0  # 2/3 cells match
        assert "mismatch" in reason.lower()

    @pytest.mark.parametrize("golden_value,agent_value,expected_min_score", [
        (100, 100, 10.0),
        (100, 101, 0.0),
        ("text", "text", 10.0),
        ("text", "Text", 0.0),
    ])
    def test_various_cell_types(self, golden_value, agent_value, expected_min_score):
        """Test different cell types (numbers, strings, etc.)."""
        input_wb = create_mock_workbook({"Sheet1": {}})
        golden_wb = create_mock_workbook({"Sheet1": {"A1": golden_value}})
        agent_wb = create_mock_workbook({"Sheet1": {"A1": agent_value}})

        score, _ = verify_accuracy(input_wb, golden_wb, agent_wb, "")

        assert score >= expected_min_score
```

#### Coverage Goals for Verifiers

- `test_accuracy_verifier.py` - 20 tests
- `test_spreadsheetbench_verifier.py` - 15 tests
- `test_root_cause_verifier.py` - 12 tests
- `test_placement_verifier.py` - 10 tests
- `test_overwriting_verifier.py` - 10 tests
- `test_hardcodes_verifier.py` - 10 tests
- `test_fallback_verifier.py` - 8 tests

### 2. API Route Tests

**Priority:** 🔴 Critical
**Location:** `tests/unit/routes/`

```python
# tests/unit/routes/test_benchmark_routes.py
import pytest
from fastapi.testclient import TestClient
from unittest.mock import Mock, patch
from service.routes.benchmark_routes import router

@pytest.fixture
def test_client():
    from fastapi import FastAPI
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)

class TestStartBenchmark:
    """Test benchmark start endpoint."""

    @patch('service.routes.benchmark_routes.modal.Function')
    def test_start_benchmark_success(self, mock_modal, test_client):
        """Test successful benchmark start."""
        # Arrange
        mock_modal.from_name.return_value.spawn.return_value = None
        payload = {
            "request_id": "test_run_001",
            "test_ids": ["test_001"],
            "num_runs": 1
        }

        # Act
        response = test_client.post("/start-benchmark", json=payload)

        # Assert
        assert response.status_code == 200
        assert response.json()["status"] == "started"
        assert mock_modal.from_name.called

    def test_start_benchmark_invalid_request_id(self, test_client):
        """Test benchmark start with invalid request_id."""
        payload = {
            "request_id": "",  # Invalid
            "test_ids": ["test_001"],
            "num_runs": 1
        }

        response = test_client.post("/start-benchmark", json=payload)

        assert response.status_code == 422  # Validation error
```

### 3. Database Tests

**Priority:** 🟡 High
**Location:** `tests/unit/service/`

```python
# tests/unit/service/test_database_service.py
import pytest
from unittest.mock import Mock, AsyncMock
from service.database_service import DatabaseService

class TestDatabaseService:
    """Test database operations."""

    @pytest.mark.asyncio
    async def test_create_benchmark_run(self):
        """Test creating a new benchmark run."""
        # Arrange
        mock_conn = AsyncMock()
        db = DatabaseService(mock_conn)
        benchmark_data = {
            "benchmark_id": "test_001",
            "total_tasks": 10,
            "status": "running"
        }

        # Act
        await db.create_benchmark_run(benchmark_data)

        # Assert
        mock_conn.execute.assert_called_once()
        call_args = mock_conn.execute.call_args
        assert "INSERT INTO benchmark_runs" in call_args[0][0]

    @pytest.mark.asyncio
    async def test_sql_injection_prevention(self):
        """Test that parameterized queries prevent SQL injection."""
        mock_conn = AsyncMock()
        db = DatabaseService(mock_conn)
        malicious_id = "test'; DROP TABLE benchmark_runs; --"

        await db.get_benchmark_run(malicious_id)

        # Verify parameterized query was used
        call_args = mock_conn.execute.call_args
        assert "$1" in call_args[0][0]  # Has placeholder
        assert malicious_id in call_args[1:]  # ID passed as parameter
```

---

## Integration Testing

### 1. Verification Pipeline Integration

**Priority:** 🔴 Critical
**Location:** `tests/integration/verification/`

```python
# tests/integration/verification/test_verification_pipeline.py
import pytest
from programmatic_verification.verification_core import (
    core_verification,
    VerificationInput
)
from tests.fixtures.excel_fixtures import create_test_workbook

@pytest.mark.integration
class TestVerificationPipeline:
    """Integration tests for end-to-end verification pipeline."""

    def test_full_verification_workflow(self, tmp_path):
        """Test complete verification workflow from files to score."""
        # Arrange - Create test Excel files
        input_file = tmp_path / "input.xlsx"
        golden_file = tmp_path / "golden.xlsx"
        agent_file = tmp_path / "agent.xlsx"

        create_test_workbook(input_file, {"Sheet1": {"A1": 100}})
        create_test_workbook(golden_file, {"Sheet1": {"A1": 200}})
        create_test_workbook(agent_file, {"Sheet1": {"A1": 200}})

        verification_input = VerificationInput(
            input_file=str(input_file),
            golden_file=str(golden_file),
            agent_output_file=str(agent_file),
            tags=["accuracy"],
            golden_diff="Update A1 to 200"
        )

        # Act
        result = core_verification(verification_input)

        # Assert
        assert result.score == 10.0
        assert result.verification_type == "accuracy"
        assert result.reason is not None
        assert result.execution_time_ms > 0

    @pytest.mark.parametrize("verifier_tag,expected_type", [
        (["accuracy"], "accuracy"),
        (["spreadsheet_benchmark"], "spreadsheetbench"),
        (["root_cause"], "root_cause"),
        (["placement"], "placement"),
    ])
    def test_verifier_selection_by_tag(self, tmp_path, verifier_tag, expected_type):
        """Test that correct verifier is selected based on tags."""
        # Setup test files
        input_file, golden_file, agent_file = setup_test_files(tmp_path)

        verification_input = VerificationInput(
            input_file=str(input_file),
            golden_file=str(golden_file),
            agent_output_file=str(agent_file),
            tags=verifier_tag,
            golden_diff=""
        )

        # Act
        result = core_verification(verification_input)

        # Assert
        assert result.verification_type == expected_type
```

### 2. Database Integration Tests

**Priority:** 🟡 High
**Location:** `tests/integration/database/`

```python
# tests/integration/database/test_database_integration.py
import pytest
import asyncpg
from service.database_service import DatabaseService

@pytest.mark.integration
@pytest.mark.database
class TestDatabaseIntegration:
    """Integration tests against real PostgreSQL."""

    @pytest.fixture
    async def test_db(self):
        """Create test database connection."""
        conn = await asyncpg.connect(
            host="localhost",
            port=5432,
            database="benchmarking_test",
            user="test_user",
            password="test_pass"
        )

        # Clean up before test
        await conn.execute("TRUNCATE TABLE benchmark_runs CASCADE")

        yield conn

        # Clean up after test
        await conn.close()

    async def test_concurrent_counter_updates(self, test_db):
        """Test that concurrent counter increments don't lose updates."""
        db = DatabaseService(test_db)

        # Create benchmark
        await db.create_benchmark_run({
            "benchmark_id": "test_concurrent",
            "total_tasks": 100,
            "status": "running"
        })

        # Simulate 10 concurrent updates
        import asyncio
        tasks = [
            db.increment_stage1_complete("test_concurrent")
            for _ in range(10)
        ]
        await asyncio.gather(*tasks)

        # Verify all increments were applied
        result = await db.get_benchmark_run("test_concurrent")
        assert result["stage1_complete"] == 10  # All 10 increments preserved
```

---

## End-to-End Testing

### Full Workflow Tests

**Priority:** 🔴 Critical
**Location:** `tests/e2e/`

```python
# tests/e2e/test_full_benchmark_workflow.py
import pytest
import time
from tests.utils.api_client import BenchmarkAPIClient

@pytest.mark.e2e
@pytest.mark.slow
class TestFullBenchmarkWorkflow:
    """E2E tests for complete benchmark workflows."""

    @pytest.fixture
    def api_client(self):
        """Create API client for staging environment."""
        return BenchmarkAPIClient(
            base_url="https://staging-benchmark-api.modal.run",
            token=os.getenv("STAGING_API_TOKEN")
        )

    def test_shortcut_benchmark_execution(self, api_client):
        """Test full Shortcut execution workflow."""
        # Step 1: Create test case
        test_id = f"e2e_test_{int(time.time())}"
        api_client.create_test({
            "test_id": test_id,
            "task_description": "Create simple spreadsheet",
            "spreadsheet_template_file": "gs://benchmark-test-data/blank.xlsx",
            "golden_file": "gs://benchmark-test-data/simple_golden.xlsx",
            "tags": ["accuracy"]
        })

        # Step 2: Start benchmark
        request_id = f"e2e_run_{int(time.time())}"
        api_client.start_benchmark({
            "request_id": request_id,
            "test_ids": [test_id],
            "num_runs": 1
        })

        # Step 3: Wait for completion (with timeout)
        wait_for_completion(api_client, request_id, timeout=300)

        # Step 4: Verify results
        status = api_client.get_benchmark_status(request_id)
        assert status["stage1_complete"] == 1
        assert status["stage1_failed"] == 0

        # Step 5: Check verification score
        scores = api_client.get_scores(request_id)
        assert len(scores) == 1
        assert 0.0 <= scores[0]["score"] <= 10.0
```

---

## Test Infrastructure

### Fixtures

**Location:** `tests/fixtures/`

```python
# tests/fixtures/workbook_fixtures.py
import pytest
from openpyxl import Workbook

@pytest.fixture
def blank_workbook():
    """Create a blank Excel workbook."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    return wb

def create_mock_workbook(data: dict):
    """
    Create a mock workbook with specified data.

    Args:
        data: {"Sheet1": {"A1": 100, "A2": "text"}}

    Returns:
        Mock WorkbookProxy object
    """
    class MockWorkbook:
        def __init__(self, data):
            self.data = data

        def get_cell(self, sheet, address):
            return self.data.get(sheet, {}).get(address)

        def get_formula(self, sheet, address):
            value = self.data.get(sheet, {}).get(address)
            if isinstance(value, str) and value.startswith("="):
                return value
            return None

        def get_all_cells(self, sheet):
            cells = []
            for address, value in self.data.get(sheet, {}).items():
                row, col = parse_excel_address(address)
                cells.append((row, col, value))
            return cells

        def close(self):
            pass

    return MockWorkbook(data)
```

### Test Utilities

**Location:** `tests/utils/`

```python
# tests/utils/assertions.py
def assert_score_in_range(score, min_score, max_score):
    """Assert score is within expected range."""
    assert min_score <= score <= max_score, (
        f"Score {score} outside range [{min_score}, {max_score}]"
    )

def assert_api_response_valid(response, expected_status=200):
    """Assert API response is valid."""
    assert response.status_code == expected_status, (
        f"Expected status {expected_status}, got {response.status_code}\n"
        f"Response: {response.json()}"
    )
```

---

## CI/CD Integration

### GitHub Actions Workflow

**Location:** `.github/workflows/test.yml`

```yaml
name: Test Suite

on:
  push:
    branches: [main, develop]
  pull_request:
    branches: [main, develop]

jobs:
  unit-tests:
    name: Unit Tests
    runs-on: ubuntu-latest
    timeout-minutes: 10

    steps:
      - uses: actions/checkout@v3

      - name: Set up Python
        uses: actions/setup-python@v4
        with:
          python-version: '3.11'

      - name: Install dependencies
        run: |
          pip install -r benchmarking/requirements.txt
          pip install pytest pytest-cov pytest-asyncio

      - name: Run unit tests
        run: |
          cd benchmarking
          pytest tests/unit/ -v --cov=. --cov-report=xml

      - name: Upload coverage
        uses: codecov/codecov-action@v3
        with:
          files: ./coverage.xml

  integration-tests:
    name: Integration Tests
    runs-on: ubuntu-latest
    timeout-minutes: 30

    services:
      postgres:
        image: postgres:15
        env:
          POSTGRES_DB: benchmarking_test
          POSTGRES_USER: test_user
          POSTGRES_PASSWORD: test_pass

    steps:
      - uses: actions/checkout@v3

      - name: Run integration tests
        run: |
          cd benchmarking
          pytest tests/integration/ -v
```

### Test Execution

```bash
# Run all tests
pytest

# Run only unit tests (fast)
pytest tests/unit/

# Run with coverage
pytest --cov=. --cov-report=html

# Run specific test file
pytest tests/unit/verifiers/test_accuracy_verifier.py -v

# Run only failed tests from last run
pytest --lf
```

---

## Implementation Roadmap

### Phase 1: Critical Foundation (Weeks 1-4)

**Goal:** Establish core testing infrastructure and cover critical paths

1. **Week 1: Setup Infrastructure**
   - Create test directory structure
   - Set up pytest configuration
   - Create fixture library
   - Configure CI/CD pipeline

2. **Week 2: Verification Tests**
   - Unit tests for all 7 verifiers (150 tests)
   - Unit tests for verifier utilities (80 tests)
   - Unit tests for WorkbookProxy (30 tests)

3. **Week 3: API Tests**
   - Unit tests for all API routes (80 tests)
   - Integration tests for API (40 tests)

4. **Week 4: Core Orchestration**
   - Unit tests for orchestration logic (80 tests)
   - Unit tests for database service (50 tests)

**Deliverables:**
- 540 unit tests
- 120 integration tests
- ~60% code coverage
- CI/CD running tests

### Phase 2: Integration & E2E (Weeks 5-8)

**Goal:** Add integration and E2E tests, achieve 70% coverage

1. **Week 5: Browser Automation**
   - Unit tests for Playwright runner
   - Integration tests for browser automation

2. **Week 6: E2E Tests**
   - Full workflow tests
   - Concurrent execution tests

3. **Week 7: Frontend Tests**
   - Component tests
   - Integration tests for API calls

4. **Week 8: Performance Tests**
   - Load tests
   - Stress tests

**Deliverables:**
- 160 integration tests
- 20 E2E tests
- ~70% code coverage

### Phase 3: Stabilization (Weeks 9-12)

**Goal:** Improve test stability and documentation

1. **Week 9: Contract Tests**
2. **Week 10: Test Stability**
3. **Week 11: Documentation**
4. **Week 12: Monitoring**

**Deliverables:**
- Stable test suite (< 1% flaky tests)
- Comprehensive documentation
- 75%+ code coverage

---

## Success Metrics

### Coverage Targets

| Metric | Current | Q1 Target | Q2 Target |
|--------|---------|-----------|-----------|
| Overall Coverage | ~15% | 60% | 70% |
| Verifier Coverage | ~10% | 85% | 90% |
| API Coverage | ~20% | 80% | 85% |

### Quality Metrics

| Metric | Target |
|--------|--------|
| Test Execution Time | < 5 min (unit) |
| Test Flakiness | < 1% |
| Production Incidents | < 2/month |
| Bug Escape Rate | < 5% |

---

## Next Steps

1. **Review & Approval** - Team review of architecture
2. **Resource Allocation** - Assign 1-2 engineers
3. **Kickoff Phase 1** - Begin implementation
4. **Weekly Reviews** - Track progress
5. **Iterate & Improve** - Adjust based on learnings

---

**Questions?** Contact the test automation engineering team.
