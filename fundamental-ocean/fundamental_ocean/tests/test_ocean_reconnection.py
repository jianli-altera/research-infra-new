"""
Tests for Ocean.db reconnection behavior.

This test verifies that Ocean.db properly reconnects when the underlying
database connection becomes stale or closed.

The bug (fixed in this commit):
- Ocean.db cached the Database instance after first connection
- Subsequent accesses returned the cached instance WITHOUT checking if usable
- If the connection died (network issue, timeout), queries would fail
- The fix: call connect() every time ocean.db is accessed (it's idempotent)

Run with:
    uv run pytest fundamental_ocean/tests/test_ocean_reconnection.py -v -s
"""

import pytest
from unittest.mock import patch, MagicMock

from fundamental_ocean import Ocean
from fundamental_ocean.db.database import Database


class TestOceanDbReconnection:
    """Test that Ocean.db properly reconnects on stale connections."""

    def test_ocean_db_reconnects_when_connection_closed(self, ocean):
        """
        Test that accessing ocean.db reconnects if the connection is closed.

        This is the core bug fix test:
        - Before fix: ocean.db would return stale connection without reconnecting
        - After fix: ocean.db calls connect() which detects closed connection and reconnects
        """
        # First access - establishes connection
        db = ocean.db
        assert db is not None
        assert db.conn is not None
        assert not db.conn.closed, "Connection should be open"

        # Simulate connection being closed (e.g., network timeout, server restart)
        db.conn.close()
        assert db.conn.closed, "Connection should now be closed"

        # Access ocean.db again - this should reconnect
        # Before the fix, this would return the stale connection
        # After the fix, connect() is called which detects and reconnects
        db2 = ocean.db

        # Verify it's the same Database instance (cached)
        assert db2 is db, "Should return the same cached Database instance"

        # But the connection should now be usable
        assert db2.conn is not None, "Connection should exist"
        assert not db2.conn.closed, "Connection should be open after reconnect"

        # Verify we can actually execute a query
        result = db2.execute("SELECT 1 as test")
        assert result == [{"test": 1}], (
            "Should be able to execute query after reconnect"
        )

    def test_ocean_db_does_not_reconnect_unnecessarily(self, ocean):
        """
        Test that ocean.db doesn't create new connections when existing one is healthy.

        The fix should be efficient - connect() returns early if connection is usable.
        """
        # First access
        db = ocean.db
        original_conn = db.conn

        # Second access - should reuse the same connection
        db2 = ocean.db
        assert db2.conn is original_conn, "Should reuse the same connection object"

    def test_ocean_db_reconnects_after_multiple_closures(self, ocean):
        """Test that reconnection works reliably across multiple close/reconnect cycles."""
        for i in range(3):
            db = ocean.db
            assert not db.conn.closed, f"Iteration {i}: Connection should be open"

            # Execute a query to verify connection works
            result = db.execute("SELECT 1 as test")
            assert result == [{"test": 1}], f"Iteration {i}: Query should work"

            # Close the connection
            db.conn.close()
            assert db.conn.closed, f"Iteration {i}: Connection should be closed"


class TestOceanDbReconnectionWithMocking:
    """
    Unit tests using mocking to verify the reconnection behavior
    without requiring a real database connection.
    """

    def test_connect_called_on_every_db_access(self):
        """
        Verify that connect() is called every time ocean.db is accessed.

        This is the key behavioral change:
        - Before: connect() only called when _database is None
        - After: connect() called on every access (it's idempotent)
        """
        with patch.object(Ocean, "__init__", lambda self, **kwargs: None):
            ocean = Ocean()
            ocean.config = MagicMock()
            ocean.profile = "default"
            ocean.profile_config = MagicMock()
            ocean.profile_config.registry.dsn = "postgresql://test"
            ocean._database = None

            # Mock the Database class with conn attribute for __del__ cleanup
            mock_db = MagicMock(spec=Database)
            mock_db.conn = None  # Prevent AttributeError in Ocean.__del__

            with patch("fundamental_ocean.core.ocean.Database", return_value=mock_db):
                with patch(
                    "fundamental_ocean.env_utils.get_environment", return_value="test"
                ):
                    with patch(
                        "fundamental_ocean.env_utils.get_schema", return_value="dev"
                    ):
                        # First access
                        _ = ocean.db
                        assert mock_db.connect.call_count == 1, (
                            "connect() should be called on first access"
                        )

                        # Second access - connect() should be called again
                        _ = ocean.db
                        assert mock_db.connect.call_count == 2, (
                            "connect() should be called on every access"
                        )

                        # Third access
                        _ = ocean.db
                        assert mock_db.connect.call_count == 3, (
                            "connect() should be called on every access"
                        )


class TestDatabaseConnectIdempotency:
    """Test that Database.connect() is idempotent (safe to call multiple times)."""

    def test_connect_returns_early_when_connection_usable(self, test_db):
        """
        Test that connect() returns early when connection is already usable.

        This ensures the fix is efficient - calling connect() repeatedly
        on a healthy connection has minimal overhead.
        """
        # Connection already established by fixture
        assert test_db.conn is not None
        assert not test_db.conn.closed

        original_conn = test_db.conn

        # Call connect() again - should return early
        test_db.connect()

        # Should be the same connection object (not reconnected)
        assert test_db.conn is original_conn, "Should keep the same connection"

    def test_connect_reconnects_when_connection_closed(self, test_db):
        """Test that connect() reconnects when connection is closed."""
        original_conn = test_db.conn

        # Close the connection
        test_db.conn.close()
        assert test_db.conn.closed

        # Call connect() - should reconnect
        test_db.connect()

        # Should be a new connection object
        assert test_db.conn is not original_conn, "Should create new connection"
        assert not test_db.conn.closed, "New connection should be open"
