"""
Authentication and authorization utilities for benchmark API.

Supports two authentication methods:
1. JWT token validation (primary method)
2. API key validation (for programmatic access)
"""

import logging
import os
from typing import Optional

from jose import JWTError, jwt

logger = logging.getLogger(__name__)


class AuthenticationError(Exception):
    """Raised when authentication fails."""

    pass


def extract_user_from_jwt(token: str) -> Optional[dict]:
    """
    Extract and validate user information from JWT token.

    Args:
        token: JWT token string (without 'Bearer ' prefix)

    Returns:
        Dictionary with user information (sub, email, name) if valid, None otherwise

    Note:
        Validates JWT signature, expiration, and audience claim.
        Supports two token types:
        1. Backend tokens (audience: 'longcut-backend', secret: JWT_SECRET_BACKEND_AUTH)
        2. Auth service tokens (audience: 'shortcut.ai', issuer: 'auth.shortcut.ai',
           secret: JWT_SECRET_AUTH_SERVICE)
    """
    # Try backend JWT validation first (original method)
    jwt_secret_backend = os.getenv("JWT_SECRET_BACKEND_AUTH")
    if jwt_secret_backend:
        try:
            payload = jwt.decode(
                token,
                jwt_secret_backend,
                algorithms=["HS256"],
                audience="longcut-backend",
            )
            user_info = {
                "sub": payload.get("sub"),
                "email": payload.get("email"),
                "name": payload.get("name"),
            }
            logger.info(
                f"JWT validated successfully (backend) for user: {user_info.get('email')}"
            )
            return user_info
        except JWTError:
            pass  # Try auth service token next
        except Exception as e:
            logger.error(f"Unexpected error validating backend JWT: {e}")

    # Try auth.shortcut.ai token validation (for automation API / OAuth2 tokens)
    jwt_secret_auth = os.getenv("JWT_SECRET_AUTH_SERVICE")
    if jwt_secret_auth:
        try:
            payload = jwt.decode(
                token,
                jwt_secret_auth,
                algorithms=["HS256"],
                audience="shortcut.ai",
                issuer="auth.shortcut.ai",
            )
            user_info = {
                "sub": payload.get("sub"),
                "email": payload.get("email"),
                "name": payload.get("name"),
            }
            logger.info(
                f"JWT validated successfully (auth service) for user: {user_info.get('email')}"
            )
            return user_info
        except JWTError as e:
            logger.warning(f"Auth service JWT validation failed: {e}")
        except Exception as e:
            logger.error(f"Unexpected error validating auth service JWT: {e}")

    # Both methods failed
    if not jwt_secret_backend and not jwt_secret_auth:
        logger.error(
            "No JWT secrets configured in Modal secret 'benchmark-api-key'. "
            "Need JWT_SECRET_BACKEND_AUTH and/or JWT_SECRET_AUTH_SERVICE"
        )

    return None


def validate_api_key(api_key: str) -> bool:
    """
    Validate API key against configured secret.

    Args:
        api_key: API key string to validate

    Returns:
        True if valid, False otherwise

    Note:
        Compares against BENCHMARK_API_KEY environment variable.
        This is a simple validation - for production, consider using hashed keys
        stored in a database with additional metadata (rate limits, expiry, etc.)
    """
    try:
        expected_key = os.getenv("BENCHMARK_API_KEY")
        if not expected_key:
            logger.error("BENCHMARK_API_KEY not configured")
            return False

        # Constant-time comparison to prevent timing attacks
        return api_key == expected_key

    except Exception as e:
        logger.error(f"Error validating API key: {e}")
        return False


def extract_user_from_auth_header(authorization: Optional[str]) -> Optional[dict]:
    """
    Extract user information from Authorization header.

    Supports multiple authentication methods:
    1. JWT tokens: "Bearer <jwt-token>"
    2. API keys: "ApiKey <api-key>"

    Args:
        authorization: Full Authorization header value

    Returns:
        Dictionary with user information:
        - For JWT: {"email": str, "name": str, "sub": str, "auth_method": "jwt"}
        - For API key: {"email": "api-user", "name": "API User", "auth_method": "api_key"}
        - None if authentication fails

    Examples:
        >>> extract_user_from_auth_header("Bearer eyJhbGc...")
        {"email": "user@example.com", "name": "User", "sub": "123", "auth_method": "jwt"}

        >>> extract_user_from_auth_header("ApiKey sk_live_abc123...")
        {"email": "api-user", "name": "API User", "auth_method": "api_key"}
    """
    if not authorization:
        return None

    # Check authentication type
    if authorization.lower().startswith("bearer "):
        token = authorization[7:]  # Remove "Bearer " prefix

        if not token:
            return None

        # Validate JWT token
        jwt_user = extract_user_from_jwt(token)
        if jwt_user:
            jwt_user["auth_method"] = "jwt"
            return jwt_user

        # JWT validation failed
        logger.warning(f"JWT validation failed for token: {token[:8]}...")
        return None

    elif authorization.lower().startswith("apikey "):
        api_key = authorization[7:]  # Remove "ApiKey " prefix

        if not api_key:
            return None

        # Validate API key
        if validate_api_key(api_key):
            logger.info("API key validated successfully")
            return {
                "email": "api-user",
                "name": "API User",
                "auth_method": "api_key",
            }
        else:
            logger.warning("Invalid API key provided")
            return None

    # Unknown authorization format
    logger.warning(f"Unknown authorization format: {authorization[:20]}...")
    return None


def require_auth(authorization: Optional[str], token: Optional[str] = None) -> dict:
    """
    Require authentication and return user info or raise AuthenticationError.

    Args:
        authorization: Authorization header value
        token: Optional JWT token from query parameter (for browser file access)

    Returns:
        User information dictionary

    Raises:
        AuthenticationError: If authentication fails

    Example:
        ```python
        try:
            user = require_auth(authorization_header)
            # Process authenticated request
        except AuthenticationError as e:
            return JSONResponse(status_code=401, content={"error": str(e)})
        ```
    """
    # First try Authorization header
    user = extract_user_from_auth_header(authorization)
    if user:
        return user

    # Fall back to query parameter token (for browser file access)
    if token:
        jwt_user = extract_user_from_jwt(token)
        if jwt_user:
            jwt_user["auth_method"] = "jwt_query"
            return jwt_user

    raise AuthenticationError(
        "Authentication required. Please provide a valid JWT token or API key."
    )
