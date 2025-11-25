#!/usr/bin/env python3
"""Test baselines endpoint with various parameter combinations"""

import requests

BASE_URL = "https://shortcut-longdev--shortcut-runner-temp-benchmark-api.modal.run"
ENDPOINT = f"{BASE_URL}/visualization/baselines"

TAGS = ["programmatically_verifiable_tasks", "unit_test"]
TASKS = ["say_hi", "type_1"]


def test_baseline(name: str, params: dict) -> None:
    """Test a single baseline request"""
    try:
        response = requests.get(ENDPOINT, params=params, timeout=10)
        status = "✅" if response.status_code == 200 else "❌"
        print(f"{status} {name}")
        print(f"   Status: {response.status_code}")
        if response.status_code == 200:
            data = response.json()
            print(f"   Results: {len(data)} baselines")
            if data:
                print(f"   Sample: {list(data.items())[:2]}")
        else:
            print(f"   Error: {response.text[:100]}")
        print()
    except Exception as e:
        print(f"❌ {name}\n   Exception: {e}\n")


if __name__ == "__main__":
    print("Testing Baselines Endpoint\n" + "=" * 50 + "\n")

    # Test 1: No filters (all baselines)
    test_baseline("No filters", {})

    # Test 2-3: Individual tasks
    for task in TASKS:
        test_baseline(f"Task: {task}", {"task_id": task})

    # Test 4-5: Individual tags
    for tag in TAGS:
        test_baseline(f"Tag: {tag}", {"tags": tag})

    # Test 6: Multiple tags
    test_baseline("Multiple tags", {"tags": TAGS})

    # Test 7-8: Task + tag combinations
    for task in TASKS:
        test_baseline(f"Task {task} + tag", {"task_id": task, "tags": TAGS[0]})

    print("=" * 50 + "\nTest run complete")
