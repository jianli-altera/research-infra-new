"""Tests for benchmark run helper functions."""

import pytest
from benchmarking.service.api.v1.endpoints.benchmark_runs.helpers import (
    compute_missing_execution_status,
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
