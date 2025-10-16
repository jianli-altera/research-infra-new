"""Example: List active sessions

Demonstrates:
- Retrieving a list of all active sessions
"""

import asyncio

import httpx


async def main():
    """List all active sessions"""
    base_url = "https://dae6x308zcq9x1.r433.modal.host"

    async with httpx.AsyncClient() as client:
        response = await client.get(f"{base_url}/sessions")
        print(f"Active sessions: {response.json()}")


if __name__ == "__main__":
    print("List Active SpreadJS Sessions")
    print("=" * 50)
    asyncio.run(main())
