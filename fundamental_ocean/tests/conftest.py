"""
Pytest configuration and shared fixtures for migration tests.

This module provides:
- Database connection management
- Test data generators
- Mock GCS client fixtures
- Transaction isolation helpers
"""

import pytest
import psycopg2
from unittest.mock import MagicMock
import json
import uuid
from datetime import datetime
import os


@pytest.fixture(scope="session")
def database_url():
    """Get database URL from environment or config."""
    from fundamental_ocean.cli.config import get_database_url

    url = get_database_url()
    if not url:
        pytest.skip("Database URL not configured")

    return url


@pytest.fixture(scope="function")
def db_transaction(database_url):
    """
    Provide a database connection wrapped in a transaction.

    The transaction is automatically rolled back after each test,
    ensuring no test data persists in the database.
    """
    conn = psycopg2.connect(database_url)
    conn.autocommit = False

    # Begin explicit transaction
    with conn.cursor() as cur:
        cur.execute("BEGIN")

    yield conn

    # Always rollback, even if test passed
    try:
        conn.rollback()
    finally:
        conn.close()


@pytest.fixture
def mock_gcs_client():
    """Mock GCS client for testing GCS operations."""

    mock_client = MagicMock()
    mock_bucket = MagicMock()
    mock_client.bucket.return_value = mock_bucket

    # Mock blob listing
    mock_blobs = []
    mock_bucket.list_blobs.return_value = mock_blobs

    return mock_client, mock_bucket, mock_blobs


@pytest.fixture
def sample_trace_data():
    """Generate sample trace data for testing."""

    def _make_trace_data(client_id=None):
        if not client_id:
            client_id = f"test_run_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}"

        return {
            "trace_id": str(uuid.uuid4()),
            "agent_trace_id": str(uuid.uuid4()),
            "client_id": client_id,
            "agent_name": "shortcut",
            "model": "gpt-4",
            "code_execution_environment": "excel",
            "source": "user",
            "trace_type": "user",
            "started_at": datetime.now().isoformat(),
            "metadata": {"test": True, "created_by": "pytest"},
            "langgraph_trace": {
                "runs": [
                    {
                        "metadata": {"client_id": client_id},
                        "run_id": str(uuid.uuid4()),
                        "status": "completed",
                    }
                ]
            },
            "message_history": [
                {"role": "user", "content": "Test message"},
                {"role": "assistant", "content": "Test response"},
            ],
        }

    return _make_trace_data


@pytest.fixture
def sample_verification_data():
    """Generate sample verification result data."""

    def _make_verification(verification_id=None, score=10):
        if not verification_id:
            verification_id = f"ver_{uuid.uuid4().hex[:12]}"

        return {
            "verification_id": verification_id,
            "task_id": f"task_{uuid.uuid4().hex[:8]}",
            "type": "agent",
            "score": score,
            "reason": "Test verification",
            "output_files": [f"gs://test-bucket/outputs/{verification_id}/output.xlsx"],
            "conversation_parts": [
                {"role": "user", "content": "Verify this output"},
                {"role": "assistant", "content": f"Score: {score}/10"},
            ],
            "duration_ms": 1500,
            "metadata": {"test": True, "timestamp": datetime.now().isoformat()},
        }

    return _make_verification


@pytest.fixture
def insert_test_trace(db_transaction, sample_trace_data):
    """Helper to insert test traces into the database."""

    def _insert_trace(trace_data=None):
        if not trace_data:
            trace_data = sample_trace_data()

        with db_transaction.cursor() as cur:
            # Insert agent_trace first
            cur.execute(
                """
                INSERT INTO agent_traces (
                    id, agent_name, trace_id, message_history, 
                    model, langgraph_trace, tools
                )
                VALUES (
                    %(agent_trace_id)s, %(agent_name)s, %(trace_id)s, 
                    %(message_history)s, %(model)s, %(langgraph_trace)s, NULL
                )
            """,
                {
                    "agent_trace_id": trace_data["agent_trace_id"],
                    "agent_name": trace_data["agent_name"],
                    "trace_id": trace_data["trace_id"],
                    "message_history": json.dumps(trace_data["message_history"]),
                    "model": trace_data["model"],
                    "langgraph_trace": json.dumps(trace_data["langgraph_trace"]),
                },
            )

            # Insert trace
            cur.execute(
                """
                INSERT INTO traces (
                    id, trace_type, agent_trace_id, code_execution_environment,
                    source, metadata, started_at
                )
                VALUES (
                    %(trace_id)s, %(trace_type)s, %(agent_trace_id)s, 
                    %(code_execution_environment)s, %(source)s, %(metadata)s,
                    %(started_at)s
                )
            """,
                {
                    "trace_id": trace_data["trace_id"],
                    "trace_type": trace_data["trace_type"],
                    "agent_trace_id": trace_data["agent_trace_id"],
                    "code_execution_environment": trace_data[
                        "code_execution_environment"
                    ],
                    "source": trace_data["source"],
                    "metadata": json.dumps(trace_data["metadata"]),
                    "started_at": trace_data.get("started_at"),
                },
            )

        return trace_data

    return _insert_trace


@pytest.fixture
def mock_gcs_benchmark_structure():
    """Mock a complete benchmark structure in GCS."""
    benchmark_id = f"test_benchmark_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

    structure = {
        "benchmark_id": benchmark_id,
        "folder": f"benchmark_runs/{benchmark_id}",
        "tasks": [
            {
                "task_id": "task_123",
                "task_name": "TestTask",
                "runs": [
                    {
                        "run_id": f"run_{uuid.uuid4().hex[:8]}",
                        "folder": f"benchmark_runs/{benchmark_id}/TestTask/run_0",
                        "metadata": {
                            "run_id": f"test_run_{datetime.now().strftime('%Y%m%d_%H%M%S')}_0",
                            "task_id": "task_123",
                            "benchmark_id": benchmark_id,
                            "status": "SUCCESS",
                        },
                        "verifications": [
                            {"verification_id": "ver_001", "score": 10, "type": "agent"}
                        ],
                    }
                ],
            }
        ],
    }

    return structure


# Test environment setup
def pytest_configure(config):
    """Configure pytest environment."""
    # Ensure we're using test database
    if "TEST" not in os.environ.get("DATABASE_URL", ""):
        import warnings

        warnings.warn(
            "Tests are not using a test database. "
            "Set DATABASE_URL to point to a test database to avoid data corruption."
        )


# Markers for different test types
def pytest_collection_modifyitems(config, items):
    """Add markers to test items."""
    for item in items:
        # Mark database tests
        if "db_transaction" in item.fixturenames:
            item.add_marker(pytest.mark.database)

        # Mark integration tests
        if "integration" in item.nodeid:
            item.add_marker(pytest.mark.integration)

        # Mark unit tests
        if "test_migration_db_utils" in item.nodeid:
            item.add_marker(pytest.mark.unit)
