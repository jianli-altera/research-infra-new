"""Example script demonstrating load testing with the Shortcut SDK.

This example shows how to run concurrent query verification tests.

Configuration:
    The new WorkbookClientConfig provides a clean way to configure the client
    without parameter drilling through multiple layers.

Usage:
    python examples/load_test_example.py
"""

import time

from shortcut_sdk import WorkbookClientConfig
from shortcut_sdk.tools.load_test import print_load_test_summary, run_load_test

# API Configuration
BENCHMARK_API_URL = "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run"
VERIFICATION_API_URL = "https://shortcut-longdev--prod-verification-api-verification-api.modal.run"

# Client Configuration (recommended approach)
client_config = WorkbookClientConfig(
    base_url="https://fairies-dev--spreadsheet-session-api-session-api.modal.run",
    spreadsheet_type="spreadjs",
    # spreadsheet_type="headless-spreadjs",  # alternative 2
    api_url="https://staging.tryshortcut.ai",  # this is needed if type is spreadjs
    agent_url="https://staging-agent.fundamentalresearch.ai",
)


def main():
    print("Starting load test...")
    print(f"Client config: {client_config.base_url}")
    print(f"Spreadsheet type: {client_config.spreadsheet_type}\n")

    # Run load test
    start_time = time.time()

    results = run_load_test(
        client_config=client_config,  # Use the config object
        benchmark_api_url=BENCHMARK_API_URL,
        verification_api_url=VERIFICATION_API_URL,
        count=2,  # Run 2 concurrent tests
        task_ids=["type_1", "bs_only_30min_3_statements_model"],  # Use specific tasks
        agent_run_timeout=600,  # 10 minute timeout per query
        data_dir="downloads",  # Save results to downloads/ directory
    )

    end_time = time.time()
    duration = end_time - start_time

    # Print summary
    print_load_test_summary(results, duration, "downloads")

    # Additional analysis
    print("\n" + "=" * 50)
    print("ADDITIONAL ANALYSIS")
    print("=" * 50)

    # Calculate pass rate
    successful = [r for r in results if r.success and r.verified]
    pass_rate = (len(successful) / len(results)) * 100
    print(f"Pass rate: {pass_rate:.1f}%")

    # Calculate average score
    scores = [r.score for r in results if r.score is not None]
    if scores:
        avg_score = sum(scores) / len(scores)
        print(f"Average score: {avg_score:.2f}")

    # Find slowest and fastest queries
    durations = [
        (r.test_num, r.task_id, r.duration_ms) for r in results if r.duration_ms is not None
    ]
    if durations:
        slowest = max(durations, key=lambda x: x[2])
        fastest = min(durations, key=lambda x: x[2])
        print(f"\nSlowest: Test {slowest[0]} ({slowest[1]}) - {slowest[2] / 1000:.1f}s")
        print(f"Fastest: Test {fastest[0]} ({fastest[1]}) - {fastest[2] / 1000:.1f}s")

    # Return exit code based on success
    failed = [r for r in results if not r.success]
    return 1 if failed else 0


if __name__ == "__main__":
    import sys

    sys.exit(main())
