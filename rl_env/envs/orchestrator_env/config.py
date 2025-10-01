#!/usr/bin/env python3
"""
Configuration and constants for the orchestrator environment running on Modal.
"""

import os

from dotenv import load_dotenv

load_dotenv()

# App/Image constants
APP_NAME = "sheet_leader_env"
DEFAULT_WORK_DIR = "/workspace"
KERNEL_MANAGER_PORT = 8899
SANDBOX_TIMEOUT = 3600  # 1 hour
SANDBOX_IDLE_TIMEOUT = 10 * 60  # 10 minutes
SANDBOX_MEMORY = 10240  # 10GB
# SANDBOX_CPU = 4.0  # 4 CPU cores (optimal based on testing)
SANDBOX_CPU = 1.0  # 1 CPU core (optimal based on testing)
HEALTH_CHECK_MAX_ATTEMPTS = 30
HEALTH_CHECK_INTERVAL = 1  # seconds


# Validate required environment variables
if not os.environ.get("ANTHROPIC_API_KEY"):
    raise ValueError("ANTHROPIC_API_KEY is not set")
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY")

MODAL_TOKEN_ID = os.environ.get("MODAL_TOKEN_ID", "ak-rJ414SKb9r9iK2MFOftT8P")
MODAL_TOKEN_SECRET = os.environ.get("MODAL_TOKEN_SECRET", "as-rijMrRHYoKXpyZJC8wQA0Y")
if not MODAL_TOKEN_ID or not MODAL_TOKEN_SECRET:
    raise ValueError("MODAL_TOKEN_ID and MODAL_TOKEN_SECRET are not set")

# Environment variables for sandbox
SANDBOX_ENV_VARS = {
    "PYTHONUNBUFFERED": "1",
    "LANG": "C.UTF-8",
    "LC_ALL": "C.UTF-8",
    "JUPYTER_ENABLE_UNSAFE_IPV6": "1",
    "JUPYTER_DEBUG": "1",
    "IPYTHON_DEBUG": "1",
    "PYTHONDEVMODE": "1",
    "MODAL_TOKEN_ID": MODAL_TOKEN_ID,
    "MODAL_TOKEN_SECRET": MODAL_TOKEN_SECRET,
    "ANTHROPIC_API_KEY": ANTHROPIC_API_KEY,
}
