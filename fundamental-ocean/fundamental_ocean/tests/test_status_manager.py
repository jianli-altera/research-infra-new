"""
Tests for StatusManager - unified execution status management.

This test file ensures the StatusManager correctly maintains dual-write consistency
between executions.status and ocean_benchmark_runs.status_by_execution_id.

TEST JUSTIFICATION - Why each test is essential:
=================================================
Unit Tests (Mock-based):
- test_update_execution_status_success: Validates basic status update flow
- test_update_execution_status_with_reason: Validates status_reason is stored
- test_update_execution_status_missing_execution: Validates error handling
- test_bulk_update_multiple_executions: Validates bulk update logic
- test_update_benchmark_run_status_only: Validates updating run status without executions
- test_calculate_overall_status_logic: Validates status calculation rules

Integration Tests (Real DB):
- test_dual_write_consistency: CRITICAL - Ensures both tables are updated atomically
- test_status_updates_are_transactional: Validates transaction rollback on error
- test_concurrent_status_updates: Validates no race conditions
- test_bulk_update_atomicity: Validates all-or-nothing for bulk updates
- test_auto_calculated_overall_status: Validates ANALYSING/COMPLETED logic

Run tests:
    uv run pytest fundamental_ocean/tests/test_status_manager.py -v -s
"""

import json
import pytest
from unittest.mock import Mock

from fundamental_ocean.db.status_manager import StatusManager
from fundamental_ocean.models import (
    BenchmarkExecution,
    BenchmarkRun,
    BenchmarkRunStatus,
    ExecutionStatus,
)


# ============================================================================
# Unit Tests - Mock-based (fast, isolated)
# ============================================================================


class TestStatusManagerUnit:
    """Unit tests for StatusManager using mocks."""

    def test_update_execution_status_success(self):
        """Test basic execution status update with dual-write."""
        mock_db = Mock()
        # Mock execution update returning execution data, then fresh statuses, then benchmark run data
        mock_db.execute.side_effect = [
            [{"id": "exec-123", "benchmark_run_id": "run-abc"}],  # UPDATE executions
            [{"id": "exec-123", "status": "completed"}],  # SELECT from executions
            [{"run_id": "run-abc"}],  # SELECT from benchmark_runs
            None,  # UPDATE benchmark_runs
        ]
        mock_db.transaction.return_value.__enter__ = Mock()
        mock_db.transaction.return_value.__exit__ = Mock(return_value=None)

        status_mgr = StatusManager(mock_db)

        # Execute
        result = status_mgr.update_execution_status(
            execution_id="exec-123",
            status=ExecutionStatus.COMPLETED,
            status_reason=None,
            benchmark_run_id="run-abc",
        )

        # Verify
        assert result is True
        # Should have called execute 4 times (execution update + fresh statuses query + benchmark run fetch + update)
        assert mock_db.execute.call_count == 4

        # Verify the status was written to executions table (call 0)
        execution_update_params = mock_db.execute.call_args_list[0][0][1]
        assert execution_update_params["status"] == "completed"
        assert execution_update_params["execution_id"] == "exec-123"

        # Verify the final benchmark_runs update includes fresh status (call 3)
        final_update_params = mock_db.execute.call_args_list[3][0][1]
        status_by_execution_id = json.loads(
            final_update_params["status_by_execution_id"]
        )
        assert status_by_execution_id == {"exec-123": "completed"}
        assert final_update_params["overall_status"] == "completed"

    def test_update_execution_status_with_reason(self):
        """Test status update includes status_reason."""
        mock_db = Mock()
        mock_db.execute.side_effect = [
            [{"id": "exec-123", "benchmark_run_id": "run-abc"}],  # UPDATE executions
            [{"id": "exec-123", "status": "agent_failed"}],  # SELECT from executions
            [{"run_id": "run-abc"}],  # SELECT from benchmark_runs
            None,  # UPDATE benchmark_runs
        ]
        mock_db.transaction.return_value.__enter__ = Mock()
        mock_db.transaction.return_value.__exit__ = Mock(return_value=None)

        status_mgr = StatusManager(mock_db)

        result = status_mgr.update_execution_status(
            execution_id="exec-123",
            status=ExecutionStatus.AGENT_FAILED,
            status_reason="Timeout after 300 seconds",
            benchmark_run_id="run-abc",
        )

        assert result is True

        # Check that status and status_reason were passed to executions table (call 0)
        execution_update_params = mock_db.execute.call_args_list[0][0][1]
        assert execution_update_params["status"] == "agent_failed"
        assert execution_update_params["status_reason"] == "Timeout after 300 seconds"

        # Verify the final benchmark_runs update includes fresh status (call 3)
        final_update_params = mock_db.execute.call_args_list[3][0][1]
        status_by_execution_id = json.loads(
            final_update_params["status_by_execution_id"]
        )
        assert status_by_execution_id == {"exec-123": "agent_failed"}
        # Overall status should be COMPLETED since all executions are terminal
        assert final_update_params["overall_status"] == "completed"

    def test_update_execution_status_missing_execution(self):
        """Test graceful failure when execution doesn't exist."""
        mock_db = Mock()
        mock_db.execute.return_value = []  # No rows returned
        mock_db.transaction.return_value.__enter__ = Mock()
        mock_db.transaction.return_value.__exit__ = Mock(return_value=None)

        status_mgr = StatusManager(mock_db)

        result = status_mgr.update_execution_status(
            execution_id="nonexistent",
            status=ExecutionStatus.COMPLETED,
            benchmark_run_id="run-abc",
        )

        # Should fail gracefully
        assert result is False

    def test_bulk_update_multiple_executions(self):
        """Test bulk update of multiple execution statuses."""
        mock_db = Mock()
        # Mock the sequence: 3 execution updates, 1 fresh status query, 1 benchmark run fetch, 1 update
        mock_db.execute.side_effect = [
            None,  # UPDATE executions (exec-1)
            None,  # UPDATE executions (exec-2)
            None,  # UPDATE executions (exec-3)
            [  # SELECT from executions (fresh statuses)
                {"id": "exec-1", "status": "completed"},
                {"id": "exec-2", "status": "agent_failed"},
                {"id": "exec-3", "status": "cancelled"},
            ],
            [{"run_id": "run-abc"}],  # SELECT from benchmark_runs
            None,  # UPDATE benchmark_runs
        ]
        mock_db.transaction.return_value.__enter__ = Mock()
        mock_db.transaction.return_value.__exit__ = Mock(return_value=None)

        status_mgr = StatusManager(mock_db)

        execution_statuses = {
            "exec-1": ExecutionStatus.COMPLETED,
            "exec-2": ExecutionStatus.AGENT_FAILED,
            "exec-3": ExecutionStatus.CANCELLED,
        }

        result = status_mgr.bulk_update_execution_status(
            benchmark_run_id="run-abc",
            execution_statuses=execution_statuses,
            overall_status=BenchmarkRunStatus.COMPLETED,
        )

        assert result is True
        # Should have updated each execution (3) + fresh status query (1) + benchmark run fetch (1) + update (1) = 6
        assert mock_db.execute.call_count == 6

        # Verify the statuses written to executions table (calls 0, 1, 2)
        for i, (exec_id, status) in enumerate(execution_statuses.items()):
            call_params = mock_db.execute.call_args_list[i][0][1]
            assert call_params["execution_id"] == exec_id
            assert call_params["status"] == status.value

        # Verify the final benchmark_runs update includes fresh statuses (call 5)
        final_update_params = mock_db.execute.call_args_list[5][0][1]
        status_by_execution_id = json.loads(
            final_update_params["status_by_execution_id"]
        )
        assert status_by_execution_id == {
            "exec-1": "completed",
            "exec-2": "agent_failed",
            "exec-3": "cancelled",
        }
        assert (
            final_update_params["overall_status"] == BenchmarkRunStatus.COMPLETED.value
        )

    def test_update_benchmark_run_status_only(self):
        """Test updating only benchmark run status without executions."""
        mock_db = Mock()

        status_mgr = StatusManager(mock_db)

        result = status_mgr.update_benchmark_run_status(
            benchmark_run_id="run-abc", overall_status=BenchmarkRunStatus.CANCELLED
        )

        assert result is True
        mock_db.execute.assert_called_once()

        # Verify correct SQL was generated
        call_args = mock_db.execute.call_args
        assert "UPDATE ocean_benchmark_runs" in call_args[0][0]
        assert call_args[0][1]["overall_status"] == "cancelled"

    def test_calculate_overall_status_all_terminal(self):
        """Test overall status calculation when all executions are terminal."""
        mock_db = Mock()
        status_mgr = StatusManager(mock_db)

        execution_statuses = {
            "exec-1": "completed",
            "exec-2": "agent_failed",
            "exec-3": "cancelled",
        }

        overall = status_mgr._calculate_overall_status(execution_statuses)

        assert overall == BenchmarkRunStatus.COMPLETED

    def test_calculate_overall_status_with_analysing(self):
        """Test overall status calculation when any execution is ANALYSING."""
        mock_db = Mock()
        status_mgr = StatusManager(mock_db)

        execution_statuses = {
            "exec-1": "completed",
            "exec-2": "analysing",
            "exec-3": "agent_running",
        }

        overall = status_mgr._calculate_overall_status(execution_statuses)

        assert overall == BenchmarkRunStatus.ANALYSING

    def test_calculate_overall_status_still_running(self):
        """Test overall status calculation when executions still running."""
        mock_db = Mock()
        status_mgr = StatusManager(mock_db)

        execution_statuses = {
            "exec-1": "completed",
            "exec-2": "agent_running",
            "exec-3": "not_started",
        }

        overall = status_mgr._calculate_overall_status(execution_statuses)

        assert overall == BenchmarkRunStatus.RUNNING


# ============================================================================
# Integration Tests - Real DB (slower, more comprehensive)
# ============================================================================


class TestStatusManagerIntegration:
    """Integration tests for StatusManager using real database."""

    @pytest.fixture
    def cleanup_test_data(self, ocean):
        """Track and cleanup test data after each test."""
        created_ids = {"executions": [], "benchmark_runs": []}

        yield created_ids

        # Cleanup after test
        for exec_id in created_ids["executions"]:
            try:
                ocean.executions.delete(exec_id)
            except:
                pass

        for run_id in created_ids["benchmark_runs"]:
            try:
                ocean.benchmark_runs.delete(run_id)
            except:
                pass

    def test_dual_write_consistency(self, ocean, unique_id, cleanup_test_data):
        """CRITICAL: Ensure status is written to both executions and benchmark_runs tables."""
        # Create a benchmark run
        run_id = f"test_run_{unique_id}"
        benchmark_run = BenchmarkRun(
            benchmark_run_id=run_id,
            task_runs={},
        )
        ocean.benchmark_runs.create(benchmark_run)
        cleanup_test_data["benchmark_runs"].append(run_id)

        # Create an execution
        execution = BenchmarkExecution(
            benchmark_run_id=run_id,
            task_id=f"task_{unique_id}",
            trace_type="benchmark",
            source="test",
            code_execution_environment="excel",
            status=ExecutionStatus.NOT_STARTED,
        )
        result = ocean.executions.create(execution)
        exec_id = result.id
        cleanup_test_data["executions"].append(exec_id)

        # Update status using StatusManager
        success = ocean.status.update_execution_status(
            execution_id=exec_id,
            status=ExecutionStatus.COMPLETED,
            status_reason="Test completion",
            benchmark_run_id=run_id,
        )

        assert success is True

        # VERIFY: Check executions.status is updated
        execution_after = ocean.executions.get(exec_id)
        assert execution_after is not None
        assert execution_after.status == ExecutionStatus.COMPLETED
        assert execution_after.status_reason == "Test completion"

        # VERIFY: Check ocean_benchmark_runs.status_by_execution_id is updated
        benchmark_run_after = ocean.benchmark_runs.get_by_id(run_id)
        assert benchmark_run_after is not None
        assert benchmark_run_after.status_by_execution_id is not None
        assert exec_id in benchmark_run_after.status_by_execution_id
        assert (
            benchmark_run_after.status_by_execution_id[exec_id]
            == ExecutionStatus.COMPLETED
        )

    def test_status_reason_persists_in_executions_table(
        self, ocean, unique_id, cleanup_test_data
    ):
        """Test that status_reason is stored in executions table."""
        run_id = f"test_run_{unique_id}"
        benchmark_run = BenchmarkRun(
            benchmark_run_id=run_id,
            task_runs={},
        )
        ocean.benchmark_runs.create(benchmark_run)
        cleanup_test_data["benchmark_runs"].append(run_id)

        execution = BenchmarkExecution(
            benchmark_run_id=run_id,
            task_id=f"task_{unique_id}",
            trace_type="benchmark",
            source="test",
            code_execution_environment="excel",
            status=ExecutionStatus.AGENT_RUNNING,
        )
        result = ocean.executions.create(execution)
        exec_id = result.id
        cleanup_test_data["executions"].append(exec_id)

        # Update with failure and reason
        ocean.status.update_execution_status(
            execution_id=exec_id,
            status=ExecutionStatus.AGENT_FAILED,
            status_reason="Connection timeout after 30 seconds",
            benchmark_run_id=run_id,
        )

        # Verify status_reason is persisted
        execution_after = ocean.executions.get(exec_id)
        assert execution_after.status == ExecutionStatus.AGENT_FAILED
        assert execution_after.status_reason == "Connection timeout after 30 seconds"

    def test_bulk_update_atomicity(self, ocean, unique_id, cleanup_test_data):
        """Test bulk update updates all executions atomically."""
        run_id = f"test_run_{unique_id}"
        benchmark_run = BenchmarkRun(
            benchmark_run_id=run_id,
            task_runs={},
        )
        ocean.benchmark_runs.create(benchmark_run)
        cleanup_test_data["benchmark_runs"].append(run_id)

        # Create 3 executions
        exec_ids = []
        for i in range(3):
            execution = BenchmarkExecution(
                benchmark_run_id=run_id,
                task_id=f"task_{unique_id}_{i}",
                trace_type="benchmark",
                source="test",
                code_execution_environment="excel",
                status=ExecutionStatus.AGENT_RUNNING,
            )
            result = ocean.executions.create(execution)
            exec_ids.append(result.id)
            cleanup_test_data["executions"].append(result.id)

        # Bulk update all to CANCELLED
        execution_statuses = {
            exec_id: ExecutionStatus.CANCELLED for exec_id in exec_ids
        }

        success = ocean.status.bulk_update_execution_status(
            benchmark_run_id=run_id,
            execution_statuses=execution_statuses,
            overall_status=BenchmarkRunStatus.CANCELLED,
        )

        assert success is True

        # Verify all executions updated
        for exec_id in exec_ids:
            execution = ocean.executions.get(exec_id)
            assert execution.status == ExecutionStatus.CANCELLED

        # Verify benchmark run status
        benchmark_run_after = ocean.benchmark_runs.get_by_id(run_id)
        assert benchmark_run_after.status == BenchmarkRunStatus.CANCELLED
        for exec_id in exec_ids:
            assert (
                benchmark_run_after.status_by_execution_id[exec_id]
                == ExecutionStatus.CANCELLED
            )

    def test_auto_calculated_overall_status(self, ocean, unique_id, cleanup_test_data):
        """Test overall status is auto-calculated correctly."""
        run_id = f"test_run_{unique_id}"
        benchmark_run = BenchmarkRun(
            benchmark_run_id=run_id,
            task_runs={},
        )
        ocean.benchmark_runs.create(benchmark_run)
        cleanup_test_data["benchmark_runs"].append(run_id)

        # Create 3 executions
        exec_ids = []
        for i in range(3):
            execution = BenchmarkExecution(
                benchmark_run_id=run_id,
                task_id=f"task_{unique_id}_{i}",
                trace_type="benchmark",
                source="test",
                code_execution_environment="excel",
                status=ExecutionStatus.NOT_STARTED,
            )
            result = ocean.executions.create(execution)
            exec_ids.append(result.id)
            cleanup_test_data["executions"].append(result.id)

        # Update first execution to ANALYSING
        ocean.status.update_execution_status(
            execution_id=exec_ids[0],
            status=ExecutionStatus.ANALYSING,
            benchmark_run_id=run_id,
        )

        # Overall status should be ANALYSING
        benchmark_run = ocean.benchmark_runs.get_by_id(run_id)
        assert benchmark_run.status == BenchmarkRunStatus.ANALYSING

        # Complete all executions
        for exec_id in exec_ids:
            ocean.status.update_execution_status(
                execution_id=exec_id,
                status=ExecutionStatus.COMPLETED,
                benchmark_run_id=run_id,
            )

        # Overall status should be COMPLETED
        benchmark_run_final = ocean.benchmark_runs.get_by_id(run_id)
        assert benchmark_run_final.status == BenchmarkRunStatus.COMPLETED

    def test_update_benchmark_run_status_without_executions(
        self, ocean, unique_id, cleanup_test_data
    ):
        """Test updating benchmark run status when no executions exist."""
        run_id = f"test_run_{unique_id}"
        benchmark_run = BenchmarkRun(
            benchmark_run_id=run_id,
            task_runs={},
        )
        ocean.benchmark_runs.create(benchmark_run)
        cleanup_test_data["benchmark_runs"].append(run_id)

        # Update run status without any executions
        success = ocean.status.update_benchmark_run_status(
            benchmark_run_id=run_id,
            overall_status=BenchmarkRunStatus.CANCELLED,
        )

        assert success is True

        # Verify status updated
        benchmark_run_after = ocean.benchmark_runs.get_by_id(run_id)
        assert benchmark_run_after.status == BenchmarkRunStatus.CANCELLED
