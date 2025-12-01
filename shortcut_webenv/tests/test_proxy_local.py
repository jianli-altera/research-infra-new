#!/usr/bin/env python3
"""
Local testing script for proxy architecture.

Usage:
1. Start local session API server:
   python shortcut_webenv/webenv/cli/session_server_main.py

2. In another terminal, run this test:
   python shortcut_webenv/tests/test_proxy_local.py
"""

import asyncio
import sys
from typing import Any, Dict

import httpx

BASE_URL = "https://fairies-dev--prod-spreadsheet-session-api.modal.run"
AGENT_URL = f"{BASE_URL}/agents"


async def test_session_creation() -> Dict[str, Any]:
    """Test creating a session with proxy mode."""
    print("\n=== Test 1: Create Session with Proxy ===")

    async with httpx.AsyncClient(timeout=30.0) as client:
        session_id = f"test-local-{int(asyncio.get_event_loop().time())}"

        payload = {
            "session_id": session_id,
            "agent_url": AGENT_URL,
            "api_url": "https://pr-sc-2442.shortcut.ai",
            "spreadsheet_type": "spreadjs",
            "init_file_url": "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/files/task/benchmark_20251012_030817_50f17180/task_102-20_20251011_012353_run_1/outputs/output_20251012_032808.xlsx",
        }

        print(f"Creating session: {session_id}")
        print(f"Payload includes init_file_url: {payload['init_file_url'][:80]}...")

        response = await client.post(f"{BASE_URL}/sessions", json=payload)

        print(f"Status: {response.status_code}")

        if response.status_code == 201:
            data = response.json()
            print("✅ Session created successfully!")
            print(f"  Session ID: {data['session_id']}")
            print(f"  VM ID: {data['vm_id']}")
            print(f"  Agent URL: {data['agent_url']}")
            print(f"  Tunnel URL: {data['tunnel_url']}")
            print(f"  Use Proxy: {data.get('use_proxy', True)}")

            # Verify agent_url matches what we sent
            if data["agent_url"] == AGENT_URL:
                print("✅ Agent URL correctly returned (same as input)")
            else:
                print(
                    f"❌ Agent URL mismatch! Expected {AGENT_URL}, got {data['agent_url']}"
                )

            return data
        else:
            print(f"❌ Failed to create session: {response.text}")
            sys.exit(1)


async def test_get_session(session_id: str) -> None:
    """Test getting session details."""
    print("\n=== Test 2: Get Session Details ===")

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.get(f"{BASE_URL}/sessions/{session_id}")

        print(f"Status: {response.status_code}")

        if response.status_code == 200:
            data = response.json()
            print("✅ Session details retrieved!")
            print(f"  Status: {data['status']}")
            print(f"  Is Alive: {data['is_alive']}")
        else:
            print(f"❌ Failed to get session: {response.text}")


async def test_list_sessions() -> None:
    """Test listing all sessions."""
    print("\n=== Test 3: List All Sessions ===")

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.get(f"{BASE_URL}/sessions")

        print(f"Status: {response.status_code}")

        if response.status_code == 200:
            data = response.json()
            print(f"✅ Found {len(data['sessions'])} session(s)")
            for session in data["sessions"][:5]:  # Show first 5
                print(f"  - {session['session_id']}: {session['status']}")
        else:
            print(f"❌ Failed to list sessions: {response.text}")


async def test_agent_event_post(session_id: str) -> str:
    """Test posting an event to the agent proxy."""
    print("\n=== Test 4: Post Agent Event ===")

    async with httpx.AsyncClient(timeout=30.0) as client:
        client_id = session_id  # Use session_id as client_id
        tool_call_id = f"call_{int(asyncio.get_event_loop().time())}"

        payload = {
            "name": "execute-code",
            "data": {
                "tool_call_id": tool_call_id,
                "code": "console.log('Hello from proxy test!');",
            },
        }

        print(f"Posting event to: {AGENT_URL}/{client_id}/events")
        print(f"Tool call ID: {tool_call_id}")

        response = await client.post(f"{AGENT_URL}/{client_id}/events", json=payload)

        print(f"Status: {response.status_code}")

        if response.status_code == 200:
            data = response.json()
            print("✅ Event posted successfully!")
            print(f"  Message: {data.get('message')}")
            return tool_call_id
        else:
            print(f"❌ Failed to post event: {response.text}")
            print("Note: This might fail if sandbox is not fully initialized yet")
            return tool_call_id


async def test_agent_exec_poll(tool_call_id: str) -> None:
    """Test polling for execution results."""
    print("\n=== Test 5: Poll for Execution Results ===")

    async with httpx.AsyncClient(timeout=35.0) as client:
        print(f"Polling: {AGENT_URL}/{tool_call_id}/exec")
        print("Waiting up to 30 seconds for result...")

        try:
            response = await client.get(
                f"{AGENT_URL}/{tool_call_id}/exec", params={"timeout": 30}
            )

            print(f"Status: {response.status_code}")

            if response.status_code == 200:
                data = response.json()
                print("✅ Result received!")
                print(f"  Data: {data}")
            elif response.status_code == 404:
                print("⚠️  Tool call not found (sandbox may not be ready)")
            else:
                print(f"❌ Failed to get result: {response.text}")
        except httpx.TimeoutException:
            print("⏱️  Polling timed out (no result within 30s)")


async def test_checkpoint_download(session_id: str) -> None:
    """Test checkpoint download endpoint."""
    print("\n=== Test 6: Download Checkpoint ===")

    async with httpx.AsyncClient(timeout=30.0) as client:
        print(f"Downloading checkpoint for session: {session_id}")

        response = await client.post(
            f"{BASE_URL}/sessions/{session_id}/download_checkpoint"
        )

        print(f"Status: {response.status_code}")

        if response.status_code == 200:
            print("✅ Checkpoint downloaded successfully!")
            print(f"  Content-Type: {response.headers.get('content-type')}")
            print(f"  Size: {len(response.content)} bytes")
        elif response.status_code == 504:
            print("⏱️  Checkpoint download timed out")
        else:
            print(f"❌ Failed to download checkpoint: {response.text}")


async def test_delete_session(session_id: str) -> None:
    """Test deleting a session."""
    print("\n=== Test 7: Delete Session ===")

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.delete(f"{BASE_URL}/sessions/{session_id}")

        print(f"Status: {response.status_code}")

        if response.status_code == 200:
            data = response.json()
            print("✅ Session deleted successfully!")
            print(f"  Message: {data['message']}")
        else:
            print(f"❌ Failed to delete session: {response.text}")


async def main():
    """Run all tests."""
    print("=" * 60)
    print("Testing Proxy Architecture - Local Server")
    print("=" * 60)
    print(f"Base URL: {BASE_URL}")
    print(f"Agent URL: {AGENT_URL}")
    print("=" * 60)

    try:
        # Test session management
        session_data = await test_session_creation()
        session_id = session_data["session_id"]

        await test_get_session(session_id)
        await test_list_sessions()

        # Test agent proxy (may fail if sandbox not ready)
        print("\n⚠️  Agent proxy tests may fail if sandbox is still initializing...")
        tool_call_id = await test_agent_event_post(session_id)
        await test_agent_exec_poll(tool_call_id)

        # Test checkpoint
        await test_checkpoint_download(session_id)

        # Cleanup
        await test_delete_session(session_id)

        print("\n" + "=" * 60)
        print("✅ All tests completed!")
        print("=" * 60)

    except httpx.ConnectError:
        print("\n❌ Connection failed!")
        print("Make sure the local server is running:")
        print("  python shortcut_webenv/webenv/cli/session_server_main.py")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Unexpected error: {e}")
        import traceback

        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
