"""
Test script for Ocean query latency.

uv run python fundamental_ocean/tests/executions_query_latency.py
"""

import time

from fundamental_ocean.core.ocean import Ocean

# Set your benchmark_run_id here
benchmark_run_id = "benchmark_20251013_184652_cd5c5b9d"

with Ocean() as ocean:
    # --- Command 1 ---
    start_time_1 = time.time()
    result_1 = ocean.executions.query(benchmark_run_id=benchmark_run_id)
    end_time_1 = time.time()
    time_1 = end_time_1 - start_time_1

    # --- Command 2 ---
    start_time_2 = time.time()
    result_2 = ocean.executions.query(
        benchmark_run_id=benchmark_run_id,
        include_fields=[
            "benchmark_run_id",
            "task_id",
            "avg_verification_score",
            "verifications",
        ],
    )
    end_time_2 = time.time()
    time_2 = end_time_2 - start_time_2

    # --- Verify field filtering ---
    expected_fields = {
        "benchmark_run_id",
        "task_id",
        "avg_verification_score",
        "verifications",
        # These are always included as required fields
        "id",
        "source",
    }

    print("\n=== Field Filtering Verification ===")
    if result_2:
        first_result = result_2[0]
        # Get the fields that are present and not None
        actual_fields = {
            k
            for k, v in first_result.__dict__.items()
            if v is not None and not k.startswith("_")
        }

        print(f"Expected fields: {sorted(expected_fields)}")
        print(f"Actual fields: {sorted(actual_fields)}")

        # Check if we only have the expected fields (or a subset)
        unexpected_fields = actual_fields - expected_fields
        if unexpected_fields:
            print(f"❌ FAIL: Unexpected fields found: {unexpected_fields}")
        else:
            print("✅ PASS: Only expected fields are present")

        # Verify the requested fields are present
        requested_fields = {
            "benchmark_run_id",
            "task_id",
            "avg_verification_score",
            "verifications",
        }
        missing_fields = requested_fields - actual_fields
        if missing_fields:
            print(f"❌ FAIL: Requested fields missing: {missing_fields}")
        else:
            print("✅ PASS: All requested fields are present")
    else:
        print("⚠️  No results returned for Command 2")

    # --- Latency Results ---
    print("\n=== Latency Benchmark Results ===")
    print(f"Benchmark Run ID: {benchmark_run_id}")
    print(f"All fields Time: {time_1:.4f} seconds")
    print(f"Filtered fields Time: {time_2:.4f} seconds")

    # Optional: quick summary comparison
    if time_1 < time_2:
        print(f"Command 1 was faster by {time_2 - time_1:.4f} seconds.")
    else:
        print(f"Command 2 was faster by {time_1 - time_2:.4f} seconds.")
