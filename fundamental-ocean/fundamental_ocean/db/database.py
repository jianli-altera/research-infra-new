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
        self._in_transaction = False  # Track if we're inside a transaction block

    def _is_connection_usable(self) -> bool:
        """Check if the current connection is usable.

        Returns:
            True if connection exists and is open, False otherwise.
        """
        if self.conn is None:
            return False
        # psycopg2 connection.closed is 0 when open, non-zero when closed
        if self.conn.closed:
            return False
        return True

    def _reset_connection(self):
        """Reset the connection state, closing any existing connection."""
        if self.conn is not None:
            try:
                if not self.conn.closed:
                    self.conn.close()
            except Exception:
                pass  # Ignore errors during cleanup
            self.conn = None

    def connect(self):
        """Connect to the database with retry logic and exponential backoff.

        If an existing connection is closed or unusable, it will be reset
        and a new connection will be established.
        """
        # Check if we have a usable connection
        if self._is_connection_usable():
            return  # Already connected and usable

        # Reset any stale connection before attempting reconnect
        if self.conn is not None:
            logger.info("Existing connection is closed/unusable, reconnecting...")
            self._reset_connection()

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
                # Use TCP keepalives to detect dead connections faster
                # - keepalives=1: Enable TCP keepalives
                # - keepalives_idle=30: Start probing after 30s of idle
                # - keepalives_interval=10: Probe every 10s
                # - keepalives_count=5: Give up after 5 failed probes (~80s total)
                # This helps detect connections dropped by firewalls/proxies
                temp_conn = psycopg2.connect(
                    conn_params,
                    keepalives=1,
                    keepalives_idle=30,
                    keepalives_interval=10,
                    keepalives_count=5,
                )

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

    def _is_retryable_error(self, error: Exception) -> bool:
        """Check if an error is retryable (connection-related).

        Args:
            error: The exception that occurred

        Returns:
            True if the error is likely due to a connection issue and retry may help.
        """
        # InterfaceError typically indicates connection issues
        if isinstance(error, psycopg2.InterfaceError):
            return True

        # OperationalError can indicate connection issues
        if isinstance(error, psycopg2.OperationalError):
            error_msg = str(error).lower()
            retryable_keywords = [
                "connection already closed",
                "connection is closed",
                "server closed the connection",
                "connection timed out",
                "network is unreachable",
                "connection refused",
                "could not connect",
                "ssl connection has been closed",
                "terminating connection",
            ]
            return any(keyword in error_msg for keyword in retryable_keywords)

        return False

    def execute(
        self, query: str, params: Optional[Tuple] = None
    ) -> List[Dict[str, Any]]:
        """Execute raw SQL query and return results as list of dicts.

        Automatically reconnects and retries on connection failures.

        Args:
            query: SQL query string
            params: Optional query parameters for parameterized queries

        Returns:
            List of dictionaries, one per row

        Raises:
            ConnectionError: If unable to establish database connection
            QueryError: If query execution fails after retries

        Example:
            results = db.execute(
                "SELECT * FROM executions WHERE benchmark_run_id = %s",
                params=("abc123",)
            )
        """
        last_exception = None

        # Determine max attempts: no retries inside transactions to preserve atomicity
        # Reconnecting mid-transaction would roll back uncommitted work and break atomicity
        # Note: max_retries is the number of retry attempts AFTER the first try
        # So total attempts = 1 (initial) + max_retries
        # Inside transactions, we only try once (no retries)
        max_attempts = 1 if self._in_transaction else (1 + self.max_retries)

        for attempt in range(max_attempts):
            # Ensure we have a usable connection
            if not self._is_connection_usable():
                self._reset_connection()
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

            except psycopg2.Error as e:
                last_exception = e

                # Don't retry inside transactions - would break atomicity
                if (
                    not self._in_transaction
                    and self._is_retryable_error(e)
                    and attempt < max_attempts - 1
                ):
                    logger.warning(
                        f"Query failed due to connection issue (attempt {attempt + 1}/{max_attempts}): {e}. "
                        f"Reconnecting and retrying..."
                    )
                    # Reset connection for next attempt
                    self._reset_connection()
                    time.sleep(self.retry_delay * (attempt + 1))  # Linear backoff
                    continue

                # Non-retryable error or final attempt
                raise QueryError(f"Query execution failed: {traceback.format_exc()}")

        # Should not reach here, but just in case
        raise QueryError(
            f"Query execution failed after {max_attempts} attempts: {last_exception}"
        )

    @contextmanager
    def transaction(self):
        """Transaction context manager for atomic operations.

        Note: Retries are disabled inside transactions to preserve atomicity.
        If a connection error occurs mid-transaction, the exception will
        propagate and the caller should retry the entire transaction.

        Example:
            with db.transaction():
                db.execute("INSERT INTO executions ...")
                db.execute("INSERT INTO verification_results ...")
                # Both commits or both rollback
        """
        # Ensure we have a usable connection
        if not self._is_connection_usable():
            self._reset_connection()
            self.connect()

        original_autocommit = self.conn.autocommit
        try:
            self.conn.autocommit = False
            self._in_transaction = True
            yield self
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise
        finally:
            self._in_transaction = False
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
