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
        # "https://un43svp0gfy5q2.r447.modal.host"
        "http://localhost:8000"
        # "https://k8txakyzoh81t0.r463.modal.host"
    )
    session_id = "test_session_4"

    async with httpx.AsyncClient(timeout=600.0) as client:
        # 1. Start a session
        print("Starting session...")
        response = await client.post(
            f"{base_url}/sessions",
            json={
                "session_id": session_id,
                "init_file_url": "https://shortcut-longdev--benchmark-service-benchmark-api.modal.run/files/task/benchmark_20251012_030817_50f17180/task_102-20_20251011_012353_run_1/outputs/output_20251012_032808.xlsx",
                "api_url": "https://pr-sc-2442.shortcut.ai",
                "agent_url": "http://localhost:8000/agents",
                "record_video": False,
            },
        )
        print(f"Start session response: {response.json()}")

        # 2. Execute code to set cell A1 to 1
        print("\nExecuting code to set cell A1 to 1...")
        response = await client.post(
            f"{base_url}/agents/{session_id}/events",
            json={
                "name": "execute-code",
                "data": {
                    "tool_call_id": "call_setcell_a1",
                    "code": """
                    async function execute(): Promise<void> {
                        const sheet = workbook.getActiveSheet();
                        sheet.setCell("D1", 1);
                    }""",  # this is spreadjs code
                },
            },
        )
        print(f"Execute code event posted: {response.json()}")

        # Poll for execution result
        print("\nWaiting for execution result...")
        response = await client.get(
            f"{base_url}/agents/call_setcell_a1/exec",
            params={"timeout": 90, "session_id": session_id},
        )
        print(f"Execution result: {response.json()}")

        # 3. Submit a user query (async)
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

            if status == "completed":
                print("Query completed successfully!")
                break
            elif status in ["failed", "error"]:
                print(f"Query failed: {status_data['query'].get('error')}")
                break

            await asyncio.sleep(2)

        # 4. Download the checkpoint
        if status == "completed":
            print("\nDownloading checkpoint...")
            response = await client.get(f"{base_url}/sessions/{session_id}/download")

            if response.status_code == 200:
                # Save the downloaded file
                output_path = Path("test_output.xlsx")
                output_path.write_bytes(response.content)
                print(f"Checkpoint downloaded to {output_path}")
            else:
                print(f"Download checkpoint status code: {response.status_code}")
                print(f"Download checkpoint failed: {response.json()}")

        # 5. Stop the session
        print("\nStopping session...")
        response = await client.delete(
            f"{base_url}/sessions/{session_id}",
        )
        print(f"Stop session response: {response.json()}")


if __name__ == "__main__":
    print("Basic SpreadJS Service Workflow")
    print("=" * 50)
    asyncio.run(main())
