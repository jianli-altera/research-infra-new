"""
Excel Online Agent Query Example.

This example demonstrates using the Excel Online environment (browser-based) to:
1. Create a session with an Excel file (uploaded to OneDrive during initialization)
2. Run an agent query
3. Wait for completion
4. Fetch conversation history using the query data endpoint
5. Download the result

The Excel environment uses Microsoft OneDrive and Excel Online, which requires
Microsoft authentication credentials to be configured.

Usage:
    # Deploy the session API to Modal first:
    # modal deploy shortcut_webenv/webenv/cli/modal_session_deployment.py

    # Then run this example:
    # uv run python examples/python/excel_query_example.py

Environment Variables:
    SESSION_API_URL: Override the default session API URL
"""

import os
from pathlib import Path

from shortcut_sdk import WorkbookClient

# Server URL - replace with your deployment
# For local development: "http://localhost:8000"
# For Modal deployment: "https://your-app--spreadsheet-session-api.modal.run"
SERVER_URL = os.environ.get(
    "SESSION_API_URL",
    "https://fairies-dev--flint-spreadsheet-session-api.modal.run",
)

# Find a test file to upload (relative to this script file)
TEST_FILE = Path(__file__).parent.parent / "assets" / "empty.xlsx"


def main():
    """Create Excel session with file, run query, get conversation history."""
    print("=" * 60)
    print("EXCEL ONLINE AGENT QUERY EXAMPLE")
    print("Query with OneDrive Integration")
    print("=" * 60)

    # Check that the test file exists before creating the session
    if not TEST_FILE.exists():
        print(f"Test file not found: {TEST_FILE}")
        print("Please ensure an Excel file exists at that path.")
        return

    print(f"\nInitial file: {TEST_FILE}")

    # For Excel, the file must be provided during session creation
    # (it gets uploaded to OneDrive as part of initialization)
    with WorkbookClient(
        SERVER_URL,
        spreadsheet_type="excel",  # Use Excel Online environment
        api_url="https://staging.plugin.shortcut.ai",
        agent_url="https://staging-agent.fundamentalresearch.ai",
        init_file=TEST_FILE,  # File is uploaded to OneDrive during session creation
    ) as client:
        print(f"\n1. Session created: {client.session_id}")

        # Step 2: Run an agent query
        print("\n2. Running agent query...")
        query = "What data is in this spreadsheet?"

        query_result = client.run_query(query)
        query_id = query_result["queryId"]
        print(f"   Query started: {query_id}")

        # Step 3: Wait for completion
        print("\n3. Waiting for query completion...")
        completion = client.wait_for_query_completion(query_id, verbose=True)
        print(f"   Status: {completion['status']}")
        if completion["status"] == "failed":
            print(f"   Query failed: {completion.get('error', 'Unknown error')}")
            return
        print(f"   Duration: {completion.get('durationMs', 0) / 1000:.1f}s")

        # Step 4: Get query data (conversation history)
        print("\n4. Fetching conversation data...")
        query_data = client.get_query_data(query_id)

        # Display results
        print("\n   Query Data Results:")

        if query_data.get("conversation"):
            conv = query_data["conversation"]
            print("\n   Conversation Details:")
            print(f"     - ID: {conv.get('id', 'N/A')}")
            print(f"     - Name: {conv.get('name', 'N/A')}")
            print(f"     - Messages: {len(conv.get('messages', []))}")

            # Show messages
            messages = conv.get("messages", [])
            if messages:
                print("\n   Messages:")
                for i, msg in enumerate(messages[:5]):
                    msg_type = msg.get("type", msg.get("role", "unknown"))
                    content = str(msg.get("content", ""))
                    content_preview = content[:80] + "..." if len(content) > 80 else content
                    print(f"     {i + 1}. [{msg_type}] {content_preview}")

                if len(messages) > 5:
                    print(f"     ... and {len(messages) - 5} more messages")
        else:
            print("   No conversation data available")

        if query_data.get("console_errors"):
            print(f"\n   Console Errors: {len(query_data['console_errors'])}")
            for err in query_data["console_errors"][:3]:
                print(f"     - {err}")

        # Step 5: Download the result
        # Note: For Excel, this closes the browser tab and downloads from OneDrive
        print("\n5. Downloading result...")
        output_file = "/tmp/excel_query_result.xlsx"
        try:
            client.download_file(output_file)
            print(f"   Downloaded to: {output_file}")
        except Exception as e:
            print(f"   Download failed: {e}")

    print("\n" + "=" * 60)
    print("EXAMPLE COMPLETE!")
    print("=" * 60)


if __name__ == "__main__":
    main()
