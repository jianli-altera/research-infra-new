"""Error handling utilities for session management"""

import asyncio
import logging
import os
import signal
import shutil
import time
from typing import Dict, Optional

from webenv.constants import VOLUME_MOUNT_PATH


async def _schedule_sandbox_shutdown(
    sessions: Dict, delay_seconds: float = 2.0
) -> None:
    """
    Schedule sandbox self-termination after a brief delay.

    This allows any in-flight HTTP responses to complete before the process exits.
    SIGTERM (signal 15) triggers graceful shutdown, giving FastAPI time to clean up.

    Before sending SIGTERM, re-checks that no new sessions have been created
    during the delay to avoid killing a sandbox that now has active sessions.

    Args:
        sessions: The sessions dict to check before shutdown
        delay_seconds: Seconds to wait before sending SIGTERM (default: 2.0)
    """
    await asyncio.sleep(delay_seconds)

    # Re-check if sessions are still empty (a new session may have started)
    if sessions:
        logging.info(f"Shutdown cancelled: {len(sessions)} session(s) now active")
        return

    pid = os.getpid()
    logging.info(f"No active sessions remaining, sending SIGTERM to PID {pid}")
    os.kill(pid, signal.SIGTERM)


async def _wait_for_video_stability(video_path: str, session_id: str) -> None:
    """
    Wait for video file to exist and stabilize after context closure.

    After closing the Playwright context, the video file needs time to be
    fully written to disk. This function waits until the file size is stable
    for 2 consecutive checks before considering it ready.

    Args:
        video_path: Path to the video file to wait for
        session_id: Session ID for logging purposes
    """
    last_size = 0
    stable_count = 0

    for attempt in range(20):  # 20 attempts, 2 seconds each = 40 seconds max
        if os.path.exists(video_path):
            try:
                size = os.path.getsize(video_path)
                logging.info(
                    f"Video file size: {size} bytes (attempt {attempt + 1}/20) for {session_id}"
                )

                if size == last_size:
                    stable_count += 1
                    # If size is stable for 2 consecutive checks, consider it ready
                    if stable_count >= 2:
                        if size > 0:
                            logging.info(
                                f"Video file ready ({size} bytes) for {session_id}"
                            )
                        else:
                            logging.warning(
                                f"Video file is empty (0 bytes) for {session_id}"
                            )
                        return
                else:
                    stable_count = 0

                last_size = size
            except OSError as e:
                logging.warning(f"Error accessing video file (may be locked): {e}")
        else:
            logging.info(f"Waiting for video file to be created at {video_path}...")

        await asyncio.sleep(2)

    logging.warning(
        f"Video file did not stabilize after 40s for {session_id} (final size: {last_size} bytes)"
    )


async def _capture_screenshot(
    page,
    session_id: str,
    error_type: str,
    data_dir: str,
) -> Optional[str]:
    """
    Internal helper to capture a screenshot.

    Args:
        page: The Playwright page object
        session_id: The session ID (for filename)
        error_type: Type label for the error (used in filename)
        data_dir: The data directory path for this session

    Returns:
        Screenshot path if successful, None otherwise
    """
    if not page or page.is_closed():
        return None

    try:
        # Use session's data directory
        os.makedirs(data_dir, exist_ok=True)

        screenshot_path = os.path.join(data_dir, f"error_{error_type}.png")
        await page.screenshot(path=screenshot_path)
        logging.info(f"Screenshot saved: {screenshot_path}")
        return screenshot_path
    except Exception as screenshot_error:
        logging.warning(f"Screenshot failed: {screenshot_error}")
        return None


async def capture_error_screenshot(
    sessions: Dict,
    session_id: str,
    error_type: str = "error",
) -> Dict[str, str]:
    """
    Capture screenshot for debugging WITHOUT closing the session.

    Use this for user errors where the session should stay alive
    (e.g., button disabled, validation errors).

    Args:
        sessions: The global sessions dictionary
        session_id: The session ID
        error_type: Type label for the error (used in filename)

    Returns:
        Dict with 'screenshot' path if captured, empty dict otherwise
    """
    diagnostic_paths = {}

    if session_id not in sessions:
        logging.warning(f"Session {session_id} not found for screenshot")
        return diagnostic_paths

    session = sessions[session_id]
    page = session.get("page")
    data_dir = session.get("data_dir", f"{VOLUME_MOUNT_PATH}/{session_id}")

    screenshot_path = await _capture_screenshot(page, session_id, error_type, data_dir)
    if screenshot_path:
        diagnostic_paths["screenshot"] = screenshot_path

    return diagnostic_paths


async def handle_error_and_cleanup(
    sessions: Dict,
    session_id: str,
    error: Exception,
    error_type: str = "error",
) -> Dict[str, str]:
    """
    Centralized error handler that cleans up session and captures diagnostics.

    This is the ONE function that handles all errors across all endpoints.
    It ensures consistent cleanup and diagnostic capture.

    Steps:
    1. Take screenshot (before closing anything)
    2. Get video path
    3. Close context and page (finalizes video)
    4. Save finalized video to permanent location
    5. Remove session from registry

    Args:
        sessions: The global sessions dictionary
        session_id: The session ID to clean up
        error: The exception that occurred
        error_type: Type label for the error (used in filenames)

    Returns:
        Dict with 'video' and 'screenshot' paths if captured, empty dict otherwise
    """
    diagnostic_paths = {}

    if session_id not in sessions:
        logging.warning(f"Session {session_id} not found for cleanup")
        return diagnostic_paths

    session = sessions[session_id]
    logging.info(f"Handling error for session {session_id}: {error}")

    try:
        # Get session's data directory
        data_dir = session.get("data_dir", f"{VOLUME_MOUNT_PATH}/{session_id}")

        # 1. Take screenshot first (before closing anything)
        page = session.get("page")
        screenshot_path = await _capture_screenshot(
            page, session_id, error_type, data_dir
        )
        if screenshot_path:
            diagnostic_paths["screenshot"] = screenshot_path

        # 2. Get video path before closing (if recording enabled)
        video_path = None
        if (
            session.get("record_video")
            and page
            and not page.is_closed()
            and hasattr(page, "video")
            and page.video
        ):
            try:
                video_path = await page.video.path()
                logging.info(f"Video path obtained: {video_path}")
            except Exception as video_error:
                logging.warning(f"Could not get video path: {video_error}")

        # 3. Close everything (this finalizes the video)
        if "page" in session and page and not page.is_closed():
            await session["page"].close()
        if "context" in session:
            await session["context"].close()

        # 4. Wait for video to be finalized and save it
        if video_path:
            try:
                # Wait for Playwright to finish writing the video file
                await _wait_for_video_stability(video_path, session_id)

                if os.path.exists(video_path):
                    # Check if video has content
                    file_size = os.path.getsize(video_path)
                    if file_size == 0:
                        logging.warning(
                            f"Video file at {video_path} is empty (0 bytes), not saving"
                        )
                    else:
                        # Use session's data directory
                        os.makedirs(data_dir, exist_ok=True)

                        timestamp = int(time.time())
                        final_video_path = os.path.join(
                            data_dir, f"error_{error_type}_{timestamp}.webm"
                        )

                        # Move the finalized video file
                        shutil.move(video_path, final_video_path)
                        diagnostic_paths["video"] = final_video_path
                        logging.info(
                            f"Video saved: {final_video_path} ({file_size} bytes)"
                        )
                else:
                    logging.warning(f"Video path {video_path} does not exist")
            except Exception as save_error:
                logging.error(f"Failed to save video: {save_error}")

    except Exception as cleanup_error:
        logging.error(f"Error during cleanup: {cleanup_error}")

    finally:
        # 5. Always remove session from registry
        if session_id in sessions:
            del sessions[session_id]
            logging.info(f"Session {session_id} removed from registry")

        # 6. If no more sessions, schedule sandbox self-termination
        # This prevents orphaned sandboxes from running until idle timeout
        if not sessions:
            logging.info(
                "No active sessions remaining after cleanup, scheduling sandbox shutdown..."
            )
            asyncio.create_task(_schedule_sandbox_shutdown(sessions))

    return diagnostic_paths
