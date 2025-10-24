"""Example: Video recording workflow

Demonstrates:
- Starting a session with video recording enabled
- Submitting a user query
- Stopping the session and saving the video
"""

import asyncio

import httpx


async def main():
    """Example usage with video recording enabled"""

    base_url = "http://localhost:8000"
    session_id = "test_video_session"

    async with httpx.AsyncClient(timeout=600.0) as client:
        # 1. Start a session with video recording enabled
        print("Starting session with video recording...")
        response = await client.post(
            f"{base_url}/sessions",
            json={
                "session_id": session_id,
                "input_file_uri": "https://shortcut-longdev--benchmark-service-benchmark-api.modal.run/files/task/benchmark_20251012_030817_50f17180/task_102-20_20251011_012353_run_1/outputs/output_20251012_032808.xlsx",
                "frontend_url": "https://pr-sc-2442.shortcut.ai",
                "agent_url": "http://localhost:8000/agents",
                "record_video": True,  # Enable video recording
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

        # 3. Stop the session and save video
        print("\nStopping session and saving video...")
        response = await client.delete(
            f"{base_url}/sessions/{session_id}",
        )
        result = response.json()
        print(f"Stop session response: {result}")
        if "video_path" in result:
            print(f"Video saved to: {result['video_path']}")


if __name__ == "__main__":
    print("SpreadJS Service Video Recording Example")
    print("=" * 50)
    asyncio.run(main())
