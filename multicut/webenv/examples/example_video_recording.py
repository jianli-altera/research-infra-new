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

    base_url = "https://dae6x308zcq9x1.r433.modal.host"
    session_id = "test_video_session"

    async with httpx.AsyncClient(timeout=600.0) as client:
        # 1. Start a session with video recording enabled
        print("Starting session with video recording...")
        response = await client.post(
            f"{base_url}/start_session",
            json={
                "session_id": session_id,
                "input_file_url": "/path/to/your/input.xlsx",
                "frontend_url": "http://localhost:3000",
                "agent_url": "http://localhost:3000",
                "headless": True,
                "record_video": True,  # Enable video recording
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

        # 3. Stop the session and save video
        print("\nStopping session and saving video...")
        response = await client.post(
            f"{base_url}/stop_session",
            json={"session_id": session_id, "save_video": True},
        )
        result = response.json()
        print(f"Stop session response: {result}")
        if "video_path" in result:
            print(f"Video saved to: {result['video_path']}")


if __name__ == "__main__":
    print("SpreadJS Service Video Recording Example")
    print("=" * 50)
    asyncio.run(main())
