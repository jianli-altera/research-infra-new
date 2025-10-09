# Ocean SDK Write API Tests

## Overview

This directory contains automated tests for the Ocean SDK Write API, implemented using pytest.

## Test Structure

```
tests/
├── conftest.py                    # Shared fixtures and pytest configuration
├── integration/
│   ├── test_write_operations.py   # Basic CRUD operations 
│   └── test_atomic_operations.py  # Atomic operations with verifications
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
# Run all tests
pytest tests/integration/

# Run with verbose output
pytest tests/integration/ -v

# Run specific test file
pytest tests/integration/test_write_operations.py

# Run specific test
pytest tests/integration/test_write_operations.py::test_smoke_test_full_workflow
```

### With Coverage
```bash
# Run with coverage report
pytest tests/integration/ --cov=fundamental_ocean/db --cov-report=term-missing

# Generate HTML coverage report
pytest tests/integration/ --cov=fundamental_ocean/db --cov-report=html
```

### Using the Test Runner Script
```bash
# Run complete test suite with coverage
./run_tests.sh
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
- Push to main or write-api branches
- Pull requests to main
- Changes to relevant files

GitHub Actions workflow: `.github/workflows/test-write-api.yml`

## Current Test Status

| Category | Tests | Status |
|----------|-------|--------|
| Basic Operations | 5 | ✅ All Passing |
| Atomic Operations | 10 | ✅ All Passing |
| Query Integration | 2 | ✅ All Passing |
| **Total** | **17** | **✅ All Passing** |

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