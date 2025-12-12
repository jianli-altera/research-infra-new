#!/usr/bin/env python3
"""
Diagnostic script to reproduce and analyze database connection issues.

This script helps diagnose the "Network is unreachable" errors that occur
when Modal containers lose database connectivity and fail to reconnect.

Usage:
    # Basic connection test
    python diagnose_db_connection.py --test basic

    # Simulate idle timeout (wait N seconds then query)
    python diagnose_db_connection.py --test idle --idle-seconds 300

    # Stress test with repeated connections
    python diagnose_db_connection.py --test stress --iterations 100

    # Test connection recovery after simulated failure
    python diagnose_db_connection.py --test recovery

    # Full diagnostic report
    python diagnose_db_connection.py --test full
"""

import argparse
import logging
import os
import socket
import sys
import time
from datetime import datetime
from typing import Optional

# Add parent directories to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(
    0,
    os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
        "fundamental-ocean",
    ),
)

import psycopg2

logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s - %(levelname)s - %(name)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


class ConnectionDiagnostics:
    """Diagnostic utilities for database connections."""

    def __init__(self):
        self.results = []

    def log_result(
        self, test_name: str, success: bool, details: str, duration_ms: float = 0
    ):
        """Log a test result."""
        result = {
            "timestamp": datetime.now().isoformat(),
            "test": test_name,
            "success": success,
            "details": details,
            "duration_ms": duration_ms,
        }
        self.results.append(result)
        status = "PASS" if success else "FAIL"
        logger.info(f"[{status}] {test_name}: {details} ({duration_ms:.2f}ms)")

    def test_dns_resolution(self, host: str) -> bool:
        """Test if we can resolve the database hostname."""
        start = time.time()
        try:
            ip = socket.gethostbyname(host)
            duration = (time.time() - start) * 1000
            self.log_result(
                "DNS Resolution", True, f"Resolved {host} to {ip}", duration
            )
            return True
        except socket.gaierror as e:
            duration = (time.time() - start) * 1000
            self.log_result(
                "DNS Resolution", False, f"Failed to resolve {host}: {e}", duration
            )
            return False

    def test_tcp_connectivity(
        self, host: str, port: int = 5432, timeout: float = 10
    ) -> bool:
        """Test raw TCP connectivity to the database."""
        start = time.time()
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(timeout)
            result = sock.connect_ex((host, port))
            sock.close()
            duration = (time.time() - start) * 1000

            if result == 0:
                self.log_result(
                    "TCP Connectivity", True, f"Connected to {host}:{port}", duration
                )
                return True
            else:
                self.log_result(
                    "TCP Connectivity",
                    False,
                    f"Connection to {host}:{port} failed (errno {result})",
                    duration,
                )
                return False
        except socket.error as e:
            duration = (time.time() - start) * 1000
            self.log_result("TCP Connectivity", False, f"Socket error: {e}", duration)
            return False

    def test_psycopg2_connection(
        self, dsn: str
    ) -> tuple[bool, Optional[psycopg2.extensions.connection]]:
        """Test psycopg2 connection establishment."""
        start = time.time()
        try:
            conn = psycopg2.connect(dsn, connect_timeout=10)
            duration = (time.time() - start) * 1000
            self.log_result(
                "psycopg2 Connection", True, "Connection established", duration
            )
            return True, conn
        except psycopg2.OperationalError as e:
            duration = (time.time() - start) * 1000
            self.log_result(
                "psycopg2 Connection", False, f"OperationalError: {e}", duration
            )
            return False, None
        except Exception as e:
            duration = (time.time() - start) * 1000
            self.log_result(
                "psycopg2 Connection", False, f"Unexpected error: {e}", duration
            )
            return False, None

    def test_connection_state(self, conn: psycopg2.extensions.connection) -> dict:
        """Inspect the state of a psycopg2 connection."""
        state = {
            "closed": conn.closed,
            "status": conn.status,
            "server_version": None,
            "backend_pid": None,
            "transaction_status": None,
        }

        if not conn.closed:
            try:
                state["server_version"] = conn.server_version
                state["backend_pid"] = conn.get_backend_pid()
                state["transaction_status"] = conn.get_transaction_status()
            except Exception as e:
                state["error"] = str(e)

        logger.info(f"Connection state: {state}")
        return state

    def test_simple_query(self, conn: psycopg2.extensions.connection) -> bool:
        """Execute a simple query to test connection."""
        start = time.time()
        try:
            with conn.cursor() as cursor:
                cursor.execute("SELECT 1 as test, NOW() as server_time")
                result = cursor.fetchone()
            duration = (time.time() - start) * 1000
            self.log_result("Simple Query", True, f"Result: {result}", duration)
            return True
        except psycopg2.Error as e:
            duration = (time.time() - start) * 1000
            self.log_result("Simple Query", False, f"Query failed: {e}", duration)
            return False

    def test_connection_after_idle(
        self, conn: psycopg2.extensions.connection, idle_seconds: int
    ) -> bool:
        """Test if connection still works after being idle."""
        logger.info(f"Waiting {idle_seconds} seconds to simulate idle connection...")

        # Check state before idle
        logger.info("Connection state BEFORE idle:")
        self.test_connection_state(conn)

        # Wait
        time.sleep(idle_seconds)

        # Check state after idle
        logger.info("Connection state AFTER idle:")
        state = self.test_connection_state(conn)

        # Try to execute query
        return self.test_simple_query(conn)

    def test_ocean_connection(self) -> bool:
        """Test connection through the Ocean SDK."""
        start = time.time()
        try:
            from fundamental_ocean import Ocean

            with Ocean() as ocean:
                # This triggers lazy connection
                result = ocean.db.execute("SELECT 1 as test")
                duration = (time.time() - start) * 1000
                self.log_result(
                    "Ocean SDK Connection", True, f"Result: {result}", duration
                )
                return True
        except Exception as e:
            duration = (time.time() - start) * 1000
            self.log_result("Ocean SDK Connection", False, f"Failed: {e}", duration)
            return False

    def test_ocean_reconnection_behavior(self) -> bool:
        """Test what happens when Ocean connection fails mid-session."""
        try:
            from fundamental_ocean import Ocean

            ocean = Ocean()

            # First query - establishes connection
            logger.info("First query (establishes connection)...")
            result1 = ocean.db.execute("SELECT 1 as first_query")
            logger.info(f"First query result: {result1}")

            # Check connection state
            logger.info("Connection state after first query:")
            if ocean._database and ocean._database.conn:
                self.test_connection_state(ocean._database.conn)

                # Manually close connection to simulate network failure
                logger.info("Simulating connection failure by closing connection...")
                ocean._database.conn.close()

                logger.info("Connection state after simulated failure:")
                self.test_connection_state(ocean._database.conn)

                # Try second query - THIS IS THE KEY TEST
                # Will Ocean reconnect or fail?
                logger.info("Second query (tests reconnection behavior)...")
                start = time.time()
                try:
                    result2 = ocean.db.execute("SELECT 2 as second_query")
                    duration = (time.time() - start) * 1000
                    self.log_result(
                        "Ocean Reconnection",
                        True,
                        f"Reconnected successfully: {result2}",
                        duration,
                    )
                    return True
                except Exception as e:
                    duration = (time.time() - start) * 1000
                    self.log_result(
                        "Ocean Reconnection",
                        False,
                        f"Failed to reconnect: {type(e).__name__}: {e}",
                        duration,
                    )
                    return False
            else:
                self.log_result(
                    "Ocean Reconnection", False, "No connection established"
                )
                return False

        except Exception as e:
            self.log_result("Ocean Reconnection", False, f"Test setup failed: {e}")
            return False

    def test_database_class_reconnection(self, dsn: str) -> bool:
        """Test Database class reconnection behavior directly."""
        try:
            from fundamental_ocean.db.database import Database

            db = Database(dsn, max_retries=3, retry_delay=1.0)

            # First connection
            logger.info("Establishing initial connection...")
            db.connect()
            logger.info(f"Connection established: conn={db.conn is not None}")

            if db.conn:
                logger.info("Connection state:")
                self.test_connection_state(db.conn)

                # Execute first query
                result1 = db.execute("SELECT 'first' as query")
                logger.info(f"First query result: {result1}")

                # Simulate connection failure
                logger.info("Simulating connection failure...")
                db.conn.close()
                logger.info(f"After close - conn.closed={db.conn.closed}")

                # Key question: Is db.conn still set?
                logger.info(f"db.conn is None: {db.conn is None}")
                logger.info(f"db.conn: {db.conn}")

                # Try second query
                logger.info("Attempting second query...")
                start = time.time()
                try:
                    result2 = db.execute("SELECT 'second' as query")
                    duration = (time.time() - start) * 1000
                    self.log_result(
                        "Database Reconnection",
                        True,
                        f"Query succeeded: {result2}",
                        duration,
                    )
                    return True
                except Exception as e:
                    duration = (time.time() - start) * 1000
                    self.log_result(
                        "Database Reconnection",
                        False,
                        f"Query failed: {type(e).__name__}: {e}",
                        duration,
                    )

                    # Diagnose WHY it failed
                    logger.info("Diagnosing failure...")
                    logger.info(f"  db.conn is None: {db.conn is None}")
                    if db.conn:
                        logger.info(f"  db.conn.closed: {db.conn.closed}")

                    return False

            return False

        except Exception as e:
            self.log_result("Database Reconnection", False, f"Test setup failed: {e}")
            return False

    def print_summary(self):
        """Print a summary of all test results."""
        print("\n" + "=" * 60)
        print("DIAGNOSTIC SUMMARY")
        print("=" * 60)

        passed = sum(1 for r in self.results if r["success"])
        failed = sum(1 for r in self.results if not r["success"])

        print(f"\nTotal tests: {len(self.results)}")
        print(f"Passed: {passed}")
        print(f"Failed: {failed}")

        if failed > 0:
            print("\nFailed tests:")
            for r in self.results:
                if not r["success"]:
                    print(f"  - {r['test']}: {r['details']}")

        print("\n" + "=" * 60)


def get_database_config():
    """Get database configuration from environment or config."""
    # Try to get from fundamental_ocean config
    try:
        from fundamental_ocean.config import get_database_url

        dsn = get_database_url()
        logger.info(f"Got DSN from fundamental_ocean config")
        return dsn
    except Exception as e:
        logger.warning(f"Could not get DSN from config: {e}")

    # Fall back to environment variable
    dsn = os.environ.get("DATABASE_URL")
    if dsn:
        logger.info("Got DSN from DATABASE_URL environment variable")
        return dsn

    raise ValueError(
        "No database configuration found. Set DATABASE_URL or configure fundamental_ocean."
    )


def extract_host_from_dsn(dsn: str) -> tuple[str, int]:
    """Extract host and port from a PostgreSQL DSN."""
    import re

    # Handle postgres:// URLs
    match = re.search(r"@([^:/]+)(?::(\d+))?/", dsn)
    if match:
        host = match.group(1)
        port = int(match.group(2)) if match.group(2) else 5432
        return host, port

    # Handle keyword format
    host_match = re.search(r"host=([^\s]+)", dsn)
    port_match = re.search(r"port=(\d+)", dsn)
    if host_match:
        host = host_match.group(1)
        port = int(port_match.group(1)) if port_match else 5432
        return host, port

    raise ValueError(f"Could not extract host from DSN")


def run_basic_test(diag: ConnectionDiagnostics, dsn: str, host: str, port: int):
    """Run basic connectivity tests."""
    print("\n--- BASIC CONNECTIVITY TESTS ---\n")

    diag.test_dns_resolution(host)
    diag.test_tcp_connectivity(host, port)

    success, conn = diag.test_psycopg2_connection(dsn)
    if success and conn:
        diag.test_connection_state(conn)
        diag.test_simple_query(conn)
        conn.close()


def run_idle_test(diag: ConnectionDiagnostics, dsn: str, idle_seconds: int):
    """Run idle connection test."""
    print(f"\n--- IDLE CONNECTION TEST ({idle_seconds}s) ---\n")

    success, conn = diag.test_psycopg2_connection(dsn)
    if success and conn:
        diag.test_connection_after_idle(conn, idle_seconds)
        conn.close()


def run_recovery_test(diag: ConnectionDiagnostics, dsn: str):
    """Run connection recovery tests."""
    print("\n--- CONNECTION RECOVERY TESTS ---\n")

    print("\n1. Testing Database class reconnection behavior:")
    diag.test_database_class_reconnection(dsn)

    print("\n2. Testing Ocean SDK reconnection behavior:")
    diag.test_ocean_reconnection_behavior()


def run_stress_test(diag: ConnectionDiagnostics, dsn: str, iterations: int):
    """Run stress test with multiple connections."""
    print(f"\n--- STRESS TEST ({iterations} iterations) ---\n")

    failures = 0
    for i in range(iterations):
        success, conn = diag.test_psycopg2_connection(dsn)
        if success and conn:
            if not diag.test_simple_query(conn):
                failures += 1
            conn.close()
        else:
            failures += 1

        if (i + 1) % 10 == 0:
            logger.info(
                f"Completed {i + 1}/{iterations} iterations, {failures} failures"
            )

    print(f"\nStress test complete: {failures}/{iterations} failures")


def run_full_diagnostic(diag: ConnectionDiagnostics, dsn: str, host: str, port: int):
    """Run full diagnostic suite."""
    print("\n" + "=" * 60)
    print("FULL DIAGNOSTIC SUITE")
    print("=" * 60)

    run_basic_test(diag, dsn, host, port)
    run_recovery_test(diag, dsn)
    run_idle_test(diag, dsn, 5)  # Short idle for full test


def main():
    parser = argparse.ArgumentParser(description="Database connection diagnostics")
    parser.add_argument(
        "--test",
        choices=["basic", "idle", "recovery", "stress", "full"],
        default="basic",
        help="Type of test to run",
    )
    parser.add_argument(
        "--idle-seconds",
        type=int,
        default=60,
        help="Seconds to wait for idle test (default: 60)",
    )
    parser.add_argument(
        "--iterations",
        type=int,
        default=100,
        help="Number of iterations for stress test (default: 100)",
    )
    parser.add_argument(
        "--dsn",
        help="Database connection string (overrides config)",
    )

    args = parser.parse_args()

    diag = ConnectionDiagnostics()

    try:
        dsn = args.dsn or get_database_config()
        host, port = extract_host_from_dsn(dsn)
        logger.info(f"Database host: {host}:{port}")
    except Exception as e:
        logger.error(f"Failed to get database configuration: {e}")
        sys.exit(1)

    try:
        if args.test == "basic":
            run_basic_test(diag, dsn, host, port)
        elif args.test == "idle":
            run_idle_test(diag, dsn, args.idle_seconds)
        elif args.test == "recovery":
            run_recovery_test(diag, dsn)
        elif args.test == "stress":
            run_stress_test(diag, dsn, args.iterations)
        elif args.test == "full":
            run_full_diagnostic(diag, dsn, host, port)
    except KeyboardInterrupt:
        print("\n\nInterrupted by user")
    finally:
        diag.print_summary()


if __name__ == "__main__":
    main()
