#!/usr/bin/env python3
"""
Quick test script for the new Ocean SDK.

uv run python fundamental_ocean/examples/query.py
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
        results = ocean.db.execute("SELECT COUNT(*) as count FROM traces LIMIT 1")
        print(f"✓ Raw SQL works: {results}")

        # Test Layer 2: Domain queries
        print("\n3. Testing Layer 2 (domain queries)...")

        # Count executions
        count = ocean.executions.count(limit=1)
        print(f"✓ executions.count() works: {count} executions")

        # Query executions
        executions = ocean.executions.query(
            benchmark_run_id="3f612998_longcut_20251001_062401", limit=2
        )
        for execution in executions:
            print(execution["agent_trace"])
            print(execution["verifications"])
            # for key in execution.keys():
            #     print(f"  {key}: {execution[key]}")
            print("\n")

        executions = ocean.executions.query(
            filter="t.task_id LIKE '%spreadsheet_bench%'"
        )
        print(f"Retrieved {len(executions)} executions")


if __name__ == "__main__":
    try:
        test_sdk()
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback

        traceback.print_exc()
