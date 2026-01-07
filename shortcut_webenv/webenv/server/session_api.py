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
from fastapi import (
    APIRouter,
    FastAPI,
    File,
    HTTPException,
    Request,
    Response,
    UploadFile,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from webenv.constants import VOLUME_MOUNT_PATH
from webenv.server.modal_utils import app as sandbox_app
from webenv.server.modal_utils import (
    better_auth_secret,
    build_excel_sandbox_image,
    build_sandbox_image,
    excel_sandbox_app,
    excel_vercel_secret,
    excel_webenv_volume,
    jwt_auth_secret,
    microsoft_auth_secret,
    vercel_secret,
    webenv_volume,
)
from webenv.server.models import (
    AgentQueryRequest,
    AgentQueryStatusResponse,
    ExecuteCodeRequest,
    FileUploadResponse,
    QueryDataResponse,
    SheetEnvType,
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

# Add CORS middleware for agent proxy routes
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "https://localhost:3000",  # SpreadJS frontend use https locally
        "http://localhost:8000",
        "https://localhost:8000",
        "https://tryshortcut.ai",
        "https://staging.tryshortcut.ai",
        "https://www.tryshortcut.ai",
        "https://dev.tryshortcut.ai",
    ],
    allow_origin_regex=(
        r"^("
        r"https://shortcut-full.*\.vercel\.app|"  # Vercel previews
        r"https://.*\.shortcut\.ai|"  # Shortcut.ai subdomains
        r"https?://ec2-[\d-]+\.([\w-]+\.)?compute(-[\d]+)?\.amazonaws\.com(:\d+)?"  # EC2 public DNS
        r")$"
    ),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

session_router = APIRouter(prefix="/sessions")
vm_router = APIRouter(prefix="/vms")


async def check_tunnel_health(
    tunnel_url: str,
    timeout: float = 5.0,
    http_client: Optional[httpx.AsyncClient] = None,
) -> bool:
    """
    Check if the tunnel URL is healthy by calling its /health endpoint.

    Args:
        tunnel_url: The tunnel URL to check
        timeout: Timeout in seconds for the health check
        http_client: Optional HTTP client to reuse. If None, creates a new one.

    Returns:
        True if the tunnel is healthy, False otherwise
    """
    try:
        if http_client is not None:
            # Reuse existing client (efficient for session_api)
            response = await http_client.get(f"{tunnel_url}/health", timeout=timeout)
        else:
            # Create new client (for standalone usage like example_sandbox.py)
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
    tunnel_url: str,
    session_id: str,
    max_attempts: int = 30,
    delay: float = 2.0,
    http_client: Optional[httpx.AsyncClient] = None,
) -> bool:
    """
    Wait for the tunnel to become ready by repeatedly checking its health.

    Args:
        tunnel_url: The tunnel URL to check
        session_id: Session ID for logging
        max_attempts: Maximum number of health check attempts
        delay: Delay in seconds between attempts
        http_client: Optional HTTP client to reuse. If None, creates a new one for each check.

    Returns:
        True if tunnel became ready, False if timeout
    """
    logger.info(f"Waiting for tunnel to become ready for session {session_id}...")

    for attempt in range(1, max_attempts + 1):
        logger.info(
            f"Health check attempt {attempt}/{max_attempts} for session {session_id}"
        )

        if await check_tunnel_health(tunnel_url, http_client=http_client):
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


async def _cleanup_failed_session(
    session_id: str,
    vm_id: Optional[str],
    created_new_vm: bool,
    reason: str,
) -> None:
    """
    Clean up resources after a failed session creation.

    Args:
        session_id: The session ID to clean up from the sessions dict
        vm_id: The VM ID to terminate (if created_new_vm is True)
        created_new_vm: Whether we created a new VM that needs termination
        reason: Reason for cleanup (for logging)
    """
    logger.info(f"Cleaning up failed session {session_id}: {reason}")

    # Remove session from Modal Dict if it was added
    try:
        if await sessions.contains.aio(session_id):
            await sessions.pop.aio(session_id)
            logger.info(f"Removed session {session_id} from sessions dict")
    except Exception as e:
        logger.warning(f"Failed to remove session {session_id} from dict: {e}")

    # Terminate the VM if we created it
    if created_new_vm and vm_id:
        try:
            sandbox = modal.Sandbox.from_id(vm_id)
            sandbox.terminate()
            logger.info(f"Terminated sandbox {vm_id} for failed session {session_id}")
        except Exception as e:
            logger.warning(f"Failed to terminate sandbox {vm_id}: {e}")


class SessionCreateRequest(BaseModel):
    # Optional session_id - if not provided, will be auto-generated (matches spreadjs_env_app behavior)
    session_id: Optional[str] = None
    spreadsheet_type: SheetEnvType = "spreadjs"
    # the vm id to use for the session (reuse existing VM)
    vm_id: Optional[str] = None
    init_file_url: Optional[str] = None  # Optional - initial file to load
    # the spreadsheet api url
    api_url: str = "https://staging.tryshortcut.ai"
    # the agent server URL for code execution
    agent_url: str = "https://staging-agent.shortcut.ai"
    # Whether to use proxy URLs (True) or direct tunnel URLs (False)
    use_proxy: bool = True
    # Session recording and authentication (passed to sandbox)
    record_video: bool = True
    bypass_token: str = "iloveshortcutai"
    vercel_bypass_header: Optional[str] = None
    # Optional client_id to pass to the browser (for tracking/analytics)
    client_id: Optional[str] = None
    # Infrastructure params (optional, for advanced use)
    port: int = 8000
    timeout: int = 1 * 60 * 60  # 1 hour
    idle_timeout: int = 10 * 60  # 10 min idle timeout
    cpu: int = 3  # 3 CPU cores because we need browser
    memory: int = 2048


class VMCreateRequest(BaseModel):
    session_id: str
    spreadsheet_type: SheetEnvType = "spreadjs"
    # Infrastructure params
    port: int = 8000
    timeout: int = 1 * 60 * 60  # 1 hour
    idle_timeout: int = 10 * 60  # 10 min idle timeout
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
    timeout: int = 1 * 60 * 60,  # 1 hour
    idle_timeout: int = 10 * 60,  # 10 min idle timeout
    cpu: int = 1,
    memory: int = 1024,
    spreadsheet_type: SheetEnvType = "spreadjs",
    http_client: Optional[httpx.AsyncClient] = None,
) -> dict:
    """
    Internal function to create a Modal VM (sandbox)

    Args:
        session_id: Unique session identifier
        port: Port to expose the sandbox on
        timeout: Sandbox max lifetime in seconds (default 1 hour)
        idle_timeout: Sandbox idle timeout in seconds (default 1 hour)
        cpu: Number of CPU cores
        memory: Memory in MB
        spreadsheet_type: Type of sheet environment (spreadjs, headless-spreadjs, excel)
        http_client: Optional HTTP client to reuse. If None, creates a new one.

    Returns dict with VM metadata:
    - vm_id
    - vm_name
    - tunnel_url
    - port
    - created_at
    - is_healthy
    """
    logger.info(
        f"Creating Modal VM for session {session_id} (type: {spreadsheet_type})..."
    )

    # Use session_id as VM name for easier identification
    vm_name = session_id

    # Create Modal sandbox (VM) based on spreadsheet_type
    if spreadsheet_type == "headless-spreadjs":
        # Create headless SpreadJS sandbox using pre-built Docker image
        from webenv.server.modal_utils import (
            build_headless_image,
            headless_app,
        )

        headless_image = build_headless_image()
        # TODO: read BYPASS_TOKEN from the secret instead of hardcoding
        sandbox = modal.Sandbox.create(
            app=headless_app,
            image=headless_image,
            secrets=[modal.Secret.from_dict({"BYPASS_TOKEN": "iloveshortcutai"})],
            timeout=timeout,
            idle_timeout=idle_timeout,
            cpu=cpu,
            memory=memory,
            encrypted_ports=[port],
            name=vm_name,
        )
    elif spreadsheet_type == "excel":
        # Excel Online sandbox with browser automation
        # Auth state is loaded from the volume at /data/excel_base_auth/
        # Phase 2 auth (add-in JWT) is performed at session start time

        excel_image = build_excel_sandbox_image()

        sandbox = modal.Sandbox.create(
            "uvicorn",
            "webenv.server.excel.env_app:app",
            "--host",
            "0.0.0.0",
            "--port",
            str(port),
            app=excel_sandbox_app,
            image=excel_image,
            timeout=timeout,
            idle_timeout=idle_timeout,
            cpu=cpu,
            memory=memory,
            volumes={VOLUME_MOUNT_PATH: excel_webenv_volume},
            encrypted_ports=[port],
            secrets=[microsoft_auth_secret, excel_vercel_secret, better_auth_secret],
            name=vm_name,
        )
    else:
        # Standard spreadjs sandbox with browser automation
        vm_image = build_sandbox_image()

        sandbox = modal.Sandbox.create(
            "uvicorn",
            "webenv.server.spreadjs_env_app:app",
            "--host",
            "0.0.0.0",
            "--port",
            str(port),
            app=sandbox_app,
            image=vm_image,
            timeout=timeout,
            idle_timeout=idle_timeout,
            cpu=cpu,
            memory=memory,
            volumes={VOLUME_MOUNT_PATH: webenv_volume},
            encrypted_ports=[port],
            secrets=[vercel_secret, better_auth_secret, jwt_auth_secret],
            name=vm_name,
        )

    # Get tunnel URL - wrap in try/except to clean up sandbox on failure
    try:
        tunnel = sandbox.tunnels()[port]
        tunnel_url = tunnel.url

        logger.info(f"VM created: {vm_name} at {tunnel_url}")

        # Wait for tunnel to become ready
        logger.info("Waiting for VM tunnel to be healthy...")
        tunnel_ready = await wait_for_tunnel_ready(
            tunnel_url, session_id, http_client=http_client
        )

        return {
            "vm_id": sandbox.object_id,
            "vm_name": vm_name,
            "tunnel_url": tunnel_url,
            "port": port,
            "created_at": datetime.utcnow().isoformat(),
            "is_healthy": tunnel_ready,
        }
    except Exception as e:
        # If anything fails after sandbox creation, terminate the sandbox
        logger.error(f"Error after sandbox creation for {session_id}: {e}")
        try:
            sandbox.terminate()
            logger.info(f"Terminated sandbox {sandbox.object_id} after error")
        except Exception as term_error:
            logger.warning(f"Failed to terminate sandbox: {term_error}")
        raise


@vm_router.post("", response_model=VMResponse)
async def create_vm(request: VMCreateRequest):
    """
    Create a Modal VM (infrastructure only)

    This creates the Modal VM and waits for it to be healthy,
    but does NOT initialize the browser session inside.

    Supports multiple environment types:
    - spreadjs: Standard browser-based SpreadJS (default)
    - headless-spreadjs: Headless Node.js server
    - excel: Excel environment (if implemented)

    To create a full session with browser initialization, use POST /sessions instead.
    """
    try:
        vm_data = await _create_vm_internal(
            session_id=request.session_id,
            port=request.port,
            timeout=request.timeout,
            idle_timeout=request.idle_timeout,
            cpu=request.cpu,
            memory=request.memory,
            spreadsheet_type=request.spreadsheet_type,
            http_client=http_client,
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
    # Auto-generate session_id if not provided (matches spreadjs_env_app behavior)
    if not request.session_id:
        request.session_id = f"sess_{uuid.uuid4().hex[:12]}"
        logger.info(f"Auto-generated session_id: {request.session_id}")

    if await sessions.contains.aio(request.session_id):
        raise HTTPException(
            status_code=400, detail=f"Session {request.session_id} already exists"
        )

    # Auto-adjust port for headless-spreadjs if not explicitly set
    # Headless servers listen on port 3000 by default, not 8000
    port = request.port
    if request.spreadsheet_type == "headless-spreadjs" and request.port == 8000:
        port = 3000
        logger.info(
            f"Auto-adjusting port to 3000 for headless-spreadjs session {request.session_id}"
        )

    # Track if we created a new VM (for cleanup on error)
    created_new_vm = False
    vm_data = None

    try:
        # Step 1: Get or create the Modal VM
        if request.vm_id:
            # Use existing VM
            logger.info(f"Using existing VM: {request.vm_id}")
            sandbox = modal.Sandbox.from_id(request.vm_id)
            tunnel = sandbox.tunnels()[port]
            tunnel_url = tunnel.url

            vm_data = {
                "vm_id": request.vm_id,
                "tunnel_url": tunnel_url,
                "port": port,
            }
        else:
            # Create new VM
            vm_data = await _create_vm_internal(
                session_id=request.session_id,
                port=port,
                timeout=request.timeout,
                idle_timeout=request.idle_timeout,
                cpu=request.cpu,
                memory=request.memory,
                spreadsheet_type=request.spreadsheet_type,
                http_client=http_client,
            )
            created_new_vm = True

            if not vm_data.get("is_healthy"):
                # Clean up the unhealthy VM we just created
                await _cleanup_failed_session(
                    session_id=request.session_id,
                    vm_id=vm_data.get("vm_id"),
                    created_new_vm=True,
                    reason="VM tunnel not healthy",
                )
                raise HTTPException(
                    status_code=503,
                    detail="VM created but tunnel not ready. Try again later.",
                )

        # Determine agent_url based on use_proxy flag
        if request.use_proxy:
            # When using proxy, use the agent_url directly
            agent_url_for_clients = request.agent_url
        else:
            # When not using proxy, use direct tunnel URL
            agent_url_for_clients = vm_data["tunnel_url"]

        # Store session data
        session_data = {
            "session_id": request.session_id,
            "vm_id": vm_data["vm_id"],
            "tunnel_url": vm_data["tunnel_url"],  # Always store for internal use
            "agent_url": agent_url_for_clients,  # Proxy URL or direct tunnel URL
            "use_proxy": request.use_proxy,  # Store flag for reference
            "status": "creating",
            "created_at": datetime.utcnow().isoformat(),
            "spreadsheet_type": request.spreadsheet_type,
            "init_file_url": request.init_file_url,
            "api_url": request.api_url,
            "requested_agent_url": request.agent_url,  # Keep original for reference
        }

        await sessions.put.aio(request.session_id, session_data)

        # Step 3: Call the VM's POST /sessions endpoint
        # Pass the appropriate agent_url based on use_proxy setting
        logger.info(
            f"Calling POST /sessions on VM for {request.session_id} (use_proxy={request.use_proxy})..."
        )

        sandbox_payload = {
            "session_id": request.session_id,
            "init_file_url": request.init_file_url or "",
            "api_url": request.api_url,
            "agent_url": agent_url_for_clients,
            "record_video": request.record_video,
            "bypass_token": request.bypass_token,
        }

        # Add optional vercel_bypass_header if provided
        if request.vercel_bypass_header:
            sandbox_payload["vercel_bypass_header"] = request.vercel_bypass_header

        # Add optional client_id if provided (for tracking/analytics in browser)
        if request.client_id:
            sandbox_payload["client_id"] = request.client_id

        response = await http_client.post(
            f"{vm_data['tunnel_url']}/sessions",
            json=sandbox_payload,
            timeout=180.0,  # 3 minutes - Excel session creation can take ~2.5 min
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

        # Return response with both camelCase (OpenAPI spec) and snake_case (legacy) fields
        response_data = {
            # OpenAPI spec compliant camelCase fields
            "success": True,
            "sessionId": request.session_id,
            "status": session_data["status"],
            # Legacy snake_case fields for backward compatibility
            "session_id": request.session_id,
            "vm_id": session_data["vm_id"],
            "tunnel_url": session_data["tunnel_url"],
            "agent_url": session_data["agent_url"],
            "use_proxy": session_data["use_proxy"],
            "created_at": session_data["created_at"],
            "is_alive": session_data.get("is_alive", True),
        }

        return JSONResponse(status_code=201, content=response_data)

    except httpx.HTTPStatusError as e:
        # HTTP error from sandbox - propagate status code appropriately
        status_code = e.response.status_code
        logger.error(
            f"HTTP {status_code} error starting session {request.session_id}: {e}"
        )

        # Clean up the sandbox we created
        await _cleanup_failed_session(
            session_id=request.session_id,
            vm_id=vm_data.get("vm_id") if vm_data else None,
            created_new_vm=created_new_vm,
            reason=f"HTTP {status_code} error from sandbox",
        )

        # Map sandbox status codes to appropriate client responses
        if status_code == 400:
            # Bad request from sandbox (e.g., invalid file URL)
            raise HTTPException(
                status_code=400, detail=f"Invalid session parameters: {e.response.text}"
            )
        elif status_code == 404:
            # Resource not found (shouldn't happen, but handle it)
            raise HTTPException(
                status_code=502, detail=f"Sandbox endpoint not found: {str(e)}"
            )
        elif 500 <= status_code < 600:
            # Server error from sandbox
            raise HTTPException(
                status_code=502, detail=f"Sandbox service error: {e.response.text}"
            )
        else:
            # Other HTTP errors
            raise HTTPException(
                status_code=502,
                detail=f"Failed to start session on sandbox (HTTP {status_code}): {str(e)}",
            )

    except httpx.TimeoutException as e:
        logger.error(f"Timeout starting session {request.session_id}: {e}")

        # Clean up the sandbox we created
        await _cleanup_failed_session(
            session_id=request.session_id,
            vm_id=vm_data.get("vm_id") if vm_data else None,
            created_new_vm=created_new_vm,
            reason="Timeout waiting for sandbox",
        )

        raise HTTPException(
            status_code=504,
            detail=f"Timeout waiting for sandbox to start session: {str(e)}",
        )

    except httpx.HTTPError as e:
        # Other HTTP errors (connection errors, etc.)
        logger.error(f"HTTP error starting session {request.session_id}: {e}")

        # Clean up the sandbox we created
        await _cleanup_failed_session(
            session_id=request.session_id,
            vm_id=vm_data.get("vm_id") if vm_data else None,
            created_new_vm=created_new_vm,
            reason=f"HTTP error: {str(e)}",
        )

        raise HTTPException(
            status_code=502, detail=f"Failed to communicate with sandbox: {str(e)}"
        )

    except HTTPException:
        # Re-raise HTTPException without additional cleanup (already handled above)
        raise

    except Exception as e:
        logger.error(f"Error creating session {request.session_id}: {e}")

        # Clean up the sandbox we created
        await _cleanup_failed_session(
            session_id=request.session_id,
            vm_id=vm_data.get("vm_id") if vm_data else None,
            created_new_vm=created_new_vm,
            reason=f"Unexpected error: {str(e)}",
        )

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
        is_healthy = await check_tunnel_health(tunnel_url, http_client=http_client)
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
            is_healthy = await check_tunnel_health(
                tunnel_url, timeout=3.0, http_client=http_client
            )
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
        tunnel_url = session_data.get("tunnel_url")
        session_data["status"] = "deleted"

        # Write metadata before cleanup
        try:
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

        try:
            if tunnel_url:
                response = await http_client.delete(
                    f"{tunnel_url}/sessions/{session_id}",
                    timeout=30.0,
                )
                response.raise_for_status()
                logger.info(f"Deleted session {session_id}")
        except Exception as e:
            logger.warning(
                f"Failed to delete session {session_id} via HTTP DELETE: {e}"
            )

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


async def _download_checkpoint_internal(session_id: str):
    """Internal handler for checkpoint download proxy logic."""
    if not await sessions.contains.aio(session_id):
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")

    session_data = await sessions.get.aio(session_id)
    tunnel_url = session_data.get("tunnel_url")

    if not tunnel_url:
        raise HTTPException(
            status_code=503, detail="Tunnel URL not available for session"
        )

    # Use GET endpoint from sandbox
    spreadjs_checkpoint_url = f"{tunnel_url}/sessions/{session_id}/download"

    try:
        logger.info(
            f"Forwarding spreadjs checkpoint download to sandbox: {spreadjs_checkpoint_url}"
        )
        response = await http_client.get(spreadjs_checkpoint_url, timeout=120.0)
        response.raise_for_status()

        return Response(
            content=response.content,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={
                "Content-Disposition": f"attachment; filename=checkpoint_{session_id}.xlsx"
            },
        )
    except httpx.TimeoutException as e:
        logger.error(f"SpreadJS checkpoint download timed out: {e}")
        raise HTTPException(
            status_code=504,
            detail=f"Request timed out while downloading spreadjs checkpoint: {str(e)}",
        )
    except httpx.HTTPError as e:
        logger.error(f"Failed to forward spreadjs checkpoint download: {e}")
        raise HTTPException(
            status_code=502, detail=f"Failed to download spreadjs checkpoint: {str(e)}"
        )


@session_router.get("/{session_id}/download")
async def download_checkpoint_alias(session_id: str):
    """
    Download SpreadJS checkpoint via GET (RESTful, proxy to sandbox).

    Downloads the current state of the SpreadJS spreadsheet as an Excel file.
    This is the recommended endpoint for downloading files.
    """
    return await _download_checkpoint_internal(session_id)


async def _upload_file_internal(session_id: str, file: UploadFile):
    """Internal handler for file upload proxy logic."""
    if not await sessions.contains.aio(session_id):
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")

    session_data = await sessions.get.aio(session_id)
    tunnel_url = session_data.get("tunnel_url")

    if not tunnel_url:
        raise HTTPException(
            status_code=503, detail="Tunnel URL not available for session"
        )

    upload_url = f"{tunnel_url}/sessions/{session_id}/upload"

    try:
        logger.info(f"Uploading file to sandbox: {upload_url}")

        # Read file content
        file_content = await file.read()

        # Forward as multipart/form-data to sandbox
        files = {"file": (file.filename, file_content, file.content_type)}

        response = await http_client.post(
            upload_url,
            files=files,
            timeout=120.0,  # 2 minutes for large files
        )
        response.raise_for_status()

        return response.json()

    except httpx.TimeoutException as e:
        logger.error(f"File upload timed out: {e}")
        raise HTTPException(status_code=504, detail=f"File upload timed out: {str(e)}")
    except httpx.HTTPStatusError as e:
        logger.error(f"HTTP error uploading file: {e}")
        raise HTTPException(
            status_code=e.response.status_code,
            detail=f"Sandbox error: {e.response.text}",
        )
    except httpx.HTTPError as e:
        logger.error(f"Failed to upload file: {e}")
        raise HTTPException(status_code=502, detail=f"Failed to upload file: {str(e)}")


@session_router.post("/{session_id}/upload", response_model=FileUploadResponse)
async def upload_file_alias(
    session_id: str, request: Request, file: Optional[UploadFile] = File(None)
):
    """
    Upload a file to the session's VM storage (proxy to sandbox).

    Supports both formats via Content-Type detection:
    - multipart/form-data: Traditional file upload (recommended for large files)
    - application/json: JSON with base64-encoded content (OpenAPI spec compliant)

    Multipart format (recommended):
        - 33% smaller payload size
        - Better memory efficiency
        - Preferred for Excel files >1MB

    JSON format:
        POST /sessions/{session_id}/upload
        Content-Type: application/json
        {"filename": "workbook.xlsx", "base64": "UEsDBBQABgAI..."}
    """
    if not await sessions.contains.aio(session_id):
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")

    session_data = await sessions.get.aio(session_id)
    tunnel_url = session_data.get("tunnel_url")

    if not tunnel_url:
        raise HTTPException(
            status_code=503, detail="Tunnel URL not available for session"
        )

    content_type = request.headers.get("content-type", "")
    upload_url = f"{tunnel_url}/sessions/{session_id}/upload"

    try:
        logger.info(f"Uploading file to sandbox ({content_type}): {upload_url}")

        if "multipart/form-data" in content_type:
            # Multipart upload - forward as-is
            if not file:
                raise HTTPException(
                    status_code=400,
                    detail="File required for multipart/form-data upload",
                )

            file_content = await file.read()
            files = {"file": (file.filename, file_content, file.content_type)}

            response = await http_client.post(
                upload_url,
                files=files,
                headers={"content-type": "multipart/form-data"},
                timeout=120.0,
            )

        elif "application/json" in content_type:
            # JSON+base64 upload - forward JSON body
            body = await request.json()
            response = await http_client.post(
                upload_url,
                json=body,
                headers={"content-type": "application/json"},
                timeout=120.0,
            )

        else:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Unsupported content-type. Use 'multipart/form-data' (recommended) "
                    "or 'application/json' with base64-encoded content."
                ),
            )

        response.raise_for_status()
        return response.json()

    except httpx.TimeoutException as e:
        logger.error(f"File upload timed out: {e}")
        raise HTTPException(status_code=504, detail=f"File upload timed out: {str(e)}")
    except httpx.HTTPStatusError as e:
        logger.error(f"HTTP error uploading file: {e}")
        raise HTTPException(
            status_code=e.response.status_code,
            detail=f"Sandbox error: {e.response.text}",
        )
    except httpx.HTTPError as e:
        logger.error(f"Failed to upload file: {e}")
        raise HTTPException(status_code=502, detail=f"Failed to upload file: {str(e)}")


@session_router.post("/{session_id}/run_agent_query")
async def run_agent_query(session_id: str, request: AgentQueryRequest):
    """
    Submit an agent query asynchronously (proxy to sandbox).

    Returns immediately with a query_id. Use GET /sessions/{session_id}/agent_queries/{query_id} to poll for status.

    Request body (SDK-compatible):
    - query: The query text
    - client_id: Optional client identifier
    - agent_mode: Execution mode (default: 'action')
    - agent_url: Optional agent URL override

    Returns:
    - 200: Query started successfully (returns queryId)
    - 404: Session not found
    - 409: Session already has a running query
    """
    if not await sessions.contains.aio(session_id):
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")

    session_data = await sessions.get.aio(session_id)
    tunnel_url = session_data.get("tunnel_url")

    if not tunnel_url:
        raise HTTPException(
            status_code=503, detail="Tunnel URL not available for session"
        )

    run_query_url = f"{tunnel_url}/sessions/{session_id}/run_agent_query"

    try:
        logger.info(f"Forwarding agent query to sandbox: {run_query_url}")

        response = await http_client.post(
            run_query_url,
            json=request.model_dump(),
            timeout=30.0,
        )

        # For 409 conflict, return as-is
        if response.status_code == 409:
            return JSONResponse(status_code=409, content=response.json())

        response.raise_for_status()
        return response.json()

    except httpx.TimeoutException as e:
        logger.error(f"Agent query request timed out: {e}")
        raise HTTPException(
            status_code=504,
            detail=f"Request timed out while submitting agent query: {str(e)}",
        )
    except httpx.HTTPStatusError as e:
        logger.error(f"HTTP error forwarding agent query: {e}")
        raise HTTPException(
            status_code=e.response.status_code,
            detail=f"Sandbox error: {e.response.text}",
        )
    except httpx.HTTPError as e:
        logger.error(f"Failed to forward agent query: {e}")
        raise HTTPException(
            status_code=502, detail=f"Failed to forward agent query: {str(e)}"
        )


@session_router.get(
    "/{session_id}/agent_queries/{query_id}", response_model=AgentQueryStatusResponse
)
async def get_agent_query_status(session_id: str, query_id: str):
    """
    Get the status of an agent query (proxy to sandbox).

    Poll this endpoint to check if the query is still running or has completed.

    Status values:
    - pending: Query is queued but not yet started
    - running: Query is currently executing
    - completed: Query finished successfully (check result field)
    - failed: Query failed (check error field)
    - timeout: Query timed out
    """
    if not await sessions.contains.aio(session_id):
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")

    session_data = await sessions.get.aio(session_id)
    tunnel_url = session_data.get("tunnel_url")

    if not tunnel_url:
        raise HTTPException(
            status_code=503, detail="Tunnel URL not available for session"
        )

    # Proxy to sandbox
    try:
        response = await http_client.get(
            f"{tunnel_url}/sessions/{session_id}/agent_queries/{query_id}",
            timeout=10.0,
        )
        response.raise_for_status()
        return response.json()

    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            return JSONResponse(
                status_code=404, content={"success": False, "error": "Query not found"}
            )
        raise HTTPException(
            status_code=e.response.status_code,
            detail=f"Sandbox error: {e.response.text}",
        )
    except httpx.HTTPError as e:
        logger.error(f"Failed to get query status: {e}")
        raise HTTPException(
            status_code=502, detail=f"Failed to get query status: {str(e)}"
        )


@session_router.get(
    "/{session_id}/agent_queries/{query_id}/data", response_model=QueryDataResponse
)
async def get_agent_query_data(session_id: str, query_id: str):
    """
    Get share link and conversation data for a query (proxy to sandbox).

    This endpoint retrieves both the share link and full conversation history
    for a completed query by forwarding the request to the sandbox.

    The sandbox calls:
    - window.shortcutAutomation.generateShareLink() - to create a public share URL
    - window.shortcutAutomation.getThreadData() - to get message history

    Returns:
    - 200: Success with share link and conversation data
    - 400: Query not completed yet (must be in 'completed' status)
    - 404: Session or query not found
    - 503: Automation API not available or tunnel unavailable
    - 502: Failed to communicate with sandbox

    Response includes:
    - share_link: Public URL for sharing the workbook
    - share_id: Unique identifier for the share link
    - conversation: Full message history with metadata
    - console_errors: Errors captured during query execution
    """
    if not await sessions.contains.aio(session_id):
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")

    session_data = await sessions.get.aio(session_id)
    tunnel_url = session_data.get("tunnel_url")

    if not tunnel_url:
        raise HTTPException(
            status_code=503, detail="Tunnel URL not available for session"
        )

    # Proxy to sandbox
    try:
        logger.info(
            f"Forwarding query data request to sandbox for session {session_id}, query {query_id}"
        )

        response = await http_client.get(
            f"{tunnel_url}/sessions/{session_id}/agent_queries/{query_id}/data",
            timeout=30.0,  # Share link generation can be slow
        )

        # Handle non-200 status codes explicitly
        if response.status_code == 404:
            return JSONResponse(status_code=404, content=response.json())
        elif response.status_code == 400:
            return JSONResponse(status_code=400, content=response.json())
        elif response.status_code == 503:
            return JSONResponse(status_code=503, content=response.json())

        response.raise_for_status()
        return response.json()

    except httpx.TimeoutException as e:
        logger.error(f"Query data request timed out: {e}")
        raise HTTPException(
            status_code=504,
            detail=f"Request timed out while fetching query data: {str(e)}",
        )
    except httpx.HTTPStatusError as e:
        logger.error(f"HTTP error fetching query data: {e}")
        raise HTTPException(
            status_code=e.response.status_code,
            detail=f"Sandbox error: {e.response.text}",
        )
    except httpx.HTTPError as e:
        logger.error(f"Failed to get query data: {e}")
        raise HTTPException(
            status_code=502, detail=f"Failed to get query data: {str(e)}"
        )


@session_router.post("/{session_id}/execute_code")
async def execute_code(session_id: str, request: ExecuteCodeRequest):
    """
    Execute code directly in the workbook context (proxy to sandbox).

    This endpoint requires the session to be using a frontend version that supports
    window.shortcutAutomation.executeCode().

    Request body:
    - code: The code to execute

    Returns:
    - 200: Code executed successfully (returns success, result, content, artifact)
    - 400: Code execution failed or automation API not available
    - 404: Session not found
    - 503: Tunnel URL not available
    """
    if not await sessions.contains.aio(session_id):
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")

    session_data = await sessions.get.aio(session_id)
    tunnel_url = session_data.get("tunnel_url")

    if not tunnel_url:
        raise HTTPException(
            status_code=503, detail="Tunnel URL not available for session"
        )

    execute_code_url = f"{tunnel_url}/sessions/{session_id}/execute_code"

    try:
        logger.info(f"Forwarding execute_code request to sandbox: {execute_code_url}")

        response = await http_client.post(
            execute_code_url,
            json=request.model_dump(),
            timeout=900.0,  # 15 minutes
        )
        response.raise_for_status()

        return response.json()

    except httpx.TimeoutException as e:
        logger.error(f"Execute code request timed out: {e}")
        raise HTTPException(
            status_code=504,
            detail=f"Request timed out while executing code: {str(e)}",
        )
    except httpx.HTTPStatusError as e:
        logger.error(f"HTTP error forwarding execute_code: {e}")
        raise HTTPException(
            status_code=e.response.status_code,
            detail=f"Sandbox error: {e.response.text}",
        )
    except httpx.HTTPError as e:
        logger.error(f"Failed to forward execute_code: {e}")
        raise HTTPException(
            status_code=502, detail=f"Failed to forward execute_code: {str(e)}"
        )


# Health check endpoint
@app.get("/health")
async def health():
    """Health check endpoint"""
    # Modal Dict doesn't support len(), so we count items manually
    session_count = sum(1 for _ in sessions.keys())
    return {"status": "healthy", "active_sessions": session_count}


# Mount routers
app.include_router(session_router, tags=["session"])
app.include_router(vm_router, tags=["vm"])
