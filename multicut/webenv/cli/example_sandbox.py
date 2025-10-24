"""
Debug script to test sandbox creation and start_session flow
Similar to the /sessions endpoint but as a standalone script
"""

import asyncio
import logging
import uuid
from datetime import datetime

import httpx
import modal

from multicut.webenv.constants import VOLUME_MOUNT_PATH
from multicut.webenv.server.modal_utils import app as sandbox_app
from multicut.webenv.server.modal_utils import (
    build_sandbox_image,
    vercel_secret,
    webenv_volume,
)
from multicut.webenv.server.session_api import wait_for_tunnel_ready

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def submit_user_query(client: httpx.AsyncClient, base_url: str, session_id: str):
    """Submit a user query to the session"""
    print("\nSubmitting user query...")
    response = await client.post(
        f"{base_url}/user_input",
        json={
            "session_id": session_id,
            "user_query": "create a fibbonaci sequence in column A for 10 numbers",
            "timeout_ms": 60000,
        },
    )
    print(f"User input response: {response.json()}")
    return response


async def create_and_start_sandbox(
    session_id: str,
    init_file_url: str = "",
    api_url: str = "https://pr-sc-2442.shortcut.ai",
    agent_url: str = "https://longcut-xkfx.onrender.com",
    port: int = 8000,
    timeout: int = 600,
    cpu: int = 3,
    memory: int = 2048,
    record_video: bool = False,
    video_dir: str = f"{VOLUME_MOUNT_PATH}/session_videos",
):
    """
    Create a Modal sandbox and start a browser session in it.

    Args:
        session_id: Unique identifier for this session
        init_file_url: Optional URL to initial file to load
        api_url: The spreadsheet API URL (frontend)
        agent_url: The agent server/proxy API URL
        port: Port to expose the sandbox on
        timeout: Sandbox timeout in seconds
        cpu: Number of CPU cores
        memory: Memory in MB
        record_video: Whether to record video of the session
        video_dir: Directory to save video recordings (defaults to /data/session_videos)
    """
    logger.info("=" * 80)
    logger.info(f"🚀 Starting sandbox creation for session: {session_id}")
    logger.info("=" * 80)

    # Step 1: Build sandbox image
    logger.info("📦 Building sandbox image...")
    sandbox_image = build_sandbox_image()

    # Generate sandbox name
    sandbox_name = f"debug-sandbox-{uuid.uuid4().hex[:8]}"

    # Step 2: Create Modal sandbox
    logger.info(f"🏗️  Creating Modal sandbox: {sandbox_name}")
    logger.info(f"   - CPU: {cpu} cores")
    logger.info(f"   - Memory: {memory} MB")
    logger.info(f"   - Port: {port}")
    logger.info(f"   - Timeout: {timeout}s")

    sandbox = modal.Sandbox.create(
        "uvicorn",
        "multicut.webenv.server.spreadjs_env_app:app",
        "--host",
        "0.0.0.0",
        "--port",
        str(port),
        app=sandbox_app,
        image=sandbox_image,
        timeout=timeout,
        cpu=cpu,
        memory=memory,
        volumes={VOLUME_MOUNT_PATH: webenv_volume},
        encrypted_ports=[port],
        secrets=[vercel_secret],
        name=sandbox_name,
    )

    # Get tunnel URL
    tunnel = sandbox.tunnels()[port]
    tunnel_url = tunnel.url

    logger.info("✓ Sandbox created!")
    logger.info(f"   - Sandbox ID: {sandbox.object_id}")
    logger.info(f"   - Sandbox Name: {sandbox_name}")
    logger.info(f"   - Tunnel URL: {tunnel_url}")

    # Step 3: Wait for tunnel to become ready
    logger.info("⏳ Waiting for sandbox tunnel to be healthy...")
    tunnel_ready = await wait_for_tunnel_ready(tunnel_url, session_id)

    if not tunnel_ready:
        logger.error("✗ Sandbox tunnel did not become healthy in time!")
        sandbox.terminate()
        return None

    # Step 5: Call the sandbox's /start_session endpoint
    logger.info("=" * 80)
    logger.info("🎬 Starting browser session in sandbox...")
    logger.info("=" * 80)
    logger.info(f"   - Session ID: {session_id}")
    logger.info(f"   - Init File URL: {init_file_url or '(none)'}")
    logger.info(f"   - Frontend URL: {api_url}")
    logger.info(f"   - Agent URL: {agent_url}")
    logger.info(f"   - Record Video: {record_video}")
    if record_video:
        logger.info(
            f"   - Video Directory: {video_dir} (will save as error_{session_id}_*.webm on failure)"
        )

    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.post(
                f"{tunnel_url}/start_session",
                json={
                    "session_id": session_id,
                    "input_file_uri": init_file_url,
                    "frontend_url": api_url,
                    "agent_url": agent_url,
                    "record_video": record_video,
                    "video_dir": video_dir,
                },
            )
            response.raise_for_status()
            result = response.json()

        logger.info("✓ Browser session started successfully!")
        logger.info(f"   Response: {result}")

        logger.info("=" * 80)
        logger.info("🎉 SUCCESS! Sandbox is ready to use")
        logger.info("=" * 80)
        logger.info(f"   Tunnel URL: {tunnel_url}")
        logger.info(f"   Sandbox ID: {sandbox.object_id}")
        logger.info(f"   Session ID: {session_id}")
        logger.info("=" * 80)

        return {
            "sandbox_id": sandbox.object_id,
            "sandbox_name": sandbox_name,
            "tunnel_url": tunnel_url,
            "session_id": session_id,
            "port": port,
            "created_at": datetime.utcnow().isoformat(),
            "start_session_response": result,
        }

    except httpx.HTTPError as e:
        logger.error(f"✗ HTTP error starting session: {e}")
        if hasattr(e, "response") and e.response is not None:
            response_text = e.response.text
            logger.error(f"   Response body: {response_text}")
            # Check if video path is in the error message
            if "video saved to:" in response_text:
                logger.info(
                    "📹 Error video was saved - check the response above for the path"
                )
        sandbox.terminate()
        return None
    except Exception as e:
        logger.error(f"✗ Error starting session: {e}")
        sandbox.terminate()
        return None


async def terminate_sandbox(client: httpx.AsyncClient, base_url: str, session_id: str):
    """Terminate the sandbox"""
    async with httpx.AsyncClient(timeout=120.0) as client:
        response = await client.post(
            f"{base_url}/stop_session", json={"session_id": session_id}
        )
        response.raise_for_status()
        return response.json()


async def main():
    """Main function to run the debug script"""
    # Generate a unique session ID
    session_id = f"debug-session-{uuid.uuid4().hex[:8]}"

    # Create and start the sandbox
    result = await create_and_start_sandbox(
        session_id=session_id,
        init_file_url="https://shortcut-longdev--benchmark-service-benchmark-api.modal.run/files/task/benchmark_20251012_030817_50f17180/task_102-20_20251011_012353_run_1/outputs/output_20251012_032808.xlsx",
        api_url="https://pr-sc-2442.shortcut.ai",
        agent_url="https://fairies-training2--agent-proxy-agent-proxy-api.modal.run/agents",
        port=8000,
        timeout=600,
        cpu=3,
        memory=2048,
        record_video=True,  # Enable video recording to debug issues
        video_dir=f"{VOLUME_MOUNT_PATH}/session_videos",  # Save to mounted volume
    )

    if not result:
        logger.error("✗ Failed to create and start sandbox")
        return

    logger.info("\n📋 Sandbox Details:")
    logger.info("   Keep this sandbox running to test it!")
    logger.info(f"   Sandbox ID: {result['sandbox_id']}")
    logger.info(f"   Tunnel URL: {result['tunnel_url']}")
    logger.info(f"   Session ID: {result['session_id']}")
    logger.info("\n   Press Ctrl+C to terminate...")

    # Keep the script running so the sandbox stays alive
    async with httpx.AsyncClient(timeout=120.0) as client:
        await submit_user_query(client, result["tunnel_url"], result["session_id"])

    await asyncio.sleep(10)

    await terminate_sandbox(client, result["tunnel_url"], result["session_id"])


if __name__ == "__main__":
    asyncio.run(main())
