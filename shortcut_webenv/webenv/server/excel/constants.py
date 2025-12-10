"""
Constants for the Excel webenv service.
"""

import os
from pathlib import Path

import dotenv

from webenv._paths import AUTH_EXCEL_DIR

dotenv.load_dotenv()

# Volume mount path for session data storage
VOLUME_MOUNT_PATH = os.getenv("VOLUME_MOUNT_PATH", "/tmp/data")

# Auth state storage paths (Microsoft auth for Excel Online)
# See webenv/_paths.py for directory structure documentation.
# EXCEL_AUTH_DIR env var can override the default location (used in Modal containers).
_auth_dir_env = os.getenv("EXCEL_AUTH_DIR")
AUTH_DIR = Path(_auth_dir_env) if _auth_dir_env else AUTH_EXCEL_DIR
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
