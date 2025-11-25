"""Tests for benchmark_runs database queries."""

import pytest
from unittest.mock import Mock, patch
from datetime import datetime
import json

from fundamental_ocean.db.benchmark_runs import BenchmarkRunQueries
from fundamental_ocean.models import BenchmarkRun, BenchmarkRunStatus, ExecutionStatus


class TestBenchmarkRunQueries:
    """Test BenchmarkRunQueries class."""

    def test_get_distinct_creators_success(self):
        """Test get_distinct_creators returns unique usernames."""
        mock_db = Mock()
        mock_db.execute.return_value = [
            {"created_by": "alice"},
            {"created_by": "bob"},
            {"created_by": "charlie"},
        ]

        queries = BenchmarkRunQueries(mock_db)
        creators = queries.get_distinct_creators()

        assert creators == ["alice", "bob", "charlie"]
        mock_db.execute.assert_called_once()

    def test_get_distinct_creators_with_nulls(self):
        """Test get_distinct_creators filters out null values."""
        mock_db = Mock()
        mock_db.execute.return_value = [
            {"created_by": "alice"},
            {"created_by": None},
            {"created_by": "bob"},
        ]

        queries = BenchmarkRunQueries(mock_db)
        creators = queries.get_distinct_creators()

        assert creators == ["alice", "bob"]

    def test_get_distinct_creators_exception(self):
        """Test get_distinct_creators handles exceptions."""
        mock_db = Mock()
        mock_db.execute.side_effect = Exception("Database error")

        queries = BenchmarkRunQueries(mock_db)
        creators = queries.get_distinct_creators()

        assert creators == []

    def test_get_distinct_agent_server_urls_success(self):
        """Test get_distinct_agent_server_urls returns unique URLs."""
        mock_db = Mock()
        mock_db.execute.return_value = [
            {"agent_server_url": "https://agent1.com"},
            {"agent_server_url": "https://agent2.com"},
            {"agent_server_url": "https://agent3.com"},
        ]

        queries = BenchmarkRunQueries(mock_db)
        urls = queries.get_distinct_agent_server_urls()

        assert urls == [
            "https://agent1.com",
            "https://agent2.com",
            "https://agent3.com",
        ]
        mock_db.execute.assert_called_once()

    def test_get_distinct_agent_server_urls_with_nulls(self):
        """Test get_distinct_agent_server_urls filters out null values."""
        mock_db = Mock()
        mock_db.execute.return_value = [
            {"agent_server_url": "https://agent1.com"},
            {"agent_server_url": None},
            {"agent_server_url": "https://agent2.com"},
        ]

        queries = BenchmarkRunQueries(mock_db)
        urls = queries.get_distinct_agent_server_urls()

        assert urls == ["https://agent1.com", "https://agent2.com"]

    def test_get_distinct_agent_server_urls_exception(self):
        """Test get_distinct_agent_server_urls handles exceptions."""
        mock_db = Mock()
        mock_db.execute.side_effect = Exception("Database error")

        queries = BenchmarkRunQueries(mock_db)
        urls = queries.get_distinct_agent_server_urls()

        assert urls == []

    def test_get_recent_runs(self):
        """Test get_recent_runs calls list with correct limit."""
        mock_db = Mock()
        mock_db.execute.return_value = []

        with patch.object(BenchmarkRunQueries, "list", return_value=[]) as mock_list:
            queries = BenchmarkRunQueries(mock_db)
            queries.get_recent_runs(limit=5)

            mock_list.assert_called_once_with(limit=5)

    def test_get_running_runs(self):
        """Test get_running_runs calls list with RUNNING status."""
        mock_db = Mock()
        mock_db.execute.return_value = []

        with patch.object(BenchmarkRunQueries, "list", return_value=[]) as mock_list:
            queries = BenchmarkRunQueries(mock_db)
            queries.get_running_runs()

            mock_list.assert_called_once_with(
                status=BenchmarkRunStatus.RUNNING, limit=100
            )

    def test_get_completed_runs(self):
        """Test get_completed_runs calls list with COMPLETED status."""
        mock_db = Mock()
        mock_db.execute.return_value = []

        with patch.object(BenchmarkRunQueries, "list", return_value=[]) as mock_list:
            queries = BenchmarkRunQueries(mock_db)
            queries.get_completed_runs(limit=15)

            mock_list.assert_called_once_with(
                status=BenchmarkRunStatus.COMPLETED, limit=15
            )

    def test_delete_success(self):
        """Test delete method successfully deletes a benchmark run."""
        mock_db = Mock()
        mock_db.execute.return_value = None

        queries = BenchmarkRunQueries(mock_db)
        result = queries.delete("bench_123")

        assert result is True
        mock_db.execute.assert_called_once()
        call_args = mock_db.execute.call_args
        assert "DELETE FROM ocean_benchmark_runs" in call_args[0][0]
        assert call_args[0][1] == ("bench_123",)

    def test_delete_exception(self):
        """Test delete method handles exceptions."""
        mock_db = Mock()
        mock_db.execute.side_effect = Exception("Database error")

        queries = BenchmarkRunQueries(mock_db)
        result = queries.delete("bench_123")

        assert result is False

    def test_update_status_no_updates(self):
        """Test update_status returns True when no updates provided."""
        mock_db = Mock()

        queries = BenchmarkRunQueries(mock_db)
        result = queries.update_status("bench_123")

        assert result is True
        # No database call should be made
        mock_db.execute.assert_not_called()

    def test_update_status_with_overall_status(self):
        """Test update_status with only overall status."""
        mock_db = Mock()

        queries = BenchmarkRunQueries(mock_db)
        result = queries.update_status(
            "bench_123", overall_status=BenchmarkRunStatus.COMPLETED
        )

        assert result is True
        mock_db.execute.assert_called_once()
        call_args = mock_db.execute.call_args
        assert "UPDATE ocean_benchmark_runs" in call_args[0][0]
        assert BenchmarkRunStatus.COMPLETED in call_args[0][1]

    def test_update_status_exception(self):
        """Test update_status handles exceptions."""
        mock_db = Mock()
        mock_db.execute.side_effect = Exception("Database error")

        queries = BenchmarkRunQueries(mock_db)
        result = queries.update_status(
            "bench_123", overall_status=BenchmarkRunStatus.COMPLETED
        )

        assert result is False

    def test_create_exception_handling(self):
        """Test create method handles exceptions gracefully."""
        from fundamental_ocean.models import TaskRun, VerificationType

        mock_db = Mock()
        mock_db.execute.side_effect = Exception("Database constraint violation")

        benchmark_run = BenchmarkRun(
            benchmark_run_id="bench_123",
            task_runs={
                "task1": TaskRun(
                    task_id="task1",
                    task_repeat_count=3,
                    verifier_repeat_counts_per_task_repeat={
                        VerificationType.ACCURACY: 1
                    },
                )
            },
            agent_commit_id="abc123",
            api_url="https://api.test.com",
        )

        queries = BenchmarkRunQueries(mock_db)
        result = queries.create(benchmark_run)

        assert result is None

    def test_get_by_id_not_found(self):
        """Test get_by_id returns None when benchmark run not found."""
        mock_db = Mock()
        mock_db.execute.return_value = []

        queries = BenchmarkRunQueries(mock_db)
        result = queries.get_by_id("nonexistent_123")

        assert result is None

    def test_get_status_not_found(self):
        """Test get_status returns None when benchmark run not found."""
        mock_db = Mock()
        mock_db.execute.return_value = []

        queries = BenchmarkRunQueries(mock_db)
        result = queries.get_status("nonexistent_123")

        assert result is None

    def test_update_status_benchmark_not_found(self):
        """Test update_status when benchmark run doesn't exist."""
        mock_db = Mock()

        with patch.object(BenchmarkRunQueries, "get_by_id", return_value=None):
            queries = BenchmarkRunQueries(mock_db)
            result = queries.update_status(
                "nonexistent_123",
                execution_statuses={"exec_1": ExecutionStatus.COMPLETED},
            )

            assert result is False

    def test_update_status_auto_calculate_completed(self):
        """Test update_status auto-calculates COMPLETED when all executions terminal."""
        mock_db = Mock()
        mock_existing_run = Mock()
        mock_existing_run.status_by_execution_id = {"exec_1": ExecutionStatus.COMPLETED}

        with patch.object(
            BenchmarkRunQueries, "get_by_id", return_value=mock_existing_run
        ):
            queries = BenchmarkRunQueries(mock_db)

            # All new statuses are terminal
            execution_statuses = {
                "exec_2": ExecutionStatus.COMPLETED,
                "exec_3": ExecutionStatus.AGENT_FAILED,  # Use AGENT_FAILED instead of FAILED
            }

            result = queries.update_status(
                "bench_123", execution_statuses=execution_statuses
            )

            assert result is True
            # Verify COMPLETED status was auto-calculated
            call_args = mock_db.execute.call_args
            assert BenchmarkRunStatus.COMPLETED in call_args[0][1]
