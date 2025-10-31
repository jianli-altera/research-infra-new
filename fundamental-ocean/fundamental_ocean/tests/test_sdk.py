#!/usr/bin/env python3
"""
Quick test script for the new Ocean SDK.

uv run python fundamental-ocean/fundamental_ocean/tests/test_sdk.py
"""

from fundamental_ocean import Ocean


def test_sdk():
    """Test the new SDK interface."""

    print("=" * 60)
    print("Testing Ocean SDK")
    print("=" * 60)

    # Test basic connection
    print("\n1. Testing connection...")
    with Ocean() as ocean:
        print("✓ Connected successfully")

        # Test Layer 1: Raw SQL
        print("\n2. Testing Layer 1 (raw SQL)...")
        results = ocean.db.execute("SELECT COUNT(*) as count FROM executions LIMIT 1")
        print(f"✓ Raw SQL works: {results}")

        # Test Layer 2: Domain queries
        print("\n3. Testing Layer 2 (domain queries)...")

        # Count executions
        count = ocean.executions.count(limit=1)
        print(f"✓ executions.count() works: {count} executions")

        # List benchmark runs (fast alternative to query)
        benchmark_runs = ocean.executions.list_benchmark_runs(limit=2)
        print(
            f"✓ executions.list_benchmark_runs() works: {len(benchmark_runs)} results"
        )
        if benchmark_runs:
            print(f"  Sample keys: {list(benchmark_runs[0].keys())[:5]}")

        # Query tasks
        tasks = ocean.tasks.query(limit=2)
        print(f"✓ tasks.query() works: {len(tasks)} results")

        # Query verifications
        verifications = ocean.verifications.query(limit=2)
        print(f"✓ verifications.query() works: {len(verifications)} results")

    print("\n" + "=" * 60)
    print("All tests passed! ✓")
    print("=" * 60)


if __name__ == "__main__":
    try:
        with Ocean() as ocean:
            task = ocean.tasks.get(task_id="spreadsheet_bench_102-20")
            print(f"Task: {task}")
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback

        traceback.print_exc()
