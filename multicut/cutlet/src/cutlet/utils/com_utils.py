"""
COM utilities for Windows Excel automation

Handles pywin32 COM cache management to prevent common Excel automation issues
"""

import logging
import os
import platform
import shutil
import time

logger = logging.getLogger(__name__)

# Optional imports for Windows-specific functionality
try:
    import win32com
    import win32com.client

    WIN32COM_AVAILABLE = True
except ImportError:
    WIN32COM_AVAILABLE = False
    logger.debug("win32com not available (not Windows or not installed)")


def clear_win32com_cache() -> bool:
    """
    Clear the pywin32 COM cache to prevent corrupted cache issues

    This resolves the common error:
    "module 'win32com.gen_py.00020813-0000-0000-C000-000000000046x0x1x9'
     has no attribute 'CLSIDToClassMap'"

    The cache can become corrupted when:
    - pywin32 or Excel is updated
    - Excel's COM registration changes
    - Cache files become inconsistent

    Returns:
        True if cache was cleared successfully, False otherwise
    """
    # Only run on Windows
    if platform.system() != "Windows":
        logger.debug("COM cache cleanup skipped (not Windows)")
        return True

    if not WIN32COM_AVAILABLE:
        logger.warning("win32com not installed, skipping cache cleanup")
        return True

    try:
        # Get the cache directory path
        cache_dir = os.path.join(win32com.__gen_path__, "..", "gen_py")
        cache_dir = os.path.normpath(cache_dir)

        if not os.path.exists(cache_dir):
            logger.info(f"COM cache directory not found: {cache_dir}")
            return True

        logger.info(f"Clearing win32com cache: {cache_dir}")

        # Remove the directory with retries (sometimes files are locked)
        max_retries = 3
        for attempt in range(max_retries):
            try:
                shutil.rmtree(cache_dir, ignore_errors=False)
                logger.info("COM cache cleared successfully")
                return True
            except Exception as e:
                if attempt < max_retries - 1:
                    logger.warning(f"Retry {attempt + 1}/{max_retries}: {e}")
                    time.sleep(0.5)
                else:
                    # Last attempt - try with ignore_errors
                    shutil.rmtree(cache_dir, ignore_errors=True)
                    logger.warning("COM cache cleared with some errors ignored")
                    return True

        return True

    except Exception as e:
        logger.error(f"Failed to clear COM cache: {e}", exc_info=True)
        return False


def ensure_excel_com_ready() -> bool:
    """
    Ensure Excel COM interface is ready by testing initialization

    This will verify that Excel can be accessed via COM.
    Uses late-binding (Dispatch) instead of early-binding (gencache)
    to avoid cache regeneration issues.

    Returns:
        True if Excel COM is ready, False otherwise
    """
    # Only run on Windows
    if platform.system() != "Windows":
        logger.debug("Excel COM check skipped (not Windows)")
        return True

    if not WIN32COM_AVAILABLE:
        logger.error("win32com not installed, Excel COM not available")
        return False

    try:
        logger.info("Testing Excel COM interface...")

        # Use Dispatch (late binding) instead of gencache.EnsureDispatch
        # This avoids issues with corrupted cache during verification
        # xlwings will handle cache regeneration properly when needed
        xl = win32com.client.Dispatch("Excel.Application")
        version = xl.Version
        xl.Quit()

        logger.info(f"Excel COM ready (Version {version})")
        return True

    except Exception as e:
        logger.error(f"Excel COM test failed: {e}", exc_info=True)
        return False


def initialize_com_environment() -> bool:
    """
    Initialize COM environment for Excel automation

    This performs:
    1. Cache cleanup to prevent corruption issues
    2. Verification that Excel COM is accessible

    Should be called once at application startup before creating any Excel instances.

    Returns:
        True if initialization successful, False otherwise
    """
    logger.info("Initializing COM environment for Excel automation...")

    # Clear potentially corrupted cache
    if not clear_win32com_cache():
        logger.warning("COM cache cleanup failed, continuing anyway...")

    # Verify Excel COM is ready
    if not ensure_excel_com_ready():
        logger.error("Excel COM initialization failed")
        return False

    logger.info("COM environment initialized successfully")
    return True
