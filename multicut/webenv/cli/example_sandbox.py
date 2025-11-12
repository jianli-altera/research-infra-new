"""
Debug script to test sandbox creation and start_session flow
Similar to the /sessions endpoint but as a standalone script

Supports multiple sheet environment types:
- spreadjs: Standard SpreadJS with browser automation
- headless-spreadjs: Headless SpreadJS Node.js server
- excel: Excel environment (if implemented)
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
    better_auth_secret,
    build_headless_image,
    build_sandbox_image,
    headless_app,
    vercel_secret,
    webenv_volume,
)
from multicut.webenv.server.models import SheetEnvType
from multicut.webenv.server.session_api import wait_for_tunnel_ready

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def submit_user_query(client: httpx.AsyncClient, base_url: str, session_id: str):
    """Submit a user query to the session"""
    print("\nSubmitting user query...")
    response = await client.post(
        f"{base_url}/sessions/{session_id}/user_input",
        json={
            "user_query": "create a fibbonaci sequence in column A for 10 numbers",
            "timeout_ms": 60000,
        },
    )
    print(f"User input response: {response.json()}")
    return response


async def create_and_start_sandbox(
    session_id: str,
    spreadsheet_type: SheetEnvType = "spreadjs",
    init_file_url: str = "",
    api_url: str = "https://staging.tryshortcut.ai",
    agent_url: str = "staging-agent.fundamentalresearch.ai",
    port: int = 8000,
    timeout: int = 600,
    cpu: int = 3,
    memory: int = 2048,
    record_video: bool = False,
):
    """
    Create a Modal sandbox and start a browser session in it.

    Args:
        session_id: Unique identifier for this session
        spreadsheet_type: Type of sheet environment (spreadjs, headless-spreadjs, excel)
        init_file_url: Optional URL to initial file to load
        api_url: The spreadsheet API URL (frontend)
        agent_url: The agent server/proxy API URL
        port: Port to expose the sandbox on
        timeout: Sandbox timeout in seconds
        cpu: Number of CPU cores
        memory: Memory in MB
        record_video: Whether to record video of the session
    """
    logger.info("=" * 80)
    logger.info(f"🚀 Starting sandbox creation for session: {session_id}")
    logger.info(f"   Type: {spreadsheet_type}")
    logger.info("=" * 80)

    # Generate sandbox name
    sandbox_name = f"debug-{spreadsheet_type}-{uuid.uuid4().hex[:8]}"

    # Step 1 & 2: Create Modal sandbox based on type
    logger.info(f"🏗️  Creating Modal sandbox: {sandbox_name}")
    logger.info(f"   - Type: {spreadsheet_type}")
    logger.info(f"   - CPU: {cpu} cores")
    logger.info(f"   - Memory: {memory} MB")
    logger.info(f"   - Port: {port}")
    logger.info(f"   - Timeout: {timeout}s")

    if spreadsheet_type == "headless-spreadjs":
        # Create headless SpreadJS sandbox
        logger.info("📦 Using pre-built headless SpreadJS Docker image...")

        # Get headless image from modal_utils
        headless_image = build_headless_image()

        # TODO: read BYPASS_TOKEN from the secret instead of hardcoding
        sandbox = modal.Sandbox.create(
            app=headless_app,
            image=headless_image,
            secrets=[modal.Secret.from_dict({"BYPASS_TOKEN": "iloveshortcutai"})],
            timeout=timeout,
            cpu=cpu,
            memory=memory,
            encrypted_ports=[port],
            name=sandbox_name,
        )
    else:
        # Standard spreadjs or excel sandbox
        logger.info("📦 Building sandbox image...")
        sandbox_image = build_sandbox_image()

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
            secrets=[vercel_secret, better_auth_secret],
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

    # Step 5: Call the sandbox's POST /sessions endpoint to initialize session
    logger.info("=" * 80)
    logger.info("🎬 Initializing session in sandbox...")
    logger.info("=" * 80)
    logger.info(f"   - Session ID: {session_id}")
    logger.info(f"   - Init File URL: {init_file_url or '(none)'}")
    logger.info(f"   - Frontend URL: {api_url}")
    logger.info(f"   - Agent URL: {agent_url}")
    logger.info(f"   - Record Video: {record_video}")

    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.post(
                f"{tunnel_url}/sessions",
                json={
                    "session_id": session_id,
                    "init_file_url": init_file_url or "",
                    "api_url": api_url,
                    "agent_url": agent_url,
                    "record_video": record_video,
                },
            )
            response.raise_for_status()
            result = response.json()

        logger.info("✓ Session initialized successfully!")
        logger.info(f"   Response: {result}")
    except httpx.HTTPError as e:
        logger.error(f"✗ HTTP error initializing session: {e}")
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
        logger.error(f"✗ Error initializing session: {e}")
        sandbox.terminate()
        return None

    logger.info("=" * 80)
    logger.info("🎉 SUCCESS! Sandbox is ready to use")
    logger.info("=" * 80)
    logger.info(f"   Type: {spreadsheet_type}")
    logger.info(f"   Tunnel URL: {tunnel_url}")
    logger.info(f"   Sandbox ID: {sandbox.object_id}")
    logger.info(f"   Session ID: {session_id}")
    logger.info("=" * 80)

    return {
        "sandbox_id": sandbox.object_id,
        "sandbox_name": sandbox_name,
        "tunnel_url": tunnel_url,
        "session_id": session_id,
        "spreadsheet_type": spreadsheet_type,
        "port": port,
        "created_at": datetime.utcnow().isoformat(),
        "start_session_response": result,
    }


async def terminate_sandbox(tunnel_url: str, session_id: str):
    """
    Terminate the sandbox session.
    """
    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.delete(f"{tunnel_url}/sessions/{session_id}")
            response.raise_for_status()
            return response.json()
    except Exception as e:
        logger.warning(f"Failed to terminate session: {e}")
        return None


async def main(spreadsheet_type: SheetEnvType):
    """
    Main function to run the debug script.

    Change spreadsheet_type to test different environments:
    - "spreadjs": Standard browser-based SpreadJS (default)
    - "headless-spreadjs": Headless Node.js server
    - "excel": Excel environment (if implemented)
    """
    # Generate a unique session ID
    session_id = f"debug-session-{uuid.uuid4().hex[:8]}"

    # Adjust defaults based on type
    if spreadsheet_type == "headless-spreadjs":
        default_port = 3000
        default_cpu = 2
        default_memory = 2048
        default_timeout = 1800  # 30 minutes
    else:
        default_port = 8000
        default_cpu = 3
        default_memory = 2048
        default_timeout = 600  # 10 minutes

    # Create and start the sandbox
    result = await create_and_start_sandbox(
        session_id=session_id,
        spreadsheet_type=spreadsheet_type,
        init_file_url="https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/files/task/benchmark_20251012_030817_50f17180/task_102-20_20251011_012353_run_1/outputs/output_20251012_032808.xlsx",
        api_url="https://staging.shortcut.ai",
        agent_url="staging-agent.fundamentalresearch.ai",
        port=default_port,
        timeout=default_timeout,
        cpu=default_cpu,
        memory=default_memory,
        record_video=True,  # Enable video recording to debug issues
    )

    if not result:
        logger.error("✗ Failed to create and start sandbox")
        return

    logger.info("\n📋 Sandbox Details:")
    logger.info("   Keep this sandbox running to test it!")
    logger.info(f"   Type: {result['spreadsheet_type']}")
    logger.info(f"   Sandbox ID: {result['sandbox_id']}")
    logger.info(f"   Tunnel URL: {result['tunnel_url']}")
    logger.info(f"   Session ID: {result['session_id']}")
    logger.info("\n   Press Ctrl+C to terminate...")

    # Keep the script running so the sandbox stays alive
    # Only submit user query for browser-based types
    if spreadsheet_type != "headless-spreadjs":
        async with httpx.AsyncClient(timeout=120.0) as client:
            await submit_user_query(client, result["tunnel_url"], result["session_id"])

    await asyncio.sleep(10)

    await terminate_sandbox(result["tunnel_url"], result["session_id"])


if __name__ == "__main__":
    sheet_env_type = "spreadjs"
    asyncio.run(main(sheet_env_type))
