"""
Constants for the Excel webenv service.
"""

import os
from pathlib import Path

import dotenv

dotenv.load_dotenv()

# Volume mount path for session data storage
VOLUME_MOUNT_PATH = os.getenv("VOLUME_MOUNT_PATH", "/tmp/data")

# Auth state storage paths (Microsoft auth for Excel Online)
# In Modal containers: EXCEL_AUTH_DIR points to volume path (/data/excel_base_auth)
# In local development: Falls back to AUTH_EXCEL_DIR from _paths.py
AUTH_DIR = Path(VOLUME_MOUNT_PATH) / "excel_base_auth"
AUTH_STATE_FILE = AUTH_DIR / "microsoft_auth.json"
SESSION_STORAGE_FILE = AUTH_DIR / "microsoft_session.json"

# Excel Online URLs
EXCEL_ONLINE_URL = "https://excel.cloud.microsoft"

# Microsoft Graph API
GRAPH_API_BASE = "https://graph.microsoft.com/v1.0"

AZURE_CLIENT_ID = os.getenv("AZURE_CLIENT_ID")
AZURE_CLIENT_SECRET = os.getenv("AZURE_CLIENT_SECRET")
AZURE_TENANT_ID = os.getenv("AZURE_TENANT_ID")
# User ID or UPN for app-only (client credentials) auth - required since /me doesn't work
AZURE_USER_ID = os.getenv("AZURE_USER_ID")

# Browser settings
DEFAULT_VIEWPORT = {"width": 1920, "height": 1080}
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)

# Addin manifest template path (for dynamic source URL injection)
# Located at webenv/server/excel/assets/manifest.benchmark.xml
ADDIN_MANIFEST_TEMPLATE_PATH = Path(__file__).parent / "assets/manifest.benchmark.xml"

# Vercel protection bypass token (for accessing protected deployments)
# In Modal context, this is loaded from the "vercel-secret" secret
VERCEL_BYPASS_TOKEN = os.getenv("VERCEL_BYPASS_TOKEN")
SHORTCUT_BYPASS_TOKEN = os.getenv("SHORTCUT_VERCEL_BYPASS_TOKEN")

# Microsoft service account credentials (for automated Excel Online login)
SERVICE_ACCOUNT_EMAIL = os.getenv(
    "SERVICE_ACCOUNT_EMAIL"
)  # important, best practice to match azure user id
SERVICE_ACCOUNT_PASSWORD = os.getenv("SERVICE_ACCOUNT_PASSWORD")

# Shortcut add-in credentials (for automated add-in authentication)
ADDIN_EMAIL = os.getenv("BETTER_AUTH_EMAIL")
ADDIN_PASSWORD = os.getenv("BETTER_AUTH_PASSWORD")

# Default add-in source URL and auth base URL
DEFAULT_ADDIN_SOURCE_URL = os.getenv(
    "ADDIN_SOURCE_URL", "https://staging.plugin.shortcut.ai"
)
ADDIN_AUTH_BASE_URL = os.getenv("ADDIN_AUTH_BASE_URL", "https://dev.tryshortcut.ai")
