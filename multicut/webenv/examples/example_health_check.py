"""Example: Health check

Demonstrates:
- Checking the service health status
"""

import asyncio

import httpx


async def main():
    """Check service health"""
    base_url = "https://dae6x308zcq9x1.r433.modal.host"

    async with httpx.AsyncClient() as client:
        response = await client.get(f"{base_url}/health")
        print(f"Health check: {response.json()}")


if __name__ == "__main__":
    print("SpreadJS Service Health Check")
    print("=" * 50)
    asyncio.run(main())
