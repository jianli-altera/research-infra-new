"""
Constants for the webenv service.

This module contains shared constants used across the webenv codebase.
"""

import os

# Volume mount path for Modal volume where session data is stored
VOLUME_MOUNT_PATH = os.getenv("VOLUME_MOUNT_PATH", "/data")
