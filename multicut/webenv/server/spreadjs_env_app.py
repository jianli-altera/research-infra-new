"""FastAPI service for SpreadJS environment sessions with unified agent proxy routes"""

import asyncio
import logging
import os
import shutil
import time
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional
from urllib.parse import urlencode

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from playwright.async_api import Browser, Page, async_playwright
from pydantic import BaseModel

# Import lightweight agent routes for sandbox
from multicut.webenv.constants import VOLUME_MOUNT_PATH
from multicut.webenv.server.browser_utils import (
    build_browser_context,
    enter_user_query,
    file_upload,
    page_retry,
    wait_for_loading,
)
from multicut.webenv.server.download_utils import download_and_save_xlsx
from multicut.webenv.server.error_utils import (
    capture_error_screenshot,
    handle_error_and_cleanup,
)
from multicut.webenv.server.sandbox_agent_routes import agent_router

load_dotenv()

logging.basicConfig(level=logging.INFO)

# Session storage
sessions: Dict[str, Dict] = {}
playwright_instance = None
browser: Optional[Browser] = None
# !! NOTE: process in Modal Sandbox should default have headless mode enabled
headless: bool = True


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
    session_id: str

    # NOTE: this is URI, the (Uniform Resource Identifier)
    # it may be a file path, such as "file:///path/to/file.xlsx"
    # it may also be a URL, such as "https://example.com/file.xlsx"
    # if it is a file path, it has to be absolute path from the root of the filesystem
    input_file_uri: str

    frontend_url: str
    # Default to localhost /agents endpoint since agent routes are in the same container
    agent_url: str = "http://localhost:8000/agents"

    record_video: bool = True
    video_dir: str = "session_videos"

    # Authentication parameters
    vercel_bypass_header: Optional[str] = None


class UserInputRequest(BaseModel):
    session_id: str
    user_query: str
    file_uploads: Optional[list[str]] = None
    timeout_ms: int = 600000


class StopSessionRequest(BaseModel):
    session_id: str
    save_video: bool = False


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


async def _setup_authentication(context, page):
    """Set up authentication cookies and headers"""
    # Set Vercel protection bypass header if provided
    vercel_bypass_header = os.getenv("VERCEL_BYPASS_HEADER")
    print(f"vercel_bypass_header: {vercel_bypass_header}")
    await context.set_extra_http_headers(
        {
            "x-vercel-protection-bypass": os.getenv("VERCEL_BYPASS_HEADER"),
            "x-vercel-set-bypass-cookie": "true",
        }
    )


@app.post("/start_session")
async def start_session(request: StartSessionRequest):
    """Start a new SpreadJS session"""
    global browser
    # FIXME: should come from request, here is for debugging purposes
    request.record_video = True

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
        await _setup_authentication(context, page)

        # Store session
        sessions[request.session_id] = {
            "context": context,
            "page": page,
            "frontend_url": request.frontend_url,
            "agent_url": request.agent_url,
            "created_at": time.time(),
            "record_video": request.record_video,
            "status": "starting",
            "data_dir": data_dir,
        }

        # Build URL with query params
        # Ensure agent_url ends with /agents for the frontend to connect properly
        agent_api_url = request.agent_url
        if not agent_api_url.endswith("/agents"):
            agent_api_url = f"{agent_api_url.rstrip('/')}/agents"

        query_params = {
            "apiUrl": agent_api_url,
            "clientId": request.session_id,
            "bypassToken": "iloveshortcutai",
        }
        benchmark_url = f"{request.frontend_url}/benchmark"
        if query_params:
            benchmark_url += f"?{urlencode(query_params)}"

        # Navigate to page
        await page.goto(benchmark_url, timeout=300000)
        await asyncio.sleep(3)
        logging.info(f"Successfully loaded benchmark page for {request.session_id}")

        # Wait for page to load
        await wait_for_loading(page)
        await asyncio.sleep(5)

        # Upload input file - wait for element to be available
        logging.info(f"Waiting for input file element for {request.session_id}")
        try:
            await page.wait_for_selector("#inputFile", timeout=10000)
            logging.info(f"Input file element found for {request.session_id}")
        except Exception as e:
            raise Exception(f"Input file element not found after 10s: {e}")

        logging.info(f"Starting file upload for {request.session_id}")
        await file_upload(page, request.input_file_uri, data_dir=data_dir)

        # Check if it's a JSON file (snapshot)
        if request.input_file_uri.lower().endswith(".json"):
            try:
                await page.wait_for_selector('text="Snapshot restored!"', timeout=10000)
                logging.info(f"Snapshot restored for {request.session_id}")
            except Exception:
                logging.warning(
                    f"Could not confirm snapshot restoration for {request.session_id}"
                )

        await asyncio.sleep(2)
        logging.info(f"Input file uploaded for {request.session_id}")

        sessions[request.session_id]["status"] = "active"
        return {
            "status": "success",
            "session_id": request.session_id,
            "message": "Session started successfully",
        }

    except Exception as e:
        logging.error(f"Error starting session {request.session_id}: {e}")

        # Use centralized error handler
        diagnostic_paths = await handle_error_and_cleanup(
            sessions, request.session_id, e, "start_session"
        )

        # Format error message with diagnostic paths
        error_detail = str(e)
        if diagnostic_paths:
            error_detail = f"{error_detail} (diagnostics: {diagnostic_paths})"

        raise HTTPException(status_code=500, detail=error_detail)


@app.post("/stop_session")
async def stop_session(request: StopSessionRequest):
    """Stop a SpreadJS session"""
    if request.session_id not in sessions:
        raise HTTPException(status_code=404, detail="Session not found")

    session = sessions[request.session_id]

    try:
        # Get session's data directory
        data_dir = session.get("data_dir", f"/data/{request.session_id}")

        # Download and save xlsx file before closing (always attempt)
        xlsx_path = None
        if "page" in session:
            page = session["page"]
            logging.info(f"Downloading xlsx from page for {request.session_id}")
            if not page.is_closed():
                logging.info(f"Downloading xlsx to {data_dir}")
                xlsx_path = await download_and_save_xlsx(
                    request.session_id, page, data_dir, sessions
                )

        # Get video path before closing context (if recording is enabled)
        video_path = None
        if session.get("record_video") and request.save_video:
            try:
                page: Page = session["page"]
                video_path = await page.video.path()
                logging.info(f"Got video path before context closure: {video_path}")
            except Exception as e:
                logging.warning(
                    f"Could not get video path for {request.session_id}: {e}"
                )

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
                logging.warning(
                    f"Video saving failed for {request.session_id}: {video_error}"
                )

        # Remove from sessions dict
        del sessions[request.session_id]

        result = {
            "status": "success",
            "session_id": request.session_id,
            "message": "Session stopped successfully",
        }

        if final_video_path:
            result["video_path"] = final_video_path

        if xlsx_path:
            result["xlsx_path"] = xlsx_path

        return result

    except Exception as e:
        logging.error(f"Error stopping session {request.session_id}: {e}")

        # Use centralized error handler
        diagnostic_paths = await handle_error_and_cleanup(
            sessions, request.session_id, e, "stop_session"
        )

        error_detail = str(e)
        if diagnostic_paths:
            error_detail = f"{error_detail} (diagnostics: {diagnostic_paths})"

        raise HTTPException(status_code=500, detail=error_detail)


@app.post("/download_checkpoint")
async def download_checkpoint(request: SessionIdRequest):
    """Download the current Excel file as bytes"""
    if request.session_id not in sessions:
        raise HTTPException(status_code=404, detail="Session not found")

    session = sessions[request.session_id]
    page: Page = session["page"]
    data_dir = session.get("data_dir", f"/data/{request.session_id}")

    try:
        logging.info(
            f"Checking for download button availability for {request.session_id}..."
        )
        logging.info(f"Downloading xlsx to {data_dir}")

        # Download and save to data_dir (raises HTTPException on error)
        xlsx_path = await download_and_save_xlsx(
            request.session_id, page, data_dir, sessions, validate_strict=True
        )

        # Read the saved file and return as bytes
        with open(xlsx_path, "rb") as f:
            file_bytes = f.read()

        logging.info(f"Checkpoint downloaded and saved to {xlsx_path}")

        return Response(
            content=file_bytes,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={
                "Content-Disposition": f"attachment; filename=checkpoint_{request.session_id}.xlsx"
            },
        )

    except HTTPException:
        # Re-raise HTTPException as-is (400, 410, etc.)
        raise
    except Exception as e:
        logging.error(f"Error downloading checkpoint for {request.session_id}: {e}")

        # Take screenshot but keep session alive (download might work on retry)
        diagnostic_paths = await capture_error_screenshot(
            sessions, request.session_id, "download_general_error"
        )

        error_detail = str(e)
        if diagnostic_paths:
            error_detail = (
                f"{error_detail} (screenshot: {diagnostic_paths.get('screenshot')})"
            )

        raise HTTPException(status_code=500, detail=error_detail)


@app.post("/user_input")
async def user_input(request: UserInputRequest):
    """Submit a user query and execute it"""
    if request.session_id not in sessions:
        raise HTTPException(status_code=404, detail="Session not found")

    session = sessions[request.session_id]
    page: Page = session["page"]

    try:
        # Enter user query
        await enter_user_query(page, request.user_query)
        await asyncio.sleep(1)
        logging.info(f"User query entered for {request.session_id}")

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

        logging.info(
            f"Query started for {request.session_id}, waiting for completion..."
        )

        # Wait for query completion
        polling_start_time = time.time()
        max_completion_attempts = 10
        completion_timeout = request.timeout_ms // max_completion_attempts

        for attempt in range(max_completion_attempts):
            if time.time() - polling_start_time > request.timeout_ms / 1000:
                logging.error(f"Query completion timed out for {request.session_id}")
                return {
                    "status": "timeout",
                    "session_id": request.session_id,
                    "message": "Query timed out",
                }

            logging.info(
                f"Query completion detection attempt {attempt + 1}/{max_completion_attempts} for {request.session_id}..."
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
                        f"Query completion detected via {completed_task.get_name()} for {request.session_id}"
                    )
                    return {
                        "status": "success",
                        "session_id": request.session_id,
                        "message": "Query completed successfully",
                    }

            except asyncio.TimeoutError:
                logging.warning(
                    f"Query completion attempt {attempt + 1} timed out for {request.session_id}"
                )
                # Cancel both tasks on timeout
                success_text_task.cancel()
                download_button_task.cancel()

                if attempt < max_completion_attempts - 1:
                    await asyncio.sleep(2)

        # If we've exhausted all attempts
        logging.error(f"All query completion attempts failed for {request.session_id}")
        return {
            "status": "failed",
            "session_id": request.session_id,
            "message": "Query failed to complete",
        }

    except Exception as e:
        logging.error(f"Error processing user input for {request.session_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


class WriteMetadataRequest(BaseModel):
    session_id: str
    session_data: dict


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


@app.get("/health")
async def health():
    """Health check endpoint - verifies browser and agent routes are ready"""
    global browser

    return {
        "status": "healthy",
        "active_sessions": len(sessions),
        "browser_connected": browser and browser.is_connected(),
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
