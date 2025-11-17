# Tests Directory

**Automated test suites for all modules.**

Location: `tests/`

---

## Purpose

Ensure code quality through automated testing at multiple levels.

---

## Structure

```
tests/
├── conftest.py            # Shared fixtures (API clients, sample files)
├── core/                  # Core module tests
│   ├── test_benchmark_api_client.py
│   ├── test_splitter.py
│   ├── unit/              # Individual function tests
│   ├── integration/       # Multi-module tests
│   ├── screening/
│   ├── split/
│   └── generation/
├── integration/           # End-to-end workflow tests
├── fixtures/              # Test data
│   └── split/
│       ├── valid_task.xlsx
│       ├── complex_task.xlsx
│       └── generate_fixtures.py
└── data/                  # Test outputs (logs)
```

---

## Why Test Organization Matters

**Mirrors src/** - Easy to find tests for any module
**Shared fixtures** - Don't duplicate test data setup
**Multiple levels** - Unit (fast), integration (thorough), end-to-end (realistic)

---

## Test Philosophy

**Test-Driven Development (TDD)**: Write tests first for core logic
**Why**: Forces clear thinking about requirements, catches bugs early, enables confident refactoring

**When to TDD**:
- Core logic (verification, splitting, generation)
- Data transformations
- API interactions

**When to skip**:
- Glue code
- Configuration files
- One-off scripts

---

## Key Test Types

### Unit Tests
**Function**: Test individual functions in isolation
**Location**: `tests/core/unit/`
**Why**: Fast feedback, pinpoint failures

### Integration Tests
**Function**: Test multiple modules working together
**Location**: `tests/core/integration/`, `tests/integration/`
**Why**: Catch interface mismatches

### End-to-End Tests
**Function**: Test complete workflows
**Location**: `tests/integration/`
**Why**: Verify real-world scenarios work

---

## Fixtures

**conftest.py provides**:
- Configured API clients
- Sample Excel files
- Temporary directories
- Mock data

**tests/fixtures/split/ contains**:
- Valid task (clean split scenario)
- Complex task (multi-sheet)
- Edge cases (orphaned sheets, shared only)
- `generate_fixtures.py` - Programmatically create test files

**Why fixtures**: Repeatable tests, don't hardcode data, easy to understand test setup

---

## Running Tests

```bash
uv run pytest                              # All tests
uv run pytest tests/core/test_splitter.py  # One file
uv run pytest -v                           # Verbose
uv run pytest --cov=src                    # With coverage
```

---

## Coverage Targets

- Core modules: >90%
- Utilities: >80%
- Pipeline steps: >85%

High coverage = confidence in changes.

---

**See:** [core/core.md](core/core.md) for what's being tested.
