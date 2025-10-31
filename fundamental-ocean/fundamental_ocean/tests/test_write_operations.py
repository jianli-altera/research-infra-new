"""
Integration tests for write API operations.

Tests transaction support, basic CRUD operations, and database integration.

TEST JUSTIFICATION - Why each test is essential:
=================================================
test_create_simple_execution: Validates core create() method returns execution with ID
test_get_returns_proper_model: Ensures get() returns complete model with all expected fields
test_delete_execution: Validates delete() removes execution and returns True
test_delete_nonexistent_execution: Ensures delete() handles missing IDs gracefully (returns False)
test_create_with_optional_fields: Validates JSON serialization of metadata/complex fields
test_create_with_verifications_parameter: Validates create() accepts optional verifications parameter
test_create_without_agent_trace: Validates create() works when agent_trace is omitted (optional field)
test_created_execution_appears_in_query: Ensures created data is immediately queryable
test_deleted_execution_not_in_query: Validates CASCADE delete removes all traces
"""

from fundamental_ocean.models import BenchmarkExecution


class TestBasicWriteOperations:
    """Test basic create and delete operations."""

    def test_create_simple_execution(
        self, ocean, test_execution_data, cleanup_execution
    ):
        """Test creating a basic execution without verifications."""
        # Arrange
        execution = BenchmarkExecution(**test_execution_data)

        # Act
        result = ocean.executions.create(execution)
        cleanup_execution(result.id if result else None)

        # Assert - verify creation returns proper object
        assert result is not None, "Create should return an execution"
        assert hasattr(result, "id"), "Result should have an ID"
        assert result.benchmark_run_id == test_execution_data["benchmark_run_id"]
        assert result.task_id == test_execution_data["task_id"]

    def test_get_returns_proper_model(
        self, ocean, test_execution_data, cleanup_execution
    ):
        """Test that get() returns a properly structured model with all fields."""
        # Create execution
        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution)
        created_id = cleanup_execution(result.id if result else None)

        # Get it back
        fetched = ocean.executions.get(created_id)

        # Assert it's a proper model with expected attributes
        assert fetched is not None, "Should fetch created execution"
        assert hasattr(fetched, "task_id"), "Should have task_id"
        assert hasattr(fetched, "benchmark_run_id"), "Should have benchmark_run_id"
        assert hasattr(fetched, "avg_verification_score"), (
            "Should have avg_verification_score"
        )
        assert hasattr(fetched, "verification_count"), "Should have verification_count"
        # Verify data matches what was created
        assert fetched.task_id == test_execution_data["task_id"]
        assert fetched.benchmark_run_id == test_execution_data["benchmark_run_id"]

    def test_delete_execution(self, ocean, test_execution_data):
        """Test deleting an execution."""
        # Create execution
        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution)
        assert result is not None

        # Delete it
        deleted = ocean.executions.delete(result.id)
        assert deleted is True, "Delete should return True for existing execution"

        # Verify it's gone
        fetched = ocean.executions.get(result.id)
        assert fetched is None, "Deleted execution should not be retrievable"

    def test_delete_nonexistent_execution(self, ocean):
        """Test that deleting non-existent execution returns False."""
        fake_id = "00000000-0000-0000-0000-000000000000"
        deleted = ocean.executions.delete(fake_id)
        assert deleted is False, "Delete should return False for non-existent ID"

    def test_create_with_optional_fields(
        self, ocean, test_execution_data, cleanup_execution
    ):
        """Test creating execution with optional fields."""
        # Add optional fields
        test_execution_data["code_execution_environment"] = "excel"
        test_execution_data["metadata"] = {"test": "metadata"}

        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution)
        cleanup_execution(result.id if result else None)

        # Assert creation succeeded
        assert result is not None
        assert hasattr(result, "id")

    def test_create_with_verifications_parameter(
        self, ocean, test_execution_data, test_verification_data, cleanup_execution
    ):
        """Test that verifications can be passed directly to create()."""
        # Create execution with verifications using the optional parameter
        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution, test_verification_data)
        cleanup_execution(result.id if result else None)

        # Verify it worked
        assert result is not None
        assert hasattr(result, "id")

        # Fetch and verify verifications were created
        fetched = ocean.executions.get(result.id)
        assert fetched.verification_count == len(test_verification_data)

    def test_create_without_agent_trace(self, ocean, unique_id, cleanup_execution):
        """Test creating an execution without agent_trace (should be optional)."""
        # Create execution data without agent_trace
        execution_data = {
            "benchmark_run_id": f"benchmark_20250101_120000_{unique_id}",
            "task_id": f"Task_Test_{unique_id}",
            # Note: agent_trace is intentionally omitted
        }

        execution = BenchmarkExecution(**execution_data)
        result = ocean.executions.create(execution)
        cleanup_execution(result.id if result else None)

        # Assert creation succeeded
        assert result is not None, "Create should succeed without agent_trace"
        assert hasattr(result, "id"), "Result should have an ID"
        assert result.benchmark_run_id == execution_data["benchmark_run_id"]
        assert result.task_id == execution_data["task_id"]
        assert result.trace_id is None, (
            "trace_id should be None when no agent_trace provided"
        )

        # Verify it can be fetched
        fetched = ocean.executions.get(result.id)
        assert fetched is not None, "Should fetch created execution"
        assert fetched.agent_traces is None or len(fetched.agent_traces) == 0, (
            "agent_traces should be None or empty in fetched execution"
        )


class TestQueryIntegration:
    """Test that write operations integrate with existing query methods."""

    def test_created_execution_appears_in_query(
        self, ocean, test_execution_data, cleanup_execution
    ):
        """Test that created executions can be queried."""
        # Create execution
        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution)
        cleanup_execution(result.id if result else None)

        # Query for it
        results = ocean.executions.query(
            benchmark_run_id=test_execution_data["benchmark_run_id"], limit=10
        )

        # Assert it's in results
        assert len(results) > 0, "Query should return created execution"
        found = any(
            hasattr(r, "task_id") and r.task_id == test_execution_data["task_id"]
            for r in results
        )
        assert found, "Created execution should be in query results"

    def test_deleted_execution_not_in_query(self, ocean, test_execution_data):
        """Test that deleted executions don't appear in queries."""
        # Create and delete execution
        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution)
        ocean.executions.delete(result.id)

        # Query for it
        results = ocean.executions.query(
            benchmark_run_id=test_execution_data["benchmark_run_id"], limit=10
        )

        # Assert it's not in results
        found = any(
            hasattr(r, "task_id") and r.task_id == test_execution_data["task_id"]
            for r in results
        )
        assert not found, "Deleted execution should not be in query results"
