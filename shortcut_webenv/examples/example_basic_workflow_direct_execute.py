"""Example: Basic SpreadJS service workflow

Demonstrates:
- Starting a session (automatically detects frontend capabilities)
- Direct code execution via /execute_code endpoint (requires modern frontend)
- Downloading the checkpoint (works with both modern and legacy frontends)
- Stopping the session

Note: This example uses the modern /execute_code endpoint. If your frontend doesn't
support window.shortcutAutomation, you'll get a 400 error with a helpful message
directing you to use the agent proxy API instead.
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
        # "http://localhost:8000"
        # "https://k8txakyzoh81t0.r463.modal.host"
        "https://fairies-training2--feitongyang-spreadsheet-session-api.modal.run"
    )
    session_id = "test_session_4"

    async with httpx.AsyncClient(timeout=600.0) as client:
        # 1. Start a session
        print("Starting session...")
        response = await client.post(
            f"{base_url}/sessions",
            json={
                "session_id": session_id,
                "init_file_url": "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/files/task/benchmark_20251012_030817_50f17180/task_102-20_20251011_012353_run_1/outputs/output_20251012_032808.xlsx",
                "api_url": "https://staging.shortcut.ai",
                "agent_url": "http://localhost:8000/agents",
                "record_video": False,
            },
        )
        print(f"Start session response: {response.json()}")

        # 2. Execute code to set cell D1 to 1
        print("\nExecuting code to set cell D1 to 1...")
        url = f"{base_url}/sessions/{session_id}/execute_code"
        try:
            response = await client.post(
                url,
                json={
                    "code": """
                    async function execute(): Promise<void> {
                        const sheet = workbook.getActiveSheet();
                        sheet.setCell("D1", 1);
                    }"""
                },
            )

            if response.status_code == 200:
                print(f"Execute code success: {response.json()}")
            elif response.status_code == 400:
                # May be due to older frontend without automation API support
                error_detail = response.json().get("detail", "")
                if "Direct code execution not supported" in error_detail:
                    print("\n⚠️  Frontend doesn't support automation API.")
                    print(f"Error: {error_detail}")
                    print(
                        "\nNote: Use agent proxy API (/agents/{{session_id}}/events) instead"
                    )
                else:
                    print(f"Code execution failed: {error_detail}")
            else:
                print(f"Unexpected error: {response.status_code} - {response.text}")
        except Exception as e:
            print(f"Error executing code: {e}")

        # 3. Download the checkpoint (works with both modern and legacy frontends)
        print("\nDownloading checkpoint...")
        try:
            response = await client.post(
                f"{base_url}/sessions/{session_id}/download_checkpoint"
            )

            if response.status_code == 200:
                # Save the downloaded file
                output_path = Path("test_output.xlsx")
                output_path.write_bytes(response.content)
                print(f"✓ Checkpoint downloaded to {output_path}")
                print("  Note: Download automatically used the appropriate method")
                print(
                    "  (automation API for modern frontends, button click for legacy)"
                )
            else:
                print(f"Download checkpoint status code: {response.status_code}")
                error_detail = response.json().get("detail", "Unknown error")
                print(f"Download checkpoint failed: {error_detail}")
        except Exception as e:
            print(f"Error downloading checkpoint: {e}")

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
