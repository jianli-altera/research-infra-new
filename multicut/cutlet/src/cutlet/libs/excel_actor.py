"""
ExcelActor - Manages a single Excel instance lifecycle

Each actor is responsible for:
- Starting Excel with COM
- Loading the Shortcut add-on
- Configuring the add-on with API URLs
- Running a single session
- Cleaning up Excel instance
"""

import asyncio
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Optional

import xlwings as xw
from appium import webdriver

from cutlet.libs.config import ExcelActorConfig
from cutlet.libs.constants import APPIUM_URL
from cutlet.libs.events import ActorState
from cutlet.libs.excel_session import ExcelSession
from cutlet.utils.registry import update_office_allowed_domain
from cutlet.utils.ui_automation import get_element_with_retry, wait_for_status

logger = logging.getLogger(__name__)


# Optional import for COM initialization
try:
    import pythoncom

    PYTHONCOM_AVAILABLE = True
except ImportError:
    PYTHONCOM_AVAILABLE = False


class COMThreadPoolExecutor(ThreadPoolExecutor):
    """
    ThreadPoolExecutor with COM initialization on each worker thread

    Each worker thread calls pythoncom.CoInitialize() before processing tasks
    and pythoncom.CoUninitialize() when shutting down.
    """

    def __init__(self, max_workers=None, thread_name_prefix="", **kwargs):
        super().__init__(
            max_workers=max_workers,
            thread_name_prefix=thread_name_prefix,
            initializer=self._com_thread_init,
            **kwargs,
        )

    @staticmethod
    def _com_thread_init():
        """Initialize COM on worker thread"""
        if PYTHONCOM_AVAILABLE:
            pythoncom.CoInitialize()
            logger.debug(f"COM initialized on thread {threading.current_thread().name}")


class ExcelActor:
    """
    Manages a single Excel instance for one session at a time
    """

    def __init__(self, config: ExcelActorConfig):
        self.config = config
        self.actor_id = config.actor_id
        self.state = ActorState.INITIALIZING

        # Excel xlwings objects (initialized later)
        self.app: Optional[xw.App] = None
        self.book: Optional[xw.Book] = None
        self.driver = None
        self.shortcut_pane = None

        # Session tracking
        self.current_session_id: Optional[str] = None
        self.current_session: Optional[ExcelSession] = None
        self.session_start_time: Optional[float] = None

        # Work directory for this actor
        self.work_dir = config.work_dir / f"actor_{self.actor_id}"
        self.work_dir.mkdir(parents=True, exist_ok=True)

        # Shared HTTP client (managed by ExcelPool)
        self._http_client = config.http_client

        # Dedicated COM thread pool executor (single thread for thread affinity)
        self._com_executor = COMThreadPoolExecutor(
            max_workers=1, thread_name_prefix=f"ExcelActor-{self.actor_id}-COM"
        )

        logger.info(f"ExcelActor {self.actor_id} created at {self.work_dir}")

    async def initialize(self) -> bool:
        """
        Initialize Excel instance and load add-on

        Returns:
            True if initialization successful
        """
        logger.info(f"ExcelActor {self.actor_id}: Initializing...")
        self.state = ActorState.INITIALIZING

        try:
            # Start Excel on dedicated COM thread (maintains thread affinity)
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(self._com_executor, self._init_excel_sync)

            # Initialize WinAppDriver once during actor initialization (reused across sessions)
            self.driver = await loop.run_in_executor(
                self._com_executor, self._attach_driver_sync
            )
            logger.info(
                f"ExcelActor {self.actor_id}: WinAppDriver attached once for all sessions"
            )

            self.state = ActorState.READY
            logger.info(f"ExcelActor {self.actor_id}: Ready")
            return True

        except Exception as e:
            logger.error(
                f"ExcelActor {self.actor_id}: Initialization failed: {e}", exc_info=True
            )
            self.state = ActorState.FAILED
            return False

    def _init_excel_sync(self):
        """
        Initialize Excel synchronously (runs in COM executor thread)
        """
        # Create Excel application with xlwings
        self.app = xw.App(visible=self.config.visible, add_book=False)

        # Configure Excel settings
        self.app.display_alerts = False
        self.app.screen_updating = True  # Keep true for UI automation

        # Access underlying COM for additional settings
        xl_app = self.app.api
        xl_app.AskToUpdateLinks = False
        xl_app.AlertBeforeOverwriting = False

        logger.info(f"ExcelActor {self.actor_id}: Excel initialized via xlwings")

        logger.info(f"ExcelActor {self.actor_id}: Excel ready")

    def _ensure_ribbon_visible(self):
        """
        Ensure Excel ribbon is fully visible (not minimized)
        Based on zweihander/excel.py implementation
        """
        try:
            THRESH_FULL = 128
            retries = 6
            xl_app = self.app.api

            def _ribbon_height() -> int:
                try:
                    rb = xl_app.CommandBars("Ribbon")
                    return int(getattr(rb, "Height", 0) or 0)
                except Exception:
                    return 0

            for attempt in range(retries):
                h = _ribbon_height()
                if h >= THRESH_FULL:
                    logger.info(
                        f"ExcelActor {self.actor_id}: Ribbon visible (height={h})"
                    )
                    return

                if h < 10:
                    # Auto-hide -> unhide
                    try:
                        xl_app.CommandBars.ExecuteMso("HideRibbon")
                    except Exception:
                        pass
                else:
                    # Tabs-only -> expand to full
                    try:
                        xl_app.CommandBars.ExecuteMso("MinimizeRibbon")
                    except Exception:
                        pass

                time.sleep(0.15 * (1 + attempt * 0.5))

            logger.warning(f"ExcelActor {self.actor_id}: Could not fully expand ribbon")

        except Exception as e:
            logger.warning(
                f"ExcelActor {self.actor_id}: Error ensuring ribbon visibility: {e}"
            )

    async def start_session(
        self,
        session: ExcelSession,
    ) -> bool:
        """
        Start a new session with this actor

        Note: Called within ExcelPool's _session_lock for thread safety.

        Args:
            session: ExcelSession object containing configuration

        Returns:
            True if session started successfully
        """
        if self.state != ActorState.READY:
            logger.error(
                f"ExcelActor {self.actor_id}: Cannot start session in state {self.state}"
            )
            return False

        logger.info(
            f"ExcelActor {self.actor_id}: Starting session {session.session_id}"
        )
        self.state = ActorState.BUSY
        self.current_session_id = session.session_id
        self.current_session = session
        self.session_start_time = time.time()

        try:
            # Download init file
            self.current_session.set_state("downloading_file")
            init_file = await self._download_init_file(session.config.init_file_url)

            # Open workbook on dedicated COM thread
            self.current_session.set_state("opening_workbook")
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(
                self._com_executor, self._open_workbook_sync, init_file
            )

            # Activate window to bring Excel to front after opening workbook
            self.current_session.set_state("activating_window")
            await loop.run_in_executor(self._com_executor, self._activate_window)

            # Small delay to ensure window activation completes
            await asyncio.sleep(0.3)
            logger.info(
                f"ExcelActor {self.actor_id}: Window activated after opening workbook"
            )

            # Update registry to allow add-in domain
            self.current_session.set_state("updating_registry")
            await loop.run_in_executor(
                None, update_office_allowed_domain, session.config.api_url
            )

            # Configure add-on
            self.current_session.set_state("configuring_addon")
            await self._configure_addon()

            # Verify add-on is ready
            self.current_session.set_state("verifying_addon")
            await self._verify_addon_ready()

            self.current_session.set_state("active")
            logger.info(
                f"ExcelActor {self.actor_id}: Session {session.session_id} started"
            )
            return True

        except Exception as e:
            logger.error(
                f"ExcelActor {self.actor_id}: Failed to start session {session.session_id}: {e}",
                exc_info=True,
            )
            self.state = ActorState.FAILED
            return False

    async def _download_init_file(self, url: str) -> Path:
        """
        Download initial Excel file from URL

        Args:
            url: URL to download from (GCS, S3, HTTP)

        Returns:
            Path to downloaded file
        """
        logger.info(f"ExcelActor {self.actor_id}: Downloading init file from {url}")

        session_dir = self.work_dir / self.current_session_id
        session_dir.mkdir(parents=True, exist_ok=True)

        file_name = url.split("/")[-1] or "init.xlsx"
        file_path = session_dir / file_name

        # Use shared HTTP client (no initialization overhead!)
        response = await self._http_client.get(url)
        response.raise_for_status()
        file_path.write_bytes(response.content)

        logger.info(f"ExcelActor {self.actor_id}: Downloaded init file to {file_path}")
        return file_path

    def _open_workbook_sync(self, file_path: Path):
        """
        Open workbook in Excel (runs in COM executor thread)
        """
        logger.info(f"ExcelActor {self.actor_id}: Opening workbook {file_path.name}")
        self.book = self.app.books.open(str(file_path))
        logger.info(f"ExcelActor {self.actor_id}: Workbook opened")

        # Ensure ribbon is visible after opening workbook (workbooks can save ribbon state)
        self._ensure_ribbon_visible()

    async def _configure_addon(self):
        """
        Configure Shortcut add-on with API and Agent URLs
        This uses UI automation to paste URLs into the add-on interface

        Note: Protected by ExcelPool's _session_lock for thread safety.
        """
        logger.info(f"ExcelActor {self.actor_id}: Configuring add-on")

        # Import UI automation helpers
        from cutlet.utils.ui_automation import (
            click_ribbon_button,
            get_element_with_retry,
            paste_into_focused,
            send_enter,
            try_detect_shortcut,
        )

        loop = asyncio.get_event_loop()

        # Activate window to ensure focus (critical for multi-actor pools)
        await loop.run_in_executor(self._com_executor, self._activate_window)

        # Small delay to ensure activation completes
        await asyncio.sleep(0.2)

        # Driver already attached during initialize() - reusing across sessions
        logger.debug(
            f"ExcelActor {self.actor_id}: Reusing driver session {self.driver.session_id}"
        )

        # Click Shortcut button on ribbon
        await loop.run_in_executor(None, click_ribbon_button)

        # Wait for Shortcut pane to appear
        found_shortcut, self.shortcut_pane = await loop.run_in_executor(
            None, lambda: try_detect_shortcut(self.driver)
        )
        if not found_shortcut:
            raise RuntimeError("Could not find Shortcut pane")
        logger.info(f"ExcelActor {self.actor_id}: Shortcut pane found")

        # Find URL input element with retry for robustness
        found_url, url_el = await loop.run_in_executor(
            None, lambda: get_element_with_retry(self.shortcut_pane, "urlInput")
        )
        if not found_url:
            raise RuntimeError("Could not find URL input")

        # Construct redirect URL
        from urllib.parse import quote

        redirect_url = f"{self.current_session.config.api_url}/automation?apiUrl={quote(self.current_session.config.agent_url, safe='')}&clientId={quote(self.current_session_id)}"

        # Paste URL (uses global pyautogui - must have focus)
        await loop.run_in_executor(
            None,
            lambda: (
                url_el.click(),
                paste_into_focused(redirect_url),
                send_enter(),
            ),
        )

        logger.info(
            f"ExcelActor {self.actor_id}: Add-on configured with {redirect_url}"
        )

    def _attach_driver_sync(self):
        """Attach WinAppDriver to Excel window (runs in COM executor thread)"""

        from appium.options.windows import WindowsOptions

        # Get window handle and format as hex with 0x prefix (required by WinAppDriver)
        hwnd = self.app.api.Hwnd
        hwnd_hex = hex(hwnd)  # Formats as "0x5307c6" - WinAppDriver requires 0x prefix!

        logger.info(
            f"ExcelActor {self.actor_id}: Attaching to window handle {hwnd_hex}"
        )

        # Use appium WindowsOptions to configure the session
        options = WindowsOptions()
        options.platform_name = "Windows"
        options.app_top_level_window = hwnd_hex

        logger.info(
            f"ExcelActor {self.actor_id}: Creating WinAppDriver session with appium"
        )

        # Create driver using appium's standard approach
        driver = webdriver.Remote(command_executor=APPIUM_URL, options=options)

        logger.info(
            f"ExcelActor {self.actor_id}: WinAppDriver session created: {driver.session_id}"
        )

        return driver

    def _activate_window(self):
        """
        Bring this Excel window to the front and activate it (runs in COM executor thread)

        Note: Protected by ExcelPool's _session_lock to prevent interference from other actors
        """
        try:
            import pyautogui
            import win32con
            import win32gui

            xl_app = self.app.api
            hwnd = xl_app.Hwnd

            # Restore if minimized
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)

            # Workaround for Windows SetForegroundWindow restrictions:
            # Simulate Alt key press to enable foreground window changes
            # This is required when running as a service or non-focused process
            try:
                pyautogui.press("alt")
                time.sleep(0.05)  # Small delay for key to register
            except Exception as e:
                logger.debug(f"ExcelActor {self.actor_id}: Could not send Alt key: {e}")

            # Bring to front and activate
            win32gui.ShowWindow(hwnd, win32con.SW_SHOW)
            win32gui.SetForegroundWindow(hwnd)

            # Verify that the window is now in the foreground
            foreground_hwnd = win32gui.GetForegroundWindow()
            if foreground_hwnd == hwnd:
                logger.info(
                    f"ExcelActor {self.actor_id}: Window activated successfully (hwnd={hex(hwnd)})"
                )
            else:
                logger.warning(
                    f"ExcelActor {self.actor_id}: Window activation incomplete - "
                    f"Expected hwnd={hex(hwnd)}, but foreground is hwnd={hex(foreground_hwnd)}"
                )

        except Exception as e:
            logger.warning(
                f"ExcelActor {self.actor_id}: Failed to activate window: {e}"
            )

    async def _verify_addon_ready(self, timeout: int = 60):
        """
        Verify that add-on is loaded and ready
        """
        logger.info(f"ExcelActor {self.actor_id}: Verifying add-on ready...")

        # Use the shortcut_pane we already found in _configure_addon()
        loop = asyncio.get_event_loop()
        found_status, status_el = await loop.run_in_executor(
            None,
            lambda: get_element_with_retry(self.shortcut_pane, "agent-status"),
        )

        if not found_status:
            raise RuntimeError("Could not find status element")

        # Wait for "ready" status
        await loop.run_in_executor(
            None, lambda: wait_for_status(status_el, "ready", timeout)
        )

        logger.info(f"ExcelActor {self.actor_id}: Add-on is ready")

    async def stop_session(self) -> bool:
        """
        Stop current session and return to ready state

        Note: Called within ExcelPool's _session_lock for thread safety.

        Returns:
            True if stopped successfully
        """
        if not self.current_session_id:
            logger.warning(f"ExcelActor {self.actor_id}: No active session to stop")
            return True

        logger.info(
            f"ExcelActor {self.actor_id}: Stopping session {self.current_session_id}"
        )
        self.state = ActorState.STOPPING

        if self.current_session is None:
            logger.warning(
                f"ExcelActor {self.actor_id}: Stale session reference detected "
                f"({self.current_session_id}), likely from previous run before restart"
            )
            return True

        try:
            # Save workbook on dedicated COM thread
            self.current_session.set_state("saving_workbook")
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(self._com_executor, self._save_workbook_sync)

            # Close workbook on dedicated COM thread
            self.current_session.set_state("closing_workbook")
            await loop.run_in_executor(self._com_executor, self._close_workbook_sync)

            # Driver remains attached for next session (not quit here)
            # Clear UI element references (need to re-find for next session)
            self.shortcut_pane = None

            # Clear session tracking
            self.current_session_id = None
            self.current_session = None
            self.session_start_time = None

            self.state = ActorState.READY
            logger.info(f"ExcelActor {self.actor_id}: Session stopped, now ready")
            return True

        except Exception as e:
            logger.error(
                f"ExcelActor {self.actor_id}: Error stopping session: {e}",
                exc_info=True,
            )
            self.state = ActorState.FAILED
            return False

    def _save_workbook_sync(self):
        """Save workbook (runs in COM executor thread)"""
        if self.book and self.current_session_id:
            output_path = self.work_dir / self.current_session_id / "output.xlsx"
            self.book.save(str(output_path))
            logger.info(f"ExcelActor {self.actor_id}: Workbook saved to {output_path}")

    def _close_workbook_sync(self):
        """Close workbook (runs in COM executor thread)"""
        if self.book:
            self.book.close()
            self.book = None
            logger.info(f"ExcelActor {self.actor_id}: Workbook closed")

    async def cleanup(self):
        """
        Cleanup Excel instance and resources
        """
        logger.info(f"ExcelActor {self.actor_id}: Cleaning up...")

        if self.current_session is None:
            logger.warning(
                f"ExcelActor {self.actor_id}: Stale session reference detected "
                f"({self.current_session_id}), likely from previous run before restart"
            )
            return

        try:
            # Stop any active session first
            if self.current_session_id:
                await self.stop_session()

            # Quit WinAppDriver session (only once during cleanup)
            if self.driver:
                try:
                    loop = asyncio.get_event_loop()
                    await loop.run_in_executor(None, self.driver.quit)
                    logger.info(
                        f"ExcelActor {self.actor_id}: WinAppDriver session closed"
                    )
                except Exception as e:
                    # Session may already be terminated (e.g., after restart)
                    # This is harmless - the session is gone, which is what we want
                    logger.debug(
                        f"ExcelActor {self.actor_id}: WinAppDriver session already terminated: {e}"
                    )
                finally:
                    self.driver = None

            # Quit Excel on dedicated COM thread
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(self._com_executor, self._quit_excel_sync)

            # Shutdown the COM executor
            self._com_executor.shutdown(wait=True)

            self.state = ActorState.STOPPING
            logger.info(f"ExcelActor {self.actor_id}: Cleanup complete")

        except Exception as e:
            logger.error(
                f"ExcelActor {self.actor_id}: Error during cleanup: {e}", exc_info=True
            )

    def _quit_excel_sync(self):
        """Quit Excel application (runs in COM executor thread)"""
        if self.app:
            try:
                self.app.quit()
            except Exception as e:
                # COM errors during shutdown are expected and harmless
                # Excel is being terminated anyway
                logger.debug(
                    f"ExcelActor {self.actor_id}: COM error during quit (expected): {e}"
                )
            finally:
                self.app = None

    def get_state(self) -> ActorState:
        """Get current actor state"""
        return self.state

    def is_available(self) -> bool:
        """Check if actor is available for new session"""
        return self.state == ActorState.READY

    def is_healthy(self) -> bool:
        """Check if actor is healthy"""
        return self.state != ActorState.FAILED

    def get_session_duration(self) -> float:
        """Get duration of current session in seconds"""
        if self.session_start_time:
            return time.time() - self.session_start_time
        return -1.0
