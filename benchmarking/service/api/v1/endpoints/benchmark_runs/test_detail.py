"""Tests for benchmark run detail endpoint helpers."""

import pytest
from benchmarking.service.api.v1.endpoints.benchmark_runs.helpers import (
    compute_missing_execution_status,
)
from benchmarking.service.api.v1.endpoints.benchmark_runs.detail import (
    compute_task_status,
    aggregate_run_level_execution_summary,
)
from fundamental_ocean.models import BenchmarkRunStatus, ExecutionStatus


class TestComputeMissingExecutionStatus:
    """Tests for compute_missing_execution_status helper function."""

    def test_cancelled_run_with_no_existing_cancelled(self):
        """Test that cancelled run marks missing executions as cancelled."""
        status, summary = compute_missing_execution_status(
            BenchmarkRunStatus.CANCELLED, 5, 0
        )
        assert status == ExecutionStatus.CANCELLED
        assert summary == {"cancelled": 5}

    def test_cancelled_run_with_existing_cancelled(self):
        """Test that cancelled run aggregates with existing cancelled count."""
        status, summary = compute_missing_execution_status(
            BenchmarkRunStatus.CANCELLED, 3, 2
        )
        assert status == ExecutionStatus.CANCELLED
        assert summary == {"cancelled": 5}

    def test_running_run_marks_as_not_started(self):
        """Test that running run marks missing executions as not_started."""
        status, summary = compute_missing_execution_status(
            BenchmarkRunStatus.RUNNING, 5, 0
        )
        assert status == ExecutionStatus.NOT_STARTED
        assert summary == {"not_started": 5}

    def test_completed_run_marks_as_not_started(self):
        """Test that completed run marks missing executions as not_started."""
        status, summary = compute_missing_execution_status(
            BenchmarkRunStatus.COMPLETED, 3, 0
        )
        assert status == ExecutionStatus.NOT_STARTED
        assert summary == {"not_started": 3}

    def test_none_status_marks_as_not_started(self):
        """Test that None status marks missing executions as not_started."""
        status, summary = compute_missing_execution_status(None, 2, 0)
        assert status == ExecutionStatus.NOT_STARTED
        assert summary == {"not_started": 2}

    def test_failed_status_marks_as_not_started(self):
        """Test that failed status marks missing executions as not_started."""
        status, summary = compute_missing_execution_status(
            BenchmarkRunStatus.FAILED, 4, 0
        )
        assert status == ExecutionStatus.NOT_STARTED
        assert summary == {"not_started": 4}

    def test_zero_missing_count_with_cancelled_run(self):
        """Test behaviour with zero missing count on cancelled run."""
        status, summary = compute_missing_execution_status(
            BenchmarkRunStatus.CANCELLED, 0, 0
        )
        assert status == ExecutionStatus.CANCELLED
        assert summary == {"cancelled": 0}

    def test_zero_missing_count_with_running_run(self):
        """Test behaviour with zero missing count on running run."""
        status, summary = compute_missing_execution_status(
            BenchmarkRunStatus.RUNNING, 0, 0
        )
        assert status == ExecutionStatus.NOT_STARTED
        assert summary == {"not_started": 0}

    def test_cancelled_with_existing_cancelled_ignores_not_started_count(self):
        """Test that existing_cancelled_count only applies to cancelled status."""
        # When run is not cancelled, existing_cancelled_count should not affect the result
        status, summary = compute_missing_execution_status(
            BenchmarkRunStatus.RUNNING, 5, 10
        )
        assert status == ExecutionStatus.NOT_STARTED
        assert summary == {"not_started": 5}
        # existing_cancelled_count of 10 is ignored because run is not cancelled


class TestComputeTaskStatus:
    """Tests for compute_task_status function."""

    def test_empty_statuses_returns_unknown(self):
        """Test that empty list returns 'unknown'."""
        assert compute_task_status([]) == "unknown"

    def test_all_completed_returns_completed(self):
        """Test that all completed executions return 'completed'."""
        assert (
            compute_task_status(["completed", "completed", "completed"]) == "completed"
        )

    def test_running_status_takes_priority(self):
        """Test that running status takes priority over completed."""
        assert (
            compute_task_status(["completed", "agent_running", "completed"])
            == "running"
        )
        assert compute_task_status(["completed", "verifying", "completed"]) == "running"
        assert compute_task_status(["completed", "analysing", "completed"]) == "running"

    def test_agent_failed_returns_agent_failed(self):
        """Test that agent_failed is returned when present."""
        assert compute_task_status(["completed", "agent_failed"]) == "agent_failed"

    def test_verification_failed_returns_verification_failed(self):
        """Test that verification_failed is returned when no agent failures."""
        assert (
            compute_task_status(["completed", "verification_failed"])
            == "verification_failed"
        )

    def test_agent_failed_priority_over_verification_failed(self):
        """Test that agent_failed has priority over verification_failed."""
        assert (
            compute_task_status(["agent_failed", "verification_failed"])
            == "agent_failed"
        )

    def test_running_priority_over_failures(self):
        """Test that running status has priority over failures."""
        assert (
            compute_task_status(["agent_running", "agent_failed", "completed"])
            == "running"
        )
        assert compute_task_status(["verifying", "verification_failed"]) == "running"

    def test_all_cancelled_returns_cancelled(self):
        """Test that all cancelled executions return 'cancelled'."""
        assert (
            compute_task_status(["cancelled", "cancelled", "cancelled"]) == "cancelled"
        )

    def test_mixed_with_cancelled_returns_partial(self):
        """Test that mixed statuses with cancelled return 'partial'."""
        assert compute_task_status(["completed", "cancelled"]) == "partial"
        assert compute_task_status(["completed", "completed", "cancelled"]) == "partial"

    def test_mixed_completed_and_failed_returns_partial(self):
        """Test that mixed completed and other statuses return 'partial'."""
        assert (
            compute_task_status(["completed", "completed", "not_started"]) == "partial"
        )

    def test_all_not_started_returns_not_started(self):
        """Test that all not_started executions return 'not_started'."""
        assert compute_task_status(["not_started", "not_started"]) == "not_started"


class TestAggregateRunLevelExecutionSummary:
    """Tests for aggregate_run_level_execution_summary function."""

    def test_empty_tasks_returns_empty_summary(self):
        """Test that empty task dict returns empty summary."""
        result = aggregate_run_level_execution_summary({})
        assert result == {}

    def test_single_task_returns_same_summary(self):
        """Test that single task's summary is returned unchanged."""
        tasks = {"task1": {"execution_summary": {"completed": 3, "agent_running": 1}}}
        result = aggregate_run_level_execution_summary(tasks)
        assert result == {"completed": 3, "agent_running": 1}

    def test_multiple_tasks_aggregates_correctly(self):
        """Test that multiple tasks aggregate their summaries."""
        tasks = {
            "task1": {"execution_summary": {"completed": 3, "agent_running": 1}},
            "task2": {"execution_summary": {"completed": 2, "agent_failed": 1}},
        }
        result = aggregate_run_level_execution_summary(tasks)
        assert result == {"completed": 5, "agent_running": 1, "agent_failed": 1}

    def test_missing_execution_summary_handled(self):
        """Test that tasks without execution_summary are handled gracefully."""
        tasks = {
            "task1": {"execution_summary": {"completed": 3}},
            "task2": {
                # No execution_summary key
            },
        }
        result = aggregate_run_level_execution_summary(tasks)
        assert result == {"completed": 3}

    def test_empty_execution_summary_handled(self):
        """Test that empty execution summaries don't affect aggregation."""
        tasks = {
            "task1": {"execution_summary": {"completed": 2}},
            "task2": {"execution_summary": {}},
        }
        result = aggregate_run_level_execution_summary(tasks)
        assert result == {"completed": 2}
