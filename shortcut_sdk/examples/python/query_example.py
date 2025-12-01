"""
Agent Query Example with Share Link and Conversation History.

This example demonstrates using the spreadjs environment (browser-based) to:
1. Create a session with the spreadjs environment
2. Upload a file
3. Run an agent query
4. Wait for completion
5. Fetch share link and conversation history using the new query data endpoint
6. Download the result

Usage:
    # Start the session API server locally:
    # python -m multicut.webenv.cli.main

    # Or deploy test Modal app:
    # modal deploy shortcut_webenv/webenv/cli/modal_session_deployment_test.py

    # Then run this example:
    # uv run python examples/python/query_example.py
"""

from pathlib import Path

from shortcut_sdk import WorkbookClient

# Server URL - replace with your test deployment
# Example: "https://your-username--spreadsheet-session-api-test-query-data-session-api.modal.run"
SERVER_URL = "http://localhost:8000"  # Using local server

# Find a test file to upload (relative to this script file)
TEST_FILE = Path(__file__).parent.parent / "assets" / "empty.xlsx"


def main():
    """Single example: Upload file, run query, get share link and conversation."""
    print("=" * 60)
    print("SPREADJS AGENT QUERY EXAMPLE")
    print("Query Data Endpoint (Share Link + Conversation)")
    print("=" * 60)

    with WorkbookClient(
        SERVER_URL,
        spreadsheet_type="spreadjs",
        api_url="https://staging.tryshortcut.ai",
        agent_url="https://staging-agent.fundamentalresearch.ai",  # Use deployed agent server
    ) as client:
        print(f"\n✓ Session created: {client.session_id}")

        # Step 1: Upload a file
        print(f"\n1. Uploading file: {TEST_FILE}")
        if not TEST_FILE.exists():
            print(f"   ✗ Test file not found: {TEST_FILE}")
            print("   Creating a simple test query without file upload...")
            return
        else:
            upload_result = client.upload_file(str(TEST_FILE))
            print(f"   ✓ Uploaded: {upload_result['filename']}")
            print(f"   ✓ File size: {upload_result['size']} bytes")

        # Step 2: Run an agent query
        print("\n2. Running agent query...")
        query = "Type 1 into cell A1"

        query_result = client.run_query(query)
        query_id = query_result["queryId"]
        print(f"   ✓ Query started: {query_id}")

        # Step 3: Wait for completion
        print("\n3. Waiting for query completion...")
        completion = client.wait_for_query_completion(query_id, verbose=True)
        print(f"   ✓ Status: {completion['status']}")
        if completion["status"] == "failed":
            print(f"   ✗ Query failed: {completion['error']}")
            return
        print(f"   ✓ Duration: {completion.get('durationMs', 0) / 1000:.1f}s")

        # Step 4: Get query data (share link and conversation) - NEW ENDPOINT!
        print("\n4. Fetching share link and conversation data...")
        query_data = client.get_query_data(query_id)

        # Step 5: Display results
        print("\n5. Query Data Results:")
        if query_data.get("share_link"):
            print(f"   ✓ Share Link: {query_data['share_link']}")
            print(f"   ✓ Share ID: {query_data['share_id']}")
        else:
            print("   ✗ No share link available")

        if query_data.get("conversation"):
            conv = query_data["conversation"]
            print("\n   ✓ Conversation Details:")
            print(f"     - ID: {conv['id']}")
            print(f"     - Name: {conv['name']}")
            print(f"     - Messages: {len(conv['messages'])}")
            print(f"     - Created: {conv['createdAt']}")
            print(f"     - Updated: {conv['lastUpdatedAt']}")

            # Show first few messages
            if conv["messages"]:
                print("\n   First few messages:")
                for i, msg in enumerate(conv["messages"][:3]):
                    role = msg.get("role", "unknown")
                    content_preview = str(msg.get("content", ""))[:60]
                    print(f"     {i + 1}. [{role}] {content_preview}...")

                if len(conv["messages"]) > 3:
                    print(f"     ... and {len(conv['messages']) - 3} more messages")
        else:
            print("   ✗ No conversation data available")

        if query_data.get("console_errors"):
            print(f"\n   ⚠ Console Errors: {len(query_data['console_errors'])}")
            for err in query_data["console_errors"][:3]:
                print(f"     - {err}")

        # Step 6: Download the result
        print("\n6. Downloading result...")
        output_file = "/tmp/query_result.xlsx"
        client.download_file(output_file)
        print(f"   ✓ Downloaded to: {output_file}")

    print("\n" + "=" * 60)
    print("✓ EXAMPLE COMPLETE!")
    print("=" * 60)


if __name__ == "__main__":
    main()
