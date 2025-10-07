#!/usr/bin/env python3
"""
Test script to run a benchmark with the current commit ID.
This tests the new commit_id functionality.

uv run python bg_agent/cli/shortcut_runner/examples/start_benchmark_commit_id.py
"""

import requests

# Configuration
API_URL = "https://shortcut-staging--shortcut-runner-benchmark-api.modal.run"  # Update with actual URL
CURRENT_COMMIT = "fd37b8c9e51bd0a4c1d2dd4ef022e8c932d5ecb1"
SHORT_COMMIT = CURRENT_COMMIT[:8]


def run_benchmark_test():
    """Run a test benchmark with the current commit ID"""

    print(f"🔵 Testing benchmark run with commit ID: {SHORT_COMMIT}")
    print(f"   Full commit: {CURRENT_COMMIT}")
    print("   Branch: commit-id-logging")

    # Test 1: Run with explicit commit ID
    print("\n1️⃣ Test 1: Running benchmark WITH commit_id specified...")
    payload = {
        "tests": {
            "say_hi": 1,  # Run test_01 once
        },
        "target_url": "https://staging.tryshortcut.ai",
        "agent_commit_id": CURRENT_COMMIT,
        "model": "claude-sonnet-4-20250514",
        "num_verification_runs": 1,
        "programmatic_only": False,
    }

    try:
        response = requests.post(
            f"{API_URL}/start-benchmark",
            json=payload,
            headers={"Content-Type": "application/json"},
        )

        if response.status_code == 200:
            result = response.json()
            print(f"✅ Success! Request ID: {result.get('request_id', 'N/A')}")
            print(f"   Spawned tasks: {result.get('spawned', [])}")
            test1_run_id = result.get("request_id")
        else:
            print(f"❌ Failed: {response.status_code} - {response.text}")
            test1_run_id = None

    except Exception as e:
        print(f"❌ Error: {e}")
        test1_run_id = None

    print("\n✅ Test complete! Check the Modal logs to verify:")
    print("   1. Test 1 should show git checkout to the specified commit")

    print("\n📋 Curl commands to check results:")
    if test1_run_id:
        print("\n# Check Test 1 run status:")
        print(f"curl -s '{API_URL}/runs/{test1_run_id}' | jq '.'")
        print("\n# Or without jq:")
        print(f"curl -s '{API_URL}/runs/{test1_run_id}'")

    print("\n# List recent runs (last 24 hours):")
    print(f"curl -s '{API_URL}/runs?hours=24' | jq '.'")

    print("\n# Check specific fields:")
    if test1_run_id:
        print(f"curl -s '{API_URL}/runs/{test1_run_id}' | jq '.agent_commit_id'")


if __name__ == "__main__":
    print("⚠️  Note: Make sure to update API_URL with your actual Modal endpoint!")
    print("   You can find it in your Modal dashboard or by running:")
    print("   modal app info shortcut-runner\n")

    run_benchmark_test()
