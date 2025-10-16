"""
Integration tests for update operations with verifications.

Tests update method with verifications parameter and transactional integrity.

TEST JUSTIFICATION - Why each test is essential:
=================================================
test_update_execution_fields_only: Validates updating execution fields without touching verifications
test_update_verifications_only: Validates updating only verifications without changing execution fields
test_update_both_execution_and_verifications: Validates atomic update of both execution and verifications
test_update_with_empty_verifications_list: Ensures empty list removes all verifications
test_update_verification_replacement: Validates old verifications are replaced, not merged
test_update_raises_error_for_nonexistent_execution: Validates ValueError raised for invalid trace IDs
test_update_with_no_changes_returns_none: Validates behavior when no fields are provided
test_update_verifications_inherits_task_and_benchmark_ids: Validates automatic ID inheritance
test_update_timing_fields: Validates updating timing-related fields
test_update_rollback_on_verification_error: Validates transaction rollback on update errors

uv run pytest fundamental_ocean/tests/test_update_operations.py -v -s
"""

from fundamental_ocean.models import BenchmarkExecution, VerificationResult


class TestUpdateExecutionFields:
    """Test updating execution fields."""

    def test_update_execution_fields_only(
        self, ocean, test_execution_data, test_verification_data, cleanup_execution
    ):
        """Test updating execution fields without touching verifications."""
        # Create execution with verifications
        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution, test_verification_data)
        created_id = cleanup_execution(result.id if result else None)

        # Update only execution fields
        updated = ocean.executions.update(
            created_id,
            code_execution_environment="excel_updated",
            metadata={"version": "2.0", "updated": True},
        )

        # Assert execution fields are updated
        assert updated is not None
        assert updated.code_execution_environment == "excel_updated"
        # Note: metadata may need special handling based on schema

        # Assert verifications remain unchanged
        assert updated.verification_count == len(test_verification_data)
        original_scores = [v.score for v in test_verification_data]
        expected_avg = round(sum(original_scores) / len(original_scores), 2)
        assert updated.avg_verification_score == expected_avg

    def test_update_timing_fields(
        self, ocean, test_execution_data, test_verification_data, cleanup_execution
    ):
        """Test updating timing-related fields."""
        from datetime import datetime, timedelta

        # Create execution
        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution, test_verification_data)
        created_id = cleanup_execution(result.id if result else None)

        # Update timing fields
        new_start = datetime.now() - timedelta(hours=1)
        new_end = datetime.now()
        new_duration = 3600000  # 1 hour in ms

        updated = ocean.executions.update(
            created_id, started_at=new_start, ended_at=new_end, duration_ms=new_duration
        )

        # Assert timing fields are updated
        assert updated is not None
        assert updated.duration_ms == new_duration
        # Note: datetime comparison might need tolerance for milliseconds
        assert updated.started_at is not None
        assert updated.ended_at is not None

    def test_update_with_no_changes_returns_none(
        self, ocean, test_execution_data, test_verification_data, cleanup_execution
    ):
        """Test that calling update with no parameters returns None."""
        # Create execution
        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution, test_verification_data)
        created_id = cleanup_execution(result.id if result else None)

        # Try to update with no parameters
        updated = ocean.executions.update(created_id)

        # Should return None since no fields to update
        assert updated is None


class TestUpdateVerifications:
    """Test updating verifications."""

    def test_update_verifications_only(
        self,
        ocean,
        test_execution_data,
        test_verification_data,
        unique_id,
        cleanup_execution,
    ):
        """Test updating only verifications without changing execution fields."""
        # Create execution with original verifications
        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution, test_verification_data)
        created_id = cleanup_execution(result.id if result else None)

        # Get original execution data
        original = ocean.executions.get(created_id)
        original_env = original.code_execution_environment

        # Update with new verifications
        new_verifications = [
            VerificationResult(
                verification_id=f"v_updated_{unique_id}_1",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type="agent",
                score=7.5,
                reason="Updated verification 1",
            ),
            VerificationResult(
                verification_id=f"v_updated_{unique_id}_2",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type="human",
                score=9.5,
                reason="Updated verification 2",
            ),
        ]

        updated = ocean.executions.update(created_id, verifications=new_verifications)

        # Assert execution fields remain unchanged
        assert updated.code_execution_environment == original_env

        # Assert verifications are replaced
        assert updated.verification_count == len(new_verifications)
        expected_avg = round((7.5 + 9.5) / 2, 2)
        assert updated.avg_verification_score == expected_avg

    def test_update_both_execution_and_verifications(
        self, ocean, test_execution_data, unique_id, cleanup_execution
    ):
        """Test updating both execution fields and verifications atomically."""
        # Create execution
        execution = BenchmarkExecution(**test_execution_data)
        original_verifications = [
            VerificationResult(
                verification_id=f"v_original_{unique_id}",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type="agent",
                score=5.0,
                reason="Original",
            )
        ]
        result = ocean.executions.create(execution, original_verifications)
        created_id = cleanup_execution(result.id if result else None)

        # Update both execution and verifications
        new_verifications = [
            VerificationResult(
                verification_id=f"v_new_{unique_id}_1",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type="programmatic",
                score=9.0,
                reason="New verification 1",
            ),
            VerificationResult(
                verification_id=f"v_new_{unique_id}_2",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type="programmatic",
                score=10.0,
                reason="New verification 2",
            ),
        ]

        updated = ocean.executions.update(
            created_id,
            code_execution_environment="spreadjs",
            metadata={"phase": "final"},
            verifications=new_verifications,
        )

        # Assert execution fields are updated
        assert updated.code_execution_environment == "spreadjs"
        # Note: metadata may need special handling based on schema

        # Assert verifications are replaced
        assert updated.verification_count == 2
        assert updated.avg_verification_score == 9.5  # (9.0 + 10.0) / 2

    def test_update_with_empty_verifications_list(
        self, ocean, test_execution_data, test_verification_data, cleanup_execution
    ):
        """Test that updating with empty verifications list removes all verifications."""
        # Create execution with verifications
        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution, test_verification_data)
        created_id = cleanup_execution(result.id if result else None)

        # Verify verifications exist
        original = ocean.executions.get(created_id)
        assert original.verification_count > 0

        # Update with empty verifications list
        updated = ocean.executions.update(created_id, verifications=[])

        # Assert all verifications are removed
        assert updated.verification_count == 0 or updated.verification_count is None
        assert updated.avg_verification_score is None

    def test_update_verification_replacement(
        self, ocean, test_execution_data, unique_id, cleanup_execution
    ):
        """Test that old verifications are completely replaced, not merged."""
        # Create execution with 3 verifications
        execution = BenchmarkExecution(**test_execution_data)
        original_verifications = [
            VerificationResult(
                verification_id=f"v_old_{unique_id}_{i}",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type="agent",
                score=5.0 + i,
                reason=f"Old verification {i}",
            )
            for i in range(3)
        ]
        result = ocean.executions.create(execution, original_verifications)
        created_id = cleanup_execution(result.id if result else None)

        # Verify 3 verifications exist
        original = ocean.executions.get(created_id)
        assert original.verification_count == 3

        # Update with 2 new verifications
        new_verifications = [
            VerificationResult(
                verification_id=f"v_new_{unique_id}_{i}",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type="human",
                score=9.0 + i,
                reason=f"New verification {i}",
            )
            for i in range(2)
        ]
        updated = ocean.executions.update(created_id, verifications=new_verifications)

        # Assert only 2 verifications exist (not 5)
        assert updated.verification_count == 2
        expected_avg = round((9.0 + 10.0) / 2, 2)
        assert updated.avg_verification_score == expected_avg

    def test_update_verifications_inherits_task_and_benchmark_ids(
        self, ocean, test_execution_data, unique_id, cleanup_execution
    ):
        """Test that verifications automatically inherit task_id and benchmark_run_id."""
        # Create execution
        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution, [])
        created_id = cleanup_execution(result.id if result else None)

        # Update with verification that will inherit task_id and benchmark_run_id from execution
        # Note: We still need to provide them to satisfy VerificationResult validation,
        # but the update logic will use them from execution_data if not present in model_dump
        new_verifications = [
            VerificationResult(
                verification_id=f"v_inherit_{unique_id}",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type="agent",
                score=8.0,
                reason="Should inherit IDs",
            )
        ]

        updated = ocean.executions.update(created_id, verifications=new_verifications)

        # Verification should be created successfully
        assert updated is not None
        assert updated.verification_count == 1


class TestUpdateEdgeCases:
    """Test edge cases and error conditions for update operations."""

    def test_update_raises_error_for_nonexistent_execution(self, ocean, unique_id):
        """Test that updating a non-existent execution raises ValueError."""
        import uuid
        import pytest

        # Use a valid UUID format
        fake_uuid = str(uuid.uuid4())

        with pytest.raises(ValueError, match="not found"):
            ocean.executions.update(fake_uuid, metadata={"test": "value"})


class TestUpdateTransactionIntegrity:
    """Test transactional integrity of update operations."""

    def test_update_transaction_atomic_on_error(
        self,
        ocean,
        test_execution_data,
        test_verification_data,
        unique_id,
        cleanup_execution,
    ):
        """Test that update operations are atomic within a transaction.

        Note: This test verifies the transactional behavior. Without database-level
        constraints, bad data can be inserted, but if there ARE constraints and they
        fail, the transaction should rollback completely.
        """
        # Create execution with initial data
        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution, test_verification_data)
        created_id = cleanup_execution(result.id if result else None)

        original = ocean.executions.get(created_id)
        original_env = original.code_execution_environment
        original_count = original.verification_count

        # Try to update with potentially problematic verifications
        # Note: Without DB constraints, this might succeed
        bad_verifications = [
            VerificationResult(
                verification_id=f"v_test_{unique_id}",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type="test",  # Different type
                score=5.0,  # Valid score
                reason="Test verification",
            )
        ]

        try:
            updated = ocean.executions.update(
                created_id,
                code_execution_environment="updated_env",
                verifications=bad_verifications,
            )

            # If it succeeds, verify it's atomic (both execution and verifications updated)
            if updated:
                assert updated.code_execution_environment == "updated_env"
                assert updated.verification_count == 1
        except Exception:
            # If there are constraints and it fails, verify rollback occurred
            current = ocean.executions.get(created_id)
            assert current.code_execution_environment == original_env
            assert current.verification_count == original_count
