"""FastAPI service for SpreadJS environment sessions with unified agent proxy routes"""

import asyncio
import base64
import logging
import os
import shutil
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional
from urllib.parse import urlencode

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from playwright.async_api import Browser, Page, async_playwright
from pydantic import BaseModel

# Import lightweight agent routes for sandbox
from webenv.constants import (
    BETTER_AUTH_TOKEN,
    VERCEL_BYPASS_HEADER,
    VOLUME_MOUNT_PATH,
)
from webenv.server.browser_utils import (
    FileDownloadError,
    build_browser_context,
    enter_user_query,
    file_upload,
    get_domain,
    page_retry,
    upload_file_with_automation_api,
    wait_for_loading,
)
from webenv.server.download_utils import download_and_save_xlsx
from webenv.server.error_utils import (
    capture_error_screenshot,
    handle_error_and_cleanup,
)
from webenv.server.models import (
    AgentQueryConflictResponse,
    AgentQueryRequest,
    AgentQueryResponse,
    AgentQueryStatusResponse,
    ConversationDetail,
    ExecuteCodeRequest,
    FileUploadBase64Request,
    FileUploadResponse,
    QueryDataResponse,
    QueryDetail,
    UserInputRequest,
    WriteMetadataRequest,
)
from webenv.server.sandbox_agent_routes import agent_router

load_dotenv()

logging.basicConfig(level=logging.INFO)

# Session storage
sessions: Dict[str, Dict] = {}
playwright_instance = None
browser: Optional[Browser] = None
# !! NOTE: process in Modal Sandbox should default have headless mode enabled
headless: bool = True

# Agent query tracking (in-memory storage)
# TODO: Implement cleanup to prevent memory leak (Bug #2 from PR review)
# This dict grows unbounded and can exhaust memory over time.
# Suggested fix: Add cleanup_old_queries() to remove queries older than 1 hour
# and call it opportunistically in run_agent_query and get_agent_query_status.
agent_queries: Dict[str, Dict] = {}


def disable_headless():
    global headless
    headless = False


def get_headless():
    global headless
    return headless


def write_session_metadata(
    session_id: str, session_data: dict, volume_mount_path: str = VOLUME_MOUNT_PATH
):
    """
    Write session metadata to date-based path for tracking and cleanup.

    Creates file: /YYYY/MM/DD/{session_id}.txt (using UTC date)

    Args:
        session_id: Session identifier
        session_data: Dictionary containing session information
        volume_mount_path: Root path where volume is mounted (default: /data)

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
                # Just the filename (flat structure, no subdirs)
                files.append(file_path.name)

    # Build metadata object
    import json

    metadata = {
        "session_id": session_id,
        "created_at": session_data.get("created_at", datetime.utcnow().isoformat()),
        "status": session_data.get("status", "unknown"),
        "vm_id": session_data.get("vm_id", "unknown"),
        "spreadsheet_type": session_data.get("spreadsheet_type", "spreadjs"),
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


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage playwright lifecycle"""
    global playwright_instance, browser, sessions

    # Startup
    playwright_instance = await async_playwright().start()
    browser = await playwright_instance.chromium.launch(
        headless=get_headless(),
        args=[
            "--no-sandbox",
            "--disable-dev-shm-usage",
            "--disable-blink-features=AutomationControlled",
            "--allow-running-insecure-content",  # Allow HTTP requests from HTTPS pages
            "--disable-web-security",  # Disable CORS and mixed content blocking
            "--disable-features=IsolateOrigins,site-per-process",  # Disable site isolation
        ],
    )
    logging.info("Playwright browser started")

    yield

    # Shutdown
    logging.info("Starting graceful shutdown...")

    # Close all sessions first
    for session_id in list(sessions.keys()):
        try:
            await _close_session(session_id)
        except Exception as e:
            logging.error(f"Error closing session {session_id}: {e}")

    # Give a moment for pending operations to complete
    await asyncio.sleep(0.5)

    # Close browser - may fail if connection already closed
    if browser:
        try:
            # Check if browser is still connected before closing
            if browser.is_connected():
                await browser.close()
                logging.info("Browser closed successfully")
            else:
                logging.info("Browser already disconnected, skipping close")
        except Exception as e:
            logging.warning(f"Error closing browser (may already be closed): {e}")

    # Give playwright more time to clean up background tasks
    # Playwright has internal monitoring tasks that need time to notice the closure
    await asyncio.sleep(1.0)

    # Stop playwright instance
    if playwright_instance:
        try:
            await playwright_instance.stop()
            logging.info("Playwright stopped successfully")
        except Exception as e:
            logging.warning(f"Error stopping playwright: {e}")

    # Final delay to let asyncio event loop process any remaining cleanup
    await asyncio.sleep(0.5)

    logging.info("Graceful shutdown complete")


app = FastAPI(
    title="Unified SpreadJS Environment and Agent Proxy Service", lifespan=lifespan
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

# Include agent router
app.include_router(agent_router, tags=["agents"])


class StartSessionRequest(BaseModel):
    # Optional session_id - if not provided, will be auto-generated (OpenAPI spec compliant)
    session_id: Optional[str] = None

    # NOTE: this is URI, the (Uniform Resource Identifier)
    # it may be a file path, such as "file:///path/to/file.xlsx"
    # it may also be a URL, such as "https://example.com/file.xlsx"
    # if it is a file path, it has to be absolute path from the root of the filesystem
    # Can be empty string if no initial file is needed
    init_file_url: str = ""

    # Spreadsheet frontend URL (e.g., https://staging.tryshortcut.ai/)
    api_url: str = "https://staging.tryshortcut.ai"
    # Default to localhost /agents endpoint since agent routes are in the same container
    agent_url: str = "http://localhost:8000/agents"

    record_video: bool = True
    video_dir: str = "session_videos"

    # Authentication parameters
    vercel_bypass_header: Optional[str] = None

    # Optional client_id to pass to the browser (for tracking/analytics)
    client_id: Optional[str] = None

    # OpenAPI spec optional fields
    ttlSeconds: Optional[int] = None  # Time-to-live in seconds

    # Bypass token for backend protection
    # TODO: need to standardize this.
    bypass_token: str = "iloveshortcutai"


class StopSessionRequest(BaseModel):
    session_id: str


class SessionIdRequest(BaseModel):
    session_id: str


async def _close_session(session_id: str):
    """Internal method to close a session"""
    if session_id not in sessions:
        return

    session = sessions[session_id]
    try:
        # Try to download xlsx before closing
        if "page" in session:
            page = session["page"]
            logging.info(f"Closing session {session_id} and downloading xlsx")
            if not page.is_closed():
                data_dir = session.get("data_dir", f"{VOLUME_MOUNT_PATH}/{session_id}")
                logging.info(f"Downloading xlsx to {data_dir}")
                await download_and_save_xlsx(session_id, page, data_dir, sessions)
            await page.close()

        if "context" in session:
            await session["context"].close()
    except Exception as e:
        logging.error(f"Error closing session resources: {e}")
    finally:
        del sessions[session_id]


async def _setup_authentication(context, page, api_url, better_auth_token):
    """Set up authentication cookies and headers"""
    # Set Vercel protection bypass header if provided
    print(f"vercel_bypass_header: {VERCEL_BYPASS_HEADER}")
    await context.set_extra_http_headers(
        {
            "x-vercel-protection-bypass": VERCEL_BYPASS_HEADER,
            "x-vercel-set-bypass-cookie": "true",
        }
    )
    cookies = [
        {
            "name": "better-auth.session_token",
            "value": better_auth_token,
            "domain": get_domain(api_url),
            "path": "/",
            "httpOnly": False,
            "secure": False,
        },
    ]
    await context.add_cookies(cookies)


@app.post("/sessions")
async def start_session(request: StartSessionRequest):
    """
    Start a new SpreadJS session.

    OpenAPI spec compliant - auto-generates session_id if not provided.
    Returns {success, sessionId, expiresAt} format per spec.
    """
    global browser
    # FIXME: should come from request, here is for debugging purposes
    request.record_video = True

    # Auto-generate session_id if not provided (OpenAPI spec requirement)
    if not request.session_id:
        request.session_id = f"sess_{uuid.uuid4().hex[:12]}"
        logging.info(f"Auto-generated session_id: {request.session_id}")

    if request.session_id in sessions:
        raise HTTPException(status_code=400, detail="Session already exists")

    # Verify browser is ready before proceeding
    if browser is None:
        raise HTTPException(status_code=503, detail="Browser not initialized")

    if not browser.is_connected():
        raise HTTPException(status_code=503, detail="Browser not connected")

    try:
        # Flat structure - all files directly in /{session_id}/
        data_dir = f"{VOLUME_MOUNT_PATH}/{request.session_id}"

        # Ensure session directory exists
        Path(data_dir).mkdir(parents=True, exist_ok=True, mode=0o755)

        # Create new context and page with video recording if enabled
        # Use data_dir for video recording so temporary videos are in the same location
        video_dir = data_dir if request.record_video else "/tmp"
        context_options = await build_browser_context(video_dir=video_dir)
        context = await browser.new_context(**context_options)
        await context.set_extra_http_headers(
            {
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8"
            }
        )

        page = await context.new_page()

        # Set up authentication if provided
        await _setup_authentication(context, page, request.api_url, BETTER_AUTH_TOKEN)

        # Store session
        sessions[request.session_id] = {
            "context": context,
            "page": page,
            "api_url": request.api_url,
            "agent_url": request.agent_url,
            "created_at": time.time(),
            "record_video": request.record_video,
            "status": "starting",
            "data_dir": data_dir,
            "has_automation_api": False,  # Will be set after detection
        }

        # Initialize a list to store console messages
        console_messages_list = []

        # Set up Playwright console message capture
        def handle_console_msg(msg):
            try:
                # Format: "TIMESTAMP - message"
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

        # Store reference to console messages in session
        sessions[request.session_id]["console_messages"] = console_messages_list

        # Build URL with query params
        # Pass agent_url directly without modification
        # Use provided client_id if available, otherwise fall back to session_id
        # When client_id is provided, append session_id to get full format: benchmark_run_id:task_id:session_id
        if request.client_id:
            # Append session_id to client_id for full tracking identifier
            full_client_id = f"{request.client_id}:{request.session_id}"
        else:
            # Fallback to session_id only (legacy behavior)
            full_client_id = request.session_id

        query_params = {
            "apiUrl": request.agent_url,
            "clientId": full_client_id,
            "bypassToken": request.bypass_token,
            "skipOnboarding": "true",
        }

        # Try root path first to detect if automation API is available
        initial_url = f"{request.api_url}"
        if query_params:
            initial_url += f"?{urlencode(query_params)}"

        # Navigate to page
        await page.goto(initial_url, timeout=300000)
        await asyncio.sleep(3)
        logging.info(f"Successfully loaded page for {request.session_id}")

        # Wait for page to load
        await wait_for_loading(page)
        await asyncio.sleep(5)

        # Detect if window.shortcutAutomation API is available
        has_automation_api = await page.evaluate("""
            () => typeof window.shortcutAutomation !== 'undefined' &&
                 typeof window.shortcutAutomation.loadFile === 'function' &&
                 typeof window.shortcutAutomation.download === 'function' &&
                 typeof window.shortcutAutomation.executeCode === 'function'
        """)

        sessions[request.session_id]["has_automation_api"] = has_automation_api
        logging.info(
            f"Session {request.session_id}: automation API available = {has_automation_api}"
        )

        # If automation API not available, navigate to /benchmark path for legacy frontend
        if not has_automation_api:
            logging.info(
                f"Automation API not detected, navigating to /benchmark path for {request.session_id}"
            )
            benchmark_url = f"{request.api_url}/benchmark"
            if query_params:
                benchmark_url += f"?{urlencode(query_params)}"

            await page.goto(benchmark_url, timeout=300000)
            await asyncio.sleep(3)
            logging.info(f"Successfully loaded benchmark page for {request.session_id}")

            # Wait for page to load again
            await wait_for_loading(page)
            await asyncio.sleep(5)

        # Upload initial file using appropriate method based on capability
        if request.init_file_url:
            if has_automation_api:
                # New way: use shortcutAutomation.loadFile() API
                logging.info(
                    f"Uploading initial file via automation API for {request.session_id}"
                )
                result = await upload_file_with_automation_api(
                    page, request.init_file_url
                )
                logging.info(
                    f"File ID: {result.get('fileId')}, Conversation ID: {result.get('conversationId')}"
                )
            else:
                # Legacy way: use file chooser
                logging.info(
                    f"Uploading initial file via legacy file chooser for {request.session_id}"
                )
                await file_upload(page, request.init_file_url, data_dir=data_dir)

                # Check if it's a JSON file (snapshot)
                if request.init_file_url.lower().endswith(".json"):
                    try:
                        await page.wait_for_selector(
                            'text="Snapshot restored!"', timeout=10000
                        )
                        logging.info(f"Snapshot restored for {request.session_id}")
                    except Exception:
                        logging.warning(
                            f"Could not confirm snapshot restoration for {request.session_id}"
                        )
        else:
            logging.info(f"No initial file specified for {request.session_id}")

        sessions[request.session_id]["status"] = "active"

        # Calculate expiresAt if ttlSeconds provided (OpenAPI spec field)
        expires_at = None
        if request.ttlSeconds:
            from datetime import datetime, timedelta

            expires_at = (
                datetime.utcnow() + timedelta(seconds=request.ttlSeconds)
            ).isoformat() + "Z"

        # Return OpenAPI spec compliant response
        return {
            "success": True,
            "sessionId": request.session_id,
            "expiresAt": expires_at,
            # Legacy fields for backward compatibility
            "status": "success",
            "session_id": request.session_id,
            "message": "Session started successfully",
        }

    except FileDownloadError as e:
        # Client error (404, 403, etc.) - fail fast but still capture diagnostics
        logging.error(f"File download error for session {request.session_id}: {e}")

        # Use centralized error handler for consistent cleanup
        diagnostic_paths = await handle_error_and_cleanup(
            sessions, request.session_id, e, "file_download_error"
        )

        # Return clear error message with 400 Bad Request
        error_detail = f"Invalid file URL: {str(e)}"
        if diagnostic_paths:
            error_detail = f"{error_detail} (diagnostics: {diagnostic_paths})"

        raise HTTPException(status_code=400, detail=error_detail)

    except Exception as e:
        # Unwrap RetryError to get the actual cause for better error messages
        actual_error = e
        if hasattr(e, "__cause__") and e.__cause__:
            actual_error = e.__cause__

        logging.error(f"Error starting session {request.session_id}: {actual_error}")

        # Use centralized error handler
        diagnostic_paths = await handle_error_and_cleanup(
            sessions, request.session_id, actual_error, "start_session"
        )

        # Format error message with diagnostic paths
        error_detail = f"Failed to start session: {str(actual_error)}"
        if diagnostic_paths:
            error_detail = f"{error_detail} (diagnostics: {diagnostic_paths})"

        raise HTTPException(status_code=500, detail=error_detail)


@app.delete("/sessions/{session_id}")
async def stop_session(session_id: str):
    """Stop a SpreadJS session"""
    if session_id not in sessions:
        raise HTTPException(status_code=404, detail="Session not found")

    session = sessions[session_id]

    try:
        # Get session's data directory
        data_dir = session.get("data_dir", f"/data/{session_id}")

        # Download and save xlsx file before closing (always attempt)
        xlsx_path = None
        if "page" in session:
            page = session["page"]
            logging.info(f"Downloading xlsx from page for {session_id}")
            if not page.is_closed():
                logging.info(f"Downloading xlsx to {data_dir}")
                xlsx_path = await download_and_save_xlsx(
                    session_id, page, data_dir, sessions
                )

        # Get video path before closing context (if recording is enabled)
        # Always save video if recording was enabled
        video_path = None
        if session.get("record_video"):
            try:
                page: Page = session["page"]
                video_path = await page.video.path()
                logging.info(f"Got video path before context closure: {video_path}")
            except Exception as e:
                logging.warning(f"Could not get video path for {session_id}: {e}")

        # Close the session
        if "page" in session:
            await session["page"].close()
        if "context" in session:
            await session["context"].close()

        # Save video file after context closure (if requested)
        final_video_path = None
        if video_path and os.path.exists(video_path):
            try:
                # Use session's data directory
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
            "status": "success",
            "session_id": session_id,
            "message": "Session stopped successfully",
        }

        if final_video_path:
            result["video_path"] = final_video_path

        if xlsx_path:
            result["xlsx_path"] = xlsx_path

        return result

    except Exception as e:
        logging.error(f"Error stopping session {session_id}: {e}")

        # Use centralized error handler
        diagnostic_paths = await handle_error_and_cleanup(
            sessions, session_id, e, "stop_session"
        )

        error_detail = str(e)
        if diagnostic_paths:
            error_detail = f"{error_detail} (diagnostics: {diagnostic_paths})"

        raise HTTPException(status_code=500, detail=error_detail)


async def _download_checkpoint_handler(session_id: str):
    """Internal handler for checkpoint download logic."""
    if session_id not in sessions:
        raise HTTPException(status_code=404, detail="Session not found")

    session = sessions[session_id]
    page: Page = session["page"]
    data_dir = session.get("data_dir", f"/data/{session_id}")

    try:
        logging.info(f"Downloading checkpoint for {session_id}...")

        # Download and save to data_dir (raises HTTPException on error)
        # This function automatically detects and uses the appropriate method
        xlsx_path = await download_and_save_xlsx(
            session_id, page, data_dir, sessions, validate_strict=True
        )

        # Read the saved file and return as bytes
        with open(xlsx_path, "rb") as f:
            file_bytes = f.read()

        # Extract filename from path (includes timestamp for uniqueness)
        file_name = os.path.basename(xlsx_path)

        logging.info(f"Checkpoint downloaded and saved to {xlsx_path}")

        return Response(
            content=file_bytes,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename={file_name}"},
        )

    except HTTPException:
        # Re-raise HTTPException as-is (400, 410, etc.)
        raise
    except Exception as e:
        logging.error(f"Error downloading checkpoint for {session_id}: {e}")

        # Take screenshot but keep session alive (download might work on retry)
        diagnostic_paths = await capture_error_screenshot(
            sessions, session_id, "download_general_error"
        )

        error_detail = str(e)
        if diagnostic_paths:
            error_detail = (
                f"{error_detail} (screenshot: {diagnostic_paths.get('screenshot')})"
            )

        raise HTTPException(status_code=500, detail=error_detail)


@app.post("/sessions/{session_id}/download_checkpoint")
async def download_checkpoint(session_id: str):
    """
    Download the current Excel file as bytes.

    Automatically uses either the window.shortcutAutomation API or legacy button-click
    method based on the session's frontend capabilities.

    Note: POST is kept for backward compatibility. Use GET /sessions/{session_id}/download instead.
    """
    return await _download_checkpoint_handler(session_id)


@app.get("/sessions/{session_id}/download")
async def download_checkpoint_alias(session_id: str):
    """
    Download the current Excel file as bytes (RESTful GET endpoint).

    This is the recommended endpoint for downloading files.
    Automatically uses either the window.shortcutAutomation API or legacy button-click
    method based on the session's frontend capabilities.
    """
    return await _download_checkpoint_handler(session_id)


async def _execute_agent_query(
    query_id: str, session_id: str, user_query: str, timeout_ms: int
):
    """
    Background task to execute agent query using automation API.

    Uses window.shortcutAutomation.runQuery() for reliable query execution.
    """
    global agent_queries

    try:
        # Mark as running
        agent_queries[query_id]["status"] = "running"

        # Check if session still exists before accessing (prevent KeyError if session deleted)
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

        # Check for automation API support
        has_automation = session.get("has_automation_api", False)

        if not has_automation:
            logging.error(
                f"Automation API not available for session {session_id} (query_id: {query_id})"
            )
            agent_queries[query_id]["status"] = "failed"
            agent_queries[query_id]["completed_at"] = time.time()
            agent_queries[query_id]["error"] = (
                "Automation API not available. This session was created with an older frontend version "
                "that does not support the automation API."
            )
            return

        logging.info(
            f"Executing agent query via automation API for {session_id} (query_id: {query_id})"
        )

        # Track console messages from the start of this query
        query_start_idx = len(session.get("console_messages", []))

        # Prepare config for automation API
        config = {
            "mode": agent_queries[query_id].get("agent_mode", "action"),
            "timeoutMs": timeout_ms,
        }

        # Add supplementary file attachments if provided
        # Note: Main workbook file should already be loaded via /upload endpoint
        file_uploads = agent_queries[query_id].get("file_uploads")
        if file_uploads:
            config["attachFiles"] = file_uploads
            logging.info(
                f"Query includes {len(file_uploads)} supplementary file(s): {file_uploads}"
            )

        # Execute query using automation API
        # The runQuery method returns a promise that resolves when the query completes
        result = await page.evaluate(
            """
            async (args) => {
                try {
                    const result = await window.shortcutAutomation.runQuery(args.query, args.config);
                    return result;
                } catch (error) {
                    return {
                        success: false,
                        error: error.message || String(error)
                    };
                }
            }
            """,
            {"query": user_query, "config": config},
        )

        # Capture console messages that occurred during this query
        query_console_messages = session.get("console_messages", [])[query_start_idx:]
        agent_queries[query_id]["console_messages"] = query_console_messages

        # Log console message count
        if query_console_messages:
            logging.info(
                f"Captured {len(query_console_messages)} console messages for query {query_id}"
            )

        # Process result
        if result.get("success"):
            duration = time.time() - agent_queries[query_id]["created_at"]
            logging.info(
                f"✓ Query completed successfully for {session_id} (query_id: {query_id}, duration: {duration:.1f}s)"
            )
            agent_queries[query_id]["status"] = "completed"
            agent_queries[query_id]["completed_at"] = time.time()
            agent_queries[query_id]["result"] = {
                "message": "Query completed successfully"
            }

            # TODO: Get conversation data and share link if needed
            # conversation_data = await page.evaluate(
            #     "async () => await window.shortcutAutomation.getConversationData()"
            # )
            # share_link = await page.evaluate(
            #     "async () => await window.shortcutAutomation.generateShareLink()"
            # )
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
            f"✗ Error executing agent query {query_id} for {session_id} (duration: {duration:.1f}s): {e}"
        )
        agent_queries[query_id]["status"] = "failed"
        agent_queries[query_id]["completed_at"] = time.time()
        agent_queries[query_id]["error"] = str(e)


@app.post("/sessions/{session_id}/user_input")
async def user_input(session_id: str, request: UserInputRequest):
    """Submit a user query and execute it (synchronous - waits for completion)"""
    if session_id not in sessions:
        raise HTTPException(status_code=404, detail="Session not found")

    session = sessions[session_id]
    page: Page = session["page"]

    try:
        # Enter user query
        await enter_user_query(page, request.user_query)
        await asyncio.sleep(1)
        logging.info(f"User query entered for {session_id}")

        # Click run query button
        @page_retry
        async def click_run_query_button():
            await page.click('button:has-text("Run Query")')

        await click_run_query_button()
        await asyncio.sleep(1)

        # Check that the query is running
        @page_retry
        async def check_for_running_query():
            await page.wait_for_selector(
                'text="Running query..."',
                state="visible",
                timeout=5000,
            )

        await check_for_running_query()

        logging.info(f"Query started for {session_id}, waiting for completion...")

        # Wait for query completion
        polling_start_time = time.time()
        max_completion_attempts = 10
        completion_timeout = request.timeout_ms // max_completion_attempts

        for attempt in range(max_completion_attempts):
            if time.time() - polling_start_time > request.timeout_ms / 1000:
                logging.error(f"Query completion timed out for {session_id}")
                return {
                    "status": "timeout",
                    "session_id": session_id,
                    "message": "Query timed out",
                }

            logging.info(
                f"Query completion detection attempt {attempt + 1}/{max_completion_attempts} for {session_id}..."
            )

            # Create named tasks
            success_text_task = asyncio.create_task(
                page.wait_for_selector(
                    'text="Query completed successfully!"',
                    timeout=completion_timeout,
                ),
                name="success text",
            )

            download_button_task = asyncio.create_task(
                page.wait_for_selector(
                    'button:has-text("Download Result"):not([disabled])',
                    timeout=completion_timeout,
                ),
                name="download button",
            )

            try:
                # Wait for either condition to complete
                done, pending = await asyncio.wait(
                    [success_text_task, download_button_task],
                    return_when=asyncio.FIRST_COMPLETED,
                    timeout=completion_timeout / 1000,
                )

                # Cancel any pending tasks
                for task in pending:
                    task.cancel()

                # Log which condition was met
                if done:
                    completed_task = done.pop()
                    logging.info(
                        f"Query completion detected via {completed_task.get_name()} for {session_id}"
                    )
                    return {
                        "status": "success",
                        "session_id": session_id,
                        "message": "Query completed successfully",
                    }

            except asyncio.TimeoutError:
                logging.warning(
                    f"Query completion attempt {attempt + 1} timed out for {session_id}"
                )
                # Cancel both tasks on timeout
                success_text_task.cancel()
                download_button_task.cancel()

                if attempt < max_completion_attempts - 1:
                    await asyncio.sleep(2)

        # If we've exhausted all attempts
        logging.error(f"All query completion attempts failed for {session_id}")
        return {
            "status": "failed",
            "session_id": session_id,
            "message": "Query failed to complete",
        }

    except Exception as e:
        logging.error(f"Error processing user input for {session_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/sessions/{session_id}/run_agent_query")
async def run_agent_query(session_id: str, request: AgentQueryRequest):
    """
    Submit an agent query asynchronously and return immediately with a query_id.

    Use GET /sessions/{session_id}/agent_queries/{query_id} to poll for completion status.

    Request body matches SDK format:
    - query: The query text
    - client_id: Optional client identifier (session_id from URL is primary)
    - agent_mode: Execution mode (default: 'action')
    - agent_url: Optional agent URL override

    Returns:
    - 200: Query started successfully (returns queryId)
    - 404: Session not found
    - 409: Session already has a running query
    """
    if session_id not in sessions:
        raise HTTPException(status_code=404, detail="Session not found")

    # Check if session already has a running query
    running_query_id = None
    running_query_text = None
    for qid, qdata in agent_queries.items():
        if qdata["session_id"] == session_id and qdata["status"] in [
            "pending",
            "running",
        ]:
            running_query_id = qid
            running_query_text = qdata["user_query"]
            break

    if running_query_id:
        return Response(
            content=AgentQueryConflictResponse(
                success=False,
                error="Session already has a query running",
                runningQueryId=running_query_id,
                runningQuery=running_query_text,
            ).model_dump_json(),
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
        "user_query": request.query,
        "client_id": request.client_id,
        "agent_mode": request.agent_mode,
        "file_uploads": request.file_uploads,  # URLs to attach to query
        "created_at": time.time(),
        "completed_at": None,
        "result": None,
        "error": None,
        "chunks": [],  # For SSE chunks
    }

    # Start background task to execute the query
    asyncio.create_task(
        _execute_agent_query(query_id, session_id, request.query, request.timeout_ms)
    )

    file_info = ""
    if request.file_uploads:
        file_info = f" with {len(request.file_uploads)} file(s): {request.file_uploads}"

    logging.info(
        f"Agent query {query_id} submitted for session {session_id} (mode: {request.agent_mode}){file_info}"
    )

    return AgentQueryResponse(
        success=True,
        queryId=query_id,
        message=f"Query started. Use /sessions/{session_id}/agent_queries/{query_id} to check progress.",
    )


@app.post("/sessions/{session_id}/execute_code")
async def execute_code(session_id: str, request: ExecuteCodeRequest):
    """
    Execute code directly in the workbook context using automation API.

    This endpoint requires the session to be using a frontend version that supports
    window.shortcutAutomation.executeCode(). For older frontend versions, use the
    agent proxy API (/agents/{session_id}/events) instead.
    """
    if session_id not in sessions:
        raise HTTPException(status_code=404, detail="Session not found")

    session = sessions[session_id]

    # Check if automation API is available for this session
    if not session.get("has_automation_api", False):
        raise HTTPException(
            status_code=400,
            detail=(
                "Direct code execution not supported. This session uses an older frontend "
                "version that doesn't support window.shortcutAutomation API. "
                "Please use the agent proxy API (/agents/{session_id}/events) instead, "
                "or upgrade to a newer frontend version."
            ),
        )

    page: Page = session["page"]

    try:
        result = await page.evaluate(
            """
            async (code) => {
                return await window.shortcutAutomation.executeCode(code);
            }
            """,
            request.code,
        )

        if not result.get("success"):
            error_msg = result.get("error", "Unknown error")
            raise HTTPException(status_code=400, detail=error_msg)

        # Extract content from automation API result
        # The JS API may return either "result" or "content" field
        content = result.get("content") or result.get("result")

        # Return both OpenAPI spec format (success, result) and legacy format (content)
        return {
            "success": True,
            "result": content,  # OpenAPI spec field
            "content": content,  # Legacy field - DEPRECATED, use 'result' instead
            "artifact": result.get("artifact"),
        }

    except HTTPException:
        raise
    except Exception as e:
        logging.error(f"Error executing code for {session_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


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


async def _upload_file_handler(session_id: str, file: UploadFile):
    """Internal handler for multipart file upload logic."""
    if session_id not in sessions:
        raise HTTPException(status_code=404, detail="Session not found")

    try:
        logging.info(
            f"Starting file upload (multipart) for session {session_id}: {file.filename}"
        )

        # Get session's data directory
        data_dir = f"{VOLUME_MOUNT_PATH}/{session_id}"
        Path(data_dir).mkdir(parents=True, exist_ok=True)

        # Generate unique filename to avoid collisions
        # Keep original extension
        file_ext = Path(file.filename).suffix if file.filename else ""
        unique_filename = f"{uuid.uuid4()}{file_ext}"
        file_path = os.path.join(data_dir, unique_filename)

        # Save uploaded file
        content = await file.read()
        with open(file_path, "wb") as f:
            f.write(content)

        logging.info(
            f"✓ File uploaded (multipart): {file.filename} → {file_path} ({len(content)} bytes, session: {session_id})"
        )

        # Load file into workbook to initialize conversation
        session = sessions[session_id]
        page = session["page"]
        has_automation = session.get("has_automation_api", False)

        # Generate HTTP URL for the file (so browser can fetch it)
        # Use localhost since browser can reach it (verified by health checks)
        http_url = (
            f"http://localhost:8000/sessions/{session_id}/files/{unique_filename}"
        )
        # Also keep file:// URL for backward compatibility
        file_url = f"file://{file_path}"

        if has_automation:
            logging.info(f"Loading uploaded file into workbook: {http_url}")
            try:
                load_result = await page.evaluate(
                    """
                    async (fileUrl) => {
                        try {
                            console.log('[loadFile] Calling loadFile with:', fileUrl);
                            const result = await window.shortcutAutomation.loadFile(fileUrl);
                            console.log('[loadFile] Result:', JSON.stringify(result));
                            return result;
                        } catch (error) {
                            console.error('[loadFile] loadFile error:', error.message);
                            return {
                                success: false,
                                error: error.message || String(error)
                            };
                        }
                    }
                    """,
                    http_url,
                )

                logging.info(f"  loadFile result: {load_result}")

                if load_result.get("success"):
                    logging.info(
                        f"✓ File loaded into workbook (session: {session_id}, fileId: {load_result.get('fileId')}, conversationId: {load_result.get('conversationId')})"
                    )
                else:
                    error_msg = load_result.get(
                        "error", "Failed to load file into workbook"
                    )
                    logging.warning(
                        f"⚠ File uploaded but failed to load into workbook (session: {session_id}): {error_msg}"
                    )
            except Exception as e:
                logging.warning(
                    f"⚠ File uploaded but error loading into workbook (session: {session_id}): {e}"
                )
        else:
            logging.info("Automation API not available, skipping loadFile() call")

        return FileUploadResponse(
            success=True,
            status="success",
            file_url=file_url,
            file_path=file_path,
            filename=file.filename or unique_filename,
            size=len(content),
        )

    except Exception as e:
        logging.error(f"Error uploading file for session {session_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


async def _upload_file_base64_handler(
    session_id: str, upload_request: FileUploadBase64Request
):
    """Internal handler for JSON+base64 file upload logic."""
    if session_id not in sessions:
        raise HTTPException(status_code=404, detail="Session not found")

    try:
        logging.info(
            f"Starting file upload (base64) for session {session_id}: {upload_request.filename}"
        )

        # Decode base64 content
        try:
            content = base64.b64decode(upload_request.base64)
        except Exception as e:
            raise HTTPException(
                status_code=400, detail=f"Invalid base64 encoding: {str(e)}"
            )

        # Get session's data directory
        data_dir = f"{VOLUME_MOUNT_PATH}/{session_id}"
        Path(data_dir).mkdir(parents=True, exist_ok=True)

        # Generate unique filename preserving extension
        file_ext = Path(upload_request.filename).suffix
        unique_filename = f"{uuid.uuid4()}{file_ext}"
        file_path = os.path.join(data_dir, unique_filename)

        # Write decoded content to disk
        with open(file_path, "wb") as f:
            f.write(content)

        logging.info(
            f"✓ File uploaded (base64): {upload_request.filename} → {file_path} ({len(content)} bytes, session: {session_id})"
        )

        # Load file into workbook to initialize conversation
        session = sessions[session_id]
        page = session["page"]
        has_automation = session.get("has_automation_api", False)

        # Generate HTTP URL for the file (so browser can fetch it)
        # TODO: Make this configurable via environment variable or derive from agent_url
        # For now, hardcode to localhost:8000 since browser and API are in same container
        http_url = (
            f"http://localhost:8000/sessions/{session_id}/files/{unique_filename}"
        )
        # Also keep file:// URL for backward compatibility
        file_url = f"file://{file_path}"

        if has_automation:
            logging.info(f"Loading uploaded file into workbook: {http_url}")
            try:
                load_result = await page.evaluate(
                    """
                    async (fileUrl) => {
                        try {
                            console.log('[loadFile] Calling loadFile with:', fileUrl);
                            const result = await window.shortcutAutomation.loadFile(fileUrl);
                            console.log('[loadFile] Result:', JSON.stringify(result));
                            return result;
                        } catch (error) {
                            console.error('[loadFile] loadFile error:', error.message);
                            return {
                                success: false,
                                error: error.message || String(error)
                            };
                        }
                    }
                    """,
                    http_url,
                )

                logging.info(f"  loadFile result: {load_result}")

                if load_result.get("success"):
                    logging.info(
                        f"✓ File loaded into workbook (session: {session_id}, fileId: {load_result.get('fileId')}, conversationId: {load_result.get('conversationId')})"
                    )
                else:
                    error_msg = load_result.get(
                        "error", "Failed to load file into workbook"
                    )
                    logging.warning(
                        f"⚠ File uploaded but failed to load into workbook (session: {session_id}): {error_msg}"
                    )
            except Exception as e:
                logging.warning(
                    f"⚠ File uploaded but error loading into workbook (session: {session_id}): {e}"
                )
        else:
            logging.info("Automation API not available, skipping loadFile() call")

        return FileUploadResponse(
            success=True,
            status="success",
            file_url=file_url,
            file_path=file_path,
            filename=upload_request.filename,
            size=len(content),
        )

    except HTTPException:
        raise
    except Exception as e:
        logging.error(f"Error uploading base64 file for session {session_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/sessions/{session_id}/upload_file", response_model=FileUploadResponse)
async def upload_file_to_session(session_id: str, file: UploadFile = File(...)):
    """
    Upload a file to the session's volume storage.

    The file is saved to the session's directory in the volume and a file:// URL
    is returned that can be used in init_file_url or file_uploads parameters.

    Args:
        session_id: The session ID
        file: The file to upload (multipart/form-data)

    Returns:
        FileUploadResponse with file:// URL and metadata

    Raises:
        HTTPException: 404 if session not found, 500 on upload errors
    """
    return await _upload_file_handler(session_id, file)


@app.post("/sessions/{session_id}/upload", response_model=FileUploadResponse)
async def upload_file_alias(
    session_id: str, request: Request, file: Optional[UploadFile] = File(None)
):
    """
    Upload a file to the session's volume storage.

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
    content_type = request.headers.get("content-type", "")

    if "multipart/form-data" in content_type:
        # Multipart upload (legacy and recommended format)
        if not file:
            raise HTTPException(
                status_code=400, detail="File required for multipart/form-data upload"
            )
        return await _upload_file_handler(session_id, file)

    elif "application/json" in content_type:
        # JSON+base64 upload (OpenAPI spec format)
        body = await request.json()
        upload_request = FileUploadBase64Request(**body)
        return await _upload_file_base64_handler(session_id, upload_request)

    else:
        raise HTTPException(
            status_code=400,
            detail=(
                "Unsupported content-type. Use 'multipart/form-data' (recommended) "
                "or 'application/json' with base64-encoded content."
            ),
        )


@app.get(
    "/sessions/{session_id}/agent_queries/{query_id}",
    response_model=AgentQueryStatusResponse,
)
async def get_agent_query_status(session_id: str, query_id: str):
    """
    Get the status of an agent query submitted via /run_agent_query.

    Poll this endpoint to check if the query is still running or has completed.

    Status values:
    - pending: Query is queued but not yet started
    - running: Query is currently executing
    - completed: Query finished successfully (check result field)
    - failed: Query failed (check error field)
    - timeout: Query timed out

    Returns SDK-compatible format matching GET /api/query/:queryId/status
    """
    if query_id not in agent_queries:
        return Response(
            content='{"success": false, "error": "Query not found"}',
            status_code=404,
            media_type="application/json",
        )

    query_data = agent_queries[query_id]

    # Verify the query belongs to this session (security check)
    if query_data["session_id"] != session_id:
        return Response(
            content='{"success": false, "error": "Query not found"}',
            status_code=404,
            media_type="application/json",
        )

    started_at = query_data["created_at"]
    completed_at = query_data.get("completed_at")
    # TODO: Calculate and include durationMs once client is ready
    # if completed_at:
    #     duration_ms = (completed_at - started_at) * 1000
    # else:
    #     duration_ms = (time.time() - started_at) * 1000

    return AgentQueryStatusResponse(
        success=True,
        query=QueryDetail(
            queryId=query_data["query_id"],
            sessionId=query_data["session_id"],
            query=query_data["user_query"],
            clientId=query_data.get("client_id"),
            status=query_data["status"],
            startedAt=started_at,
            completedAt=completed_at,
            # durationMs=duration_ms,  # TODO: Uncomment once field is added to model
            chunks=query_data.get("chunks", []),
            error=query_data.get("error"),
        ),
    )


@app.get(
    "/sessions/{session_id}/agent_queries/{query_id}/data",
    response_model=QueryDataResponse,
)
async def get_agent_query_data(session_id: str, query_id: str):
    """
    Get share link and conversation data for a completed query.

    Calls window.shortcutAutomation.generateShareLink() and
    window.shortcutAutomation.getConversationData() to retrieve:
    - Public share link for the workbook state after query
    - Full conversation/message history
    - Any console errors captured during execution

    Returns:
    - 200: Success with share link and conversation data
    - 404: Query not found or doesn't belong to this session
    - 503: Automation API not available in this session

    Raises:
    - HTTPException: 404 if query not found
                    503 if automation API unavailable, 500 on other errors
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

    # Check for automation API support
    has_automation = session.get("has_automation_api", False)
    if not has_automation:
        return Response(
            content=QueryDataResponse(
                success=False,
                query_id=query_id,
                session_id=session_id,
                error=(
                    "Automation API not available. This session was created with an older frontend version "
                    "that does not support window.shortcutAutomation API."
                ),
            ).model_dump_json(),
            status_code=503,
            media_type="application/json",
        )

    page: Page = session["page"]

    try:
        logging.info(f"Fetching query data for {session_id} (query_id: {query_id})...")

        # Call both automation API methods in parallel
        result = await page.evaluate(
            """
            async () => {
                try {
                    const [shareResult, convResult] = await Promise.all([
                        window.shortcutAutomation.generateShareLink(),
                        window.shortcutAutomation.getConversationData()
                    ]);
                    return {
                        success: true,
                        shareResult,
                        convResult
                    };
                } catch (error) {
                    return {
                        success: false,
                        error: error.message || String(error)
                    };
                }
            }
            """
        )

        if not result.get("success"):
            error_msg = result.get("error", "Unknown error fetching query data")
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

        # Extract share link data
        share_result = result.get("shareResult", {})
        share_link = share_result.get("shareLink")
        share_id = share_result.get("shareId")

        # Extract conversation data
        conv_result = result.get("convResult", {})
        conversation_data = conv_result.get("conversation")
        console_errors = conv_result.get("consoleErrors", [])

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

        # Get console messages captured by Playwright for this query
        console_messages = query_data.get("console_messages", [])

        # Save console messages to file in session volume
        console_messages_file = None
        if console_messages:
            data_dir = session.get("data_dir", f"{VOLUME_MOUNT_PATH}/{session_id}")
            console_log_path = f"{data_dir}/console_messages_{query_id}.txt"
            try:
                with open(console_log_path, "w") as f:
                    f.write("\n".join(console_messages))
                console_messages_file = console_log_path
                logging.info(
                    f"Saved {len(console_messages)} console messages to {console_log_path}"
                )
            except Exception as e:
                logging.error(f"Failed to save console messages to file: {e}")

        # Store console messages file path in query data for later retrieval
        if console_messages_file:
            query_data["console_messages_file"] = console_messages_file

        logging.info(
            f"✓ Query data retrieved successfully for {query_id} (share_id: {share_id}, messages: {len(conversation.messages) if conversation else 0}, console_messages: {len(console_messages)})"
        )

        return QueryDataResponse(
            success=True,
            query_id=query_id,
            session_id=session_id,
            share_link=share_link,
            share_id=share_id,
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


@app.get("/health")
async def health():
    """Health check endpoint - verifies browser and agent routes are ready"""
    global browser

    return {
        "status": "healthy",
        "active_sessions": len(sessions),
        "browser_connected": browser and browser.is_connected(),
    }


@app.get("/sessions/{session_id}")
async def get_session(session_id: str):
    """Get details about a specific session"""
    if session_id not in sessions:
        raise HTTPException(status_code=404, detail="Session not found")

    session_data = sessions[session_id]
    return {
        "session_id": session_id,
        "status": session_data.get("status", "active"),
        "created_at": session_data["created_at"],
        "age_seconds": time.time() - session_data["created_at"],
        "record_video": session_data.get("record_video", False),
        "data_dir": session_data.get("data_dir"),
    }


@app.get("/sessions")
async def list_sessions():
    """List all active sessions"""
    return {
        "sessions": [
            {
                "session_id": session_id,
                "created_at": session_data["created_at"],
                "age_seconds": time.time() - session_data["created_at"],
            }
            for session_id, session_data in sessions.items()
        ]
    }


@app.get("/sessions/{session_id}/files/{filename}")
async def serve_uploaded_file(session_id: str, filename: str):
    """
    Serve an uploaded file via HTTP so the frontend can fetch it.

    This endpoint allows the browser to access files that were uploaded to the session's
    storage directory. It's necessary because browsers cannot access file:// URLs for
    security reasons.
    """
    if session_id not in sessions:
        raise HTTPException(status_code=404, detail="Session not found")

    session = sessions[session_id]
    data_dir = session.get("data_dir", f"{VOLUME_MOUNT_PATH}/{session_id}")
    file_path = Path(data_dir) / filename

    # Security check: ensure the file is within the session directory
    try:
        file_path = file_path.resolve()
        data_dir_resolved = Path(data_dir).resolve()
        if not str(file_path).startswith(str(data_dir_resolved)):
            raise HTTPException(status_code=403, detail="Access denied")
    except Exception:
        raise HTTPException(status_code=403, detail="Invalid file path")

    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found")

    if not file_path.is_file():
        raise HTTPException(status_code=400, detail="Not a file")

    # Determine media type based on file extension
    media_type = "application/octet-stream"
    if filename.endswith(".xlsx"):
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    elif filename.endswith(".xls"):
        media_type = "application/vnd.ms-excel"
    elif filename.endswith(".csv"):
        media_type = "text/csv"

    # Read and return file
    with open(file_path, "rb") as f:
        content = f.read()

    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f"inline; filename={filename}"},
    )
