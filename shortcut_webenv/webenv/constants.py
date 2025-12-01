"""
Constants for the webenv service.

This module contains shared constants used across the webenv codebase.
"""

import os

import dotenv

dotenv.load_dotenv()

# Volume mount path for Modal volume where session data is stored
VOLUME_MOUNT_PATH = os.getenv("VOLUME_MOUNT_PATH", "/tmp/data")
BETTER_AUTH_TOKEN = os.getenv("BETTER_AUTH_TOKEN")
VERCEL_BYPASS_HEADER = os.getenv("VERCEL_BYPASS_HEADER")
