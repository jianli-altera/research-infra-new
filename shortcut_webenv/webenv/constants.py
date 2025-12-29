"""
Constants for the webenv service.

This module contains shared constants used across the webenv codebase.
"""

import os

import dotenv

dotenv.load_dotenv()

# Volume mount path for Modal volume where session data is stored
VOLUME_MOUNT_PATH = os.getenv("VOLUME_MOUNT_PATH", "/tmp/data")

# Legacy Better Auth session token (deprecated - kept for backward compatibility)
BETTER_AUTH_TOKEN = os.getenv("BETTER_AUTH_TOKEN")

# Vercel protection bypass header for staging/preview deployments
VERCEL_BYPASS_HEADER = os.getenv("VERCEL_BYPASS_HEADER")

# OAuth2 JWT token generation (new auth flow)
# This secret must match the JWT_SECRET used by auth.shortcut.ai
JWT_SECRET_AUTH_SERVICE = os.getenv("JWT_SECRET_AUTH_SERVICE")

# Default test user credentials from better-auth-secrets
BETTER_AUTH_EMAIL = os.getenv("BETTER_AUTH_EMAIL")
BETTER_AUTH_PASSWORD = os.getenv("BETTER_AUTH_PASSWORD")
