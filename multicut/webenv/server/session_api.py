"""
FastAPI Session Management API
Creates and manages Modal sandbox sessions for SpreadJS environments

!! NOTE: this is a stop-gap, the plan is to move this to multi-cut api server.
"""

import asyncio
import logging
import os
from datetime import datetime
from typing import Literal, Optional

import httpx
import modal
from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from multicut.webenv.server.modal_utils import app as sandbox_app
from multicut.webenv.server.modal_utils import build_sandbox_image, webenv_volume

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# In-memory session storage (could be replaced with a database)
sessions = modal.Dict.from_name("multicut-webenv-sessions", create_if_missing=True)

# Create FastAPI app
app = FastAPI(title="SpreadJS Session Management API", version="1.0.0")
session_router = APIRouter(prefix="/sessions")


async def check_tunnel_health(tunnel_url: str, timeout: float = 5.0) -> bool:
    """
    Check if the tunnel URL is healthy by calling its /health endpoint.

    Args:
        tunnel_url: The tunnel URL to check
        timeout: Timeout in seconds for the health check

    Returns:
        True if the tunnel is healthy, False otherwise
    """
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.get(f"{tunnel_url}/health")
            if response.status_code == 200:
                logger.info(f"Tunnel {tunnel_url} is healthy")
                return True
            else:
                logger.warning(
                    f"Tunnel {tunnel_url} returned status {response.status_code}"
                )
                return False
    except Exception as e:
        logger.warning(f"Failed to check tunnel health for {tunnel_url}: {e}")
        return False


async def wait_for_tunnel_ready(
    tunnel_url: str, session_id: str, max_attempts: int = 30, delay: float = 2.0
) -> bool:
    """
    Wait for the tunnel to become ready by repeatedly checking its health.

    Args:
        tunnel_url: The tunnel URL to check
        session_id: Session ID for logging
        max_attempts: Maximum number of health check attempts
        delay: Delay in seconds between attempts

    Returns:
        True if tunnel became ready, False if timeout
    """
    logger.info(f"Waiting for tunnel to become ready for session {session_id}...")

    for attempt in range(1, max_attempts + 1):
        logger.info(
            f"Health check attempt {attempt}/{max_attempts} for session {session_id}"
        )

        if await check_tunnel_health(tunnel_url):
            logger.info(
                f"Tunnel is ready for session {session_id} after {attempt} attempts"
            )
            return True

        if attempt < max_attempts:
            await asyncio.sleep(delay)

    logger.warning(
        f"Tunnel failed to become ready for session {session_id} after {max_attempts} attempts"
    )
    return False


class SessionCreateRequest(BaseModel):
    session_id: str
    port: int = 8000
    timeout: int = 600
    cpu: int = 1
    memory: int = 1024
    init_file_url: Optional[str] = None
    api_url: str = "https://pr-403.shortcut.ai"
    agent_url: str = "https://longcut-xkfx.onrender.com/"


class SessionResponse(BaseModel):
    session_id: str
    sandbox_id: str
    sandbox_name: str
    tunnel_url: str
    status: Literal["creating", "active", "stopped"]
    created_at: str
    port: int
    is_healthy: Optional[bool] = None
    is_running: Optional[bool] = None


@session_router.post("", response_model=SessionResponse)
async def create_session(request: SessionCreateRequest):
    """
    Create a new spreadsheet session with a Modal sandbox

    Returns tunnel URL, sandbox ID, and sandbox name
    """
    if await sessions.contains.aio(request.session_id):
        raise HTTPException(
            status_code=400, detail=f"Session {request.session_id} already exists"
        )

    try:
        logger.info(f"Creating session {request.session_id}...")

        # Build sandbox image
        logger.info("Building sandbox image...")
        sandbox_image = build_sandbox_image()

        # Get Vercel bypass header from environment
        vercel_bypass_header = os.getenv("VERCEL_BYPASS_HEADER", "")
        # Generate sandbox name
        sandbox_name = f"spreadjs-session-{request.session_id}"

        # Create Modal sandbox
        logger.info(f"Creating Modal sandbox for session {request.session_id}...")
        sandbox = modal.Sandbox.create(
            "uvicorn",
            "multicut.webenv.server.spreadjs_env_app:app",
            "--host",
            "0.0.0.0",
            "--port",
            str(request.port),
            app=sandbox_app,
            image=sandbox_image,
            timeout=request.timeout,
            cpu=request.cpu,
            memory=request.memory,
            volumes={"/data": webenv_volume},
            encrypted_ports=[request.port],
            secrets=[
                modal.Secret.from_dict({"VERCEL_BYPASS_HEADER": vercel_bypass_header})
            ],
            name=sandbox_name,
        )

        # Get tunnel URL
        logger.info("Creating tunnel...")
        tunnel = sandbox.tunnels()[request.port]
        tunnel_url = tunnel.url

        # Store session data
        session_data = {
            "session_id": request.session_id,
            "sandbox_id": sandbox.object_id,
            "sandbox_name": sandbox_name,
            "tunnel_url": tunnel_url,
            "status": "creating",
            "created_at": datetime.utcnow().isoformat(),
            "port": request.port,
            "init_file_url": request.init_file_url,
            "api_url": request.api_url,
            "agent_url": request.agent_url,
        }

        await sessions.put.aio(request.session_id, session_data)
        logger.info(f"Session {request.session_id} created successfully!")

        # Wait for tunnel to become ready and update status
        logger.info(f"Checking tunnel health for session {request.session_id}...")
        tunnel_ready = await wait_for_tunnel_ready(tunnel_url, request.session_id)

        if tunnel_ready:
            session_data["status"] = "active"
            await sessions.put.aio(request.session_id, session_data)
            logger.info(f"Session {request.session_id} is now active!")
        else:
            logger.warning(f"Session {request.session_id} created but tunnel not ready")

        # Return response without sandbox_object
        response_data = session_data.copy()
        return JSONResponse(status_code=201, content=response_data)

    except Exception as e:
        logger.error(f"Error creating session {request.session_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@session_router.get("/{session_id}")
async def get_session(session_id: str):
    """Get session status and details"""
    if not await sessions.contains.aio(session_id):
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")

    session_data = (await sessions.get.aio(session_id)).copy()

    # Check sandbox status
    try:
        sandbox = modal.Sandbox.from_id(session_data["sandbox_id"])
        sandbox.poll()
        is_running = sandbox.returncode is None
        session_data["is_running"] = is_running
        if not is_running:
            session_data["status"] = "stopped"
            # Update in storage
            updated_data = await sessions.get.aio(session_id)
            updated_data["status"] = "stopped"
            await sessions.put.aio(session_id, updated_data)
    except Exception as e:
        logger.warning(f"Could not check sandbox status: {e}")
        session_data["is_running"] = False

    # Check tunnel health and update status if currently creating
    if session_data["status"] == "creating" and session_data.get("is_running", False):
        tunnel_url = session_data.get("tunnel_url")
        if tunnel_url:
            is_healthy = await check_tunnel_health(tunnel_url)
            session_data["is_healthy"] = is_healthy

            if is_healthy:
                session_data["status"] = "active"
                # Update in storage
                updated_data = await sessions.get.aio(session_id)
                updated_data["status"] = "active"
                await sessions.put.aio(session_id, updated_data)
                logger.info(
                    f"Session {session_id} tunnel is healthy, status updated to active"
                )

    # Add health status for active sessions
    elif session_data["status"] == "active":
        tunnel_url = session_data.get("tunnel_url")
        if tunnel_url:
            is_healthy = await check_tunnel_health(tunnel_url)
            session_data["is_healthy"] = is_healthy
            if not is_healthy:
                session_data["status"] = "stopped"
                # Update in storage
                updated_data = await sessions.get.aio(session_id)
                updated_data["status"] = "stopped"
                await sessions.put.aio(session_id, updated_data)
                logger.info(
                    f"Session {session_id} tunnel is not healthy, status updated to stopped"
                )

    return JSONResponse(status_code=200, content=session_data)


@session_router.get("")
async def list_sessions():
    """List all sessions with health status"""
    session_list = []

    async for session_id, session_data in sessions.items.aio():
        session_copy = session_data.copy()

        # Check sandbox status
        try:
            sandbox = modal.Sandbox.from_id(session_data["sandbox_id"])
            sandbox.poll()
            is_running = sandbox.returncode is None
            session_copy["is_running"] = is_running
            if not is_running and session_copy["status"] != "stopped":
                session_copy["status"] = "stopped"
                # Update in storage
                updated_data = await sessions.get.aio(session_id)
                updated_data["status"] = "stopped"
                await sessions.put.aio(session_id, updated_data)
        except Exception:
            session_copy["is_running"] = False

        # Check tunnel health
        tunnel_url = session_copy.get("tunnel_url")
        if tunnel_url and session_copy.get("is_running", False):
            is_healthy = await check_tunnel_health(tunnel_url, timeout=3.0)
            session_copy["is_healthy"] = is_healthy

            # Update status to active if tunnel is healthy and status is creating
            if is_healthy and session_copy["status"] == "creating":
                session_copy["status"] = "active"
                # Update in storage
                updated_data = await sessions.get.aio(session_id)
                updated_data["status"] = "active"
                await sessions.put.aio(session_id, updated_data)

        session_list.append(session_copy)

    return JSONResponse(
        status_code=200, content={"total": len(session_list), "sessions": session_list}
    )


@session_router.delete("/{session_id}")
async def delete_session(session_id: str):
    """Delete a session and terminate its sandbox"""
    if not await sessions.contains.aio(session_id):
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")

    try:
        # Get session data
        session_data = await sessions.get.aio(session_id)

        # Try to terminate sandbox
        sandbox_id = session_data.get("sandbox_id")
        if sandbox_id:
            try:
                sandbox = modal.Sandbox.from_id(sandbox_id)
                sandbox.terminate()
                logger.info(f"Terminated sandbox for session {session_id}")
            except Exception as e:
                logger.warning(f"Could not terminate sandbox: {e}")

        # Remove from sessions
        await sessions.delete.aio(session_id)
        logger.info(f"Deleted session {session_id}")

        return JSONResponse(
            status_code=200,
            content={
                "message": f"Session {session_id} deleted",
                "session_id": session_id,
            },
        )

    except Exception as e:
        logger.error(f"Error deleting session {session_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# Health check endpoint
@app.get("/health")
async def health():
    """Health check endpoint"""
    return {"status": "healthy", "active_sessions": len(sessions)}


# Mount session router
app.include_router(session_router)
