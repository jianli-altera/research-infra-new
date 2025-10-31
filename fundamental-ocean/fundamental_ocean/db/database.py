"""Low-level database access interface (Layer 1)."""

import traceback
from contextlib import contextmanager
from typing import Any, Dict, List, Optional, Tuple

import psycopg2
import psycopg2.extras


class Database:
    """Low-level database interface for raw SQL queries.

    This is Layer 1 of the Ocean SDK - provides direct SQL access.
    """

    def __init__(self, connection_string: str, search_path: str = None):
        """Initialize database connection.

        Args:
            connection_string: PostgreSQL connection string
            search_path: Optional PostgreSQL search_path to set for this connection
        """
        self.connection_string = connection_string
        self.search_path = search_path
        self.conn: Optional[psycopg2.extensions.connection] = None

    def connect(self):
        """Connect to the database."""
        if self.conn is not None:
            return  # Already connected

        try:
            self.conn = psycopg2.connect(self.connection_string)

            # Set search_path BEFORE enabling autocommit to ensure it persists
            if self.search_path:
                with self.conn.cursor() as cursor:
                    cursor.execute(f"SET search_path TO {self.search_path}")
                self.conn.commit()

            self.conn.autocommit = True
        except Exception as e:
            raise ConnectionError(f"Failed to connect to database: {e}")

    def disconnect(self):
        """Disconnect from the database."""
        if self.conn:
            self.conn.close()
            self.conn = None

    def execute(
        self, query: str, params: Optional[Tuple] = None
    ) -> List[Dict[str, Any]]:
        """Execute raw SQL query and return results as list of dicts.

        Args:
            query: SQL query string
            params: Optional query parameters for parameterized queries

        Returns:
            List of dictionaries, one per row

        Raises:
            ConnectionError: If not connected to database
            QueryError: If query execution fails

        Example:
            results = db.execute(
                "SELECT * FROM executions WHERE benchmark_run_id = %s",
                params=("abc123",)
            )
        """
        if self.conn is None:
            self.connect()

        try:
            with self.conn.cursor(
                cursor_factory=psycopg2.extras.RealDictCursor
            ) as cursor:
                cursor.execute(query, params)

                # Handle queries that don't return results (INSERT, UPDATE, etc.)
                if cursor.description is None:
                    return []

                results = cursor.fetchall()
                # Convert RealDictRow to regular dicts
                return [dict(row) for row in results]

        except psycopg2.Error:
            raise QueryError(f"Query execution failed: {traceback.format_exc()}")

    @contextmanager
    def transaction(self):
        """Transaction context manager for atomic operations.

        Example:
            with db.transaction():
                db.execute("INSERT INTO executions ...")
                db.execute("INSERT INTO verification_results ...")
                # Both commits or both rollback
        """
        if self.conn is None:
            self.connect()

        original_autocommit = self.conn.autocommit
        try:
            self.conn.autocommit = False
            yield self
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise
        finally:
            self.conn.autocommit = original_autocommit

    def __enter__(self):
        """Context manager entry."""
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.disconnect()


class ConnectionError(Exception):
    """Database connection errors."""

    pass


class QueryError(Exception):
    """Query execution errors."""

    pass
