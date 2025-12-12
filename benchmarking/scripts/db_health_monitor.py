#!/usr/bin/env python3
"""
Database health monitoring cron job.

Continuously monitors database connectivity and logs results.
Alerts when connections fail repeatedly.

Deploy with:
    modal deploy benchmarking/scripts/db_health_monitor.py

Run manually:
    modal run --env longdev benchmarking/scripts/db_health_monitor.py::check_db_health
"""

import logging
import os
import time
from datetime import datetime

import modal

# Configure logging
logging.basicConfig(
    level=logging.INFO,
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

app = modal.App(name="db-health-monitor")

# Use the same proxy as benchmarking service
proxy = modal.Proxy.from_name("shortcut-benchmark", environment_name="staging")


def check_psycopg2_connection() -> dict:
    """Test psycopg2 (Ocean SDK) connection."""
    import psycopg2
    from fundamental_ocean.config import get_database_url

    result = {"type": "psycopg2", "success": False}
    start = time.time()

    try:
        dsn = get_database_url()
        conn = psycopg2.connect(dsn, connect_timeout=10)
        with conn.cursor() as cur:
            cur.execute("SELECT 1")
        conn.close()
        result["success"] = True
        result["latency_ms"] = (time.time() - start) * 1000
    except Exception as e:
        result["error"] = str(e)
        result["error_type"] = type(e).__name__
        result["latency_ms"] = (time.time() - start) * 1000

    return result


async def check_asyncpg_connection() -> dict:
    """Test asyncpg connection pool."""
    import asyncpg
    from fundamental_ocean.config import get_database_url, get_schema

    result = {"type": "asyncpg", "success": False}
    start = time.time()

    try:
        dsn = get_database_url()
        schema = get_schema()

        conn = await asyncpg.connect(
            dsn,
            ssl="prefer",
            timeout=10,
            server_settings={"search_path": f"{schema},public"},
        )
        await conn.fetchval("SELECT 1")
        await conn.close()
        result["success"] = True
        result["latency_ms"] = (time.time() - start) * 1000
    except Exception as e:
        result["error"] = str(e)
        result["error_type"] = type(e).__name__
        result["latency_ms"] = (time.time() - start) * 1000

    return result


def check_ocean_sdk() -> dict:
    """Test Ocean SDK connection and query."""
    result = {"type": "ocean_sdk", "success": False}
    start = time.time()

    try:
        from fundamental_ocean import Ocean

        with Ocean() as ocean:
            ocean.db.execute("SELECT 1 as health_check")
        result["success"] = True
        result["latency_ms"] = (time.time() - start) * 1000
    except Exception as e:
        result["error"] = str(e)
        result["error_type"] = type(e).__name__
        result["latency_ms"] = (time.time() - start) * 1000

    return result


@app.function(
    image=image,
    secrets=secrets,
    timeout=120,
    proxy=proxy,
)
def check_db_health() -> dict:
    """
    Check database health for all connection types.

    Returns dict with health status for psycopg2, asyncpg, and Ocean SDK.
    """
    import asyncio

    results = {
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "environment": os.environ.get("ENV", "unknown"),
        "checks": [],
        "all_healthy": True,
    }

    # Check psycopg2
    logger.info("Checking psycopg2 connection...")
    psycopg2_result = check_psycopg2_connection()
    results["checks"].append(psycopg2_result)
    if not psycopg2_result["success"]:
        results["all_healthy"] = False
        logger.error(f"psycopg2 check FAILED: {psycopg2_result.get('error')}")
    else:
        logger.info(f"psycopg2 check OK ({psycopg2_result['latency_ms']:.1f}ms)")

    # Check asyncpg
    logger.info("Checking asyncpg connection...")
    asyncpg_result = asyncio.run(check_asyncpg_connection())
    results["checks"].append(asyncpg_result)
    if not asyncpg_result["success"]:
        results["all_healthy"] = False
        logger.error(f"asyncpg check FAILED: {asyncpg_result.get('error')}")
    else:
        logger.info(f"asyncpg check OK ({asyncpg_result['latency_ms']:.1f}ms)")

    # Check Ocean SDK
    logger.info("Checking Ocean SDK...")
    ocean_result = check_ocean_sdk()
    results["checks"].append(ocean_result)
    if not ocean_result["success"]:
        results["all_healthy"] = False
        logger.error(f"Ocean SDK check FAILED: {ocean_result.get('error')}")
    else:
        logger.info(f"Ocean SDK check OK ({ocean_result['latency_ms']:.1f}ms)")

    # Summary
    if results["all_healthy"]:
        logger.info("✅ All database health checks PASSED")
    else:
        logger.error("❌ Some database health checks FAILED")
        # Log details for alerting
        for check in results["checks"]:
            if not check["success"]:
                logger.error(
                    f"  - {check['type']}: {check.get('error_type', 'Unknown')}: {check.get('error', 'No details')}"
                )

    return results


@app.function(
    image=image,
    secrets=secrets,
    timeout=120,
    proxy=proxy,
    schedule=modal.Cron("*/15 * * * *"),  # Run every 15 minutes
)
def db_health_cron() -> dict:
    """
    Scheduled cron job to check database health every 15 minutes.

    Logs results and can be used for alerting based on Modal logs.
    """
    logger.info("🔍 Database health check cron started")

    result = check_db_health.local()

    # Log summary in a format easy to search/alert on
    if result["all_healthy"]:
        print(f"DB_HEALTH_CHECK: OK at {result['timestamp']}")
    else:
        failed_checks = [c["type"] for c in result["checks"] if not c["success"]]
        print(
            f"DB_HEALTH_CHECK: FAILED at {result['timestamp']} - {', '.join(failed_checks)}"
        )

    return result


@app.local_entrypoint()
def main():
    """Run a single health check."""
    print("Running database health check...")
    result = check_db_health.remote()

    print("\n" + "=" * 60)
    print("DATABASE HEALTH CHECK RESULTS")
    print("=" * 60)
    print(f"Timestamp: {result['timestamp']}")
    print(f"Environment: {result['environment']}")
    print(f"Status: {'✅ HEALTHY' if result['all_healthy'] else '❌ UNHEALTHY'}")
    print()

    for check in result["checks"]:
        status = "✅ OK" if check["success"] else "❌ FAIL"
        print(f"{check['type']}: {status}")
        if check["success"]:
            print(f"  Latency: {check['latency_ms']:.1f}ms")
        else:
            print(f"  Error: {check.get('error_type', 'Unknown')}")
            print(f"  Details: {check.get('error', 'No details')}")
        print()

    return result
