"""
Constants for Cutlet
"""

import os
import platform

# Appium / WinAppDriver
APPIUM_URL = os.getenv("APPIUM_URL", "http://127.0.0.1:4723")

# File paths
if platform.system() == "Windows":
    DEFAULT_WORK_DIR = "C:/cutlet/work"
    DEFAULT_GIT_REPO = "C:/cutlet"
else:
    DEFAULT_WORK_DIR = os.path.expanduser("~/cutlet/work")
    DEFAULT_GIT_REPO = os.path.expanduser("~/cutlet")

# Heartbeat (constant, not configurable)
HEARTBEAT_INTERVAL = 10  # seconds - constant default

# Pool config
DEFAULT_MAX_POOL_SIZE = 8
DEFAULT_MIN_POOL_SIZE = 4
DEFAULT_HEARTBEAT_INTERVAL = 10  # seconds

# Remote API Server
DEFAULT_API_SERVER_URL = (
    "https://fairies-training2--multicut-server-multicut-server.modal.run"
)
