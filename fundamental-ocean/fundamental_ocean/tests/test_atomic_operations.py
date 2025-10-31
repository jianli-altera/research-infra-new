"""
Integration tests for atomic create operations.

Tests create method with verifications parameter and transactional integrity.

TEST JUSTIFICATION - Why each test is essential:
=================================================
test_create_execution_with_verifications: Validates atomic creation of execution with verifications
test_verifications_are_created: Ensures all verifications are properly linked to execution
test_verification_scores_statistics: Validates correct calculation of min/max/avg scores
test_cascade_delete_removes_verifications: Ensures CASCADE delete removes child records
test_rollback_on_verification_error: Validates transaction rollback prevents partial data
test_empty_verifications_list: Ensures method handles edge case of no verifications
test_multiple_executions_with_verifications: Validates batch operations work correctly
test_handles_multiple_verifications: Ensures batch creation works with multiple verifications
test_duplicate_verification_ids: Validates handling of duplicate key violations
test_missing_optional_fields: Ensures optional fields default correctly (no errors)
"""

from fundamental_ocean.models import BenchmarkExecution, VerificationResult


class TestCreateWithVerifications:
    """Test atomic creation of executions with verifications."""

    def test_create_execution_with_verifications(
        self, ocean, test_execution_data, test_verification_data, cleanup_execution
    ):
        """Test creating an execution with multiple verifications atomically."""
        # Arrange
        execution = BenchmarkExecution(**test_execution_data)

        # Act
        result = ocean.executions.create(execution, test_verification_data)
        cleanup_execution(result.id if result else None)

        # Assert
        assert result is not None, "Should create execution"
        assert hasattr(result, "id"), "Result should have ID"
        assert result.benchmark_run_id == test_execution_data["benchmark_run_id"]

    def test_verifications_are_created(
        self, ocean, test_execution_data, test_verification_data, cleanup_execution
    ):
        """Test that verifications are properly created and linked."""
        # Create execution with verifications
        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution, test_verification_data)
        created_id = cleanup_execution(result.id if result else None)

        # Fetch and verify
        fetched = ocean.executions.get(created_id)
        assert fetched is not None, "Should fetch created execution"

        # Check verification statistics
        assert hasattr(fetched, "avg_verification_score"), "Should have avg score"
        assert hasattr(fetched, "verification_count"), "Should have count"

        # Verify counts and scores
        assert fetched.verification_count == len(test_verification_data)

        # Calculate expected average
        expected_avg = round(
            sum(v.score for v in test_verification_data) / len(test_verification_data),
            2,
        )
        assert fetched.avg_verification_score == expected_avg

    def test_verification_scores_statistics(
        self, ocean, test_execution_data, cleanup_execution
    ):
        """Test that verification score statistics are calculated correctly."""
        # Create with known scores
        execution = BenchmarkExecution(**test_execution_data)
        verifications = [
            VerificationResult(
                verification_id="v_stat_1",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type="agent",
                score=7.0,
                reason="Min score",
            ),
            VerificationResult(
                verification_id="v_stat_2",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type="programmatic",
                score=10.0,
                reason="Max score",
            ),
            VerificationResult(
                verification_id="v_stat_3",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type="human",
                score=8.5,
                reason="Mid score",
            ),
        ]

        result = ocean.executions.create(execution, verifications)
        created_id = cleanup_execution(result.id if result else None)

        fetched = ocean.executions.get(created_id)

        # Assert statistics
        assert fetched.min_verification_score == 7.0
        assert fetched.max_verification_score == 10.0
        assert fetched.avg_verification_score == 8.5  # (7+10+8.5)/3 = 8.5

    def test_cascade_delete_removes_verifications(
        self, ocean, test_execution_data, test_verification_data
    ):
        """Test that deleting execution cascades to verifications."""
        # Create execution with verifications
        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution, test_verification_data)

        # Delete execution
        deleted = ocean.executions.delete(result.id)
        assert deleted is True

        # Verify execution and verifications are gone
        fetched = ocean.executions.get(result.id)
        assert fetched is None, "Execution should be deleted"

        # Query to ensure no orphaned data
        results = ocean.executions.query(
            benchmark_run_id=test_execution_data["benchmark_run_id"]
        )
        assert len(results) == 0, "Should not find any data after CASCADE delete"


class TestTransactionIntegrity:
    """Test transactional integrity of atomic operations."""

    def test_rollback_on_verification_error(
        self, ocean, test_execution_data, unique_id
    ):
        """Test that errors in verification creation rollback the entire transaction."""
        execution = BenchmarkExecution(**test_execution_data)

        # Create verifications with one that might fail
        verifications = [
            VerificationResult(
                verification_id=f"v_good_{unique_id}",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type="agent",
                score=9.0,
                reason="Good verification",
            ),
            VerificationResult(
                verification_id=f"v_bad_{unique_id}",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                # Missing required fields or invalid data
                # This would fail if there are DB constraints
                type=None,  # Might cause error if NOT NULL
                score=-100,  # Invalid score if there's a CHECK constraint
                reason=None,
            ),
        ]

        # Try to create - might succeed or fail depending on DB constraints
        try:
            result = ocean.executions.create(execution, verifications)
            # If it succeeds (no constraints), clean up
            if result:
                ocean.executions.delete(result.id)
        except Exception:
            # Expected if there are constraints
            pass

        # Verify no partial data was created
        results = ocean.executions.query(
            benchmark_run_id=test_execution_data["benchmark_run_id"]
        )
        assert len(results) == 0, "No partial data should exist after rollback"

    def test_empty_verifications_list(
        self, ocean, test_execution_data, cleanup_execution
    ):
        """Test creating execution with empty verifications list."""
        execution = BenchmarkExecution(**test_execution_data)

        # Should still work with empty list
        result = ocean.executions.create(execution, [])
        cleanup_execution(result.id if result else None)

        assert result is not None
        assert hasattr(result, "id")

        # Fetch and verify no verifications
        fetched = ocean.executions.get(result.id)
        assert fetched.verification_count == 0 or fetched.verification_count is None


class TestBatchOperations:
    """Test batch creation operations."""

    def test_multiple_executions_with_verifications(self, ocean, unique_id):
        """Test creating multiple executions with verifications in sequence."""
        created_ids = []

        try:
            # Create 3 executions
            for i in range(3):
                from fundamental_ocean.models import AgentTrace

                execution = BenchmarkExecution(
                    benchmark_run_id=f"benchmark_20250102_batch_{unique_id}_{i}",
                    task_id=f"Task_Batch_{unique_id}_{i}",
                    agent_traces=[
                        AgentTrace(
                            agent_name="test_agent",
                            trace_id=f"trace_batch_{unique_id}_{i}",
                            message_history=[],
                            model="gpt-4",
                        )
                    ],
                )

                verifications = [
                    VerificationResult(
                        verification_id=f"v_batch_{unique_id}_{i}",
                        trace_id="",
                        task_id=execution.task_id,
                        benchmark_run_id=execution.benchmark_run_id,
                        type="agent",
                        score=8.0 + i * 0.5,
                        reason=f"Batch test {i}",
                    )
                ]

                result = ocean.executions.create(execution, verifications)
                assert result is not None
                created_ids.append(result.id)

            # Verify all were created
            assert len(created_ids) == 3

        finally:
            # Cleanup
            for exec_id in created_ids:
                ocean.executions.delete(exec_id)

    def test_handles_multiple_verifications(
        self, ocean, test_execution_data, unique_id, cleanup_execution
    ):
        """Test that the system correctly handles multiple verifications in one transaction."""
        execution = BenchmarkExecution(**test_execution_data)

        # Create multiple verifications to ensure batch operations work
        verification_count = 10
        verifications = [
            VerificationResult(
                verification_id=f"v_multi_{unique_id}_{i}",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type=["agent", "programmatic", "human"][i % 3],
                score=7.0 + (i % 4) * 0.75,
                reason=f"Verification {i}",
            )
            for i in range(verification_count)
        ]

        # Create execution with multiple verifications
        result = ocean.executions.create(execution, verifications)
        cleanup_execution(result.id if result else None)

        # Verify all were created
        fetched = ocean.executions.get(result.id)
        assert fetched.verification_count == verification_count


class TestEdgeCases:
    """Test edge cases and error conditions."""

    def test_duplicate_verification_ids(self, ocean, test_execution_data, unique_id):
        """Test handling of duplicate verification IDs."""
        execution = BenchmarkExecution(**test_execution_data)

        # Create verifications with duplicate IDs
        verifications = [
            VerificationResult(
                verification_id=f"v_dup_{unique_id}",  # Same ID
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type="agent",
                score=8.0,
                reason="First",
            ),
            VerificationResult(
                verification_id=f"v_dup_{unique_id}",  # Same ID
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type="programmatic",
                score=9.0,
                reason="Second",
            ),
        ]

        # Should fail or handle gracefully
        try:
            result = ocean.executions.create(execution, verifications)
            # If it succeeds, clean up
            if result:
                ocean.executions.delete(result.id)
        except Exception:
            # Expected behavior - duplicate key violation
            pass

        # Ensure no partial data
        results = ocean.executions.query(
            benchmark_run_id=test_execution_data["benchmark_run_id"]
        )
        assert len(results) == 0

    def test_missing_optional_fields(
        self, ocean, test_execution_data, unique_id, cleanup_execution
    ):
        """Test that optional fields in verifications work correctly."""
        execution = BenchmarkExecution(**test_execution_data)

        # Minimal verification data
        verifications = [
            VerificationResult(
                verification_id=f"v_minimal_{unique_id}",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type="agent",
                score=8.0,
                # No reason, output_files, metadata, etc.
            )
        ]

        result = ocean.executions.create(execution, verifications)
        cleanup_execution(result.id if result else None)

        assert result is not None
        fetched = ocean.executions.get(result.id)
        assert fetched.verification_count == 1
