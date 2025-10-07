#!/usr/bin/env python3
"""
Simple example of registering and verifying an external benchmark.

Flow:
1. Register benchmark with 2 tasks
2. Verify "say_hi" twice with summaries:
   - Once from local file
   - Once from path in /data/task
3. Get benchmark result
"""

import json

import requests

# Configuration
API_BASE_URL = "https://shortcut-longdev--shortcut-runner-1-benchmark-api.modal.run"
TASK_ID = "type_1"
LOCAL_FILE = "/Users/flint/Desktop/shortcut/bg_agent/cli/benchmark_cli/empty_file.xlsx"
REMOTE_PATH = "/data/task/benchmark_20251003_195814_6491bbb7/task_type_1_run_1/outputs/output_20251003_195907.xlsx"


def print_result(data, title):
    """Pretty print result"""
    print(f"\n{title}:")
    print(json.dumps(data, indent=2))


def main():
    print("🚀 Simple External Benchmark Example\n")

    # Step 1: Register benchmark with 2 tasks
    print("📝 Step 1: Registering benchmark...")
    register_response = requests.post(
        f"{API_BASE_URL}/learning/register-benchmark",
        json={
            "benchmark_name": "Type 1 Example",
            "total_tasks": 1,
            "expected_verifications_per_task": 0,
        },
    )
    register_data = register_response.json()

    if not register_data.get("success"):
        print(f"❌ Registration failed: {register_data}")
        return

    benchmark_id = register_data["benchmark_id"]
    print(f"✅ Registered benchmark: {benchmark_id}")

    # Step 2a: Verify from local file (with summary)
    print("\n🔍 Step 2a: Verifying from local file...")
    with open(LOCAL_FILE, "rb") as f:
        verify1_response = requests.post(
            f"{API_BASE_URL}/learning/verify-with-file",
            data={
                "task_id": TASK_ID,
                "benchmark_id": benchmark_id,
                "summarize": True,
            },
            files={"output_file": f},
        )
    verify1_data = verify1_response.json()
    print(f"✅ Score: {verify1_data.get('score', 0):.2f}/10")
    if verify1_data.get("score_summary"):
        print(f"📝 Summary: {verify1_data['score_summary'][:100]}...")

    # Step 2b: Verify from remote path (with summary)
    print("\n🔍 Step 2b: Verifying from remote path...")
    verify2_response = requests.post(
        f"{API_BASE_URL}/learning/verify",
        json={
            "task_id": TASK_ID,
            "output_file": REMOTE_PATH,
            "benchmark_id": benchmark_id,
            "summarize": True,
        },
    )
    verify2_data = verify2_response.json()
    print(f"✅ Score: {verify2_data.get('score', 0):.2f}/10")
    if verify2_data.get("score_summary"):
        print(f"📝 Summary: {verify2_data['score_summary'][:100]}...")

    # Step 3: Get benchmark result
    print("\n📊 Step 3: Getting benchmark result...")
    status_response = requests.get(f"{API_BASE_URL}/runs/{benchmark_id}/status")
    status_data = status_response.json()

    print_result(status_data, "Benchmark Status")
    print(
        f"\n✨ Completed: {status_data.get('completed_programmatic')}/{status_data.get('total_tasks')} tasks"
    )
    print(f"   Fully complete: {status_data.get('fully_complete')}")

    print("\n🔗 View at: https://app.tryshortcut.ai/experimental/devtools")


if __name__ == "__main__":
    main()
