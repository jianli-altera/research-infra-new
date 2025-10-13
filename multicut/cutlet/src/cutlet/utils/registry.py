"""
Windows Registry utilities for Office add-in domain management
Adapted from zweihander/orch.py
"""

import logging
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

# Windows-only registry import
try:
    import winreg

    WINREG_AVAILABLE = True
except ImportError:
    WINREG_AVAILABLE = False


def update_office_allowed_domain(url: str) -> bool:
    """
    Update Windows registry to allow Office add-in domain

    Args:
        url: URL to register (e.g., https://example.com/path)

    Returns:
        True if successful or already correct, False on error
    """
    if not WINREG_AVAILABLE:
        logger.warning("winreg not available, skipping registry update")
        return False

    regpath = r"SOFTWARE\Microsoft\Office\16.0\WEF\AllowedAppDomains"

    # Parse the URL and extract root domain
    parsed = urlparse(url)
    root_url = f"{parsed.scheme}://{parsed.netloc}"

    # Extract subdomain (everything before the main domain)
    netloc_parts = parsed.netloc.split(".")
    if len(netloc_parts) > 2:  # Has subdomain
        subdomain = netloc_parts[0]
    else:
        subdomain = ""  # No subdomain (e.g., domain.com)

    # Construct the registry key name
    key_name = f"AppDomain-{subdomain}"

    # Open or create the registry key and set the value
    try:
        # Check if value already exists and is correct
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, regpath) as reg_key:
                existing_value, _ = winreg.QueryValueEx(reg_key, key_name)
                if existing_value == root_url:
                    logger.info(f"Registry already correct: {key_name} = {root_url}")
                    return True
        except (FileNotFoundError, OSError):
            pass  # Key doesn't exist, we'll create it

        # Open the key with write access (creates if doesn't exist)
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, regpath) as reg_key:
            # Set the value (REG_SZ for string type)
            winreg.SetValueEx(reg_key, key_name, 0, winreg.REG_SZ, root_url)
            logger.info(f"Successfully set {key_name} = {root_url}")
            logger.info(f"  in HKEY_CURRENT_USER\\{regpath}")
            return True
    except Exception as e:
        logger.error(f"Error setting registry key: {e}")
        return False
