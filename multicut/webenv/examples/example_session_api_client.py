"""
Example client for the Session Management API

This demonstrates how to:
1. Health check the API
2. Create a new session (which creates a Modal sandbox and waits for it to be healthy)
3. Get session details with health status
4. List all sessions with health status
5. Delete a session
"""

import asyncio
import os
from typing import Optional

import httpx
from dotenv import load_dotenv

load_dotenv()


class SessionAPIClient:
    """Client for interacting with the Session Management API"""

    def __init__(self, api_url: str):
        self.api_url = api_url.rstrip("/")
        self.client = httpx.AsyncClient(timeout=120.0)

    async def create_session(
        self,
        session_id: str,
        port: int = 8000,
        timeout: int = 600,
        cpu: int = 1,
        memory: int = 1024,
        init_file_url: Optional[str] = None,
        api_url: str = "https://pr-403.shortcut.ai",
        agent_url: str = "https://longcut-xkfx.onrender.com/",
    ) -> dict:
        """Create a new session with a Modal sandbox"""
        response = await self.client.post(
            f"{self.api_url}/sessions",
            json={
                "session_id": session_id,
                "port": port,
                "timeout": timeout,
                "cpu": cpu,
                "memory": memory,
                "init_file_url": init_file_url,
                "api_url": api_url,
                "agent_url": agent_url,
            },
        )
        response.raise_for_status()
        return response.json()

    async def get_session(self, session_id: str) -> dict:
        """Get session details"""
        response = await self.client.get(f"{self.api_url}/sessions/{session_id}")
        response.raise_for_status()
        return response.json()

    async def list_sessions(self) -> dict:
        """List all sessions"""
        response = await self.client.get(f"{self.api_url}/sessions")
        response.raise_for_status()
        return response.json()

    async def delete_session(self, session_id: str) -> dict:
        """Delete a session and terminate its sandbox"""
        response = await self.client.delete(f"{self.api_url}/sessions/{session_id}")
        response.raise_for_status()
        return response.json()

    async def health_check(self) -> dict:
        """Check API health"""
        response = await self.client.get(f"{self.api_url}/health")
        response.raise_for_status()
        return response.json()

    async def close(self):
        """Close the HTTP client"""
        await self.client.aclose()


async def main():
    """Example usage of the Session API Client"""

    # Get API URL from environment or use default
    api_url = os.getenv("SESSION_API_URL", "http://localhost:8000")

    print(f"Connecting to Session API at: {api_url}\n")

    client = SessionAPIClient(api_url)

    try:
        # 1. Health check
        print("=" * 60)
        print("1. Checking API health...")
        print("=" * 60)
        health = await client.health_check()
        print(f"Health: {health}")
        print()

        # 2. Create a session
        print("=" * 60)
        print("2. Creating a new session...")
        print("=" * 60)
        print("Note: The API will wait for the tunnel to become healthy...")
        print("This may take 10-60 seconds...")
        session_id = "test-session-001"
        session = await client.create_session(
            session_id=session_id,
            port=8000,
            timeout=600,
            cpu=1,
            memory=1024,
        )
        print("Session created!")
        print(f"  Session ID: {session['session_id']}")
        print(f"  Sandbox ID: {session['sandbox_id']}")
        print(f"  Sandbox Name: {session['sandbox_name']}")
        print(f"  Tunnel URL: {session['tunnel_url']}")
        print(f"  Status: {session['status']}")
        print(f"  Is Healthy: {session.get('is_healthy', 'N/A')}")
        print(f"  Is Running: {session.get('is_running', 'N/A')}")
        print()

        # 3. Get session details
        print("=" * 60)
        print("3. Getting session details...")
        print("=" * 60)
        session_details = await client.get_session(session_id)
        print(f"Session ID: {session_details['session_id']}")
        print(f"Status: {session_details['status']}")
        print(f"Is Healthy: {session_details.get('is_healthy', 'N/A')}")
        print(f"Is Running: {session_details.get('is_running', 'N/A')}")
        print(f"Tunnel URL: {session_details['tunnel_url']}")
        print()

        # 4. List all sessions
        print("=" * 60)
        print("4. Listing all sessions...")
        print("=" * 60)
        all_sessions = await client.list_sessions()
        print(f"Total sessions: {all_sessions['total']}")
        for sess in all_sessions["sessions"]:
            health_status = "✓" if sess.get("is_healthy") else "✗"
            print(f"  - {sess['session_id']}: {sess['status']} {health_status}")
        print()

        # 5. Wait a bit before cleanup
        print("=" * 60)
        print("5. Waiting 5 seconds before cleanup...")
        print("=" * 60)
        await asyncio.sleep(5)

        # 6. Delete session
        print("=" * 60)
        print("6. Deleting session...")
        print("=" * 60)
        deleted = await client.delete_session(session_id)
        print(f"Session deleted: {deleted['message']}")
        print()

        print("=" * 60)
        print("Example completed successfully!")
        print("=" * 60)

    except httpx.HTTPStatusError as e:
        print(f"HTTP error occurred: {e}")
        print(f"Response: {e.response.text}")
    except Exception as e:
        print(f"Error occurred: {e}")
    finally:
        await client.close()


if __name__ == "__main__":
    asyncio.run(main())
