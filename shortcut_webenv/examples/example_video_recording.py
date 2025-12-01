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
                "init_file_url": "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/files/task/benchmark_20251012_030817_50f17180/task_102-20_20251011_012353_run_1/outputs/output_20251012_032808.xlsx",
                "api_url": "https://pr-sc-2442.shortcut.ai",
                "agent_url": "https://staging-agent.fundamentalresearch.ai",
                "record_video": True,  # Enable video recording
            },
        )
        print(f"Start session response: {response.json()}")

        # 2. Submit an agent query (async)
        print("\nSubmitting agent query...")
        response = await client.post(
            f"{base_url}/sessions/{session_id}/run_agent_query",
            json={
                "query": "Calculate the sum of column A",
                "timeout_ms": 60000,
            },
        )
        query_result = response.json()
        print(f"Query submitted: {query_result}")
        query_id = query_result["queryId"]

        # Poll for query completion
        print("\nWaiting for query completion...")
        while True:
            response = await client.get(
                f"{base_url}/sessions/{session_id}/agent_queries/{query_id}"
            )
            status_data = response.json()
            status = status_data["query"]["status"]
            print(f"Query status: {status}")

            if status in ["completed", "failed", "error"]:
                break

            await asyncio.sleep(2)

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
