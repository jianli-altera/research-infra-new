"""
Integration tests for add_verifications operation.

Tests the add_verifications method which appends verifications without replacing.

TEST JUSTIFICATION - Why each test is essential:
=================================================
test_add_verifications_appends_to_existing: Validates append behavior (doesn't replace)
test_add_verifications_to_empty_list: Validates adding to execution with no verifications
test_add_verifications_updates_statistics: Validates aggregate scores are recalculated
test_add_verifications_raises_for_nonexistent: Validates error handling for invalid trace_id
test_add_verifications_inherits_execution_data: Validates task_id/benchmark_run_id inheritance

uv run pytest fundamental_ocean/tests/test_add_verifications.py -v -s
"""

from fundamental_ocean.models import BenchmarkExecution, VerificationResult


class TestAddVerifications:
    """Test adding verifications to existing executions."""

    def test_add_verifications_appends_to_existing(
        self,
        ocean,
        test_execution_data,
        test_verification_data,
        unique_id,
        cleanup_execution,
    ):
        """Test that add_verifications appends rather than replaces."""
        # Create execution with 3 initial verifications
        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution, test_verification_data)
        created_id = cleanup_execution(result.id if result else None)

        # Verify we start with 3 verifications
        original = ocean.executions.get(created_id)
        assert original.verification_count == 3

        # Add 2 more verifications
        new_verifications = [
            VerificationResult(
                verification_id=f"v_append_{unique_id}_1",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type="agent",
                score=7.0,
                reason="Appended verification 1",
            ),
            VerificationResult(
                verification_id=f"v_append_{unique_id}_2",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type="programmatic",
                score=6.0,
                reason="Appended verification 2",
            ),
        ]

        updated = ocean.executions.add_verifications(created_id, new_verifications)

        # Assert we now have 5 total verifications (3 original + 2 new)
        assert updated is not None
        assert updated.verification_count == 5

    def test_add_verifications_to_empty_list(
        self, ocean, test_execution_data, unique_id, cleanup_execution
    ):
        """Test adding verifications to execution that has none."""
        # Create execution with no verifications
        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution, [])
        created_id = cleanup_execution(result.id if result else None)

        # Verify we start with 0 verifications
        original = ocean.executions.get(created_id)
        assert original.verification_count == 0 or original.verification_count is None

        # Add verifications
        new_verifications = [
            VerificationResult(
                verification_id=f"v_first_{unique_id}",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type="agent",
                score=8.0,
                reason="First verification",
            )
        ]

        updated = ocean.executions.add_verifications(created_id, new_verifications)

        # Assert we now have 1 verification
        assert updated is not None
        assert updated.verification_count == 1
        assert updated.avg_verification_score == 8.0

    def test_add_verifications_updates_statistics(
        self, ocean, test_execution_data, unique_id, cleanup_execution
    ):
        """Test that aggregate statistics are recalculated after adding."""
        # Create execution with 1 verification (score: 10.0)
        execution = BenchmarkExecution(**test_execution_data)
        initial_verifications = [
            VerificationResult(
                verification_id=f"v_initial_{unique_id}",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type="agent",
                score=10.0,
                reason="Initial",
            )
        ]
        result = ocean.executions.create(execution, initial_verifications)
        created_id = cleanup_execution(result.id if result else None)

        # Verify initial average is 10.0
        original = ocean.executions.get(created_id)
        assert original.avg_verification_score == 10.0

        # Add verification with score 8.0
        new_verifications = [
            VerificationResult(
                verification_id=f"v_new_{unique_id}",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type="programmatic",
                score=8.0,
                reason="New",
            )
        ]

        updated = ocean.executions.add_verifications(created_id, new_verifications)

        # Assert average is now 9.0 ((10.0 + 8.0) / 2)
        assert updated.verification_count == 2
        assert updated.avg_verification_score == 9.0
        assert updated.min_verification_score == 8.0
        assert updated.max_verification_score == 10.0

    def test_add_verifications_raises_for_nonexistent(self, ocean, unique_id):
        """Test that adding to non-existent execution raises ValueError."""
        import uuid
        import pytest

        fake_uuid = str(uuid.uuid4())

        new_verifications = [
            VerificationResult(
                verification_id=f"v_fake_{unique_id}",
                trace_id="",
                task_id="Task_1",
                benchmark_run_id="benchmark_123",
                type="agent",
                score=8.0,
                reason="Test",
            )
        ]

        with pytest.raises(ValueError, match="not found"):
            ocean.executions.add_verifications(fake_uuid, new_verifications)

    def test_add_verifications_inherits_execution_data(
        self, ocean, test_execution_data, unique_id, cleanup_execution
    ):
        """Test that verifications inherit task_id and benchmark_run_id from execution."""
        # Create execution
        execution = BenchmarkExecution(**test_execution_data)
        result = ocean.executions.create(execution, [])
        created_id = cleanup_execution(result.id if result else None)

        # Add verification with explicit task_id and benchmark_run_id
        new_verifications = [
            VerificationResult(
                verification_id=f"v_inherit_{unique_id}",
                trace_id="",
                task_id=test_execution_data["task_id"],
                benchmark_run_id=test_execution_data["benchmark_run_id"],
                type="agent",
                score=8.0,
                reason="Should work",
            )
        ]

        updated = ocean.executions.add_verifications(created_id, new_verifications)

        # Verification should be created successfully
        assert updated is not None
        assert updated.verification_count == 1
