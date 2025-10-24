"""
FastAPI Session Management API
Creates and manages Modal sandbox sessions for SpreadJS environments

!! NOTE: this is a stop-gap, the plan is to move this to multi-cut api server.
"""

import asyncio
import logging
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Literal, Optional

import httpx
import modal
from fastapi import APIRouter, FastAPI, HTTPException, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from multicut.webenv.constants import VOLUME_MOUNT_PATH
from multicut.webenv.server.modal_utils import app as sandbox_app
from multicut.webenv.server.modal_utils import (
    build_sandbox_image,
    vercel_secret,
    webenv_volume,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# In-memory session storage (could be replaced with a database)
sessions = modal.Dict.from_name("multicut-webenv-sessions", create_if_missing=True)

# Global HTTP client for reuse across requests
http_client: Optional[httpx.AsyncClient] = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage HTTP client lifecycle"""
    global http_client

    # Startup: create shared HTTP client
    http_client = httpx.AsyncClient(timeout=120.0)
    logger.info("HTTP client initialized")

    yield

    # Shutdown: close HTTP client
    if http_client:
        await http_client.aclose()
        logger.info("HTTP client closed")


# Create FastAPI app with lifespan
app = FastAPI(
    title="SpreadJS Session Management API", version="1.0.0", lifespan=lifespan
)
session_router = APIRouter(prefix="/sessions")
vm_router = APIRouter(prefix="/vms")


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
        response = await http_client.get(f"{tunnel_url}/health", timeout=timeout)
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
    spreadsheet_type: str = "spreadjs"  # excel, sheets, etc
    # the vm id to use for the session (reuse existing VM)
    vm_id: Optional[str] = None
    init_file_url: Optional[str] = None  # Optional - initial file to load
    # the spreadsheet api url
    api_url: str = "https://pr-sc-2442.shortcut.ai"
    # the agent server/proxy api url (defaults to localhost /agents in unified sandbox)
    agent_url: str = "http://localhost:8000/agents"
    # Infrastructure params (optional, for advanced use)
    port: int = 8000
    timeout: int = 12 * 60 * 60  # 12 hours
    cpu: int = 3  # 3 CPU cores because we need browser
    memory: int = 2048


class VMCreateRequest(BaseModel):
    session_id: str
    # Infrastructure params
    port: int = 8000
    timeout: int = 12 * 60 * 60  # 12 hours
    cpu: int = 1
    memory: int = 1024


class VMResponse(BaseModel):
    vm_id: str
    vm_name: str
    tunnel_url: str
    port: int
    created_at: str
    is_healthy: Optional[bool] = None


class SessionResponse(BaseModel):
    session_id: str
    vm_id: str
    tunnel_url: str
    status: Literal["creating", "active", "stopped"]
    created_at: str


async def _create_vm_internal(
    session_id: str,
    port: int = 8000,
    timeout: int = 12 * 60 * 60,  # 12 hours
    cpu: int = 1,
    memory: int = 1024,
) -> dict:
    """
    Internal function to create a Modal VM (sandbox)

    Returns dict with VM metadata:
    - vm_id
    - vm_name
    - tunnel_url
    - port
    - created_at
    - is_healthy
    """
    logger.info(f"Creating Modal VM for session {session_id}...")

    # Build VM image
    vm_image = build_sandbox_image()

    # Use session_id as VM name for easier identification
    vm_name = session_id

    # Create Modal sandbox (VM)
    sandbox = modal.Sandbox.create(
        "uvicorn",
        "multicut.webenv.server.spreadjs_env_app:app",
        "--host",
        "0.0.0.0",
        "--port",
        str(port),
        app=sandbox_app,
        image=vm_image,
        timeout=timeout,
        cpu=cpu,
        memory=memory,
        volumes={VOLUME_MOUNT_PATH: webenv_volume},
        encrypted_ports=[port],
        secrets=[vercel_secret],
        name=vm_name,
    )

    # Get tunnel URL
    tunnel = sandbox.tunnels()[port]
    tunnel_url = tunnel.url

    logger.info(f"VM created: {vm_name} at {tunnel_url}")

    # Wait for tunnel to become ready
    logger.info("Waiting for VM tunnel to be healthy...")
    tunnel_ready = await wait_for_tunnel_ready(tunnel_url, session_id)

    return {
        "vm_id": sandbox.object_id,
        "vm_name": vm_name,
        "tunnel_url": tunnel_url,
        "port": port,
        "created_at": datetime.utcnow().isoformat(),
        "is_healthy": tunnel_ready,
    }


@vm_router.post("", response_model=VMResponse)
async def create_vm(request: VMCreateRequest):
    """
    Create a Modal VM (infrastructure only)

    This creates the Modal VM and waits for it to be healthy,
    but does NOT initialize the browser session inside.

    To create a full session with browser initialization, use POST /sessions instead.
    """
    try:
        vm_data = await _create_vm_internal(
            session_id=request.session_id,
            port=request.port,
            timeout=request.timeout,
            cpu=request.cpu,
            memory=request.memory,
        )
        return JSONResponse(status_code=201, content=vm_data)

    except Exception as e:
        logger.error(f"Error creating VM for session {request.session_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@session_router.post("", response_model=SessionResponse)
async def create_session(request: SessionCreateRequest):
    """
    Create a new spreadsheet session (all-in-one)

    This is a convenience endpoint that:
    1. Creates a Modal VM with a browser environment (or uses existing vm_id)
    2. Waits for the VM to be healthy
    3. Calls the VM's /start_session endpoint to initialize the browser session

    For more control, use POST /vms first to create infrastructure only,
    then call the VM's /start_session endpoint directly.
    """
    if await sessions.contains.aio(request.session_id):
        raise HTTPException(
            status_code=400, detail=f"Session {request.session_id} already exists"
        )

    try:
        # Step 1: Get or create the Modal VM
        if request.vm_id:
            # Use existing VM
            logger.info(f"Using existing VM: {request.vm_id}")
            sandbox = modal.Sandbox.from_id(request.vm_id)
            tunnel = sandbox.tunnels()[request.port]
            tunnel_url = tunnel.url

            vm_data = {
                "vm_id": request.vm_id,
                "tunnel_url": tunnel_url,
                "port": request.port,
            }
        else:
            # Create new VM
            vm_data = await _create_vm_internal(
                session_id=request.session_id,
                port=request.port,
                timeout=request.timeout,
                cpu=request.cpu,
                memory=request.memory,
            )

            if not vm_data.get("is_healthy"):
                raise HTTPException(
                    status_code=503,
                    detail="VM created but tunnel not ready. Try again later.",
                )

        # Store session data
        session_data = {
            "session_id": request.session_id,
            "vm_id": vm_data["vm_id"],
            "tunnel_url": vm_data["tunnel_url"],
            "agent_url": f"{vm_data['tunnel_url']}/agents",  # Direct URL to sandbox's agent endpoints
            "status": "creating",
            "created_at": datetime.utcnow().isoformat(),
            "spreadsheet_type": request.spreadsheet_type,
            "init_file_url": request.init_file_url,
            "api_url": request.api_url,
            "requested_agent_url": request.agent_url,  # Keep original for reference
        }

        await sessions.put.aio(request.session_id, session_data)

        # Step 3: Call the VM's /start_session endpoint
        logger.info(f"Calling /start_session on VM for {request.session_id}...")
        response = await http_client.post(
            f"{vm_data['tunnel_url']}/start_session",
            json={
                "session_id": request.session_id,
                "input_file_uri": request.init_file_url or "",
                "frontend_url": request.api_url,
                "agent_url": f"{vm_data['tunnel_url']}/agents",  # Use tunnel URL so frontend can reach it
                "record_video": False,
                "video_dir": f"{VOLUME_MOUNT_PATH}/session_videos",
            },
        )
        response.raise_for_status()

        # Update status to active
        session_data["status"] = "active"
        session_data["is_alive"] = True
        await sessions.put.aio(request.session_id, session_data)

        # Write metadata for tracking
        try:
            response = await http_client.post(
                f"{vm_data['tunnel_url']}/write_metadata",
                json={
                    "session_id": request.session_id,
                    "session_data": session_data,
                },
                timeout=30.0,
            )
            response.raise_for_status()
            logger.info(f"Metadata written for {request.session_id}")
        except Exception as e:
            logger.warning(f"Failed to write initial metadata: {e}")

        logger.info(f"Session {request.session_id} is now active!")

        return JSONResponse(status_code=201, content=session_data)

    except httpx.HTTPError as e:
        logger.error(f"HTTP error starting session {request.session_id}: {e}")
        raise HTTPException(
            status_code=502, detail=f"Failed to start session on sandbox: {str(e)}"
        )
    except Exception as e:
        logger.error(f"Error creating session {request.session_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@session_router.post("/{session_id}/download_checkpoint")
async def download_checkpoint(session_id: str):
    """
    Download the current Excel file from the session

    This proxies the request to the sandbox's /download_checkpoint endpoint
    and returns the Excel file bytes to the user.
    """
    if not await sessions.contains.aio(session_id):
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")

    session_data = await sessions.get.aio(session_id)
    tunnel_url = session_data.get("tunnel_url")

    if not tunnel_url:
        raise HTTPException(
            status_code=500, detail="Session does not have a tunnel URL"
        )

    try:
        # Call the sandbox's /download_checkpoint endpoint
        logger.info(f"Downloading checkpoint for session {session_id}...")
        response = await http_client.post(
            f"{tunnel_url}/download_checkpoint",
            json={"session_id": session_id},
            timeout=60.0,
        )
        response.raise_for_status()

        # Return the Excel file bytes with proper headers
        return Response(
            content=response.content,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={
                "Content-Disposition": f"attachment; filename=checkpoint_{session_id}.xlsx"
            },
        )

    except httpx.HTTPError as e:
        logger.error(f"HTTP error downloading checkpoint for {session_id}: {e}")
        raise HTTPException(
            status_code=502, detail=f"Failed to download checkpoint: {str(e)}"
        )
    except Exception as e:
        logger.error(f"Error downloading checkpoint for {session_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@session_router.get("/{session_id}")
async def get_session(session_id: str):
    """Get session status and details"""
    if not await sessions.contains.aio(session_id):
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")

    session_data = (await sessions.get.aio(session_id)).copy()

    # Check VM status (is the VM process still running?)
    try:
        vm_id = session_data.get("vm_id")
        if vm_id:
            sandbox = modal.Sandbox.from_id(vm_id)
            sandbox.poll()
            is_running = sandbox.returncode is None
            session_data["vm_running"] = True if is_running else False
        else:
            session_data["vm_running"] = False
    except Exception as e:
        logger.warning(f"Could not check VM status: {e}")
        session_data["vm_running"] = False

    # Check tunnel health (is the service responding?)
    tunnel_url = session_data.get("tunnel_url")
    if tunnel_url and session_data.get("vm_running", False):
        is_healthy = await check_tunnel_health(tunnel_url)
        session_data["is_alive"] = True if is_healthy else False
    else:
        session_data["is_alive"] = False

    return JSONResponse(status_code=200, content=session_data)


@session_router.get("")
async def list_sessions():
    """List all sessions with health status"""
    session_list = []

    async for session_id, session_data in sessions.items.aio():
        session_copy = session_data.copy()

        # Check VM status (is the VM process still running?)
        try:
            vm_id = session_data.get("vm_id")
            if vm_id:
                sandbox = modal.Sandbox.from_id(vm_id)
                sandbox.poll()
                is_running = sandbox.returncode is None
                session_copy["is_running"] = is_running
            else:
                session_copy["is_running"] = False
        except Exception:
            session_copy["is_running"] = False

        # Check tunnel health (is the service responding?)
        tunnel_url = session_copy.get("tunnel_url")
        if tunnel_url and session_copy.get("is_running", False):
            is_healthy = await check_tunnel_health(tunnel_url, timeout=3.0)
            session_copy["is_healthy"] = is_healthy
        else:
            session_copy["is_healthy"] = False

        session_list.append(session_copy)

    return JSONResponse(
        status_code=200, content={"total": len(session_list), "sessions": session_list}
    )


@session_router.delete("/{session_id}")
async def delete_session(session_id: str):
    """Delete a session and terminate its VM"""
    if not await sessions.contains.aio(session_id):
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")

    try:
        # Get session data
        session_data = await sessions.get.aio(session_id)

        # Write metadata before cleanup
        try:
            session_data["status"] = "deleted"
            tunnel_url = session_data.get("tunnel_url")

            if tunnel_url:
                response = await http_client.post(
                    f"{tunnel_url}/write_metadata",
                    json={"session_id": session_id, "session_data": session_data},
                    timeout=30.0,
                )
                response.raise_for_status()
                logger.info(f"Metadata written for {session_id}")
        except Exception as e:
            logger.warning(f"Failed to write metadata for {session_id}: {e}")

        # Try to terminate VM
        vm_id = session_data.get("vm_id")
        if vm_id:
            try:
                sandbox = modal.Sandbox.from_id(vm_id)
                sandbox.terminate()
                logger.info(f"Terminated VM for session {session_id}")
            except Exception as e:
                logger.warning(f"Could not terminate VM: {e}")

        # Remove from sessions
        await sessions.pop.aio(session_id)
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


# Mount routers
app.include_router(session_router)
app.include_router(vm_router)
