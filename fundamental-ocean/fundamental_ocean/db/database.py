"""Low-level database access interface (Layer 1)."""

import logging
import time
import traceback
from contextlib import contextmanager
from typing import Any, Dict, List, Optional, Tuple

import psycopg2
import psycopg2.extras

logger = logging.getLogger(__name__)


class Database:
    """Low-level database interface for raw SQL queries.

    This is Layer 1 of the Ocean SDK - provides direct SQL access.
    """

    def __init__(
        self,
        connection_string: str,
        search_path: str = None,
        max_retries: int = 3,
        retry_delay: float = 1.0,
        connect_timeout: int = 10,
    ):
        """Initialize database connection.

        Args:
            connection_string: PostgreSQL connection string
            search_path: Optional PostgreSQL search_path to set for this connection
            max_retries: Maximum number of connection retry attempts (default: 3)
            retry_delay: Initial delay between retries in seconds (default: 1.0)
            connect_timeout: Connection timeout in seconds (default: 10)
        """
        self.connection_string = connection_string
        self.search_path = search_path
        self.conn: Optional[psycopg2.extensions.connection] = None
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        self.connect_timeout = connect_timeout

    def connect(self):
        """Connect to the database with retry logic and exponential backoff."""
        if self.conn is not None:
            return  # Already connected

        last_exception = None
        delay = self.retry_delay
        actual_attempts = 0

        for attempt in range(self.max_retries):
            actual_attempts = attempt + 1
            temp_conn = None
            try:
                # Add connect_timeout to connection string if not already present
                conn_params = self.connection_string
                # Parse connection string to check for existing connect_timeout parameter
                # Support both DSN format (postgres://...) and keyword format
                if (
                    "connect_timeout=" not in conn_params
                    and "connect-timeout=" not in conn_params
                ):
                    separator = "&" if "?" in conn_params else "?"
                    conn_params = f"{conn_params}{separator}connect_timeout={self.connect_timeout}"

                logger.debug(
                    f"Attempting database connection (attempt {attempt + 1}/{self.max_retries})"
                )
                temp_conn = psycopg2.connect(conn_params)

                # Set search_path BEFORE enabling autocommit to ensure it persists
                if self.search_path:
                    with temp_conn.cursor() as cursor:
                        cursor.execute(f"SET search_path TO {self.search_path}")
                    temp_conn.commit()

                temp_conn.autocommit = True

                # Only assign to self.conn after successful setup
                self.conn = temp_conn
                logger.info("Database connection established successfully")
                return  # Success!

            except psycopg2.OperationalError as e:
                # Close temp connection if it was created but setup failed
                if temp_conn is not None:
                    try:
                        temp_conn.close()
                    except Exception:
                        pass  # Ignore errors during cleanup

                last_exception = e
                error_msg = str(e).lower()

                # Check if it's a transient network error
                is_transient = any(
                    keyword in error_msg
                    for keyword in [
                        "network is unreachable",
                        "connection refused",
                        "timeout",
                        "could not connect",
                        "connection timed out",
                    ]
                )

                if is_transient and attempt < self.max_retries - 1:
                    logger.warning(
                        f"Transient connection error (attempt {attempt + 1}/{self.max_retries}): {e}. "
                        f"Retrying in {delay:.1f}s..."
                    )
                    time.sleep(delay)
                    # Exponential backoff
                    delay = min(delay * 2, 30)  # Cap at 30 seconds
                else:
                    # Non-transient error or final attempt
                    break

            except Exception as e:
                # Close temp connection if it was created but setup failed
                if temp_conn is not None:
                    try:
                        temp_conn.close()
                    except Exception:
                        pass  # Ignore errors during cleanup

                # Non-recoverable error
                last_exception = e
                break

        # All retries exhausted or non-recoverable error
        raise ConnectionError(
            f"Failed to connect to database after {actual_attempts} attempt(s): {last_exception}"
        )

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
