# Migration Tests

This directory contains tests for the database migration scripts, particularly focusing on the GCS to CloudSQL migration processes.

## Test Structure

### Unit Tests (`test_migration_db_utils.py`)
Tests individual database utility functions in isolation:
- `find_trace_by_client_id` - Tests trace lookup with column name conflict resolution
- `update_trace_as_benchmark` - Tests trace type updates and constraint validation
- `insert_verifier_trace` - Tests verifier trace insertion
- `insert_verification_result` - Tests verification result insertion

### Integration Tests (`test_longcut_migration_integration.py`)
Tests the complete migration flow:
- Full task run processing
- Verification result processing
- Statistics tracking
- Error handling and edge cases

### Test Fixtures (`conftest.py`)
Shared fixtures and utilities:
- `db_transaction` - Database connection with automatic rollback
- `sample_trace_data` - Generate test trace data
- `insert_test_trace` - Helper to insert test data
- `mock_gcs_client` - Mock GCS operations

## Running Tests

### Prerequisites
1. Set up a test database (separate from production)
2. Set environment variables:
   ```bash
   export DATABASE_URL="postgresql://user:pass@localhost/test_db"
   export GCS_CREDENTIALS_JSON='{"type": "service_account", ...}'
   export GCS_BUCKET="test-bucket"
   ```

### Run All Tests
```bash
# From project root
pytest fundamental_ocean/tests/ -v

# With coverage
pytest fundamental_ocean/tests/ --cov=fundamental_ocean.migration --cov-report=html
```

### Run Specific Test Categories
```bash
# Only unit tests
pytest fundamental_ocean/tests/ -v -m unit

# Only integration tests  
pytest fundamental_ocean/tests/ -v -m integration

# Only database tests
pytest fundamental_ocean/tests/ -v -m database

# Skip database tests (useful in CI without database)
pytest fundamental_ocean/tests/ -v -m "not database"
```

### Run Individual Test Files
```bash
# Test db_utils functions
pytest fundamental_ocean/tests/test_migration_db_utils.py -v

# Test integration flow
pytest fundamental_ocean/tests/test_longcut_migration_integration.py -v
```

## Test Database Setup

The tests use transactions that are rolled back after each test, ensuring:
- No test data persists in the database
- Tests are isolated from each other
- Tests can be run repeatedly without cleanup

However, you should still use a separate test database to avoid any risk to production data.

### Create Test Database
```sql
CREATE DATABASE fundamental_ocean_test;
-- Apply the same schema as production
```

## Writing New Tests

### Database Tests
```python
def test_my_database_function(db_transaction):
    """Test with automatic transaction rollback."""
    # All database changes will be rolled back
    with db_transaction.cursor() as cur:
        cur.execute("INSERT INTO traces ...")
    
    # Test your function
    result = my_function(db_transaction)
    assert result == expected
```

### Mock GCS Tests
```python
@patch('fundamental_ocean.migration.gcs_utils.read_json_from_gcs')
def test_gcs_operation(mock_read_json):
    """Test with mocked GCS operations."""
    mock_read_json.return_value = {"test": "data"}
    
    # Test your GCS-dependent function
    result = process_gcs_data("bucket", "path")
    assert result == expected
```

## Common Issues

### Column Name Conflicts
The original bug where `SELECT t.*, at.*` caused `agent_traces.id` to overwrite `traces.id` is tested in:
- `test_column_name_conflict_resolution`

### Transaction Management
Tests ensure proper transaction handling:
- Autocommit is disabled for transaction control
- Commits happen after successful updates
- Rollbacks happen on errors

### Constraint Violations
Database constraints are tested:
- `benchmark_trace_requirements` constraint
- Required fields for benchmark traces

## Debugging Failed Tests

1. Check test output for SQL errors
2. Verify test database connection
3. Ensure schema matches production
4. Check for leftover test data (shouldn't happen with rollback)

## CI/CD Integration

These tests should run in CI pipelines:
```yaml
# Example GitHub Actions
- name: Run Tests
  env:
    DATABASE_URL: ${{ secrets.TEST_DATABASE_URL }}
  run: |
    pytest fundamental_ocean/tests/ -v --junit-xml=test-results.xml
```
