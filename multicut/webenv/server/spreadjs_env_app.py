"""FastAPI service for SpreadJS environment sessions"""

import asyncio
import logging
import os
import shutil
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Dict, Optional
from urllib.parse import urlencode

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Response
from playwright.async_api import Browser, Page, async_playwright
from pydantic import BaseModel

from multicut.webenv.server.browser_utils import (
    build_browser_context,
    enter_user_query,
    file_upload,
    page_retry,
    wait_for_loading,
)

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


app = FastAPI(title="SpreadJS Environment Service", lifespan=lifespan)


class StartSessionRequest(BaseModel):
    session_id: str

    # NOTE: this is URI, the (Uniform Resource Identifier)
    # it may be a file path, such as "file:///path/to/file.xlsx"
    # it may also be a URL, such as "https://example.com/file.xlsx"
    # if it is a file path, it has to be absolute path from the root of the filesystem
    input_file_uri: str

    frontend_url: str
    agent_url: str

    record_video: bool = False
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
        if "page" in session:
            await session["page"].close()
        if "context" in session:
            await session["context"].close()
    except Exception as e:
        logging.error(f"Error closing session resources: {e}")
    finally:
        del sessions[session_id]


async def _setup_authentication(context, page, vercel_bypass_header: Optional[str]):
    """Set up authentication cookies and headers"""
    # Set Vercel protection bypass header if provided
    print(f"vercel_bypass_header: {vercel_bypass_header}")
    if vercel_bypass_header:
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

    if request.session_id in sessions:
        raise HTTPException(status_code=400, detail="Session already exists")

    try:
        # Ensure video directory exists if recording is enabled
        if request.record_video:
            Path(request.video_dir).mkdir(parents=True, exist_ok=True, mode=0o755)

        # Create new context and page with video recording if enabled
        video_dir = request.video_dir if request.record_video else "/tmp"
        context_options = await build_browser_context(video_dir=video_dir)
        context = await browser.new_context(**context_options)
        await context.set_extra_http_headers(
            {
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8"
            }
        )

        page = await context.new_page()

        # Set up authentication if provided
        await _setup_authentication(context, page, request.vercel_bypass_header)

        # Build URL with query params
        query_params = {
            "apiUrl": request.agent_url,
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

        # Upload input file
        input_exists = await page.locator("#inputFile").count() > 0
        if not input_exists:
            raise Exception("Input file element not found")

        logging.info(f"Starting file upload for {request.session_id}")
        await file_upload(page, request.input_file_uri)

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

        # Store session
        sessions[request.session_id] = {
            "context": context,
            "page": page,
            "frontend_url": request.frontend_url,
            "agent_url": request.agent_url,
            "created_at": time.time(),
            "record_video": request.record_video,
            "video_dir": request.video_dir,
        }

        return {
            "status": "success",
            "session_id": request.session_id,
            "message": "Session started successfully",
        }

    except Exception as e:
        logging.error(f"Error starting session {request.session_id}: {e}")
        # Cleanup on error
        if request.session_id in sessions:
            await _close_session(request.session_id)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/stop_session")
async def stop_session(request: StopSessionRequest):
    """Stop a SpreadJS session"""
    if request.session_id not in sessions:
        raise HTTPException(status_code=404, detail="Session not found")

    session = sessions[request.session_id]
    video_path = None
    final_video_path = None

    try:
        # Get video path before closing context (if recording is enabled)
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

        # Now save/move the video file after context closure
        if session.get("record_video") and request.save_video and video_path:
            try:
                final_video_path = await _save_video_after_context_close(
                    str(video_path),
                    request.session_id,
                    session.get("video_dir", "session_videos"),
                )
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

        return result

    except Exception as e:
        logging.error(f"Error stopping session {request.session_id}: {e}")
        # Ensure session is cleaned up even on error
        if request.session_id in sessions:
            del sessions[request.session_id]
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/download_checkpoint")
async def download_checkpoint(request: SessionIdRequest):
    """Download the current Excel file as bytes"""
    if request.session_id not in sessions:
        raise HTTPException(status_code=404, detail="Session not found")

    session = sessions[request.session_id]
    page: Page = session["page"]

    try:
        # Wait a moment to ensure download is ready
        await asyncio.sleep(1)

        # Set up download handling
        async with page.expect_download() as download_info:
            # Click download button
            @page_retry
            async def download_button_click():
                await page.click('button:has-text("Download Result")')

            await download_button_click()

        download = await download_info.value

        # Save to temporary file first (similar to spreadjs_env_runner.py approach)
        import tempfile
        import time

        timestamp = time.strftime("%Y%m%d_%H%M%S")
        temp_dir = tempfile.mkdtemp()
        temp_file_path = os.path.join(
            temp_dir, f"checkpoint_{request.session_id}_{timestamp}.xlsx"
        )

        try:
            # Save the downloaded file to temp location
            await download.save_as(temp_file_path)

            # Read the bytes from the saved file
            with open(temp_file_path, "rb") as f:
                file_bytes = f.read()

            # Return as response with proper mimetype
            return Response(
                content=file_bytes,
                media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                headers={
                    "Content-Disposition": f"attachment; filename=checkpoint_{request.session_id}.xlsx"
                },
            )
        finally:
            # Clean up temp file and directory
            import shutil

            if os.path.exists(temp_dir):
                shutil.rmtree(temp_dir)

    except Exception as e:
        logging.error(f"Error downloading checkpoint for {request.session_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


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


async def _save_video_after_context_close(
    video_path: str, session_id: str, video_dir: str
) -> Optional[str]:
    """Save the recorded video with a meaningful filename after context closure"""
    try:
        if not video_path:
            logging.warning("No video path provided")
            return None

        # Create a meaningful filename with timestamp
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        video_filename = f"{session_id}_{timestamp}.webm"
        final_video_path = os.path.join(video_dir, video_filename)

        # Wait for video file to exist and be stable (context closure should have finalized it)
        await _wait_for_video_stability(video_path, session_id)

        # Move/rename the video file
        if os.path.exists(video_path):
            logging.info(f"Copying video file from {video_path} to {final_video_path}")
            # do not use copy2, it will fail on cross-device moves when it tries to copy file metadata
            shutil.copy(video_path, final_video_path)
            logging.info(f"Video recording saved to {final_video_path}")
            os.remove(video_path)
            return final_video_path
        else:
            logging.warning(f"Video file not found at {video_path}")
            return None

    except Exception as e:
        logging.error(f"Error saving video for {session_id}: {e}")
        return None


async def _wait_for_video_stability(video_path: str, session_id: str) -> None:
    """Wait for video file to exist and be stable"""
    last_size = 0
    for _ in range(20):  # 20 attempts, 2 seconds each = 40 seconds max
        if os.path.exists(video_path):
            try:
                # Check if file is accessible and has content
                size = os.path.getsize(video_path)
                logging.info(f"Video file size: {size} bytes, last size: {last_size}")
                if size > 0 and size == last_size:
                    logging.info(f"Video file ready ({size} bytes) for {session_id}")
                    return
                last_size = size
            except OSError:
                pass  # File might still be locked
        else:
            logging.warning(
                f"Video file not found at {video_path} during the video stability check"
            )
            break

        await asyncio.sleep(2)

    logging.warning(f"Video file timeout after 40s for {session_id}")


@app.get("/health")
async def health():
    """Health check endpoint"""
    return {"status": "healthy", "active_sessions": len(sessions)}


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
