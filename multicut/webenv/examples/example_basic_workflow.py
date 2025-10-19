"""Example: Basic SpreadJS service workflow

Demonstrates:
- Starting a session
- Submitting a user query
- Downloading the checkpoint
- Stopping the session
"""

import asyncio
from pathlib import Path

import httpx


async def main():
    """Basic workflow example"""

    # base_url = "https://dae6x308zcq9x1.r433.modal.host"
    # base_url = "https://y3scrfgwgab32y.r443.modal.host"
    # base_url = "http://localhost:8000"
    base_url = (
        # "https://ta-01k7q8caj8gg86t0bnfam27eck-8000.wo-qd7kpl8sbr58k9iph2pocold1.w.modal.host"
        "https://un43svp0gfy5q2.r447.modal.host"
        # "http://localhost:8000"
        # "https://k8txakyzoh81t0.r463.modal.host"
    )
    session_id = "test_session_4"

    async with httpx.AsyncClient(timeout=600.0) as client:
        # 1. Start a session
        print("Starting session...")
        response = await client.post(
            f"{base_url}/start_session",
            json={
                "session_id": session_id,
                "input_file_uri": "https://shortcut-longdev--benchmark-service-benchmark-api.modal.run/files/task/benchmark_20251012_030817_50f17180/task_102-20_20251011_012353_run_1/outputs/output_20251012_032808.xlsx",
                "frontend_url": "https://pr-sc-2442.shortcut.ai",
                "agent_url": "https://fairies-training2--agent-proxy-agent-proxy-api.modal.run/agents",
                "record_video": False,
                "video_dir": "session_videos",
            },
        )
        print(f"Start session response: {response.json()}")

        # 2. Submit a user query
        print("\nSubmitting user query...")
        response = await client.post(
            f"{base_url}/user_input",
            json={
                "session_id": session_id,
                "user_query": "Calculate the sum of column A",
                "timeout_ms": 60000,
            },
        )
        print(f"User input response: {response.json()}")

        # 3. Download the checkpoint
        if response.json()["status"] == "success":
            print("\nDownloading checkpoint...")
            response = await client.post(
                f"{base_url}/download_checkpoint", json={"session_id": session_id}
            )

            if response.status_code == 200:
                # Save the downloaded file
                output_path = Path("test_output.xlsx")
                output_path.write_bytes(response.content)
                print(f"Checkpoint downloaded to {output_path}")
            else:
                print(f"Download checkpoint status code: {response.status_code}")
                print(f"Download checkpoint failed: {response.json()}")

        # 4. Stop the session
        print("\nStopping session...")
        response = await client.post(
            f"{base_url}/stop_session",
            json={"session_id": session_id, "save_video": False},
        )
        print(f"Stop session response: {response.json()}")


if __name__ == "__main__":
    print("Basic SpreadJS Service Workflow")
    print("=" * 50)
    asyncio.run(main())
