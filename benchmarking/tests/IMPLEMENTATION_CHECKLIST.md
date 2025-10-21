# Test Implementation Checklist

**Quick Start Guide for Test Team**

---

## Week 0: Pre-Kickoff Setup

### Infrastructure Setup

```bash
# 1. Create directory structure
cd benchmarking
mkdir -p tests/{unit,integration,e2e,contract,performance,fixtures,data,utils}
mkdir -p tests/unit/{verifiers,verifier_utils,routes,service,runners}
mkdir -p tests/data/{excel_files,json,scripts}

# 2. Create pytest configuration
cat > tests/pytest.ini << 'EOF'
[pytest]
testpaths = tests
python_files = test_*.py
python_classes = Test*
python_functions = test_*
addopts =
    -v
    --strict-markers
    --tb=short
    --cov=.
    --cov-report=term-missing
    --cov-report=html
markers =
    unit: Unit tests
    integration: Integration tests
    e2e: End-to-end tests
    slow: Slow tests (skip in quick runs)
    flaky: Flaky tests (auto-retry)
EOF

# 3. Install test dependencies
pip install pytest pytest-cov pytest-asyncio pytest-mock pytest-timeout

# 4. Create base conftest.py
cat > tests/conftest.py << 'EOF'
import pytest

# Add project root to path
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

@pytest.fixture
def mock_workbook():
    """Basic mock workbook fixture."""
    from tests.fixtures.workbook_fixtures import create_mock_workbook
    return create_mock_workbook
EOF
```

**Checklist:**
- [ ] Directory structure created
- [ ] pytest.ini configured
- [ ] Dependencies installed
- [ ] conftest.py created
- [ ] Can run `pytest tests/` (0 tests collected)

---

### Test Data Generation

```bash
# Create test data generator
cat > tests/data/scripts/generate_test_data.py << 'EOF'
from openpyxl import Workbook
from pathlib import Path

OUTPUT_DIR = Path(__file__).parent.parent / "excel_files"
OUTPUT_DIR.mkdir(exist_ok=True)

def create_blank_workbook():
    """Create blank Excel workbook."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    wb.save(OUTPUT_DIR / "blank.xlsx")
    print("✓ Created blank.xlsx")

def create_simple_data():
    """Create workbook with simple data."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Sheet1"

    # 10x10 grid
    for row in range(1, 11):
        for col in range(1, 11):
            ws.cell(row=row, column=col, value=row * col)

    wb.save(OUTPUT_DIR / "simple_data.xlsx")
    print("✓ Created simple_data.xlsx")

def create_with_formulas():
    """Create workbook with formulas."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Sheet1"

    ws["A1"] = 100
    ws["A2"] = 200
    ws["A3"] = 300
    ws["A4"] = "=SUM(A1:A3)"

    wb.save(OUTPUT_DIR / "with_formulas.xlsx")
    print("✓ Created with_formulas.xlsx")

def generate_all():
    """Generate all test files."""
    print("Generating test data files...")
    create_blank_workbook()
    create_simple_data()
    create_with_formulas()
    print("\n✅ Test data generation complete!")

if __name__ == "__main__":
    generate_all()
EOF

# Run generator
python tests/data/scripts/generate_test_data.py
```

**Checklist:**
- [ ] Generator script created
- [ ] 3+ test files generated
- [ ] Files in `tests/data/excel_files/`
- [ ] Files can be opened in Excel

---

### CI/CD Setup

```yaml
# Create .github/workflows/test.yml
name: Test Suite

on:
  push:
    branches: [main, develop]
  pull_request:
    branches: [main, develop]

jobs:
  test:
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
          cd benchmarking
          pip install -e .
          pip install pytest pytest-cov pytest-asyncio pytest-mock

      - name: Run tests
        run: |
          cd benchmarking
          pytest tests/ -v --cov=. --cov-report=xml

      - name: Upload coverage
        uses: codecov/codecov-action@v3
        with:
          files: ./benchmarking/coverage.xml
```

**Checklist:**
- [ ] CI workflow created
- [ ] GitHub Actions enabled
- [ ] First run passes (0 tests)
- [ ] Codecov configured

---

## Week 1: First Tests

### Day 1: Team Kickoff

**Morning (2 hours):**
- [ ] Review TEST_ARCHITECTURE.md together
- [ ] Review RECOMMENDATIONS.md
- [ ] Discuss test patterns and conventions
- [ ] Assign initial focus areas:
  - Engineer 1: Accuracy verifier tests
  - Engineer 2: Mock fixtures
  - Engineer 3: API route tests

**Afternoon:**
- [ ] Set up local environments
- [ ] Clone repo and run existing tests
- [ ] Review verification system code
- [ ] Familiarize with pytest patterns

---

### Days 2-3: First 10 Tests

**Create fixture library:**

```python
# tests/fixtures/workbook_fixtures.py
import pytest

def create_mock_workbook(data: dict):
    """
    Create mock workbook for testing.

    Args:
        data: {"Sheet1": {"A1": 100, "A2": "=A1*2"}}

    Returns:
        Mock WorkbookProxy
    """
    class MockWorkbookProxy:
        def __init__(self, sheet_data):
            self._data = sheet_data

        def get_cell(self, sheet: str, address: str):
            return self._data.get(sheet, {}).get(address)

        def get_formula(self, sheet: str, address: str):
            value = self._data.get(sheet, {}).get(address)
            if isinstance(value, str) and value.startswith("="):
                return value
            return None

        def get_all_cells(self, sheet: str):
            result = []
            for addr, val in self._data.get(sheet, {}).items():
                # Parse address like "A1" -> (1, 1)
                col = ord(addr[0]) - ord('A') + 1
                row = int(addr[1:])
                result.append((row, col, val))
            return result

        def get_sheet_names(self):
            return list(self._data.keys())

        def close(self):
            pass

    return MockWorkbookProxy(data)

@pytest.fixture
def blank_workbook():
    """Fixture for blank workbook."""
    return create_mock_workbook({"Sheet1": {}})

@pytest.fixture
def simple_workbook():
    """Fixture for workbook with simple data."""
    return create_mock_workbook({
        "Sheet1": {
            "A1": 100,
            "A2": 200,
            "A3": 300
        }
    })
```

**Create first test file:**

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
        assert score == 10.0, f"Expected perfect score, got {score}"
        assert reason is not None and len(reason) > 0

    def test_no_match_returns_0(self):
        """When agent output doesn't match golden, score should be 0."""
        input_wb = create_mock_workbook({"Sheet1": {}})
        golden_wb = create_mock_workbook({"Sheet1": {"A1": 200}})
        agent_wb = create_mock_workbook({"Sheet1": {"A1": 100}})

        score, reason = verify_accuracy(input_wb, golden_wb, agent_wb, "")

        assert score == 0.0
        assert "mismatch" in reason.lower() or "incorrect" in reason.lower()

    def test_partial_match_proportional_score(self):
        """Score should be proportional to percentage of matching cells."""
        input_wb = create_mock_workbook({"Sheet1": {}})
        golden_wb = create_mock_workbook({
            "Sheet1": {"A1": 100, "A2": 200, "A3": 300}
        })
        agent_wb = create_mock_workbook({
            "Sheet1": {"A1": 100, "A2": 201, "A3": 300}
        })

        score, reason = verify_accuracy(input_wb, golden_wb, agent_wb, "")

        # 2 out of 3 cells match = ~6.67
        assert 6.0 <= score <= 7.0

    @pytest.mark.parametrize("golden,agent,expected_min", [
        (100, 100, 10.0),  # Perfect match
        (100, 101, 0.0),   # Mismatch
        ("text", "text", 10.0),  # String match
        ("text", "Text", 0.0),   # Case sensitive
    ])
    def test_various_cell_types(self, golden, agent, expected_min):
        """Test different cell value types."""
        input_wb = create_mock_workbook({"Sheet1": {}})
        golden_wb = create_mock_workbook({"Sheet1": {"A1": golden}})
        agent_wb = create_mock_workbook({"Sheet1": {"A1": agent}})

        score, _ = verify_accuracy(input_wb, golden_wb, agent_wb, "")

        assert score >= expected_min
```

**Run tests:**

```bash
cd benchmarking
pytest tests/unit/verifiers/test_accuracy_verifier.py -v
```

**Checklist:**
- [ ] Fixture library created
- [ ] First test file created
- [ ] 4+ tests passing
- [ ] Tests run in < 1 second
- [ ] Coverage > 5%

---

### Days 4-5: Expand to 25 Tests

**Add more test scenarios:**

```python
# Continue in test_accuracy_verifier.py

def test_empty_cells_handled(self):
    """Empty cells should not cause errors."""
    input_wb = create_mock_workbook({"Sheet1": {}})
    golden_wb = create_mock_workbook({"Sheet1": {"A1": None, "A2": 200}})
    agent_wb = create_mock_workbook({"Sheet1": {"A1": None, "A2": 200}})

    score, reason = verify_accuracy(input_wb, golden_wb, agent_wb, "")

    assert score == 10.0  # Both have same empty + value

def test_multiple_sheets(self):
    """Should verify across multiple sheets."""
    input_wb = create_mock_workbook({"Sheet1": {}, "Sheet2": {}})
    golden_wb = create_mock_workbook({
        "Sheet1": {"A1": 100},
        "Sheet2": {"B1": 200}
    })
    agent_wb = create_mock_workbook({
        "Sheet1": {"A1": 100},
        "Sheet2": {"B1": 200}
    })

    score, reason = verify_accuracy(input_wb, golden_wb, agent_wb, "")

    assert score == 10.0

def test_formula_vs_value(self):
    """Should compare formula results, not formulas themselves."""
    input_wb = create_mock_workbook({"Sheet1": {}})
    golden_wb = create_mock_workbook({"Sheet1": {"A1": "=100+100"}})  # Formula
    agent_wb = create_mock_workbook({"Sheet1": {"A1": 200}})  # Hardcoded value

    score, reason = verify_accuracy(input_wb, golden_wb, agent_wb, "")

    # Should match if evaluated result is same
    assert score > 0  # At least partial credit

# Add 15-20 more tests for:
# - Large datasets (100+ cells)
# - Edge cases (very large numbers, special characters)
# - Error handling (division by zero, #REF! errors)
# - Performance (should complete in < 100ms)
```

**Checklist:**
- [ ] 25 tests written
- [ ] All tests passing
- [ ] Tests documented with docstrings
- [ ] Code reviewed by team
- [ ] PR merged
- [ ] CI passing
- [ ] Coverage ~8%

---

## Week 2: Expand Coverage

### Create More Test Files

**Priority order:**
1. `test_fallback_verifier.py` (15 tests)
2. `test_workbook_proxy.py` (10 tests)
3. `test_compare_cell_utils.py` (15 tests)

**Template for new test file:**

```python
# tests/unit/verifiers/test_fallback_verifier.py
import pytest
from programmatic_verification.verifier_definitions.fallback_verifier import verify_fallback
from tests.fixtures.workbook_fixtures import create_mock_workbook

class TestFallbackVerifier:
    """Test suite for fallback verification strategy."""

    def test_basic_functionality(self):
        """Test basic fallback verification."""
        # TODO: Implement
        pass

    # Add 14 more tests...
```

**Checklist:**
- [ ] 3 new test files created
- [ ] 40 more tests written
- [ ] All tests passing
- [ ] Coverage ~15%
- [ ] Weekly progress review held

---

## Week 3-4: Continue Expansion

Follow the revised timeline in RECOMMENDATIONS.md:
- Week 3: SpreadsheetBench verifier (30 tests)
- Week 4: Root cause + placement verifiers (30 tests)

---

## Quick Reference

### Running Tests

```bash
# All tests
pytest

# Only unit tests
pytest tests/unit/

# Specific file
pytest tests/unit/verifiers/test_accuracy_verifier.py

# Specific test
pytest tests/unit/verifiers/test_accuracy_verifier.py::TestAccuracyVerifier::test_perfect_match_returns_10

# With coverage
pytest --cov=. --cov-report=html

# Only fast tests (skip slow)
pytest -m "not slow"

# Verbose output
pytest -v

# Stop at first failure
pytest -x

# Run last failed tests
pytest --lf

# Parallel execution (faster)
pytest -n auto
```

---

### Writing Good Tests

**Pattern:**
```python
def test_feature_scenario_expected_result(self):
    """Clear description of what this test verifies."""
    # Arrange - Set up test data
    input_data = setup_test_data()

    # Act - Execute the code being tested
    result = function_under_test(input_data)

    # Assert - Verify the result
    assert result == expected_value
    assert result.property == expected_property
```

**DO:**
- ✅ Test behavior, not implementation
- ✅ Use descriptive test names
- ✅ One assertion concept per test
- ✅ Use fixtures for setup
- ✅ Add docstrings explaining "why"
- ✅ Use parametrize for similar scenarios

**DON'T:**
- ❌ Test private methods directly
- ❌ Have tests depend on each other
- ❌ Use hardcoded values (use fixtures)
- ❌ Make tests too complex
- ❌ Skip assertions ("test passes if no exception")

---

### Common Patterns

**Parametrized Tests:**
```python
@pytest.mark.parametrize("input,expected", [
    (100, 10.0),
    (50, 5.0),
    (0, 0.0),
])
def test_scoring(input, expected):
    score = calculate_score(input)
    assert score == expected
```

**Fixtures:**
```python
@pytest.fixture
def test_workbook():
    """Reusable test workbook."""
    wb = create_mock_workbook({"Sheet1": {"A1": 100}})
    yield wb
    wb.close()  # Cleanup

def test_with_fixture(test_workbook):
    result = process(test_workbook)
    assert result == expected
```

**Async Tests:**
```python
@pytest.mark.asyncio
async def test_async_function():
    result = await async_function()
    assert result == expected
```

**Exception Testing:**
```python
def test_raises_error():
    with pytest.raises(ValueError, match="Invalid input"):
        function_that_should_raise()
```

---

### Troubleshooting

**Tests not found:**
```bash
# Ensure pytest can find tests
pytest --collect-only

# Check pytest.ini settings
cat tests/pytest.ini
```

**Import errors:**
```python
# Add to tests/conftest.py
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
```

**Fixtures not found:**
```bash
# List all available fixtures
pytest --fixtures
```

**Coverage not accurate:**
```bash
# Use --cov with correct path
pytest --cov=programmatic_verification tests/
```

**Slow tests:**
```bash
# Profile test duration
pytest --durations=10
```

---

## Daily Checklist

**Every Morning:**
- [ ] Pull latest code
- [ ] Run tests locally (`pytest tests/unit/`)
- [ ] Check CI status
- [ ] Daily standup (15 min)

**During Development:**
- [ ] Write test first (TDD)
- [ ] Run test (should fail)
- [ ] Implement code
- [ ] Run test (should pass)
- [ ] Refactor if needed
- [ ] Commit with clear message

**Before PR:**
- [ ] All tests passing locally
- [ ] Coverage increased (or maintained)
- [ ] Tests documented with docstrings
- [ ] No hardcoded values
- [ ] Code formatted (`black`, `isort`)
- [ ] PR description explains changes

**After PR Merged:**
- [ ] Update tracking dashboard
- [ ] Celebrate! 🎉

---

## Weekly Checklist

**Every Friday:**
- [ ] Update tracking dashboard
  - Tests written this week: ___
  - Cumulative tests: ___
  - Coverage: ___%
  - Flaky tests: ___
- [ ] Weekly progress review (30 min)
- [ ] Review flaky tests log
- [ ] Post update to #engineering Slack
- [ ] Plan next week's work

---

## Monthly Checklist

**End of Month:**
- [ ] Team confidence survey
- [ ] Review all flaky tests (fix or delete)
- [ ] Update documentation
- [ ] Performance review (test execution time)
- [ ] Report to CTO/stakeholders
- [ ] Celebrate progress! 🎊

---

## Success Criteria

### Week 1
- [ ] 25 tests passing
- [ ] CI configured and green
- [ ] Coverage > 5%
- [ ] Team aligned on patterns

### Week 4
- [ ] 110 tests passing
- [ ] Coverage > 25%
- [ ] No flaky tests
- [ ] CI runs in < 3 minutes

### Week 8
- [ ] 250 tests passing
- [ ] Coverage > 40%
- [ ] Fixture library complete
- [ ] Test data generated

### Week 16
- [ ] 600 tests passing
- [ ] Coverage > 60%
- [ ] Integration tests complete
- [ ] Documentation complete

---

## Getting Help

**Blocked on something?**
1. Ask in daily standup
2. Post in #test-automation Slack
3. Pair with another team member
4. Escalate to test lead

**Found a bug?**
1. Write a failing test first
2. File a GitHub issue
3. Fix the bug
4. Verify test now passes

**Unsure about test approach?**
1. Review existing tests for similar scenarios
2. Ask test lead for guidance
3. Try simple approach first

---

## Resources

- [TEST_ARCHITECTURE.md](./TEST_ARCHITECTURE.md) - Overall architecture
- [RECOMMENDATIONS.md](./RECOMMENDATIONS.md) - Detailed recommendations
- [pytest documentation](https://docs.pytest.org/)
- [Python testing best practices](https://docs.python-guide.org/writing/tests/)

---

**Questions?** Ask in #test-automation or contact the test lead.

**Let's build a rock-solid test suite! 💪**
