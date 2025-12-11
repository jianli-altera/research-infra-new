"""FastAPI service for Excel Online environment sessions.

Provides browser automation for Excel Online via Playwright, including:
- Session management (create, delete, list)
- Opening blank workbooks or existing OneDrive files
- Loading the Shortcut Excel add-in
- Running agent queries and polling for results

Authentication Architecture (2-phase):
- Phase 1 (base auth): Microsoft login + manifest upload, stored in Modal volume
  at /data/excel_base_auth/. Created once via setup_addin_auth.py.
- Phase 2 (per-session): At session start, loads base state from volume and
  authenticates the add-in with a fresh JWT token.

Usage:
    uv run uvicorn webenv.server.excel_env_app:app --reload --port 5000
"""

import asyncio
import base64
import json
import logging
import os
import shutil
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from fastapi import FastAPI, HTTPException, Response
from playwright.async_api import Browser, Page, async_playwright
from pydantic import BaseModel

from webenv.server.excel.auth_utils import (
    auth_state_exists,
    authenticate_and_inject_token,
    copy_addin_auth_to_custom_url,
    get_storage_state_path,
    restore_session_storage,
)
from webenv.server.excel.browser_utils import (
    MicrosoftLoginRequiredError,
    get_thread_data_from_addin,
    open_addin,
    open_workbook,
    run_query_in_addin,
    wait_for_addin_ready,
    wait_for_excel_ready,
)
from webenv.server.excel.constants import (
    DEFAULT_USER_AGENT,
    DEFAULT_VIEWPORT,
    VOLUME_MOUNT_PATH,
)
from webenv.server.excel.manifest_utils import load_storage_state_with_addin
from webenv.server.excel.ms_graph_client import (
    GraphAPIError,
    delete_file,
    download_file,
    get_token,
    upload_file,
)
from webenv.server.models import (
    AgentQueryRequest,
    AgentQueryResponse,
    AgentQueryStatusResponse,
    ConversationDetail,
    QueryDataResponse,
    QueryDetail,
    WriteMetadataRequest,
)

logging.basicConfig(level=logging.INFO)

# Session storage
sessions: Dict[str, Dict] = {}
playwright_instance = None
browser: Optional[Browser] = None
headless: bool = True  # Set to False for local debugging with visible browser

# Agent query tracking (in-memory storage)
# Maps query_id -> query state dict
agent_queries: Dict[str, Dict] = {}


def disable_headless():
    """Disable headless mode for debugging."""
    global headless
    headless = False


def get_headless():
    """Get current headless setting."""
    return headless


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage playwright lifecycle."""
    global playwright_instance, browser, sessions

    # Startup
    playwright_instance = await async_playwright().start()
    browser = await playwright_instance.chromium.launch(
        headless=get_headless(),
        args=[
            "--no-sandbox",
            "--disable-dev-shm-usage",
            "--disable-blink-features=AutomationControlled",
        ],
    )
    logging.info("Playwright browser started")

    yield

    # Shutdown
    logging.info("Starting graceful shutdown...")

    # Close all sessions
    for session_id in list(sessions.keys()):
        try:
            await _close_session(session_id)
        except Exception as e:
            logging.error(f"Error closing session {session_id}: {e}")

    await asyncio.sleep(0.5)

    # Close browser
    if browser:
        try:
            if browser.is_connected():
                await browser.close()
                logging.info("Browser closed successfully")
        except Exception as e:
            logging.warning(f"Error closing browser: {e}")

    await asyncio.sleep(1.0)

    # Stop playwright
    if playwright_instance:
        try:
            await playwright_instance.stop()
            logging.info("Playwright stopped successfully")
        except Exception as e:
            logging.warning(f"Error stopping playwright: {e}")

    logging.info("Graceful shutdown complete")


app = FastAPI(
    title="Excel Online Environment Service",
    lifespan=lifespan,
)


# Request/Response models
class StartSessionRequest(BaseModel):
    # Optional session_id - if not provided, will be auto-generated (OpenAPI spec compliant)
    session_id: Optional[str] = None

    # NOTE: this is URI, the (Uniform Resource Identifier)
    # it may be a file path, such as "file:///path/to/file.xlsx"
    # it may also be a URL, such as "https://example.com/file.xlsx"
    # For Excel, can also be base64-encoded content with prefix "base64:<filename>:<content>"
    # Can be empty string if no initial file is needed
    init_file_url: str = ""

    # Spreadsheet frontend URL (e.g., https://staging.tryshortcut.ai/)
    api_url: str = "https://staging.tryshortcut.ai"
    # Agent server URL for code execution (not currently used by Excel, but kept for parity)
    agent_url: str = "https://staging-agent.fundamentalresearch.ai"

    record_video: bool = True
    video_dir: str = "session_videos"

    # Authentication parameters
    vercel_bypass_header: Optional[str] = None

    # Optional client_id to pass to the browser (for tracking/analytics)
    client_id: Optional[str] = None

    # OpenAPI spec optional fields
    ttlSeconds: Optional[int] = (
        None  # Time-to-live in seconds (for reference, not enforced here)
    )

    # Bypass token for backend protection
    bypass_token: str = "iloveshortcutai"


class SessionResponse(BaseModel):
    success: bool
    session_id: str
    message: str
    workbook_url: Optional[str] = None  # The OneDrive URL of the opened workbook


async def _close_session(session_id: str):
    """Internal method to close a session."""
    if session_id not in sessions:
        return

    session = sessions[session_id]
    try:
        if "page" in session and not session["page"].is_closed():
            await session["page"].close()
        if "context" in session:
            await session["context"].close()
    except Exception as e:
        logging.error(f"Error closing session resources: {e}")
    finally:
        del sessions[session_id]


async def _create_session_context(
    request: StartSessionRequest,
    data_dir: str,
    use_storage_state: bool = True,
) -> tuple:
    """
    Create browser context and page for a session.

    Args:
        request: Session request parameters
        data_dir: Directory for session data (videos, etc.)
        use_storage_state: Whether to load saved auth state (False for fresh auth)

    Returns:
        Tuple of (context, page)
    """
    global browser

    context_options = {
        "viewport": DEFAULT_VIEWPORT,
        "user_agent": DEFAULT_USER_AGENT,
        "accept_downloads": True,
    }

    # Load storage state if available and requested
    if use_storage_state and auth_state_exists():
        if request.api_url:
            logging.info(f"Using custom add-in source URL: {request.api_url}")
            context_options["storage_state"] = load_storage_state_with_addin(
                source_url=request.api_url
            )
        else:
            context_options["storage_state"] = get_storage_state_path()

    if request.record_video:
        context_options["record_video_dir"] = data_dir
        context_options["record_video_size"] = DEFAULT_VIEWPORT

    # Create context and page
    context = await browser.new_context(**context_options)

    # Restore Microsoft session storage if we have auth state
    if use_storage_state and auth_state_exists():
        await restore_session_storage(context)

        # Copy add-in auth cookies to custom api_url if needed
        if request.api_url:
            await copy_addin_auth_to_custom_url(context, request.api_url)

    page = await context.new_page()
    return context, page


@app.post("/sessions", response_model=SessionResponse)
async def start_session(request: StartSessionRequest):
    """
    Start a new Excel Online session.

    Creates a browser context with saved auth state, then:
    1. Opens a blank workbook (or uploaded file)
    2. If Microsoft login is required, auto-creates base auth state
    3. Opens the Shortcut add-in
    4. Authenticates add-in with fresh JWT (Phase 2)

    Auto-auth: If no auth state exists or session shows login required,
    automatically performs Phase 1 auth (Microsoft login + manifest upload)
    and saves state to volume for future sessions.
    """
    global browser

    # Auto-generate session_id if not provided
    if not request.session_id:
        request.session_id = f"excel_{uuid.uuid4().hex[:12]}"
        logging.info(f"Auto-generated session_id: {request.session_id}")

    if request.session_id in sessions:
        raise HTTPException(status_code=400, detail="Session already exists")

    if browser is None or not browser.is_connected():
        raise HTTPException(status_code=503, detail="Browser not ready")

    # Setup data directory
    data_dir = f"{VOLUME_MOUNT_PATH}/{request.session_id}"
    Path(data_dir).mkdir(parents=True, exist_ok=True)

    context = None
    page = None

    try:
        # Determine if we have existing auth state
        from webenv.server.excel.constants import AUTH_DIR, AUTH_STATE_FILE

        logging.info(f"DEBUG: AUTH_DIR = {AUTH_DIR}")
        logging.info(f"DEBUG: AUTH_STATE_FILE = {AUTH_STATE_FILE}")
        logging.info(f"DEBUG: AUTH_STATE_FILE.exists() = {AUTH_STATE_FILE.exists()}")

        has_auth_state = auth_state_exists()

        if has_auth_state:
            logging.info("Loading existing auth state from volume")
            context, page = await _create_session_context(
                request, data_dir, use_storage_state=True
            )
        else:
            raise HTTPException(status_code=500, detail="No auth state found")

        # Store session early so cleanup works on error
        sessions[request.session_id] = {
            "context": context,
            "page": page,
            "created_at": time.time(),
            "status": "starting",
            "data_dir": data_dir,
            "record_video": request.record_video,
            "item_id": None,
        }

        # Initialize console message capture
        console_messages_list: List[str] = []

        def handle_console_msg(msg):
            try:
                timestamp = time.time()
                console_entry = f"{timestamp} - {msg.text}"
                console_messages_list.append(console_entry)
                logging.debug(
                    f"[{request.session_id}] Console [{msg.type}]: {msg.text}"
                )
            except Exception as e:
                logging.warning(
                    f"Error capturing console message for {request.session_id}: {e}"
                )

        page.on("console", handle_console_msg)
        sessions[request.session_id]["console_messages"] = console_messages_list

        # Step 0: Handle file upload if init_file_url provided
        workbook_url = None
        item_id = None

        if request.init_file_url:
            logging.info(
                f"Step 0: Uploading file to OneDrive from: {request.init_file_url}"
            )

            if request.init_file_url.startswith("base64:"):
                parts = request.init_file_url.split(":", 2)
                if len(parts) != 3:
                    raise HTTPException(
                        status_code=400,
                        detail="Invalid base64 format. Expected 'base64:<filename>:<content>'",
                    )
                filename = parts[1]
                file_content = base64.b64decode(parts[2])
            else:
                file_path = Path(request.init_file_url)
                if not file_path.exists():
                    raise HTTPException(
                        status_code=400,
                        detail=f"File not found: {request.init_file_url}",
                    )
                filename = file_path.name
                file_content = file_path.read_bytes()

            unique_filename = f"{request.session_id}_{filename}"

            try:
                token = get_token()
                drive_item = await upload_file(
                    token=token,
                    file_content=file_content,
                    filename=unique_filename,
                )
                workbook_url = drive_item.web_url
                item_id = drive_item.id
                sessions[request.session_id]["item_id"] = item_id
                logging.info(
                    f"File uploaded to OneDrive: {workbook_url} (item_id: {item_id})"
                )
            except GraphAPIError as e:
                raise HTTPException(
                    status_code=502,
                    detail=f"Failed to upload file to OneDrive: {e.message}",
                )

        # Step 1: Open workbook (raises MicrosoftLoginRequiredError if auth needed)
        # If auth is needed, session_api will call the auth function and retry
        if workbook_url:
            logging.info(f"Step 1: Opening workbook from URL: {workbook_url}")
            workbook_url = await open_workbook(page, workbook_url=workbook_url)
        else:
            logging.info("Step 1: Opening blank workbook...")
            workbook_url = await open_workbook(page)

        await wait_for_excel_ready(page)
        sessions[request.session_id]["workbook_url"] = workbook_url

        # Step 2: Open the Shortcut add-in
        logging.info("Step 2: Opening Shortcut add-in...")
        await open_addin(page)
        await wait_for_addin_ready(page)

        # Step 3: Authenticate add-in (Phase 2 - fresh JWT)
        logging.info("Step 3: Authenticating add-in (Phase 2)...")
        await authenticate_and_inject_token(page)
        logging.info("Add-in authentication complete")

        sessions[request.session_id]["status"] = "active"

        return SessionResponse(
            success=True,
            session_id=request.session_id,
            message="Session started successfully",
            workbook_url=workbook_url,
        )

    except MicrosoftLoginRequiredError as e:
        logging.error(f"Microsoft login required for session {request.session_id}: {e}")
        if request.session_id in sessions:
            await _close_session(request.session_id)
        # Return 401 with specific error code so session_api can trigger auth flow
        raise HTTPException(
            status_code=401,
            detail={"error": "microsoft_login_required", "message": str(e)},
        )
    except HTTPException:
        raise
    except Exception as e:
        logging.error(f"Error starting session {request.session_id}: {e}")
        if request.session_id in sessions:
            await _close_session(request.session_id)
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/sessions/{session_id}")
async def stop_session(session_id: str):
    """Stop an Excel Online session."""
    if session_id not in sessions:
        raise HTTPException(status_code=404, detail="Session not found")

    session = sessions[session_id]

    try:
        data_dir = session.get("data_dir", f"{VOLUME_MOUNT_PATH}/{session_id}")

        # Get video path before closing context (if recording is enabled)
        video_path = None
        if session.get("record_video"):
            try:
                page: Page = session["page"]
                if not page.is_closed():
                    video_path = await page.video.path()
                    logging.info(f"Got video path before context closure: {video_path}")
            except Exception as e:
                logging.warning(f"Could not get video path for {session_id}: {e}")

        # Close the session resources
        if "page" in session and not session["page"].is_closed():
            await session["page"].close()
        if "context" in session:
            await session["context"].close()

        # Save video file after context closure (if recording was enabled)
        final_video_path = None
        if video_path and os.path.exists(video_path):
            try:
                os.makedirs(data_dir, exist_ok=True)
                timestamp = int(time.time())
                final_video_path = os.path.join(data_dir, f"session_{timestamp}.webm")
                shutil.move(video_path, final_video_path)
                logging.info(f"Video saved: {final_video_path}")
            except Exception as video_error:
                logging.warning(f"Video saving failed for {session_id}: {video_error}")

        # Remove from sessions dict
        del sessions[session_id]

        result = {
            "success": True,
            "session_id": session_id,
            "message": "Session stopped successfully",
        }

        if final_video_path:
            result["video_path"] = final_video_path

        return result

    except Exception as e:
        logging.error(f"Error stopping session {session_id}: {e}")
        # Ensure session is cleaned up even on error
        if session_id in sessions:
            del sessions[session_id]
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/sessions/{session_id}")
async def get_session(session_id: str):
    """Get details about a specific session."""
    if session_id not in sessions:
        raise HTTPException(status_code=404, detail="Session not found")

    session = sessions[session_id]
    return {
        "session_id": session_id,
        "status": session.get("status", "active"),
        "created_at": session["created_at"],
        "age_seconds": time.time() - session["created_at"],
        "workbook_url": session.get("workbook_url"),
        "data_dir": session.get("data_dir"),
    }


@app.get("/sessions")
async def list_sessions():
    """List all active sessions."""
    return {
        "sessions": [
            {
                "session_id": sid,
                "created_at": sdata["created_at"],
                "age_seconds": time.time() - sdata["created_at"],
                "status": sdata.get("status"),
            }
            for sid, sdata in sessions.items()
        ]
    }


# =============================================================================
# Agent Query Endpoints
# =============================================================================


async def _execute_agent_query(
    query_id: str,
    session_id: str,
    user_query: str,
    timeout_ms: int,
    agent_mode: str,
    file_uploads: list[str] | None = None,
):
    """
    Background task to execute agent query in the Excel add-in.

    Uses browser_utils.run_query_in_addin() which calls
    window.shortcutAutomation.runQuery() in the add-in iframe.
    """
    global agent_queries

    try:
        agent_queries[query_id]["status"] = "running"

        if session_id not in sessions:
            logging.error(
                f"Session {session_id} no longer exists (query_id: {query_id})"
            )
            agent_queries[query_id]["status"] = "failed"
            agent_queries[query_id]["completed_at"] = time.time()
            agent_queries[query_id]["error"] = (
                "Session was terminated before query could execute"
            )
            return

        session = sessions[session_id]
        page: Page = session["page"]

        logging.info(
            f"Executing query in add-in for {session_id} (query_id: {query_id})"
        )

        result = await run_query_in_addin(
            page,
            query=user_query,
            timeout_ms=timeout_ms,
            agent_mode=agent_mode,
            file_uploads=file_uploads,
        )

        if result.get("success"):
            duration = time.time() - agent_queries[query_id]["created_at"]
            logging.info(
                f"✓ Query completed for {session_id} (query_id: {query_id}, duration: {duration:.1f}s)"
            )
            agent_queries[query_id]["status"] = "completed"
            agent_queries[query_id]["completed_at"] = time.time()
            agent_queries[query_id]["result"] = {
                "message": "Query completed successfully"
            }
        else:
            error_msg = result.get("error", "Unknown error during query execution")
            duration = time.time() - agent_queries[query_id]["created_at"]
            logging.error(
                f"✗ Query failed for {session_id} (query_id: {query_id}, duration: {duration:.1f}s): {error_msg}"
            )
            agent_queries[query_id]["status"] = "failed"
            agent_queries[query_id]["completed_at"] = time.time()
            agent_queries[query_id]["error"] = error_msg

    except Exception as e:
        duration = time.time() - agent_queries[query_id]["created_at"]
        logging.error(
            f"✗ Error executing query {query_id} for {session_id} (duration: {duration:.1f}s): {e}"
        )
        agent_queries[query_id]["status"] = "failed"
        agent_queries[query_id]["completed_at"] = time.time()
        agent_queries[query_id]["error"] = str(e)


@app.post("/sessions/{session_id}/run_agent_query", response_model=AgentQueryResponse)
async def run_agent_query(session_id: str, request: AgentQueryRequest):
    """
    Submit an agent query asynchronously.

    Returns immediately with a query_id. Poll GET /sessions/{session_id}/agent_queries/{query_id}
    to check for completion.

    Only one query can run per session at a time. Returns 409 if a query is already running.
    """
    if session_id not in sessions:
        raise HTTPException(status_code=404, detail="Session not found")

    # Check if session already has a running query
    for qid, qdata in agent_queries.items():
        if qdata["session_id"] == session_id and qdata["status"] in [
            "pending",
            "running",
        ]:
            return Response(
                content=f'{{"success": false, "error": "Session already has a query running", "running_query_id": "{qid}"}}',
                status_code=409,
                media_type="application/json",
            )

    # Generate unique query ID
    query_id = str(uuid.uuid4())

    # Create query record
    agent_queries[query_id] = {
        "query_id": query_id,
        "session_id": session_id,
        "status": "pending",
        "query": request.query,
        "agent_mode": request.agent_mode,
        "file_uploads": request.file_uploads,
        "created_at": time.time(),
        "completed_at": None,
        "result": None,
        "error": None,
    }

    # Start background task
    asyncio.create_task(
        _execute_agent_query(
            query_id,
            session_id,
            request.query,
            request.timeout_ms,
            request.agent_mode,
            request.file_uploads,
        )
    )

    file_info = ""
    if request.file_uploads:
        file_info = f" with {len(request.file_uploads)} file(s): {request.file_uploads}"
    logging.info(
        f"Agent query {query_id} submitted for session {session_id}{file_info}"
    )

    return AgentQueryResponse(
        success=True,
        queryId=query_id,
        message=f"Query started. Poll /sessions/{session_id}/agent_queries/{query_id} for status.",
    )


@app.get(
    "/sessions/{session_id}/agent_queries/{query_id}",
    response_model=AgentQueryStatusResponse,
)
async def get_agent_query_status(session_id: str, query_id: str):
    """
    Get the status of an agent query.

    Status values:
    - pending: Query is queued but not yet started
    - running: Query is currently executing
    - completed: Query finished successfully
    - failed: Query failed (check error field)
    """
    if query_id not in agent_queries:
        raise HTTPException(status_code=404, detail="Query not found")

    query_data = agent_queries[query_id]

    # Verify the query belongs to this session
    if query_data["session_id"] != session_id:
        raise HTTPException(status_code=404, detail="Query not found")

    return AgentQueryStatusResponse(
        success=True,
        query=QueryDetail(
            queryId=query_data["query_id"],
            sessionId=query_data["session_id"],
            query=query_data["query"],
            clientId=None,
            status=query_data["status"],
            startedAt=query_data["created_at"],
            completedAt=query_data.get("completed_at"),
            chunks=[],
            error=query_data.get("error"),
        ),
    )


def _save_console_messages_to_file(
    query_id: str, session_id: str, console_messages: list, data_dir: str
) -> Optional[str]:
    """
    Save console messages to a file in the session's data directory.

    This is a synchronous function that can be called from finally blocks
    to ensure console messages are persisted even if the session is terminated.

    Returns the path to the saved file, or None if saving failed.
    """
    if not console_messages:
        return None

    console_log_path = f"{data_dir}/console_messages_{query_id}.txt"
    try:
        with open(console_log_path, "w") as f:
            f.write("\n".join(console_messages))
        logging.info(
            f"Saved {len(console_messages)} console messages to {console_log_path}"
        )
        return console_log_path
    except Exception as e:
        logging.error(f"Failed to save console messages to file: {e}")
        return None


@app.get(
    "/sessions/{session_id}/agent_queries/{query_id}/data",
    response_model=QueryDataResponse,
)
async def get_agent_query_data(session_id: str, query_id: str):
    """
    Get conversation data for a completed query.

    Calls window.shortcutAutomation.getThreadData() in the add-in to retrieve:
    - Full conversation/message history
    - Any console errors captured during execution

    Note: Share links are not available in the Excel addin since Excel
    manages the workbook directly (use OneDrive sharing instead).

    Returns:
    - 200: Success with conversation data
    - 404: Query not found or doesn't belong to this session
    - 500: Error fetching data from add-in

    Raises:
        HTTPException: 404 if query/session not found, 500 on other errors
    """
    # Validate query exists
    if query_id not in agent_queries:
        return Response(
            content=QueryDataResponse(
                success=False,
                query_id=query_id,
                session_id=session_id,
                error="Query not found",
            ).model_dump_json(),
            status_code=404,
            media_type="application/json",
        )

    query_data = agent_queries[query_id]

    # Verify the query belongs to this session (security check)
    if query_data["session_id"] != session_id:
        return Response(
            content=QueryDataResponse(
                success=False,
                query_id=query_id,
                session_id=session_id,
                error="Query not found",
            ).model_dump_json(),
            status_code=404,
            media_type="application/json",
        )

    # Check session still exists
    if session_id not in sessions:
        return Response(
            content=QueryDataResponse(
                success=False,
                query_id=query_id,
                session_id=session_id,
                error="Session no longer exists",
            ).model_dump_json(),
            status_code=404,
            media_type="application/json",
        )

    session = sessions[session_id]
    page: Page = session["page"]

    # Check if page is still open
    if page.is_closed():
        return Response(
            content=QueryDataResponse(
                success=False,
                query_id=query_id,
                session_id=session_id,
                error="Browser page is closed",
            ).model_dump_json(),
            status_code=500,
            media_type="application/json",
        )

    try:
        logging.info(f"Fetching query data for {session_id} (query_id: {query_id})...")

        # Call the add-in automation API to get thread data
        result = await get_thread_data_from_addin(page)

        if not result.get("success"):
            error_msg = result.get("error", "Unknown error fetching thread data")
            logging.error(f"Error fetching query data for {query_id}: {error_msg}")
            return Response(
                content=QueryDataResponse(
                    success=False,
                    query_id=query_id,
                    session_id=session_id,
                    error=error_msg,
                ).model_dump_json(),
                status_code=500,
                media_type="application/json",
            )

        # Extract conversation data
        conversation_data = result.get("conversation")
        console_errors = result.get("consoleErrors", [])

        # Build conversation detail if available
        conversation = None
        if conversation_data:
            conversation = ConversationDetail(
                id=conversation_data.get("id", ""),
                name=conversation_data.get("name", ""),
                messages=conversation_data.get("messages", []),
                createdAt=conversation_data.get("createdAt", 0),
                lastUpdatedAt=conversation_data.get("lastUpdatedAt", 0),
            )

        message_count = len(conversation.messages) if conversation else 0
        logging.info(
            f"✓ Query data retrieved successfully for {query_id} (messages: {message_count})"
        )

        return QueryDataResponse(
            success=True,
            query_id=query_id,
            session_id=session_id,
            # share_link and share_id are not available in Excel addin
            share_link=None,
            share_id=None,
            conversation=conversation,
            console_errors=console_errors,
        )

    except Exception as e:
        logging.error(f"Error fetching query data for {query_id}: {e}")
        return Response(
            content=QueryDataResponse(
                success=False,
                query_id=query_id,
                session_id=session_id,
                error=str(e),
            ).model_dump_json(),
            status_code=500,
            media_type="application/json",
        )

    finally:
        # ALWAYS save console messages to file, even if the function fails or session is terminating
        # This captures all console output during the query execution
        try:
            if session_id in sessions:
                session = sessions[session_id]
                all_console_messages = session.get("console_messages", [])

                if all_console_messages:
                    data_dir = session.get(
                        "data_dir", f"{VOLUME_MOUNT_PATH}/{session_id}"
                    )
                    console_file = _save_console_messages_to_file(
                        query_id, session_id, all_console_messages, data_dir
                    )
                    if console_file:
                        query_data["console_messages_file"] = console_file
        except Exception as save_error:
            logging.error(
                f"Failed to save console messages in finally block for query {query_id}: {save_error}"
            )


# =============================================================================
# File Upload / Download Endpoints
# =============================================================================


@app.post("/sessions/{session_id}/upload")
async def upload_file_to_session(session_id: str):
    """
    Upload a file to the session.

    NOT IMPLEMENTED: For Excel Online, files must be uploaded during session creation
    via the init_file_url parameter. Mid-session uploads are not supported because
    Excel Online requires navigating to a new workbook URL, which would disrupt
    the current session state.

    Use init_file_url in the POST /sessions request instead.
    """
    raise HTTPException(
        status_code=501,
        detail=(
            "Mid-session file upload not supported for Excel Online. "
            "Use init_file_url parameter when creating the session instead."
        ),
    )


async def _download_workbook(session_id: str) -> tuple[bytes, str]:
    """
    Internal function to download the workbook from OneDrive.

    Closes the browser tab to release the file lock, downloads via Graph API,
    then deletes the file from OneDrive.

    Returns:
        Tuple of (file_content_bytes, filename)

    Raises:
        HTTPException: If session not found, no item_id, or download fails
    """
    if session_id not in sessions:
        raise HTTPException(status_code=404, detail="Session not found")

    session = sessions[session_id]
    item_id = session.get("item_id")

    if not item_id:
        raise HTTPException(
            status_code=400,
            detail=(
                "No file to download. This session was not started with init_file_url, "
                "so there is no uploaded file to download."
            ),
        )

    # Step 1: Close the browser tab to release the file lock
    logging.info(f"Closing browser tab to release file lock for session {session_id}")
    page = session.get("page")
    if page and not page.is_closed():
        await page.close()
    session["status"] = "downloading"

    # Step 2: Download the file via Graph API
    try:
        logging.info(f"Downloading file from OneDrive (item_id: {item_id})")
        token = get_token()
        file_content = await download_file(token=token, item_id=item_id)
        logging.info(f"Downloaded {len(file_content)} bytes from OneDrive")
    except GraphAPIError as e:
        raise HTTPException(
            status_code=502,
            detail=f"Failed to download file from OneDrive: {e.message}",
        )

    # Step 3: Delete the file from OneDrive
    try:
        logging.info(f"Deleting file from OneDrive (item_id: {item_id})")
        await delete_file(token=token, item_id=item_id)
        logging.info("File deleted from OneDrive")
        session["item_id"] = None  # Clear the item_id
    except GraphAPIError as e:
        # Log but don't fail - file was downloaded successfully
        logging.warning(f"Failed to delete file from OneDrive: {e.message}")

    # Generate filename
    filename = f"checkpoint_{session_id}.xlsx"

    return file_content, filename


@app.get("/sessions/{session_id}/download")
async def download_workbook(session_id: str):
    """
    Download the current workbook state.

    This endpoint:
    1. Closes the browser tab (required to release Excel's file lock)
    2. Downloads the file via Microsoft Graph API
    3. Deletes the file from OneDrive (cleanup)
    4. Returns the file content

    Note: After calling this endpoint, the session's browser tab will be closed.
    The session itself remains active but the workbook is no longer open.

    Only works for sessions started with init_file_url (uploaded files).
    """
    file_content, filename = await _download_workbook(session_id)

    return Response(
        content=file_content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@app.get("/sessions/{session_id}/checkpoint")
async def download_checkpoint(session_id: str):
    """
    Alias for /sessions/{session_id}/download for backward compatibility.
    """
    return await download_workbook(session_id)


@app.get("/health")
async def health():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "active_sessions": len(sessions),
        "active_queries": len(
            [q for q in agent_queries.values() if q["status"] in ["pending", "running"]]
        ),
        "browser_connected": browser and browser.is_connected(),
        "auth_configured": auth_state_exists(),
    }


# =============================================================================
# Metadata Endpoints
# =============================================================================


def write_session_metadata(
    session_id: str, session_data: dict, volume_mount_path: str = VOLUME_MOUNT_PATH
) -> str:
    """
    Write session metadata to date-based path for tracking and cleanup.

    Creates file: /YYYY/MM/DD/{session_id}.txt (using UTC date)

    Args:
        session_id: Session identifier
        session_data: Dictionary containing session information
        volume_mount_path: Root path where volume is mounted

    Returns:
        str: Path to created metadata file
    """
    now = datetime.utcnow()
    metadata_dir = (
        Path(volume_mount_path)
        / f"{now.year:04d}"
        / f"{now.month:02d}"
        / f"{now.day:02d}"
    )
    metadata_dir.mkdir(parents=True, exist_ok=True)

    metadata_file = metadata_dir / f"{session_id}.txt"

    # Collect file list from session directory (flat structure)
    session_dir = Path(volume_mount_path) / session_id
    files = []
    if session_dir.exists():
        for file_path in session_dir.iterdir():
            if file_path.is_file():
                files.append(file_path.name)

    # Build metadata object
    metadata = {
        "session_id": session_id,
        "created_at": session_data.get("created_at", datetime.utcnow().isoformat()),
        "status": session_data.get("status", "unknown"),
        "vm_id": session_data.get("vm_id", "unknown"),
        "spreadsheet_type": session_data.get("spreadsheet_type", "excel"),
        "api_url": session_data.get("api_url", ""),
        "agent_url": session_data.get("agent_url", ""),
        "init_file_url": session_data.get("init_file_url", ""),
        "files": files,
        "metadata_written_at": datetime.utcnow().isoformat(),
    }

    # Write metadata as JSON
    with open(metadata_file, "w") as f:
        json.dump(metadata, f, indent=2)

    return str(metadata_file)


@app.post("/write_metadata")
async def write_metadata_endpoint(request: WriteMetadataRequest):
    """
    Write session metadata to volume for tracking and cleanup.

    This endpoint creates a metadata file at /data/YYYY/MM/DD/{session_id}.txt
    that tracks session information and files. These metadata files enable:
    - Querying which sessions exist by date
    - Bulk cleanup of old sessions (future cleanup script)
    - Downloading session files by ID (future download script)

    Called by session_api during session lifecycle (creation/deletion).
    """
    try:
        metadata_file = write_session_metadata(
            session_id=request.session_id,
            session_data=request.session_data,
            volume_mount_path=VOLUME_MOUNT_PATH,
        )

        return {
            "status": "success",
            "metadata_file": metadata_file,
            "session_id": request.session_id,
        }
    except Exception as e:
        logging.error(f"Failed to write metadata for {request.session_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))
