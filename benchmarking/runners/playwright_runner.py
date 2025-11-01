"""Playwright runner for Shortcut benchmark testing"""

import asyncio
import logging
import os
import shutil
import time
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, urlencode, urlparse

from dotenv import load_dotenv
from playwright.async_api import BrowserContext, Page, async_playwright

from benchmarking.runners.browser_utils import (
    build_browser_context,
    enter_user_query,
    file_upload,
    get_domain,
    page_retry,
    upload_supplementary_files,
    wait_for_loading,
)
from benchmarking.runners.playwright_handlers import PlaywrightHandlers
from benchmarking.type.event import ShortcutRunnerResult

load_dotenv()


class ShortcutRunner(PlaywrightHandlers):
    """
    Shortcut Benchmark Runner using local Playwright

    Parameters:
    - test_url: (str, optional) The URL of the Shortcut app to test
        default: http://localhost:3000
    - session_cookie: (str, optional) The session cookie for authentication
    - vercel_bypass_header: (str, optional) The x-vercel-protection-bypass header value for authentication
    - headless: (bool, optional) Whether to run browser in headless mode (default: True)
    - downloads_path: (str, optional) Path to save downloads (default: "downloads")
    - record_video: (bool, optional) Whether to record video (default: False)
    - video_dir: (str, optional) Directory for video recordings (default: "videos")
    - capture_network: (bool, optional) Whether to capture network trace (default: False)
    - query_params: (Optional[Dict[str, str]]) Query parameters for benchmark URL
    """

    def __init__(
        self,
        test_url: str = "http://localhost:3000",
        session_cookie: Optional[str] = None,
        vercel_bypass_header: Optional[str] = None,
        headless: bool = True,
        downloads_path: str = "downloads",
        record_video: bool = False,
        video_dir: str = "videos",
        capture_network: bool = False,
        query_params: Optional[Dict[str, str]] = None,
        console_flush_time_s: int = 60,
    ):
        self.test_url = test_url
        self.session_cookie = session_cookie
        self.vercel_bypass_header = vercel_bypass_header
        self.headless = headless
        self.downloads_path = downloads_path
        self.record_video = record_video
        self.video_dir = video_dir
        self.capture_network = capture_network
        self.query_params = query_params or {}
        self.console_flush_time_s = console_flush_time_s

        # Initialize message tracking for this run
        self.message_history: List[Dict] = []
        self.current_chunk: List[Dict] = []
        self.has_summarized = False
        self.share_link = None

        # Initialize network tracking
        self.network_trace: List[Dict] = []

        # Initialize console error tracking
        self.console_errors: List[str] = []

        # Add VercelLoop timing tracking
        self.vercel_loop_timings: List[Dict[str, Any]] = []

        # Initialize selected tool definitions tracking
        self.selected_tool_definitions: Optional[List[Dict]] = None

    async def run(
        self,
        user_query: str,
        input_file: str,
        supplementary_file_paths: Optional[List[str]] = None,
        output_dir: str = "benchmark_outputs",
        task_name: str = "benchmark",
        timeout_ms: int = 600000,
    ) -> ShortcutRunnerResult:
        """Run the benchmark using browser automation with local Playwright.

        This method manages queue-based concurrency control to limit the number of
        concurrent Playwright browser instances running across all Modal containers.
        """

        # Import queue management functions from main.py
        try:
            from cli.shortcut_runner.main import (
                acquire_playwright_slot,
                release_playwright_slot,
            )

            QUEUE_ENABLED = True
        except ImportError:
            # Gracefully handle case where queue functions aren't available (e.g., local testing)
            QUEUE_ENABLED = False
            logging.warning(
                "Playwright queue functions not available - running without concurrency control"
            )

        token = None
        if QUEUE_ENABLED:
            print("Acquiring playwright slot...")
            # Acquire a slot from the queue (blocks if queue is full)
            token = acquire_playwright_slot(timeout=60 * 60)  # 60 minute timeout

        try:
            return await self._run(
                user_query,
                input_file,
                supplementary_file_paths,
                output_dir,
                task_name,
                timeout_ms,
            )
        finally:
            # Always release the slot back to the queue, even on error
            if QUEUE_ENABLED and token is not None:
                release_playwright_slot(token)

    async def _run(
        self,
        user_query: str,
        input_file: str,
        supplementary_file_paths: Optional[List[str]] = None,
        output_dir: str = "benchmark_outputs",
        task_name: str = "benchmark",
        timeout_ms: int = 600000,
    ) -> ShortcutRunnerResult:
        """Run the benchmark using browser automation with local Playwright.

        Args:
            user_query: The query to run
            input_file: Path to the input Excel file
            supplementary_file_paths: List of paths to supplementary files
            output_dir: Directory to save output files
            task_name: Name of the task for logging purposes
            timeout_ms: Maximum time to wait for query completion (default 10 minutes)

        Returns:
            ShortcutRunnerResult: Contains the following keys:
                - success (bool): Whether the run completed successfully
                - output_file (Optional[str]): Path to the downloaded output file
                - total_time_ms (float): Total execution time in milliseconds
                - error (Optional[str]): Error message if the run failed
                - conversation_parts (str): JSON string containing AI conversation history
                - share_link (str): Share link for the completed query (empty string if not available)
                - video_file (Optional[str]): Path to video recording if video recording is enabled
        """
        if supplementary_file_paths is None:
            supplementary_file_paths = []

        logging.info(f"input_file: {input_file}")
        logging.info(f"supplementary_file_paths: {supplementary_file_paths}")
        result = {
            "success": False,
            "output_file": None,
            "total_time_ms": 0,
            "error": None,
        }

        # Initialize message chunks for this run
        self.message_history = []
        self.current_chunk = []
        self.has_summarized = False
        self.network_trace = []  # Reset network trace
        self.console_errors = []  # Reset console errors for this run
        self.selected_tool_definitions = None  # Reset tool definitions

        start_time = time.time()

        # Ensure output, downloads, and video directories exist
        Path(output_dir).mkdir(parents=True, exist_ok=True)
        Path(self.downloads_path).mkdir(parents=True, exist_ok=True)
        if self.record_video:
            Path(self.video_dir).mkdir(parents=True, exist_ok=True, mode=0o755)

        try:
            async with async_playwright() as playwright:
                # Launch browser
                browser = await playwright.chromium.launch(
                    headless=self.headless,
                    args=[
                        "--no-sandbox",
                        "--disable-dev-shm-usage",
                        "--disable-blink-features=AutomationControlled",
                    ],
                )
                context_options = await build_browser_context(video_dir="/tmp")

                context = await browser.new_context(**context_options)

                # Set downloads path
                await context.set_extra_http_headers(
                    {
                        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8"
                    }
                )

                page = await context.new_page()

                # Add console message listener
                async def handle_console(msg):
                    await self._handle_console_message(msg)

                page.on("console", handle_console)

                # Add network listeners if capture is enabled
                if self.capture_network:

                    async def handle_request(request):
                        await self._handle_network_request(request)

                    async def handle_response(response):
                        await self._handle_network_response(response)

                    page.on("request", handle_request)
                    page.on("response", handle_response)

                # Set up authentication if provided
                await self._setup_authentication(context, page)

                # Track workflow error separately
                workflow_error = None

                # Navigate and run the benchmark with separate error handling
                try:
                    query_status = await self._run_benchmark_workflow(
                        page,
                        user_query,
                        input_file,
                        supplementary_file_paths,
                        task_name,
                        timeout_ms,
                    )

                    # Always attempt download regardless of status
                    output_file = await self._handle_download(
                        page, output_dir, task_name
                    )

                    if output_file:
                        result["output_file"] = output_file
                        # Only mark as success if query completed normally
                        result["success"] = query_status == "success"
                    else:
                        workflow_error = "Download failed after query completion"

                    # Set workflow_error based on status
                    if query_status == "cancelled":
                        workflow_error = "Query cancelled by user after timeout"
                    elif query_status == "failed":
                        workflow_error = "Query did not complete within timeout"
                    # else: query_status == "success", workflow_error stays None

                except Exception as e:
                    workflow_error = str(e)
                    logging.error(f"Workflow error for {task_name}: {e}")

                # Always attempt video handling if recording is enabled
                # Get video path before closing context (if recording is enabled)
                video_path = None
                if self.record_video:
                    try:
                        video_path = await page.video.path()
                        logging.info(
                            f"Got video path before context closure: {video_path}"
                        )
                    except Exception as e:
                        logging.warning(
                            f"Could not get video path for {task_name}: {e}"
                        )

                # Allow time for any pending console messages to be processed
                logging.info("Waiting for console messages to complete...")
                await asyncio.sleep(self.console_flush_time_s)

                # Close context first (which also closes all pages) with timeout
                try:
                    await asyncio.wait_for(context.close(), timeout=30.0)
                except (asyncio.TimeoutError, Exception) as e:
                    logging.error(f"Context close timed out or failed: {e}")
                    # Silently proceed

                # Then close browser with timeout
                try:
                    await asyncio.wait_for(browser.close(), timeout=30.0)
                except (asyncio.TimeoutError, Exception) as e:
                    logging.error(f"Browser close timed out or failed: {e}")
                    # Silently proceed

                # Now save/move the video file after context closure
                final_video_path = None
                if self.record_video and video_path:
                    print("discovered video path", video_path)
                    try:
                        final_video_path = await self._save_video_after_context_close(
                            str(video_path), task_name
                        )
                        if final_video_path:
                            result["video_file"] = final_video_path
                    except Exception as video_error:
                        logging.warning(
                            f"Video saving failed for {task_name}: {video_error}"
                        )

                # Set error if workflow failed
                if workflow_error:
                    result["success"] = False
                    result["error"] = workflow_error

        except Exception as e:
            result["success"] = False
            result["error"] = str(e)
            logging.error(f"\033[91mBenchmark error for {task_name}: {e}\033[0m")

        end_time = time.time()
        result["total_time_ms"] = (end_time - start_time) * 1000

        # Finalize message history
        if self.current_chunk:
            self.message_history.extend(self.current_chunk)

        # Log the conversation parts summary
        if self.message_history:
            logging.info(
                f"Captured {len(self.message_history)} conversation messages for {task_name}"
            )
        else:
            logging.warning(f"No conversation messages captured for {task_name}")

        result["conversation_parts"] = self.message_history

        # Add network trace if capture was enabled
        if self.capture_network and self.network_trace:
            result["network_trace"] = self.network_trace
            logging.info(
                f"Captured {len(self.network_trace)} network events for {task_name}"
            )

        # Ensure share_link is always a string in the result
        if isinstance(self.share_link, str):
            result["share_link"] = self.share_link
        else:
            logging.warning(
                f"Share link is not a string: {type(self.share_link).__name__} - {self.share_link}"
            )
            result["share_link"] = ""

        # Add console errors if any were captured
        if self.console_errors:
            result["console_errors"] = self.console_errors
            logging.info(
                f"Captured {len(self.console_errors)} console errors for {task_name}"
            )

        # Add VercelLoop timings if any were captured
        if self.vercel_loop_timings:
            result["vercel_loop_timings"] = self.vercel_loop_timings
            logging.info(
                f"Captured {len(self.vercel_loop_timings)} VercelLoop timing events for {task_name}"
            )

        # Add selected tool definitions if captured
        if self.selected_tool_definitions:
            result["selected_tool_definitions"] = self.selected_tool_definitions
            logging.info(
                f"Captured {len(self.selected_tool_definitions)} tool definitions for {task_name}"
            )

        # Reset for next run
        self.message_history = []
        self.current_chunk = []
        self.has_summarized = False
        self.network_trace = []  # Reset network trace
        self.console_errors = []  # Reset console errors
        self.vercel_loop_timings = []  # Add this to the reset section
        self.selected_tool_definitions = None  # Reset tool definitions

        return ShortcutRunnerResult(**result)

    async def _setup_authentication(self, context: BrowserContext, page: Page):
        """Set up authentication cookies and headers"""
        # Add session cookie if provided
        print(f"self.session_cookie: {self.session_cookie}")
        if self.session_cookie:
            domain = (
                get_domain(self.test_url)
                if "localhost" not in self.test_url
                else "localhost"
            )
            cookies = [
                {
                    "name": "better-auth.session_token",
                    "value": self.session_cookie,
                    "domain": domain,
                    "path": "/",
                    "httpOnly": False,
                    "secure": "localhost" not in self.test_url,
                },
            ]
            await context.add_cookies(cookies)

        # Set Vercel protection bypass header if provided
        if self.vercel_bypass_header:
            await context.set_extra_http_headers(
                {
                    "x-vercel-protection-bypass": self.vercel_bypass_header,
                    "x-vercel-set-bypass-cookie": "true",
                }
            )

    async def _run_benchmark_workflow(
        self,
        page: Page,
        user_query: str,
        input_file: str,
        supplementary_file_paths: List[str],
        task_name: str,
        timeout_ms: int,
    ) -> str:  # Changed from bool to str
        """Execute the main benchmark workflow

        Returns:
            str: Status from _run_query_and_wait ("success", "cancelled", or "failed")
        """

        logging.info(f"Running benchmark workflow for {task_name}...")
        logging.info(f"Input file: {input_file}")
        logging.info(f"Supplementary file paths: {supplementary_file_paths}")
        logging.info(f"User query: {user_query}")
        logging.info(f"Timeout: {timeout_ms}")
        logging.info(f"Test URL: {self.test_url}")
        logging.info(f"Query params: {self.query_params}")

        parsed_url = urlparse(self.test_url)
        query_string = parsed_url.query

        # parse_qs returns Dict[str, List[str]], extract first value of each
        parsed_params = parse_qs(query_string)
        extracted_params = {k: v[0] for k, v in parsed_params.items()}

        # Update self.query_params with extracted params
        self.query_params.update(extracted_params)

        # Add default for useInterrupt if not already present
        # This ensures consistent behavior across all code paths
        if 'useInterrupt' not in self.query_params:
            self.query_params['useInterrupt'] = 'false'

        logging.info(f"Parsed URL: {parsed_url}")
        logging.info(f"Extracted query params: {extracted_params}")

        # Reconstruct base URL with /shortcut path
        self.test_url = f"{parsed_url.scheme}://{parsed_url.netloc}"
        logging.info(f"Updated test URL: {self.test_url}")
        logging.info(f"Updated query params: {self.query_params}")

        # Navigate to benchmark page with query params
        benchmark_url = f"{self.test_url}/benchmark"
        if self.query_params:
            benchmark_url += f"?{urlencode(self.query_params)}"

        await page.goto(benchmark_url, timeout=300000)
        await asyncio.sleep(3)
        logging.info(f"Successfully loaded benchmark page for {task_name}...")

        # Check authentication
        current_url = page.url
        if "/home" in current_url:
            logging.error(
                "Authentication failed - redirected to home page. Please ensure your session cookie is valid and not expired."
            )
            raise Exception(
                "Authentication failed - redirected to home page. Please ensure your session cookie is valid and not expired."
            )

        # Wait for benchmark page to load
        await wait_for_loading(page)
        await asyncio.sleep(5)

        # Upload input file
        await self._upload_input_file(page, input_file, task_name)
        await asyncio.sleep(1)

        # Upload supplementary files
        await self._upload_supplementary_files(
            page, supplementary_file_paths, task_name
        )
        await asyncio.sleep(1)

        # Enter user query
        await enter_user_query(page, user_query)
        await asyncio.sleep(1)
        logging.info(f"User query entered for {task_name}")

        # Run query and wait for completion
        query_status = await self._run_query_and_wait(page, task_name, timeout_ms)

        return query_status

    async def _upload_supplementary_files(
        self, page: Page, supplementary_file_paths: List[str], task_name: str
    ):
        """Upload supplementary files if provided"""
        if not supplementary_file_paths:
            return

        supplementary_input_exists = (
            await page.locator("#supplementaryFile").count() > 0
        )
        if not supplementary_input_exists:
            raise Exception("Supplementary file input element not found")

        logging.info(f"Starting supplementary file uploads for {task_name}")

        await upload_supplementary_files(page, supplementary_file_paths)

        # Wait for files to appear in the UI
        try:
            await page.wait_for_selector(
                "text=/[1-9][0-9]* supplementary files? attached/", timeout=120000
            )
            logging.info(
                f"Confirmed supplementary files are visible in UI for {task_name}"
            )
        except Exception as e:
            logging.warning(f"Could not confirm supplementary files in UI: {e}")

    async def _upload_input_file(self, page: Page, input_file: str, task_name: str):
        """Upload the main input file"""
        input_exists = await page.locator("#inputFile").count() > 0
        if not input_exists:
            raise Exception("Input file element not found")

        logging.info(f"Starting file upload for {task_name}")

        await file_upload(page, input_file)

        # Check if it's a JSON file (snapshot)
        if input_file.lower().endswith(".json"):
            # Wait for snapshot restoration to complete
            try:
                await page.wait_for_selector('text="Snapshot restored!"', timeout=10000)
                logging.info(f"Snapshot restored for {task_name}")
            except:
                logging.warning(
                    f"Could not confirm snapshot restoration for {task_name}"
                )

        await asyncio.sleep(2)
        logging.info(f"Input file uploaded for {task_name}")

    async def _run_query_and_wait(
        self, page: Page, task_name: str, timeout_ms: int
    ) -> str:  # Changed from bool to str
        """Execute the query and wait for completion

        Returns:
            str: "success" if completed normally, "cancelled" if cancelled, "failed" if timed out
        """
        logging.info(f"Clicking run query button for {task_name}")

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

        logging.info(f"Waiting for query completion for {task_name}...")
        polling_start_time = time.time()

        # Multiple strategies to detect query completion
        max_completion_attempts = 10
        completion_timeout = timeout_ms // max_completion_attempts

        for attempt in range(max_completion_attempts):
            if time.time() - polling_start_time > timeout_ms / 1000:
                logging.error(f"Query completion timed out for {task_name}")
                break  # Break to attempt cancel

            logging.info(
                f"Query completion detection attempt {attempt + 1}/{max_completion_attempts} for {task_name}..."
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
                        f"Query completion detected via {completed_task.get_name()} for {task_name}"
                    )
                    return "success"  # Normal completion

            except asyncio.TimeoutError:
                logging.warning(
                    f"Query completion attempt {attempt + 1} timed out for {task_name}"
                )
                # Cancel both tasks on timeout
                success_text_task.cancel()
                download_button_task.cancel()

                if attempt < max_completion_attempts - 1:
                    await asyncio.sleep(2)

        # If we've exhausted all attempts, try to cancel the query
        logging.error(
            f"All query completion attempts failed for {task_name}, attempting to cancel..."
        )

        # Click the cancel button if it exists
        cancel_button = await page.query_selector("#cancel-query-button")
        if cancel_button:
            logging.info(f"Clicking Cancel Query button for {task_name}")
            await cancel_button.click()

            # Wait up to 60 seconds for the query to complete (after cancellation)
            try:
                await page.wait_for_selector(
                    'text="Query completed successfully!"',
                    timeout=60000,  # 60 seconds
                )
                logging.info(f"Query completed after cancellation for {task_name}")
                return "cancelled"  # Successful cancellation
            except:
                logging.warning(
                    f"Query did not complete after cancellation for {task_name}"
                )
        else:
            logging.warning(f"Cancel Query button not found for {task_name}")

        return "failed"  # Failed/timeout

    async def _handle_download(
        self, page: Page, output_dir: str, task_name: str
    ) -> Optional[str]:
        """Handle file download and return the output file path"""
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

        # Generate output filename with timestamp
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        output_filename = f"output_{timestamp}.xlsx"
        output_path = os.path.join(output_dir, output_filename)

        # Save the downloaded file
        await download.save_as(output_path)

        logging.info(f"Download saved successfully to {output_path} for {task_name}")
        return output_path

    async def _save_video_after_context_close(
        self, video_path: str, task_name: str
    ) -> Optional[str]:
        """Save the recorded video with a meaningful filename after context closure"""
        try:
            if not video_path:
                logging.warning("No video path provided")
                return None

            # Create a meaningful filename with timestamp
            timestamp = time.strftime("%Y%m%d_%H%M%S")
            video_filename = f"{task_name}_{timestamp}.webm"
            final_video_path = os.path.join(self.video_dir, video_filename)

            # Wait for video file to exist and be stable (context closure should have finalized it)
            await self._wait_for_video_stability(video_path, task_name)

            # Move/rename the video file
            if os.path.exists(video_path):
                print(f"Copying video file from {video_path} to {final_video_path}")
                # do not use copy2, it will fail on cross-device moves  when it tries to copy file metadata
                shutil.copy(video_path, final_video_path)
                logging.info(f"Video recording saved to {final_video_path}")
                os.remove(video_path)
                return final_video_path
            else:
                logging.warning(f"Video file not found at {video_path}")
                return None

        except Exception as e:
            logging.error(f"Error saving video for {task_name}: {e}")
            # Log more details about the error
            import traceback

            logging.error(f"Traceback: {traceback.format_exc()}")
            return None

    async def _wait_for_video_stability(self, video_path: str, task_name: str) -> None:
        """Wait for video file to exist and be stable"""
        last_size = 0
        for _ in range(20):  # 10 attempts, 2 seconds each = 20 seconds max
            if os.path.exists(video_path):
                try:
                    # Check if file is accessible and has content
                    size = os.path.getsize(video_path)
                    print(f"Video file size: {size} bytes, last size: {last_size}")
                    if size > 0 and size == last_size:
                        logging.info(f"Video file ready ({size} bytes) for {task_name}")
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

        logging.warning(f"Video file timeout after 20s for {task_name}")
