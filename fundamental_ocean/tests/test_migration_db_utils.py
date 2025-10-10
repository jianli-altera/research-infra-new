#!/usr/bin/env python3
"""
Test suite for migration database utilities.

These tests use transactions that are rolled back to ensure database state
is not permanently modified. Each test runs in isolation.
"""

import pytest
import psycopg2
from psycopg2.extras import RealDictCursor
import json
from datetime import datetime
import uuid

# TODO: Fix imports - the module fundamental_ocean.migration.verification_migration
# does not exist in the current codebase. The db_utils module was likely moved
# or refactored. Need to find the correct location of these database utilities.

pytest.skip(
    "Test file needs to be updated - module "
    "fundamental_ocean.migration.verification_migration does not exist. "
    "The db_utils functions need to be located in the current codebase.",
    allow_module_level=True
)


class TestDatabaseConnection:
    """Base class for database tests with transaction management."""

    @pytest.fixture
    def db_connection(self):
        """
        Provide a database connection with autocommit disabled.
        Each test runs in a transaction that is rolled back.
        """
        from fundamental_ocean.config import get_database_url

        conn = psycopg2.connect(get_database_url())
        conn.autocommit = False

        yield conn

        # Always rollback to ensure no test data persists
        conn.rollback()
        conn.close()

    @pytest.fixture
    def test_trace_data(self):
        """Provide test data for creating traces."""
        return {
            "trace_id": str(uuid.uuid4()),
            "agent_trace_id": str(uuid.uuid4()),
            "client_id": f"test_run_{datetime.now().strftime('%Y%m%d_%H%M%S')}_0",
            "task_id": "test_task_123",
            "benchmark_run_id": f"test_benchmark_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
        }


class TestFindTraceByClientId(TestDatabaseConnection):
    """Test the find_trace_by_client_id function."""

    def test_find_existing_trace(self, db_connection, test_trace_data):
        """Test finding a trace that exists with the correct client_id."""
        with db_connection.cursor() as cur:
            # Insert test agent_trace
            cur.execute(
                """
                INSERT INTO agent_traces (id, agent_name, trace_id, message_history, model, langgraph_trace)
                VALUES (%(agent_trace_id)s, 'test_agent', %(trace_id)s, '[]', 'test-model', %(langgraph_trace)s)
            """,
                {
                    "agent_trace_id": test_trace_data["agent_trace_id"],
                    "trace_id": test_trace_data["trace_id"],
                    "langgraph_trace": json.dumps(
                        {
                            "runs": [
                                {
                                    "metadata": {
                                        "client_id": test_trace_data["client_id"]
                                    }
                                }
                            ]
                        }
                    ),
                },
            )

            # Insert test trace
            cur.execute(
                """
                INSERT INTO traces (id, trace_type, agent_trace_id, code_execution_environment, source, metadata)
                VALUES (%(trace_id)s, 'user', %(agent_trace_id)s, 'excel', 'user', '{}')
            """,
                {
                    "trace_id": test_trace_data["trace_id"],
                    "agent_trace_id": test_trace_data["agent_trace_id"],
                },
            )

        # Test the function
        result = db_utils.find_trace_by_client_id(
            db_connection, test_trace_data["client_id"]
        )

        assert result is not None
        assert result["id"] == test_trace_data["trace_id"]
        assert result["source"] == "user"
        assert result["code_execution_environment"] == "excel"

    def test_find_nonexistent_trace(self, db_connection):
        """Test that None is returned for a non-existent client_id."""
        result = db_utils.find_trace_by_client_id(
            db_connection, "nonexistent_client_id"
        )
        assert result is None

    def test_find_trace_wrong_environment(self, db_connection, test_trace_data):
        """Test that traces with non-excel environment are not returned."""
        with db_connection.cursor() as cur:
            # Insert test agent_trace
            cur.execute(
                """
                INSERT INTO agent_traces (id, agent_name, trace_id, message_history, model, langgraph_trace)
                VALUES (%(agent_trace_id)s, 'test_agent', %(trace_id)s, '[]', 'test-model', %(langgraph_trace)s)
            """,
                {
                    "agent_trace_id": test_trace_data["agent_trace_id"],
                    "trace_id": test_trace_data["trace_id"],
                    "langgraph_trace": json.dumps(
                        {
                            "runs": [
                                {
                                    "metadata": {
                                        "client_id": test_trace_data["client_id"]
                                    }
                                }
                            ]
                        }
                    ),
                },
            )

            # Insert trace with wrong environment
            cur.execute(
                """
                INSERT INTO traces (id, trace_type, agent_trace_id, code_execution_environment, source, metadata)
                VALUES (%(trace_id)s, 'user', %(agent_trace_id)s, 'python', 'user', '{}')
            """,
                {
                    "trace_id": test_trace_data["trace_id"],
                    "agent_trace_id": test_trace_data["agent_trace_id"],
                },
            )

        result = db_utils.find_trace_by_client_id(
            db_connection, test_trace_data["client_id"]
        )
        assert result is None

    def test_column_name_conflict_resolution(self, db_connection, test_trace_data):
        """Test that the column name conflict between traces.id and agent_traces.id is resolved."""
        with db_connection.cursor() as cur:
            # Insert test data
            cur.execute(
                """
                INSERT INTO agent_traces (id, agent_name, trace_id, message_history, model, langgraph_trace)
                VALUES (%(agent_trace_id)s, 'test_agent', %(trace_id)s, '[]', 'test-model', %(langgraph_trace)s)
            """,
                {
                    "agent_trace_id": test_trace_data["agent_trace_id"],
                    "trace_id": test_trace_data["trace_id"],
                    "langgraph_trace": json.dumps(
                        {
                            "runs": [
                                {
                                    "metadata": {
                                        "client_id": test_trace_data["client_id"]
                                    }
                                }
                            ]
                        }
                    ),
                },
            )

            cur.execute(
                """
                INSERT INTO traces (id, trace_type, agent_trace_id, code_execution_environment, source, metadata)
                VALUES (%(trace_id)s, 'user', %(agent_trace_id)s, 'excel', 'user', '{}')
            """,
                {
                    "trace_id": test_trace_data["trace_id"],
                    "agent_trace_id": test_trace_data["agent_trace_id"],
                },
            )

        result = db_utils.find_trace_by_client_id(
            db_connection, test_trace_data["client_id"]
        )

        # The important test: traces.id should be returned, not agent_traces.id
        assert result["id"] == test_trace_data["trace_id"]
        assert result["id"] != test_trace_data["agent_trace_id"]
        assert result["agent_trace_table_id"] == test_trace_data["agent_trace_id"]


class TestUpdateTraceAsBenchmark(TestDatabaseConnection):
    """Test the update_trace_as_benchmark function."""

    def test_successful_update(self, db_connection, test_trace_data):
        """Test successfully updating a trace to benchmark type."""
        with db_connection.cursor() as cur:
            # Insert a test trace
            cur.execute(
                """
                INSERT INTO traces (id, trace_type, agent_trace_id, code_execution_environment, source, metadata)
                VALUES (%(trace_id)s, 'user', %(agent_trace_id)s, 'excel', 'user', '{}')
            """,
                {
                    "trace_id": test_trace_data["trace_id"],
                    "agent_trace_id": test_trace_data["agent_trace_id"],
                },
            )

        # Update the trace
        verification_ids = ["ver_1", "ver_2", "ver_3"]
        db_utils.update_trace_as_benchmark(
            db_connection,
            test_trace_data["trace_id"],
            test_trace_data["task_id"],
            test_trace_data["benchmark_run_id"],
            verification_ids,
        )

        # Verify the update
        with db_connection.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT source, trace_type, task_id, benchmark_run_id, verification_ids
                FROM traces WHERE id = %s
            """,
                (test_trace_data["trace_id"],),
            )

            result = cur.fetchone()

            assert result["source"] == "benchmark"
            assert result["trace_type"] == "benchmark"
            assert result["task_id"] == test_trace_data["task_id"]
            assert result["benchmark_run_id"] == test_trace_data["benchmark_run_id"]
            assert result["verification_ids"] == verification_ids

    def test_update_nonexistent_trace(self, db_connection, test_trace_data):
        """Test that updating a non-existent trace doesn't raise an error."""
        # This should not raise an exception
        db_utils.update_trace_as_benchmark(
            db_connection,
            "nonexistent_trace_id",
            test_trace_data["task_id"],
            test_trace_data["benchmark_run_id"],
            [],
        )

        # Verify no rows were affected by checking cursor.rowcount
        with db_connection.cursor() as cur:
            cur.execute("""
                UPDATE traces SET source = 'benchmark' WHERE id = 'nonexistent_id'
            """)
            assert cur.rowcount == 0

    def test_constraint_validation(self, db_connection, test_trace_data):
        """Test that database constraints are respected."""
        with db_connection.cursor() as cur:
            # Insert a test trace
            cur.execute(
                """
                INSERT INTO traces (id, trace_type, agent_trace_id, code_execution_environment, source, metadata)
                VALUES (%(trace_id)s, 'user', %(agent_trace_id)s, 'excel', 'user', '{}')
            """,
                {
                    "trace_id": test_trace_data["trace_id"],
                    "agent_trace_id": test_trace_data["agent_trace_id"],
                },
            )

        # Update should work with all required fields
        db_utils.update_trace_as_benchmark(
            db_connection,
            test_trace_data["trace_id"],
            test_trace_data["task_id"],
            test_trace_data["benchmark_run_id"],
            [],
        )

        # Verify constraint is satisfied
        with db_connection.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT trace_type, task_id, benchmark_run_id
                FROM traces WHERE id = %s
            """,
                (test_trace_data["trace_id"],),
            )

            result = cur.fetchone()
            assert result["trace_type"] == "benchmark"
            assert result["task_id"] is not None
            assert result["benchmark_run_id"] is not None


class TestInsertVerifierTrace(TestDatabaseConnection):
    """Test the insert_verifier_trace function."""

    def test_insert_verifier_trace(self, db_connection):
        """Test inserting a verifier agent trace."""
        verifier_trace = AgentTrace()
        verifier_trace.agent_name = "verifier"
        verifier_trace.trace_id = "test_verification_123_verifier"
        verifier_trace.message_history = [{"role": "user", "content": "Test message"}]
        verifier_trace.model = "claude-sonnet-4-20250514"

        # Insert the trace
        trace_uuid = db_utils.insert_verifier_trace(db_connection, verifier_trace)

        assert trace_uuid is not None

        # Verify the insertion
        with db_connection.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT agent_name, trace_id, model, message_history
                FROM agent_traces WHERE id = %s
            """,
                (trace_uuid,),
            )

            result = cur.fetchone()
            assert result["agent_name"] == "verifier"
            assert result["trace_id"] == "test_verification_123_verifier"
            assert result["model"] == "claude-sonnet-4-20250514"
            assert (
                json.loads(result["message_history"]) == verifier_trace.message_history
            )


class TestInsertVerificationResult(TestDatabaseConnection):
    """Test the insert_verification_result function."""

    def test_insert_verification_result(self, db_connection, test_trace_data):
        """Test inserting a verification result."""
        # First create necessary traces
        with db_connection.cursor() as cur:
            # Create main trace
            cur.execute(
                """
                INSERT INTO traces (id, trace_type, agent_trace_id, code_execution_environment, source)
                VALUES (%(trace_id)s, 'benchmark', %(agent_trace_id)s, 'excel', 'benchmark')
            """,
                {
                    "trace_id": test_trace_data["trace_id"],
                    "agent_trace_id": test_trace_data["agent_trace_id"],
                },
            )

            # Create verifier trace
            cur.execute(
                """
                INSERT INTO agent_traces (id, agent_name, trace_id, message_history, model)
                VALUES (%(id)s, 'verifier', 'ver_trace_123', '[]', 'claude-sonnet-4-20250514')
            """,
                {"id": str(uuid.uuid4())},
            )

            verifier_trace_id = (
                cur.fetchone()[0] if cur.rowcount > 0 else str(uuid.uuid4())
            )

        # Test data
        verification = {
            "verification_id": "test_ver_123",
            "task_id": test_trace_data["task_id"],
            "type": "programmatic",
            "score": 9.5,
            "reason": "Test passed successfully",
            "output_files": ["file1.xlsx", "file2.csv"],
            "duration_ms": 1500,
            "metadata": {"test": "data"},
        }

        # Insert verification result
        db_utils.insert_verification_result(
            db_connection,
            verification,
            test_trace_data["trace_id"],
            test_trace_data["benchmark_run_id"],
            verifier_trace_id,
        )

        # Verify insertion
        with db_connection.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT * FROM verification_results 
                WHERE verification_id = %s
            """,
                (verification["verification_id"],),
            )

            result = cur.fetchone()
            assert result["trace_id"] == test_trace_data["trace_id"]
            assert result["task_id"] == test_trace_data["task_id"]
            assert result["benchmark_run_id"] == test_trace_data["benchmark_run_id"]
            assert result["score"] == 9.5
            assert result["type"] == "programmatic"


if __name__ == "__main__":
    # Run tests with pytest
    pytest.main([__file__, "-v"])
