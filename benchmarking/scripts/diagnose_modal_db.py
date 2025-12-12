#!/usr/bin/env python3
"""
Modal-specific database connection diagnostic.

This script runs ON Modal to diagnose connection issues in the actual
production environment with the proxy configuration.

Deploy and run with:
    modal run benchmarking/scripts/diagnose_modal_db.py::run_diagnostics
    modal run benchmarking/scripts/diagnose_modal_db.py::run_idle_test --idle-seconds 300
    modal run benchmarking/scripts/diagnose_modal_db.py::run_continuous_monitor --duration 3600
"""

import asyncio
import logging
import os
import socket
import time
from datetime import datetime

import modal

# Configure logging
logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s - %(levelname)s - %(name)s - %(message)s",
)
logger = logging.getLogger(__name__)

# Use the same image as the benchmarking service
from benchmarking.deployment.image import image

# Use create_env_secret to properly set ENV and DEPLOY_USERNAME
from fundamental_ocean.modal_utils.app_names import create_env_secret

# Create secrets - gcs_secret contains POSTGRES_PASSWORD needed for DB connection
gcs_secret = modal.Secret.from_name("googlecloud-secret")

# Combine env secret with gcs secret
secrets = create_env_secret(gcs_secret)

app = modal.App(name="db-connection-diagnostics")

# Use the same proxy as benchmarking service (shortcut workspace, staging environment)
proxy = modal.Proxy.from_name("shortcut-benchmark", environment_name="staging")


def get_db_config():
    """Get database configuration."""
    from fundamental_ocean.config import get_database_url, get_schema

    return get_database_url(), get_schema()


def test_tcp_connectivity(host: str, port: int = 5432, timeout: float = 10) -> dict:
    """Test raw TCP connectivity."""
    result = {"test": "tcp_connectivity", "host": host, "port": port}
    start = time.time()
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(timeout)
        status = sock.connect_ex((host, port))
        sock.close()
        result["duration_ms"] = (time.time() - start) * 1000
        result["success"] = status == 0
        result["error_code"] = status
    except Exception as e:
        result["duration_ms"] = (time.time() - start) * 1000
        result["success"] = False
        result["error"] = str(e)
    return result


def test_psycopg2_connection(dsn: str) -> dict:
    """Test psycopg2 connection."""
    import psycopg2

    result = {"test": "psycopg2_connection"}
    start = time.time()
    try:
        conn = psycopg2.connect(dsn, connect_timeout=10)
        result["duration_ms"] = (time.time() - start) * 1000
        result["success"] = True
        result["server_version"] = conn.server_version
        result["backend_pid"] = conn.get_backend_pid()
        conn.close()
    except psycopg2.OperationalError as e:
        result["duration_ms"] = (time.time() - start) * 1000
        result["success"] = False
        result["error"] = str(e)
        result["error_type"] = "OperationalError"
    except Exception as e:
        result["duration_ms"] = (time.time() - start) * 1000
        result["success"] = False
        result["error"] = str(e)
        result["error_type"] = type(e).__name__
    return result


def test_ocean_reconnection() -> dict:
    """Test Ocean SDK reconnection behavior - THE KEY TEST."""
    result = {"test": "ocean_reconnection"}

    try:
        from fundamental_ocean import Ocean

        ocean = Ocean()

        # First query
        logger.info("Executing first query...")
        start = time.time()
        ocean.db.execute("SELECT 1")
        result["first_query_ms"] = (time.time() - start) * 1000
        result["first_query_success"] = True

        # Record connection state
        if ocean._database and ocean._database.conn:
            result["conn_before_close"] = {
                "closed": ocean._database.conn.closed,
                "status": ocean._database.conn.status,
            }

            # Simulate connection failure
            logger.info("Simulating connection failure...")
            ocean._database.conn.close()

            result["conn_after_close"] = {
                "closed": ocean._database.conn.closed,
                "conn_is_none": ocean._database.conn is None,
            }

            # Try second query - does it reconnect?
            logger.info("Executing second query (reconnection test)...")
            start = time.time()
            try:
                ocean.db.execute("SELECT 2")
                result["second_query_ms"] = (time.time() - start) * 1000
                result["second_query_success"] = True
                result["reconnected"] = True
            except Exception as e:
                result["second_query_ms"] = (time.time() - start) * 1000
                result["second_query_success"] = False
                result["reconnected"] = False
                result["second_query_error"] = str(e)
                result["second_query_error_type"] = type(e).__name__

        result["success"] = result.get("reconnected", False)

    except Exception as e:
        result["success"] = False
        result["error"] = str(e)
        result["error_type"] = type(e).__name__

    return result


def test_connection_after_idle(idle_seconds: int) -> dict:
    """Test connection after idle period."""
    import psycopg2

    result = {"test": "connection_after_idle", "idle_seconds": idle_seconds}

    try:
        dsn, schema = get_db_config()

        # Establish connection
        logger.info("Establishing connection...")
        conn = psycopg2.connect(dsn, connect_timeout=10)

        result["initial_connection"] = {
            "success": True,
            "backend_pid": conn.get_backend_pid(),
        }

        # Execute initial query
        logger.info("Executing initial query...")
        with conn.cursor() as cur:
            cur.execute("SELECT 1")

        # Wait
        logger.info(f"Waiting {idle_seconds} seconds...")
        for i in range(idle_seconds):
            if i % 60 == 0:
                logger.info(f"  {i}/{idle_seconds} seconds elapsed...")
            time.sleep(1)

        # Check connection state after idle
        result["after_idle"] = {
            "closed_flag": conn.closed,
        }

        # Try query after idle
        logger.info("Executing query after idle...")
        start = time.time()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT 2")
            result["after_idle"]["query_success"] = True
            result["after_idle"]["query_ms"] = (time.time() - start) * 1000
        except Exception as e:
            result["after_idle"]["query_success"] = False
            result["after_idle"]["query_ms"] = (time.time() - start) * 1000
            result["after_idle"]["query_error"] = str(e)
            result["after_idle"]["query_error_type"] = type(e).__name__

        conn.close()
        result["success"] = result["after_idle"].get("query_success", False)

    except Exception as e:
        result["success"] = False
        result["error"] = str(e)

    return result


async def test_asyncpg_pool() -> dict:
    """Test asyncpg connection pool behavior."""
    import asyncpg

    result = {"test": "asyncpg_pool"}

    try:
        dsn, schema = get_db_config()

        # Create pool similar to production
        logger.info("Creating asyncpg pool...")
        start = time.time()
        pool = await asyncpg.create_pool(
            dsn,
            ssl="prefer",
            min_size=2,
            max_size=5,
            command_timeout=60,
            server_settings={"search_path": f"{schema},public"},
            max_inactive_connection_lifetime=300.0,
        )
        result["pool_creation_ms"] = (time.time() - start) * 1000
        result["pool_created"] = True

        # Execute query
        logger.info("Executing query through pool...")
        start = time.time()
        async with pool.acquire() as conn:
            await conn.fetchval("SELECT 1")
        result["query_ms"] = (time.time() - start) * 1000
        result["query_success"] = True

        # Pool stats
        result["pool_stats"] = {
            "size": pool.get_size(),
            "free_size": pool.get_idle_size(),
            "min_size": pool.get_min_size(),
            "max_size": pool.get_max_size(),
        }

        await pool.close()
        result["success"] = True

    except Exception as e:
        result["success"] = False
        result["error"] = str(e)
        result["error_type"] = type(e).__name__

    return result


async def test_database_service_reconnection() -> dict:
    """Test DatabaseServiceImpl reconnection behavior - THE KEY TEST for asyncpg."""
    result = {"test": "database_service_reconnection"}

    try:
        from benchmarking.service.db.database_service import DatabaseServiceImpl, _pool
        import benchmarking.service.db.database_service as db_module

        impl = DatabaseServiceImpl()

        # Initialize pool
        logger.info("Initializing pool...")
        await impl.initialize_pool()
        result["initial_pool_created"] = db_module._pool is not None

        # Execute first operation
        logger.info("Executing first operation...")
        start = time.time()
        first_result = await impl.execute_operation(
            "execute_raw_query", {"query": "SELECT 1 as first_query"}
        )
        result["first_query_ms"] = (time.time() - start) * 1000
        result["first_query_success"] = first_result.get("success", False)

        # Simulate pool failure by closing it
        logger.info("Simulating pool failure by closing pool...")
        if db_module._pool is not None:
            await db_module._pool.close()
            result["pool_closed"] = True

            # Don't set to None - this simulates a "dead but present" pool
            result["pool_is_none_after_close"] = db_module._pool is None

        # Execute second operation - should trigger reconnection
        logger.info("Executing second operation (reconnection test)...")
        start = time.time()
        try:
            second_result = await impl.execute_operation(
                "execute_raw_query", {"query": "SELECT 2 as second_query"}
            )
            result["second_query_ms"] = (time.time() - start) * 1000
            result["second_query_success"] = second_result.get("success", False)
            result["reconnected"] = second_result.get("success", False)
            if not second_result.get("success"):
                result["second_query_error"] = second_result.get("error")
        except Exception as e:
            result["second_query_ms"] = (time.time() - start) * 1000
            result["second_query_success"] = False
            result["reconnected"] = False
            result["second_query_error"] = str(e)

        result["success"] = result.get("reconnected", False)

        # Cleanup
        await impl.close_pool()

    except Exception as e:
        result["success"] = False
        result["error"] = str(e)
        result["error_type"] = type(e).__name__

    return result


def extract_host_from_dsn(dsn: str) -> str:
    """Extract host from DSN."""
    import re

    match = re.search(r"@([^:/]+)", dsn)
    if match:
        return match.group(1)
    match = re.search(r"host=([^\s]+)", dsn)
    if match:
        return match.group(1)
    return "unknown"


@app.function(
    image=image,
    secrets=secrets,
    timeout=600,
    proxy=proxy,
)
def run_diagnostics():
    """Run full diagnostic suite on Modal."""
    results = {
        "timestamp": datetime.now().isoformat(),
        "environment": os.environ.get("ENV", "unknown"),
        "modal_task_id": os.environ.get("MODAL_TASK_ID", "unknown"),
        "tests": [],
    }

    try:
        dsn, schema = get_db_config()
        host = extract_host_from_dsn(dsn)
        results["db_host"] = host
        results["schema"] = schema

        logger.info(f"Running diagnostics for {host} (schema: {schema})")

        # 1. TCP connectivity
        logger.info("\n=== TCP Connectivity Test ===")
        results["tests"].append(test_tcp_connectivity(host))

        # 2. psycopg2 connection
        logger.info("\n=== psycopg2 Connection Test ===")
        results["tests"].append(test_psycopg2_connection(dsn))

        # 3. Ocean reconnection (THE KEY TEST for psycopg2)
        logger.info("\n=== Ocean Reconnection Test ===")
        results["tests"].append(test_ocean_reconnection())

        # 4. asyncpg pool
        logger.info("\n=== asyncpg Pool Test ===")
        results["tests"].append(asyncio.run(test_asyncpg_pool()))

        # 5. DatabaseService reconnection (THE KEY TEST for asyncpg)
        logger.info("\n=== DatabaseService Reconnection Test ===")
        results["tests"].append(asyncio.run(test_database_service_reconnection()))

    except Exception as e:
        results["error"] = str(e)

    # Print summary
    print("\n" + "=" * 60)
    print("DIAGNOSTIC RESULTS")
    print("=" * 60)

    for test in results["tests"]:
        status = "PASS" if test.get("success") else "FAIL"
        print(f"\n[{status}] {test['test']}")
        for k, v in test.items():
            if k != "test":
                print(f"  {k}: {v}")

    return results


@app.function(
    image=image,
    secrets=secrets,
    timeout=3600,  # 1 hour max
    proxy=proxy,
)
def run_idle_test(idle_seconds: int = 300):
    """Test connection behavior after idle period."""
    logger.info(f"Running idle test with {idle_seconds}s wait...")
    result = test_connection_after_idle(idle_seconds)

    print("\n" + "=" * 60)
    print(f"IDLE TEST RESULTS ({idle_seconds}s)")
    print("=" * 60)
    for k, v in result.items():
        print(f"  {k}: {v}")

    return result


@app.function(
    image=image,
    secrets=secrets,
    timeout=7200,  # 2 hours max
    proxy=proxy,
)
def run_continuous_monitor(duration: int = 3600, interval: int = 60):
    """Continuously monitor connection health."""
    import psycopg2

    results = []
    dsn, schema = get_db_config()

    logger.info(
        f"Starting continuous monitor for {duration}s, checking every {interval}s"
    )

    # Establish initial connection
    conn = psycopg2.connect(dsn, connect_timeout=10)
    initial_pid = conn.get_backend_pid()
    logger.info(f"Initial connection established, backend PID: {initial_pid}")

    start_time = time.time()
    check_count = 0

    while time.time() - start_time < duration:
        check_count += 1
        elapsed = int(time.time() - start_time)

        check_result = {
            "check_number": check_count,
            "elapsed_seconds": elapsed,
            "timestamp": datetime.now().isoformat(),
        }

        try:
            # Check if connection still works
            check_start = time.time()
            with conn.cursor() as cur:
                cur.execute("SELECT 1")

            check_result["success"] = True
            check_result["query_ms"] = (time.time() - check_start) * 1000
            check_result["conn_closed"] = conn.closed
            check_result["backend_pid"] = conn.get_backend_pid()

            logger.info(
                f"Check {check_count} @ {elapsed}s: SUCCESS "
                f"(query: {check_result['query_ms']:.1f}ms, pid: {check_result['backend_pid']})"
            )

        except psycopg2.OperationalError as e:
            check_result["success"] = False
            check_result["error"] = str(e)
            check_result["error_type"] = "OperationalError"

            logger.error(f"Check {check_count} @ {elapsed}s: FAILED - {e}")

            # Try to reconnect
            try:
                conn = psycopg2.connect(dsn, connect_timeout=10)
                check_result["reconnected"] = True
                check_result["new_backend_pid"] = conn.get_backend_pid()
                logger.info(
                    f"  Reconnected successfully, new PID: {check_result['new_backend_pid']}"
                )
            except Exception as re:
                check_result["reconnected"] = False
                check_result["reconnect_error"] = str(re)
                logger.error(f"  Reconnection failed: {re}")

        except Exception as e:
            check_result["success"] = False
            check_result["error"] = str(e)
            check_result["error_type"] = type(e).__name__
            logger.error(f"Check {check_count} @ {elapsed}s: ERROR - {e}")

        results.append(check_result)
        time.sleep(interval)

    # Summary
    successes = sum(1 for r in results if r.get("success"))
    failures = len(results) - successes

    print("\n" + "=" * 60)
    print("CONTINUOUS MONITOR SUMMARY")
    print("=" * 60)
    print(f"Duration: {duration}s")
    print(f"Checks: {len(results)}")
    print(f"Successes: {successes}")
    print(f"Failures: {failures}")

    if failures > 0:
        print("\nFailure details:")
        for r in results:
            if not r.get("success"):
                print(f"  @ {r['elapsed_seconds']}s: {r.get('error', 'unknown')}")
                if r.get("reconnected"):
                    print(f"    -> Reconnected (new PID: {r.get('new_backend_pid')})")
                elif "reconnect_error" in r:
                    print(f"    -> Reconnect failed: {r['reconnect_error']}")

    return {
        "duration": duration,
        "total_checks": len(results),
        "successes": successes,
        "failures": failures,
        "results": results,
    }


if __name__ == "__main__":
    # For local testing
    print("Run this script on Modal:")
    print("  modal run benchmarking/scripts/diagnose_modal_db.py::run_diagnostics")
    print(
        "  modal run benchmarking/scripts/diagnose_modal_db.py::run_idle_test --idle-seconds 300"
    )
    print(
        "  modal run benchmarking/scripts/diagnose_modal_db.py::run_continuous_monitor --duration 3600"
    )
