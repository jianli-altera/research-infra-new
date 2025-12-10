"""
Utilities for Office add-in manifest manipulation.

Provides functions for:
- Extracting GUIDs from manifest XML
- Injecting manifest into storage state for sideloading
- Loading storage state with custom add-in URLs
"""

import json
import logging
import re
import time
from pathlib import Path
from typing import Union

from webenv.server.excel.constants import ADDIN_MANIFEST_TEMPLATE_PATH, AUTH_STATE_FILE
from webenv.server.excel.browser_utils import load_addin_manifest

logging.basicConfig(level=logging.INFO)

# Origin where the addin manifest is stored in localStorage
EXCEL_OFFICEAPPS_ORIGIN = "https://usc-excel.officeapps.live.com"


def extract_guid_from_manifest(xml_content: str) -> str | None:
    """
    Extract the <Id> GUID from an Office add-in manifest XML.

    Args:
        xml_content: The manifest XML content as a string

    Returns:
        The GUID in lowercase, or None if not found
    """
    match = re.search(r"<Id>([a-fA-F0-9-]+)</Id>", xml_content)
    if match:
        return match.group(1).lower()
    return None


def inject_addin_manifest_into_storage_state(
    storage_state: dict,
    xml_content: str,
) -> dict:
    """
    Inject a custom add-in manifest XML into the storage state's localStorage.

    Office Online reads sideloaded add-in manifests from localStorage using a
    specific key format: __OSF_UPLOADFILE.Manifest.16.{guid}

    This function extracts the GUID from the manifest's <Id> element and creates
    the appropriate localStorage entry.

    Args:
        storage_state: Playwright storage state dict (will be modified in place)
        xml_content: The add-in manifest XML content

    Returns:
        The modified storage_state dict

    Raises:
        ValueError: If the GUID cannot be extracted from the manifest
    """
    addin_guid = extract_guid_from_manifest(xml_content)
    if not addin_guid:
        raise ValueError("Could not extract <Id> GUID from manifest XML")

    logging.info(f"Extracted add-in GUID from manifest: {addin_guid}")

    storage_key = f"__OSF_UPLOADFILE.Manifest.16.{addin_guid}"
    storage_value = json.dumps(
        {
            "data": xml_content,
            "createdOn": int(time.time() * 1000),
            "refreshRate": 86400000,  # 24 hours in ms
        }
    )

    # Find the correct origin in storage_state
    target_origin = None
    for origin in storage_state.get("origins", []):
        if "officeapps.live.com" in origin.get("origin", ""):
            target_origin = origin
            break

    if target_origin is None:
        # Create a new origin entry if none exists
        target_origin = {"origin": EXCEL_OFFICEAPPS_ORIGIN, "localStorage": []}
        storage_state.setdefault("origins", []).append(target_origin)

    # Find and update or add the manifest entry
    local_storage = target_origin.get("localStorage", [])
    found = False
    for item in local_storage:
        if item.get("name", "").startswith("__OSF_UPLOADFILE.Manifest.16."):
            item["name"] = storage_key
            item["value"] = storage_value
            found = True
            logging.info(f"Updated existing add-in manifest entry: {storage_key}")
            break

    if not found:
        local_storage.append({"name": storage_key, "value": storage_value})
        target_origin["localStorage"] = local_storage
        logging.info(f"Added new add-in manifest entry: {storage_key}")

    return storage_state


# Known plugin origins that may contain auth data (authToken, etc.)
KNOWN_PLUGIN_ORIGINS = [
    "https://localhost:4000",
    "https://staging.plugin.shortcut.ai",
    "https://plugin.shortcut.ai",
]

# localStorage keys to copy from existing plugin origin to target origin
PLUGIN_LOCALSTORAGE_KEYS = [
    "authToken",
    "Office API client",
    "excel-addin-thread-store",
]


def copy_plugin_localstorage_to_target(
    storage_state: dict,
    target_url: str,
) -> dict:
    """
    Copy plugin localStorage data from any existing plugin origin to the target URL.

    When the auth state was created with one source_url (e.g., staging.plugin.shortcut.ai)
    but we want to load the add-in from a different URL (e.g., localhost:4000), we need
    to copy the localStorage data (especially authToken) to the new origin.

    Args:
        storage_state: Playwright storage state dict (will be modified in place)
        target_url: The target origin URL (e.g., "https://localhost:4000")

    Returns:
        The modified storage_state dict
    """
    from urllib.parse import urlparse

    parsed = urlparse(target_url)
    target_origin = f"{parsed.scheme}://{parsed.netloc}"

    # Check if target origin already exists with auth data
    for origin in storage_state.get("origins", []):
        if origin.get("origin") == target_origin:
            has_auth = any(
                item.get("name") == "authToken"
                for item in origin.get("localStorage", [])
            )
            if has_auth:
                logging.info(
                    f"Target origin {target_origin} already has authToken, skipping copy"
                )
                return storage_state

    # Find source origin with plugin auth data
    source_origin_data = None
    source_origin_url = None

    for origin in storage_state.get("origins", []):
        origin_url = origin.get("origin", "")
        if origin_url == target_origin:
            continue  # Skip target origin
        if any(known in origin_url for known in KNOWN_PLUGIN_ORIGINS):
            # Check if this origin has authToken
            has_auth = any(
                item.get("name") == "authToken"
                for item in origin.get("localStorage", [])
            )
            if has_auth:
                source_origin_data = origin
                source_origin_url = origin_url
                break

    if not source_origin_data:
        logging.warning(
            "No source plugin origin with authToken found, cannot copy localStorage"
        )
        return storage_state

    logging.info(
        f"Copying plugin localStorage from {source_origin_url} to {target_origin}"
    )

    # Extract items to copy
    items_to_copy = []
    for item in source_origin_data.get("localStorage", []):
        if item.get("name") in PLUGIN_LOCALSTORAGE_KEYS:
            items_to_copy.append({"name": item["name"], "value": item["value"]})
            logging.info(f"  - Copying {item.get('name')}")

    if not items_to_copy:
        logging.warning("No matching localStorage keys found to copy")
        return storage_state

    # Find or create target origin entry
    target_origin_entry = None
    for origin in storage_state.get("origins", []):
        if origin.get("origin") == target_origin:
            target_origin_entry = origin
            break

    if target_origin_entry is None:
        target_origin_entry = {"origin": target_origin, "localStorage": []}
        storage_state.setdefault("origins", []).append(target_origin_entry)
        logging.info(f"Created new origin entry for {target_origin}")

    # Add copied items to target origin
    existing_keys = {
        item.get("name") for item in target_origin_entry.get("localStorage", [])
    }
    for item in items_to_copy:
        if item["name"] not in existing_keys:
            target_origin_entry.setdefault("localStorage", []).append(item)

    logging.info(f"Copied {len(items_to_copy)} localStorage items to {target_origin}")
    return storage_state


def load_storage_state_with_addin(
    source_url: str,
    auth_state_path: Union[str, Path, None] = None,
    template_path: Union[str, Path, None] = None,
) -> dict:
    """
    Load auth storage state and inject a custom add-in manifest.

    Combines loading the auth state file with injecting a manifest that uses
    a custom source URL. This is the main entry point for setting up a browser
    context with a sideloaded add-in.

    Args:
        source_url: The URL to use for the add-in's SourceLocation
                   (e.g., "https://localhost:4002" for local development)
        auth_state_path: Path to the auth state JSON file. If not provided,
                        uses AUTH_STATE_FILE from constants.
        template_path: Path to the manifest template XML. If not provided,
                      uses ADDIN_MANIFEST_TEMPLATE_PATH from constants.

    Returns:
        Storage state dict ready for use with browser.new_context()

    Raises:
        FileNotFoundError: If auth state file doesn't exist
        ValueError: If manifest GUID cannot be extracted
    """
    auth_path = Path(auth_state_path) if auth_state_path else AUTH_STATE_FILE
    if not auth_path.exists():
        raise FileNotFoundError(
            f"Auth state not found at {auth_path}. Run auth setup first."
        )

    storage_state = json.loads(auth_path.read_text(encoding="utf-8"))

    # Copy plugin localStorage to target origin if needed
    storage_state = copy_plugin_localstorage_to_target(storage_state, source_url)

    # Load manifest template with custom source URL
    xml_content = load_addin_manifest(
        source_url=source_url,
        template_path=template_path,
    )

    # Inject into storage state
    storage_state = inject_addin_manifest_into_storage_state(storage_state, xml_content)

    logging.info(f"Loaded storage state with add-in source URL: {source_url}")
    return storage_state
