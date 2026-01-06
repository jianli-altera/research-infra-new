"""
OAuth2 Access Token Generation for Shortcut WebEnv

This module generates JWT access tokens compatible with auth.shortcut.ai's OAuth2 flow.
Tokens are generated locally using the same JWT secret, avoiding any network calls
or rate limiting concerns.

Token Format:
- Algorithm: HS256
- Issuer: auth.shortcut.ai
- Audience: shortcut.ai
- Claims: sub (userId), email, name, tokenVersion
- Expiry: 1 hour (default)

Usage:
    from webenv.server.auth_token import generate_access_token

    token = generate_access_token(
        user_id="user-123",
        email="user@example.com",
        name="Test User",
        jwt_secret=os.getenv("JWT_SECRET_AUTH_SERVICE")
    )
"""

import logging
import time

import jwt

logger = logging.getLogger(__name__)

# Default token configuration (matches auth.shortcut.ai)
DEFAULT_ISSUER = "auth.shortcut.ai"
DEFAULT_AUDIENCE = "shortcut.ai"
DEFAULT_ALGORITHM = "HS256"
DEFAULT_EXPIRY_SECONDS = 3600  # 1 hour
DEFAULT_TOKEN_VERSION = 0


def generate_access_token(
    user_id: str,
    email: str,
    name: str,
    jwt_secret: str,
    expires_in: int = DEFAULT_EXPIRY_SECONDS,
    issuer: str = DEFAULT_ISSUER,
    audience: str = DEFAULT_AUDIENCE,
    token_version: int = DEFAULT_TOKEN_VERSION,
) -> str:
    """
    Generate an OAuth2 access token compatible with auth.shortcut.ai.

    Args:
        user_id: User's unique identifier (maps to 'sub' claim)
        email: User's email address
        name: User's display name
        jwt_secret: The JWT signing secret (must match auth service's JWT_SECRET)
        expires_in: Token validity in seconds (default: 3600 = 1 hour)
        issuer: JWT issuer claim (default: auth.shortcut.ai)
        audience: JWT audience claim (default: shortcut.ai)
        token_version: Token version for forced logout support (default: 0)

    Returns:
        Signed JWT access token string

    Raises:
        ValueError: If jwt_secret is not provided or too short
    """
    if not jwt_secret:
        raise ValueError("jwt_secret is required for token generation")

    if len(jwt_secret) < 32:
        raise ValueError("jwt_secret must be at least 32 characters")

    now = int(time.time())

    payload = {
        "sub": user_id,
        "email": email,
        "name": name,
        "tokenVersion": token_version,
        "iat": now,
        "exp": now + expires_in,
        "iss": issuer,
        "aud": audience,
    }

    token = jwt.encode(payload, jwt_secret, algorithm=DEFAULT_ALGORITHM)

    logger.debug(f"Generated access token for user {email} (expires in {expires_in}s)")

    return token
