#!/usr/bin/env python3
"""
Test to verify all agent module imports work in notebooks
"""

import time
from pathlib import Path

import httpx

BASE_URL = "https://fairies--sheet-leader-env"
INSTANCE_ID = "Task_3"


def run_segment_files(client, run_id: str, start: int = 1, end: int = 8) -> None:
    """Load seg{N}.py files and execute each as a notebook cell in order.

    Args:
        client: The shared HTTP client session
        run_id: The current run ID for the sandbox
        start: First segment number (inclusive)
        end: Last segment number (inclusive)
    """

    # Determine directory containing seg files (same dir as this test)
    seg_dir = Path(__file__).parent

    for i in range(start, end + 1):
        seg_path = seg_dir / f"seg{i}.py"
        print(f"\n9.{i} Running {seg_path.name}...")

        if not seg_path.exists():
            print(f"❌ Skipping: {seg_path} does not exist")
            continue

        try:
            code = seg_path.read_text(encoding="utf-8")
        except Exception as e:
            print(f"❌ Failed to read {seg_path.name}: {e}")
            continue

        response = client.post(
            f"{BASE_URL}-execute-cell.modal.run",
            json={
                "instance_id": INSTANCE_ID,
                "run_id": run_id,
                "notebook_id": "main",
                "cell_content": code,
            },
        )

        result = response.json()
        if result.get("stdout"):
            print(result["stdout"])
        if result.get("stderr"):
            print(f"Stderr: {result['stderr']}")
        if result.get("error"):
            print(f"Error: {result['error']}")


def test_module_imports():
    """Test that all agent modules can be imported in notebooks"""
    print("=== Testing Agent Module Imports ===\n")

    run_id = f"test_imports_{int(time.time())}"

    with httpx.Client(timeout=300) as client:
        # 1. Initialize sandbox
        print("1. Initializing sandbox...")
        response = client.post(
            f"{BASE_URL}-init-sandbox.modal.run",
            json={
                "instance_id": INSTANCE_ID,
                "run_id": run_id,
                "notebook_id": "main",
                "model_endpoint": "test",
            },
        )

        init_data = response.json()
        if not init_data.get("success"):
            print(f"❌ Failed to initialize sandbox: {init_data}")
            return

        # print(f"init_sandbox response: {init_data}")
        print("✅ Sandbox initialized\n")

        # 9. Run segment files seg1.py -> seg8.py
        print("\n9. Running segment files (seg1.py -> seg8.py)...")
        run_segment_files(client, run_id, start=1, end=3)

        # 10. Cleanup
        print("\n10. Terminating sandbox...")
        url = f"{BASE_URL}-terminate-sandbox.modal.run"
        print(f"terminate_sandbox url: {url}")
        response = client.post(
            url,
            json={"instance_id": INSTANCE_ID, "run_id": run_id, "notebook_id": "main"},
        )
        print(f"terminate_sandbox response: {response}")

        if response.json().get("success"):
            print("✅ Sandbox terminated")
        else:
            print(f"⚠️  Termination result: {response.json()}")

        print("\n✅ Module import test complete!")


if __name__ == "__main__":
    test_module_imports()
