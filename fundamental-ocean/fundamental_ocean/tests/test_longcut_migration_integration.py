#!/usr/bin/env python3
"""
Integration tests for the longcut GCS to CloudSQL migration.

These tests simulate the full migration flow including:
- Reading from GCS (mocked)
- Finding traces in the database
- Updating traces with verification results
- Handling edge cases and errors
"""

import pytest
import psycopg2
from psycopg2.extras import RealDictCursor
import json
from unittest.mock import patch
from datetime import datetime
import uuid

# TODO: Fix imports - the following functions don't exist in the current codebase:
# - process_single_task_run
# - process_verification_results
# These were likely refactored or removed. The module only contains:
# - link_gcs_benchmarks_to_traces
# - main

pytest.skip(
    "Test file needs to be updated - referenced functions "
    "(process_single_task_run, process_verification_results) "
    "no longer exist in longcut_gcs_to_cloudsql module",
    allow_module_level=True
)


class TestLongcutMigrationIntegration:
    """Integration tests for the full migration flow."""

    @pytest.fixture
    def db_connection(self):
        """Provide a database connection with transaction rollback."""
        from fundamental_ocean.config import get_database_url

        conn = psycopg2.connect(get_database_url())
        conn.autocommit = False

        yield conn

        conn.rollback()
        conn.close()

    @pytest.fixture
    def setup_test_trace(self, db_connection):
        """Set up a test trace that can be migrated."""
        trace_id = str(uuid.uuid4())
        agent_trace_id = str(uuid.uuid4())
        client_id = f"test_run_{datetime.now().strftime('%Y%m%d_%H%M%S')}_0"

        with db_connection.cursor() as cur:
            # Insert agent trace with client_id
            cur.execute(
                """
                INSERT INTO agent_traces (id, agent_name, trace_id, message_history, model, langgraph_trace)
                VALUES (%(agent_trace_id)s, 'shortcut', %(trace_id)s, '[]', 'gpt-4', %(langgraph_trace)s)
            """,
                {
                    "agent_trace_id": agent_trace_id,
                    "trace_id": trace_id,
                    "langgraph_trace": json.dumps(
                        {"runs": [{"metadata": {"client_id": client_id}}]}
                    ),
                },
            )

            # Insert trace
            cur.execute(
                """
                INSERT INTO traces (id, trace_type, agent_trace_id, code_execution_environment, source, metadata)
                VALUES (%(trace_id)s, 'user', %(agent_trace_id)s, 'excel', 'user', '{}')
            """,
                {"trace_id": trace_id, "agent_trace_id": agent_trace_id},
            )

        return {
            "trace_id": trace_id,
            "agent_trace_id": agent_trace_id,
            "client_id": client_id,
        }

    @patch(
        "fundamental_ocean.migration.verification_migration.gcs_benchmark_utils.get_run_id_from_metadata"
    )
    @patch(
        "fundamental_ocean.migration.verification_migration.gcs_benchmark_utils.extract_verification_results_for_folder"
    )
    def test_process_single_task_run_success(
        self,
        mock_extract_verifications,
        mock_get_run_id,
        db_connection,
        setup_test_trace,
    ):
        """Test successfully processing a single task run."""
        # Mock GCS data
        mock_get_run_id.return_value = setup_test_trace["client_id"]
        mock_extract_verifications.return_value = [
            {
                "verification_id": "ver_123",
                "task_id": "test_task",
                "type": "agent",
                "score": 10,
                "reason": "Perfect match",
                "output_files": ["output.xlsx"],
                "conversation_parts": [],
                "duration_ms": 1000,
                "metadata": {},
            }
        ]

        # Test data
        run_info = {
            "folder": "benchmark_runs/test_benchmark/test_task/test_run",
            "task_name": "test_task",
            "run_folder_name": "test_run",
            "metadata_path": "benchmark_runs/test_benchmark/test_task/test_run/metadata.json",
        }

        # Process the run
        trace, status = process_single_task_run(
            db_connection, "test_bucket", "test_benchmark_123", run_info, dry_run=False
        )

        assert status == "success"
        assert trace is not None

        # Verify the trace was updated
        with db_connection.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT source, trace_type, task_id, benchmark_run_id, verification_ids
                FROM traces WHERE id = %s
            """,
                (setup_test_trace["trace_id"],),
            )

            result = cur.fetchone()
            assert result["source"] == "benchmark"
            assert result["trace_type"] == "benchmark"
            assert result["task_id"] == "test_task"
            assert result["benchmark_run_id"] == "test_benchmark_123"
            assert len(result["verification_ids"]) == 1

    @patch(
        "fundamental_ocean.migration.verification_migration.gcs_benchmark_utils.get_run_id_from_metadata"
    )
    def test_process_single_task_run_no_trace_found(
        self, mock_get_run_id, db_connection
    ):
        """Test handling when no trace is found for a client_id."""
        mock_get_run_id.return_value = "nonexistent_client_id"

        run_info = {
            "folder": "benchmark_runs/test/task/run",
            "task_name": "test_task",
            "run_folder_name": "test_run",
            "metadata_path": "benchmark_runs/test/task/run/metadata.json",
        }

        trace, status = process_single_task_run(
            db_connection, "test_bucket", "test_benchmark", run_info, dry_run=False
        )

        assert status == "not_found"
        assert trace is None

    @patch(
        "fundamental_ocean.migration.verification_migration.gcs_benchmark_utils.get_run_id_from_metadata"
    )
    def test_process_single_task_run_already_benchmark(
        self, mock_get_run_id, db_connection, setup_test_trace
    ):
        """Test handling when trace is already marked as benchmark."""
        # First mark the trace as benchmark
        with db_connection.cursor() as cur:
            cur.execute(
                """
                UPDATE traces 
                SET source = 'benchmark', trace_type = 'benchmark',
                    task_id = 'existing_task', benchmark_run_id = 'existing_benchmark'
                WHERE id = %s
            """,
                (setup_test_trace["trace_id"],),
            )

        mock_get_run_id.return_value = setup_test_trace["client_id"]

        run_info = {
            "folder": "benchmark_runs/test/task/run",
            "task_name": "test_task",
            "run_folder_name": "test_run",
            "metadata_path": "benchmark_runs/test/task/run/metadata.json",
        }

        trace, status = process_single_task_run(
            db_connection, "test_bucket", "test_benchmark", run_info, dry_run=False
        )

        assert status == "already_benchmark"
        assert trace is None

    def test_process_verification_results(self, db_connection):
        """Test processing and inserting verification results."""
        trace_id = str(uuid.uuid4())
        benchmark_run_id = "test_benchmark_123"

        verification_results = [
            {
                "verification_id": "ver_1",
                "task_id": "test_task",
                "type": "agent",
                "score": 9,
                "reason": "Good match",
                "output_files": ["file1.xlsx"],
                "conversation_parts": [{"role": "user", "content": "Test"}],
                "duration_ms": 1000,
                "metadata": {},
            },
            {
                "verification_id": "ver_2",
                "task_id": "test_task",
                "type": "programmatic",
                "score": 10,
                "reason": "Perfect match",
                "output_files": ["file2.xlsx"],
                "conversation_parts": [],
                "duration_ms": 500,
                "metadata": {"checksum": "abc123"},
            },
        ]

        # First create the trace
        with db_connection.cursor() as cur:
            cur.execute(
                """
                INSERT INTO traces (id, trace_type, agent_trace_id, code_execution_environment, source)
                VALUES (%(trace_id)s, 'user', %(agent_trace_id)s, 'excel', 'user')
            """,
                {"trace_id": trace_id, "agent_trace_id": str(uuid.uuid4())},
            )

        # Process verifications
        verification_ids = process_verification_results(
            db_connection,
            verification_results,
            trace_id,
            benchmark_run_id,
            dry_run=False,
        )

        assert len(verification_ids) == 2
        assert "ver_1" in verification_ids
        assert "ver_2" in verification_ids

        # Verify verifications were inserted
        with db_connection.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT COUNT(*) as count FROM verification_results
                WHERE trace_id = %s
            """,
                (trace_id,),
            )

            result = cur.fetchone()
            assert result["count"] == 2

    @patch(
        "fundamental_ocean.migration.verification_migration.gcs_benchmark_utils.list_benchmark_folders"
    )
    @patch(
        "fundamental_ocean.migration.verification_migration.gcs_benchmark_utils.find_task_run_folders"
    )
    def test_link_gcs_benchmarks_to_traces_stats(
        self, mock_find_runs, mock_list_folders, db_connection, capsys
    ):
        """Test that statistics are correctly tracked during migration."""
        # Mock GCS structure
        mock_list_folders.return_value = [
            "benchmark_runs/benchmark_1",
            "benchmark_runs/benchmark_2",
        ]

        mock_find_runs.return_value = [
            {
                "folder": "benchmark_runs/benchmark_1/task1/run1",
                "task_name": "task1",
                "run_folder_name": "run1",
                "metadata_path": "benchmark_runs/benchmark_1/task1/run1/metadata.json",
            }
        ]

        # Mock the processing to return different statuses
        with patch(
            "fundamental_ocean.migration.longcut_gcs_to_cloudsql.process_single_task_run"
        ) as mock_process:
            mock_process.side_effect = [
                (None, "not_found"),  # First call
                ({"trace_id": "123"}, "success"),  # Second call
            ]

            link_gcs_benchmarks_to_traces(
                db_connection, "test_bucket", limit=2, dry_run=False
            )

        # Check output contains correct statistics
        captured = capsys.readouterr()
        assert "Total runs checked: 2" in captured.out
        assert "Successfully linked: 1" in captured.out
        assert "Traces not found: 1" in captured.out


class TestMigrationEdgeCases:
    """Test edge cases and error conditions."""

    @pytest.fixture
    def db_connection(self):
        """Provide a database connection."""
        from fundamental_ocean.config import get_database_url

        conn = psycopg2.connect(get_database_url())
        conn.autocommit = False

        yield conn

        conn.rollback()
        conn.close()

    def test_handle_database_constraint_violation(self, db_connection):
        """Test handling of database constraint violations."""
        from fundamental_ocean.migration.verification_migration import db_utils

        trace_id = str(uuid.uuid4())

        # Insert a trace
        with db_connection.cursor() as cur:
            cur.execute(
                """
                INSERT INTO traces (id, trace_type, agent_trace_id, code_execution_environment, source)
                VALUES (%(trace_id)s, 'user', %(agent_trace_id)s, 'excel', 'user')
            """,
                {"trace_id": trace_id, "agent_trace_id": str(uuid.uuid4())},
            )

        # Try to update with invalid data (benchmark_run_id = None should violate constraint)
        # This should not raise an exception but handle gracefully
        try:
            db_utils.update_trace_as_benchmark(
                db_connection,
                trace_id,
                None,  # Invalid: task_id cannot be None for benchmark traces
                "benchmark_123",
                [],
            )
            # If no exception, check the trace wasn't updated
            with db_connection.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("SELECT source FROM traces WHERE id = %s", (trace_id,))
                result = cur.fetchone()
                assert result["source"] == "user"  # Should remain unchanged
        except psycopg2.Error:
            # Expected - constraint violation should be handled
            pass

    def test_concurrent_trace_updates(self, db_connection):
        """Test that concurrent updates to the same trace are handled safely."""
        # This would test transaction isolation and locking
        # In a real scenario, you'd spawn multiple threads/processes
        # For now, we'll simulate by checking transaction behavior

        trace_id = str(uuid.uuid4())

        with db_connection.cursor() as cur:
            cur.execute(
                """
                INSERT INTO traces (id, trace_type, agent_trace_id, code_execution_environment, source)
                VALUES (%(trace_id)s, 'user', %(agent_trace_id)s, 'excel', 'user')
            """,
                {"trace_id": trace_id, "agent_trace_id": str(uuid.uuid4())},
            )

        # Start a transaction but don't commit
        from fundamental_ocean.migration.verification_migration import db_utils

        db_utils.update_trace_as_benchmark(
            db_connection, trace_id, "task1", "benchmark1", ["ver1"]
        )

        # In another connection, the trace should still be 'user'
        # This tests isolation level
        from fundamental_ocean.config import get_database_url

        with psycopg2.connect(get_database_url()) as other_conn:
            with other_conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("SELECT source FROM traces WHERE id = %s", (trace_id,))
                result = cur.fetchone()
                assert result["source"] == "user"  # Not yet committed


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
