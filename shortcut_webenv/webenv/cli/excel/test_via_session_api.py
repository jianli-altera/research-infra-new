"""Example client to test Excel Online environment through session_api.py.

This script demonstrates how to use the session_api orchestration layer to:
1. Create an Excel session (spawns Modal VM + initializes browser)
2. Run an agent query (proxied through session_api to excel_env_app)
3. Poll for query completion
4. Get query data (conversation messages)
5. Download the workbook
6. Cleanup the session

Usage:
    # The session_api must be deployed to Modal first:
    modal deploy shortcut_webenv/webenv/cli/modal_session_deployment.py

    # or running locally:
    uv run uvicorn webenv.server.session_api:app --reload --port 8000

    # Then run this client:
    uv run -m webenv.cli.excel.test_via_session_api
        [--api-url https://staging.plugin.shortcut.ai]
        [--agent-url https://staging-agent.fundamentalresearch.ai]
        [--session-api-url http://localhost:8000]
"""

import argparse
import json
import time
from pathlib import Path

import requests

# Default session API URL
DEFAULT_SESSION_API_URL = "http://localhost:8000"

# Used by helper functions - set from args in main()
SESSION_API_URL = DEFAULT_SESSION_API_URL

# Default add-in URL for sideloading
DEFAULT_API_URL = "https://staging.plugin.shortcut.ai"

# Default agent URL
DEFAULT_AGENT_URL = "https://staging-agent.fundamentalresearch.ai"

# Local file to upload (relative to this script's directory)
INIT_FILE_PATH = Path(__file__).parent / "assets" / "empty.xlsx"

# Output directory for downloaded files
OUTPUT_DIR = Path("/tmp")

# Default query to run
DEFAULT_QUERY = "What data is in this spreadsheet?"


def create_session(
    init_file_path: Path | None = None,
    api_url: str | None = None,
    agent_url: str | None = None,
    record_video: bool = True,
) -> dict:
    """Create a new Excel session through session_api.

    This will:
    1. Create a Modal VM running excel_env_app
    2. Wait for the VM to be healthy
    3. Initialize the browser session with Excel Online

    Args:
        init_file_path: Local file path to read and upload to OneDrive
        api_url: Add-in source URL (for sideloading)
        agent_url: Agent server URL for code execution
        record_video: Whether to record browser session video
    """
    import base64

    payload = {
        "spreadsheet_type": "excel",
        "record_video": record_video,
    }

    # If a local file is provided, encode it as base64
    # Format: "base64:<filename>:<base64_content>"
    if init_file_path:
        file_content = init_file_path.read_bytes()
        b64_content = base64.b64encode(file_content).decode("utf-8")
        payload["init_file_url"] = f"base64:{init_file_path.name}:{b64_content}"

    if api_url:
        payload["api_url"] = api_url
    if agent_url:
        payload["agent_url"] = agent_url

    print(
        f"Creating session with payload: {json.dumps(payload, indent=2, default=str)}"
    )
    response = requests.post(f"{SESSION_API_URL}/sessions", json=payload, timeout=300)
    response.raise_for_status()
    return response.json()


def get_session(session_id: str) -> dict:
    """Get session status and details."""
    response = requests.get(f"{SESSION_API_URL}/sessions/{session_id}", timeout=30)
    response.raise_for_status()
    return response.json()


def run_query(session_id: str, query: str, timeout_ms: int = 300000) -> dict:
    """Submit an agent query and return immediately with query_id.

    Args:
        session_id: The session ID
        query: The query text
        timeout_ms: Query timeout in milliseconds (default 5 minutes)
    """
    response = requests.post(
        f"{SESSION_API_URL}/sessions/{session_id}/run_agent_query",
        json={"query": query, "timeout_ms": timeout_ms},
        timeout=60,
    )
    response.raise_for_status()
    return response.json()


def poll_query_status(
    session_id: str, query_id: str, poll_interval: float = 3.0
) -> dict:
    """Poll for query completion, returns final status."""
    while True:
        response = requests.get(
            f"{SESSION_API_URL}/sessions/{session_id}/agent_queries/{query_id}",
            timeout=30,
        )
        response.raise_for_status()
        data = response.json()

        # Status is nested inside the 'query' object per AgentQueryStatusResponse model
        query_detail = data.get("query", {})
        current_status = query_detail.get("status")
        print(f"  Query status: {current_status}")

        if current_status in ["completed", "failed", "timeout"]:
            return data

        time.sleep(poll_interval)


def get_query_data(session_id: str, query_id: str) -> dict:
    """Get conversation data for a completed query.

    Returns conversation messages and console errors from the add-in.
    """
    response = requests.get(
        f"{SESSION_API_URL}/sessions/{session_id}/agent_queries/{query_id}/data",
        timeout=60,
    )
    response.raise_for_status()
    return response.json()


def download_workbook(session_id: str) -> bytes | None:
    """Download the workbook from the session.

    Note: For Excel, this closes the browser tab and downloads from OneDrive.
    """
    response = requests.get(
        f"{SESSION_API_URL}/sessions/{session_id}/download",
        timeout=120,
    )

    if response.status_code == 400:
        print(f"  Cannot download: {response.json().get('detail')}")
        return None
    if response.status_code == 501:
        print(f"  Download not implemented: {response.json().get('detail')}")
        return None

    response.raise_for_status()
    return response.content


def delete_session(session_id: str) -> dict:
    """Delete the session and terminate the VM."""
    response = requests.delete(f"{SESSION_API_URL}/sessions/{session_id}", timeout=60)
    response.raise_for_status()
    return response.json()


def list_sessions() -> dict:
    """List all active sessions."""
    response = requests.get(f"{SESSION_API_URL}/sessions", timeout=30)
    response.raise_for_status()
    return response.json()


def main():
    parser = argparse.ArgumentParser(
        description="Test Excel Online environment through session_api"
    )
    parser.add_argument(
        "--session-api-url",
        default=DEFAULT_SESSION_API_URL,
        help=f"Session API URL (default: {DEFAULT_SESSION_API_URL})",
    )
    parser.add_argument(
        "--api-url",
        default=DEFAULT_API_URL,
        help=f"Add-in source URL (default: {DEFAULT_API_URL})",
    )
    parser.add_argument(
        "--agent-url",
        default=DEFAULT_AGENT_URL,
        help=f"Agent server URL (default: {DEFAULT_AGENT_URL})",
    )
    parser.add_argument(
        "--file",
        type=Path,
        default=INIT_FILE_PATH,
        help=f"Excel file to upload (default: {INIT_FILE_PATH})",
    )
    parser.add_argument(
        "--query",
        default=DEFAULT_QUERY,
        help=f"Query to run (default: '{DEFAULT_QUERY}')",
    )
    parser.add_argument(
        "--no-video",
        action="store_true",
        help="Disable video recording",
    )
    parser.add_argument(
        "--skip-query",
        action="store_true",
        help="Skip running a query (just create session and download)",
    )
    parser.add_argument(
        "--list-sessions",
        action="store_true",
        help="List all active sessions and exit",
    )

    args = parser.parse_args()

    # Set the global SESSION_API_URL from args
    global SESSION_API_URL
    SESSION_API_URL = args.session_api_url

    # Handle list sessions command
    if args.list_sessions:
        print(f"Listing sessions from {SESSION_API_URL}...")
        result = list_sessions()
        print(f"Total sessions: {result.get('total', 0)}")
        for session in result.get("sessions", []):
            print(
                f"  - {session.get('session_id')}: {session.get('status')} "
                f"(healthy={session.get('is_healthy')}, running={session.get('is_running')})"
            )
        return

    session_id = None

    try:
        # Step 1: Create session
        print(f"\n{'=' * 60}")
        print("Step 1: Creating Excel session through session_api...")
        print(f"{'=' * 60}")

        if not args.file.exists():
            print(f"Error: File not found: {args.file}")
            print("Please ensure the file exists.")
            return

        print(f"Session API: {SESSION_API_URL}")
        print(f"Add-in URL: {args.api_url}")
        print(f"Agent URL: {args.agent_url}")
        print(f"File: {args.file}")
        print(f"Video recording: {not args.no_video}")

        result = create_session(
            init_file_path=args.file,
            api_url=args.api_url,
            agent_url=args.agent_url,
            record_video=not args.no_video,
        )

        session_id = result.get("session_id") or result.get("sessionId")
        print("\nSession created successfully!")
        print(f"  Session ID: {session_id}")
        print(f"  VM ID: {result.get('vm_id')}")
        print(f"  Tunnel URL: {result.get('tunnel_url')}")
        print(f"  Status: {result.get('status')}")

        # Step 2: Run agent query (optional)
        if not args.skip_query:
            print(f"\n{'=' * 60}")
            print("Step 2: Run agent query")
            print(f"{'=' * 60}")

            query = input(
                f"Enter query (or press Enter for default: '{args.query}'): "
            ).strip()
            if not query:
                query = args.query

            print(f"Submitting query: {query}")
            query_result = run_query(session_id, query)
            query_id = query_result.get("query_id") or query_result.get("queryId")
            print(f"Query submitted: {query_id}")

            # Poll for completion
            print("Polling for completion...")
            final_response = poll_query_status(session_id, query_id)

            # Extract status from nested query object
            query_detail = final_response.get("query", {})
            final_status = query_detail.get("status")

            if final_status == "completed":
                print("Query completed successfully!")
            else:
                print(f"Query ended with status: {final_status}")
                if query_detail.get("error"):
                    print(f"Error: {query_detail['error']}")

            # Step 2.5: Get query data
            print(f"\n{'=' * 60}")
            print("Step 2.5: Get query data (conversation)")
            print(f"{'=' * 60}")

            print("Fetching conversation data from add-in...")
            query_data = get_query_data(session_id, query_id)

            if query_data.get("success"):
                conversation = query_data.get("conversation")
                if conversation:
                    print(f"Conversation ID: {conversation.get('id')}")
                    print(f"Conversation name: {conversation.get('name')}")
                    messages = conversation.get("messages", [])
                    print(f"Message count: {len(messages)}")
                    # Print first few messages as preview
                    for i, msg in enumerate(messages[:3]):
                        msg_type = msg.get("type", "unknown")
                        content = str(msg.get("content", ""))[:100]
                        print(f"  [{i}] {msg_type}: {content}...")
                    if len(messages) > 3:
                        print(f"  ... and {len(messages) - 3} more messages")

                console_errors = query_data.get("console_errors", [])
                if console_errors:
                    print(f"Console errors ({len(console_errors)}):")
                    for err in console_errors[:5]:
                        print(f"  - {str(err)[:100]}...")
            else:
                print(f"Failed to get query data: {query_data.get('error')}")

        # Step 3: Download workbook
        print(f"\n{'=' * 60}")
        print("Step 3: Download workbook")
        print(f"{'=' * 60}")
        print("Note: This will close the browser tab and download from OneDrive.")
        input("Press Enter to download workbook...")

        print("Downloading workbook...")
        workbook_data = download_workbook(session_id)

        if workbook_data:
            output_path = OUTPUT_DIR / f"{session_id}_result.xlsx"
            with open(output_path, "wb") as f:
                f.write(workbook_data)
            print(f"Workbook saved to: {output_path} ({len(workbook_data)} bytes)")

        # Step 4: Cleanup
        print(f"\n{'=' * 60}")
        print("Step 4: Cleanup")
        print(f"{'=' * 60}")
        input("Press Enter to delete session and terminate VM...")

        delete_result = delete_session(session_id)
        print(f"Session deleted: {delete_result}")
        session_id = None  # Mark as cleaned up

    except KeyboardInterrupt:
        print("\n\nInterrupted by user")
    except requests.exceptions.ConnectionError:
        print(f"\nError: Could not connect to session API at {SESSION_API_URL}")
        print("Make sure the session_api is deployed to Modal:")
        print("  modal deploy shortcut_webenv/webenv/server/session_api.py")
    except requests.exceptions.HTTPError as e:
        print(f"\nHTTP Error: {e}")
        if e.response is not None:
            print(f"Response: {e.response.text}")
    except Exception as e:
        print(f"\nError: {e}")
        raise
    finally:
        # Cleanup if session still exists
        if session_id:
            try:
                print(f"\nCleaning up session {session_id}...")
                delete_session(session_id)
            except Exception as cleanup_error:
                print(f"Cleanup failed: {cleanup_error}")


if __name__ == "__main__":
    main()
