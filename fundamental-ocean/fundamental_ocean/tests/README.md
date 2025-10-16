# Ocean SDK Write API Tests

## Overview

This directory contains automated tests for the Ocean SDK Write API, implemented using pytest.

## Test Structure

```
tests/
├── conftest.py                     # Shared fixtures and pytest configuration
├── test_write_operations.py        # Basic CRUD operations for write API
├── test_atomic_operations.py       # Atomic operations with verifications
├── test_sdk.py                     # Manual SDK test script (not pytest)
├── test_cli.py                     # Manual CLI test script (not pytest)
├── test_processing.py              # Manual processing test script (not pytest)
└── README.md                       # This file
```

## Test Coverage

### test_write_operations.py 
Tests basic write functionality:
- ✅ Create simple executions
- ✅ Get created executions
- ✅ Delete executions
- ✅ Transaction support (commit/rollback)
- ✅ Query integration with write operations
- ✅ Optional fields handling

### test_atomic_operations.py 
Tests atomic operations:
- ✅ Create executions with verifications
- ✅ Verification statistics calculation
- ✅ CASCADE delete behavior
- ✅ Transaction rollback on errors
- ✅ Batch operations performance
- ✅ Edge cases and error handling

## Running Tests

### Quick Start
```bash
# Run write API tests only
pytest fundamental_ocean/tests/test_write_operations.py fundamental_ocean/tests/test_atomic_operations.py

# Run all pytest tests (may include tests with missing dependencies)
pytest fundamental_ocean/tests/

# Run with verbose output
pytest fundamental_ocean/tests/ -v

# Run specific test file
pytest fundamental_ocean/tests/test_write_operations.py

# Run specific test class
pytest fundamental_ocean/tests/test_atomic_operations.py::TestCreateWithVerifications

# Run specific test
pytest fundamental_ocean/tests/test_write_operations.py::TestBasicWriteOperations::test_create_simple_execution
```

### With Coverage
```bash
# Run with coverage report (terminal output)
pytest fundamental_ocean/tests/ --cov=fundamental_ocean --cov-report=term-missing

# Generate HTML coverage report
pytest fundamental_ocean/tests/ --cov=fundamental_ocean --cov-report=html

# Both terminal and HTML reports
pytest fundamental_ocean/tests/ --cov=fundamental_ocean --cov-report=term-missing --cov-report=html

# View HTML coverage report
open htmlcov/index.html
```

### Useful Options
```bash
# Stop on first failure
pytest fundamental_ocean/tests/ -x

# Show local variables in tracebacks
pytest fundamental_ocean/tests/ -l

# Short traceback format
pytest fundamental_ocean/tests/ --tb=short

# Quiet mode (less output)
pytest fundamental_ocean/tests/ -q

# Show slowest tests
pytest fundamental_ocean/tests/ --durations=10

# Run tests matching a pattern
pytest fundamental_ocean/tests/ -k "verification"
```

## Test Fixtures

The `conftest.py` file provides reusable fixtures:

- `ocean`: Ocean SDK instance
- `unique_id`: Unique identifier for test isolation
- `test_execution_data`: Sample execution data with unique IDs
- `test_verification_data`: Sample verification data
- `cleanup_execution`: Automatic cleanup after tests
- `test_db`: Direct database access for low-level tests

## Writing New Tests

### Example Test Structure
```python
def test_new_feature(ocean, test_execution_data, cleanup_execution):
    """Test description."""
    # Arrange
    execution = BenchmarkExecution(**test_execution_data)

    # Act
    result = ocean.executions.create(execution)
    cleanup_execution(result.id)  # Ensures cleanup

    # Assert
    assert result is not None
    assert hasattr(result, 'id')
```

### Best Practices
1. Use fixtures for common setup
2. Always cleanup created data
3. Use unique IDs to avoid conflicts
4. Test both success and failure cases
5. Keep tests isolated and independent
6. Use descriptive test names

## CI/CD Integration

Tests run automatically on:
- Push to main branch
- Pull requests to main branch

GitHub Actions workflow: `.github/workflows/test.yml`

## Current Test Status

| Category | Tests | Status |
|----------|-------|--------|
| Basic Operations | 6 | ✅ All Passing |
| Atomic Operations | 10 | ✅ All Passing |
| Query Integration | 2 | ✅ All Passing |
| **Total** | **18** | **✅ All Passing** |

All tests are passing. Transaction behavior is tested through the actual API methods rather than low-level database operations.

## Troubleshooting

### Common Issues

1. **Database Connection Errors**
   - Ensure PostgreSQL is running
   - Check DATABASE_URL environment variable
   - Verify ocean.toml configuration

2. **Import Errors**
   - Install package: `pip install -e .`
   - Install test deps: `pip install pytest pytest-cov`

3. **Constraint Violations**
   - Database has constraints on benchmark_run_id format
   - User traces require different fields than benchmark traces

## Future Improvements

- [ ] Add performance benchmarks
- [ ] Add stress tests for concurrent operations
- [ ] Add integration tests with Modal import
- [ ] Add tests for Google IAM authentication
- [ ] Mock database for unit tests (currently all integration)