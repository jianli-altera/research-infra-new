"""
Test script to verify that os.kill(os.getpid(), signal.SIGTERM) properly
terminates a Modal sandbox.

This script:
1. Creates a minimal Modal sandbox running a simple FastAPI server
2. Calls an endpoint that triggers self-termination via SIGTERM
3. Verifies the sandbox actually terminates

Usage:
    modal run shortcut_webenv/webenv/cli/test_sandbox_self_terminate.py
"""

import asyncio
import logging
import time

import httpx
import modal

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Create a simple test app
test_app = modal.App.lookup("test-sandbox-self-terminate", create_if_missing=True)

# Minimal image with just FastAPI
test_image = modal.Image.debian_slim(python_version="3.12").pip_install(
    "fastapi", "uvicorn"
)

# Inline FastAPI app code that will run in the sandbox
FASTAPI_CODE = '''
import os
import signal
import asyncio
from fastapi import FastAPI

app = FastAPI()

@app.get("/health")
async def health():
    return {"status": "healthy", "pid": os.getpid()}

@app.post("/self-terminate")
async def self_terminate():
    """Trigger self-termination after a brief delay"""
    pid = os.getpid()
    print(f"Self-termination requested. PID: {pid}")

    # Schedule termination after response is sent
    async def delayed_kill():
        await asyncio.sleep(1)  # Give time for response to be sent
        print(f"Sending SIGTERM to PID {pid}...")
        os.kill(pid, signal.SIGTERM)

    asyncio.create_task(delayed_kill())
    return {"status": "terminating", "pid": pid}

@app.post("/self-terminate-immediate")
async def self_terminate_immediate():
    """Trigger immediate self-termination (may not return response)"""
    pid = os.getpid()
    print(f"Immediate self-termination. PID: {pid}")
    os.kill(pid, signal.SIGTERM)
    return {"status": "should not see this"}
'''


async def test_sandbox_self_terminate():
    """
    Test that os.kill(os.getpid(), signal.SIGTERM) terminates a Modal sandbox.
    """
    logger.info("=" * 60)
    logger.info("Testing sandbox self-termination via SIGTERM")
    logger.info("=" * 60)

    # Create sandbox with inline FastAPI app
    logger.info("Creating test sandbox...")

    sandbox = modal.Sandbox.create(
        "python",
        "-c",
        f"""
{FASTAPI_CODE}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
""",
        app=test_app,
        image=test_image,
        timeout=300,  # 5 minutes max
        cpu=0.5,
        memory=512,
        encrypted_ports=[8000],
    )

    tunnel = sandbox.tunnels()[8000]
    tunnel_url = tunnel.url
    sandbox_id = sandbox.object_id

    logger.info(f"Sandbox created: {sandbox_id}")
    logger.info(f"Tunnel URL: {tunnel_url}")

    # Wait for sandbox to be ready
    logger.info("Waiting for sandbox to be ready...")
    async with httpx.AsyncClient(timeout=30.0) as client:
        for attempt in range(15):
            try:
                response = await client.get(f"{tunnel_url}/health")
                if response.status_code == 200:
                    health_data = response.json()
                    logger.info(f"Sandbox healthy! PID: {health_data.get('pid')}")
                    break
            except Exception as e:
                logger.info(f"Attempt {attempt + 1}/15: {e}")
            await asyncio.sleep(2)
        else:
            logger.error("Sandbox did not become healthy!")
            sandbox.terminate()
            return False

    # Check sandbox status before termination
    sandbox.poll()
    logger.info(
        f"Sandbox status before self-terminate: returncode={sandbox.returncode}"
    )

    # Trigger self-termination
    logger.info("Triggering self-termination via /self-terminate endpoint...")
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(f"{tunnel_url}/self-terminate")
            logger.info(f"Self-terminate response: {response.json()}")
    except Exception as e:
        logger.warning(f"Error calling self-terminate (may be expected): {e}")

    # Wait and check if sandbox terminated
    logger.info("Waiting for sandbox to terminate...")
    terminated = False
    for i in range(30):  # Wait up to 30 seconds
        await asyncio.sleep(1)
        sandbox.poll()

        if sandbox.returncode is not None:
            logger.info(f"Sandbox terminated! Return code: {sandbox.returncode}")
            terminated = True
            break

        # Also check if health endpoint fails (sandbox died)
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                response = await client.get(f"{tunnel_url}/health")
                logger.info(
                    f"  [{i + 1}s] Sandbox still running (health: {response.status_code})"
                )
        except Exception:
            logger.info(
                f"  [{i + 1}s] Health check failed (sandbox may be terminating)"
            )

    # Final verification
    sandbox.poll()
    logger.info("=" * 60)
    if terminated or sandbox.returncode is not None:
        logger.info(
            f"SUCCESS: Sandbox self-terminated with return code: {sandbox.returncode}"
        )
        logger.info("os.kill(os.getpid(), signal.SIGTERM) WORKS for Modal sandboxes!")
        return True
    else:
        logger.error("FAILED: Sandbox did not self-terminate")
        logger.info("Manually terminating sandbox...")
        sandbox.terminate()
        return False


if __name__ == "__main__":
    result = asyncio.run(test_sandbox_self_terminate())
    exit(0 if result else 1)
