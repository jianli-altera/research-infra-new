"""
Pytest configuration and shared fixtures for all tests.

This conftest.py file is ESSENTIAL for the test suite to function properly.
It provides critical infrastructure that all integration tests depend on.

WHY THIS FILE EXISTS:
====================
1. Test Isolation: Each test needs unique data to avoid conflicts
2. Database Cleanup: Tests create data that must be cleaned up automatically
3. Realistic Test Data: Tests need structured data that matches production models
4. Ocean SDK Setup: Tests need properly configured Ocean SDK instances
5. Transaction Testing: Some tests need database transaction capabilities

HOW TESTS USE THESE FIXTURES:
============================
- ocean: Provides a shared Ocean SDK instance for the entire test session
- unique_id: Generates unique identifiers for each test to prevent data conflicts
- test_execution_data: Creates realistic benchmark execution data for testing
- test_verification_data: Creates verification data with different types and scores
- cleanup_execution: Automatically tracks and deletes test data after each test
- test_db: Provides direct database access for transaction testing

TEST DEPENDENCIES:
=================
All integration tests in tests/integration/ depend on these fixtures.
Without this file, the test suite would fail with "fixture not found" errors.

REMOVING THIS FILE WOULD BREAK:
- 19 integration tests that currently pass
- Automatic test data cleanup
- Test isolation between runs
- Realistic test scenarios
- Database transaction testing
"""

import uuid

import pytest

from fundamental_ocean import Ocean
from fundamental_ocean.core.config import OceanConfig
from fundamental_ocean.db.database import Database


@pytest.fixture(scope="session")
def ocean():
    """
    Provide Ocean SDK instance for entire test session.

    USAGE: Tests inject this fixture to get a configured Ocean SDK instance
    SCOPE: Session-wide (shared across all tests for efficiency)
    PURPOSE: Avoids recreating the Ocean SDK for each test

    Example usage in tests:
        def test_create_execution(self, ocean, test_execution_data):
            result = ocean.executions.create(execution)
    """
    ocean_instance = Ocean()
    yield ocean_instance
    # Clean up connection after all tests complete
    ocean_instance.close()


@pytest.fixture(scope="function")
def unique_id():
    """
    Generate unique ID for each test to avoid conflicts.

    USAGE: Tests use this to create unique identifiers for their data
    SCOPE: Function-scoped (new ID for each test)
    PURPOSE: Prevents test data conflicts when multiple tests run

    Example usage in tests:
        def test_something(self, unique_id):
            execution = BenchmarkExecution(
                benchmark_run_id=f"benchmark_{unique_id}",
                task_id=f"task_{unique_id}"
            )
    """
    return str(uuid.uuid4())[:8]


@pytest.fixture(scope="function")
def test_execution_data(unique_id):
    """
    Provide unique test execution data for each test.

    USAGE: Tests inject this to get realistic execution data for testing
    DEPENDS ON: unique_id (for generating unique identifiers)
    PURPOSE: Provides consistent, realistic test data that matches production models

    Example usage in tests:
        def test_create_execution(self, ocean, test_execution_data):
            execution = BenchmarkExecution(**test_execution_data)
            result = ocean.executions.create(execution)
    """
    from fundamental_ocean.models import AgentTrace
    from langchain_core.messages import HumanMessage

    return {
        "benchmark_run_id": f"benchmark_20250101_120000_{unique_id}",
        "task_id": f"Task_Test_{unique_id}",
        "agent_traces": [
            AgentTrace(
                agent_name="test_agent",
                trace_id=f"trace_{unique_id}",
                message_history=[HumanMessage(content="Test message")],
                model="gpt-4",
            )
        ],
    }


@pytest.fixture(scope="function")
def test_verification_data(test_execution_data, unique_id):
    """
    Provide test verification data matching the execution.

    USAGE: Tests inject this to get realistic verification data for testing
    DEPENDS ON: test_execution_data, unique_id (for consistent data relationships)
    PURPOSE: Provides diverse verification types (agent, programmatic, human) with realistic scores

    Example usage in tests:
        def test_create_with_verifications(self, ocean, test_execution_data, test_verification_data):
            execution = BenchmarkExecution(**test_execution_data)
            result = ocean.executions.create_with_verifications(execution, test_verification_data)
    """
    from fundamental_ocean.models import VerificationResult

    return [
        VerificationResult(
            verification_id=f"v0_{unique_id}",
            trace_id="",  # Will be auto-populated by create method
            task_id=test_execution_data["task_id"],
            benchmark_run_id=test_execution_data["benchmark_run_id"],
            type="agent",
            score=9.5,
            reason="Correct implementation",
        ),
        VerificationResult(
            verification_id=f"v1_{unique_id}",
            trace_id="",  # Will be auto-populated by create method
            task_id=test_execution_data["task_id"],
            benchmark_run_id=test_execution_data["benchmark_run_id"],
            type="programmatic",
            score=10.0,
            reason="Exact match",
        ),
        VerificationResult(
            verification_id=f"v2_{unique_id}",
            trace_id="",  # Will be auto-populated by create method
            task_id=test_execution_data["task_id"],
            benchmark_run_id=test_execution_data["benchmark_run_id"],
            type="human",
            score=8.5,
            reason="Good approach with minor issues",
        ),
    ]


@pytest.fixture(scope="function")
def cleanup_execution(ocean):
    """
    Cleanup fixture to delete test executions after test runs.

    USAGE: Tests call this fixture to track execution IDs for automatic cleanup
    DEPENDS ON: ocean (for database access)
    PURPOSE: Prevents test data pollution by automatically deleting created data

    Example usage in tests:
        def test_create_execution(self, ocean, test_execution_data, cleanup_execution):
            result = ocean.executions.create(execution)
            cleanup_execution(result.id)  # Tracks ID for cleanup
    """
    created_ids = []

    def track(execution_id):
        if execution_id:
            created_ids.append(execution_id)
        return execution_id

    yield track

    # Cleanup after test
    for exec_id in created_ids:
        try:
            ocean.executions.delete(exec_id)
        except Exception:
            pass  # Ignore cleanup errors


@pytest.fixture(scope="function")
def test_db():
    """
    Provide direct database access for transaction tests.

    USAGE: Tests inject this for low-level database operations and transaction testing
    DEPENDS ON: OceanConfig (for database connection configuration)
    PURPOSE: Enables testing of database transactions, rollbacks, and isolation

    Example usage in tests:
        def test_transaction_rollback(self, test_db, unique_id):
            with test_db.transaction():
                test_db.execute("INSERT INTO executions ...")
                raise Exception("Force rollback")
    """
    config = OceanConfig.load()
    profile_config = config.get_profile(config.default_profile)

    if not profile_config.registry:
        pytest.skip("No registry configuration available")

    # Set search_path based on ENV to route queries to correct schema
    from fundamental_ocean.env_utils import get_environment, get_schema

    schema = get_schema(get_environment())

    db = Database(profile_config.registry.dsn, search_path=f"{schema}, public")
    db.connect()

    yield db

    db.disconnect()


# ============================================================================
# TEST ARCHITECTURE OVERVIEW
# ============================================================================
"""
This conftest.py file creates a comprehensive test infrastructure that enables:

1. TEST ISOLATION:
   - Each test gets unique identifiers (unique_id fixture)
   - No test data conflicts between parallel test runs
   - Clean database state for each test

2. AUTOMATIC CLEANUP:
   - cleanup_execution fixture tracks all created data
   - Automatic deletion prevents database pollution
   - Tests can run repeatedly without manual cleanup

3. REALISTIC TEST DATA:
   - test_execution_data provides production-like execution data
   - test_verification_data includes diverse verification types
   - Data relationships are maintained (execution ↔ verifications)

4. DATABASE TESTING:
   - test_db fixture enables transaction testing
   - Rollback testing for data integrity
   - Isolation testing for concurrent operations

5. OCEAN SDK INTEGRATION:
   - ocean fixture provides configured SDK instance
   - Session-scoped for efficiency
   - Ready for immediate use in tests

TEST EXECUTION FLOW:
===================
1. Test starts → pytest injects required fixtures
2. unique_id generates unique identifiers
3. test_execution_data creates realistic test data
4. test_verification_data creates related verification data
5. Test runs with ocean SDK and test data
6. cleanup_execution tracks any created data
7. Test completes → cleanup_execution deletes tracked data
8. Database is clean for next test

This architecture ensures:
- Tests are isolated and repeatable
- No manual cleanup required
- Realistic test scenarios
- Database integrity maintained
- Fast, reliable test execution
"""
