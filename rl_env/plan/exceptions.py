"""
Error taxonomy for rl_env.

This module defines a clear hierarchy of exceptions to help AI agents
understand when to retry operations vs when to fail fast.

Design Principles:
1. All errors inherit from RLEnvError (for easy catching)
2. Clear separation: RetryableError (transient) vs FatalError (permanent)
3. Specific error types for common scenarios
4. Helpful error messages with context

Usage:
    from rl_env.exceptions import NetworkError, InvalidCodeError

    try:
        result = await env.execute_code(code)
    except NetworkError as e:
        # Network issue - safe to retry
        await asyncio.sleep(1)
        result = await env.execute_code(code)
    except InvalidCodeError as e:
        # Bad code - don't retry, fix the code
        logger.error("Code has syntax errors", error=str(e))
        raise

AI Agent Pattern:
    # AI agents should generate this pattern
    from rl_env.exceptions import RetryableError, FatalError

    max_retries = 3
    for attempt in range(max_retries):
        try:
            return await operation()
        except RetryableError as e:
            if attempt == max_retries - 1:
                raise
            await asyncio.sleep(2 ** attempt)  # Exponential backoff
        except FatalError:
            raise  # Don't retry fatal errors
"""

from typing import Optional, Dict, Any


class RLEnvError(Exception):
    """
    Base exception for all rl_env errors.

    All exceptions in rl_env inherit from this, making it easy to catch
    any rl_env-specific error.

    Attributes:
        message: Human-readable error message
        details: Additional error context (dict)

    Example:
        >>> try:
        ...     await env.execute_code(bad_code)
        ... except RLEnvError as e:
        ...     logger.error("RL env error", error=str(e), details=e.details)
    """

    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        self.message = message
        self.details = details or {}
        super().__init__(message)

    def __str__(self) -> str:
        if self.details:
            details_str = ", ".join(f"{k}={v}" for k, v in self.details.items())
            return f"{self.message} ({details_str})"
        return self.message


# ============================================================================
# RETRYABLE ERRORS - Safe to retry with backoff
# ============================================================================

class RetryableError(RLEnvError):
    """
    Base class for transient errors that are safe to retry.

    These errors typically indicate temporary issues like network glitches,
    rate limits, or service unavailability.

    AI agents should retry operations that raise RetryableError,
    preferably with exponential backoff.

    Example:
        >>> for attempt in range(3):
        ...     try:
        ...         result = await env.setup()
        ...         break
        ...     except RetryableError:
        ...         if attempt < 2:
        ...             await asyncio.sleep(2 ** attempt)
        ...         else:
        ...             raise
    """
    pass


class NetworkError(RetryableError):
    """
    Network connectivity issue.

    Raised when HTTP request fails due to timeout, connection refused,
    or other network-level errors.

    Examples:
        - Connection timeout
        - DNS resolution failure
        - Connection refused
        - SSL/TLS handshake failure
    """
    pass


class ServiceUnavailableError(RetryableError):
    """
    External service is temporarily unavailable.

    Raised when dependent service (session manager, agent proxy, etc.)
    returns 503 or other unavailability status.

    Examples:
        - Session manager overloaded
        - Agent proxy restarting
        - Modal infrastructure maintenance
    """
    pass


class RateLimitError(RetryableError):
    """
    Rate limit exceeded.

    Raised when hitting API rate limits. Should retry after backoff.

    Attributes:
        retry_after: Seconds to wait before retrying (if provided by API)
    """

    def __init__(self, message: str, retry_after: Optional[int] = None, **kwargs):
        super().__init__(message, {"retry_after": retry_after, **kwargs})
        self.retry_after = retry_after


class TimeoutError(RetryableError):
    """
    Operation timed out.

    Raised when operation exceeds configured timeout.
    May be retryable with longer timeout.

    Examples:
        - Session setup took >120s
        - Code execution took >300s
        - Checkpoint retrieval timed out
    """
    pass


# ============================================================================
# FATAL ERRORS - Do NOT retry, fix the issue
# ============================================================================

class FatalError(RLEnvError):
    """
    Base class for permanent errors that should not be retried.

    These errors indicate issues that won't resolve with retries,
    such as invalid input, authentication failures, or missing resources.

    AI agents should NOT retry operations that raise FatalError.
    Instead, fix the underlying issue and try again.
    """
    pass


class ConfigurationError(FatalError):
    """
    Invalid or missing configuration.

    Raised when required configuration is missing or invalid.

    Examples:
        - Missing environment variable
        - Invalid URL format
        - Hardcoded credential detected
        - Environment mismatch (prod using dev URL)
    """
    pass


class AuthenticationError(FatalError):
    """
    Authentication failed.

    Raised when credentials are invalid or expired.

    Examples:
        - Invalid bearer token
        - Expired Modal token
        - Missing authorization header
    """
    pass


class AuthorizationError(FatalError):
    """
    Permission denied.

    Raised when authenticated but not authorized for operation.

    Examples:
        - Insufficient permissions for operation
        - Resource belongs to different user
    """
    pass


class InvalidCodeError(FatalError):
    """
    User-provided code is invalid.

    Raised when JavaScript code has syntax errors or runtime errors
    that indicate code issues (not environment issues).

    Examples:
        - Syntax error in JavaScript
        - Reference to undefined variable
        - Invalid Excel API usage
    """
    pass


class ResourceNotFoundError(FatalError):
    """
    Requested resource doesn't exist.

    Raised when trying to access non-existent resource.

    Examples:
        - Task ID not found
        - Checkpoint ID not found
        - Session ID doesn't exist
        - File not found in GCS
    """
    pass


class ValidationError(FatalError):
    """
    Input validation failed.

    Raised when user input doesn't meet requirements.

    Examples:
        - Invalid task_id format
        - Empty code string
        - Negative timeout value
    """
    pass


# ============================================================================
# SPECIFIC ERRORS - Common scenarios
# ============================================================================

class SessionSetupError(RetryableError):
    """
    Failed to setup session.

    Usually retryable - may indicate temporary VM unavailability.

    Example:
        >>> try:
        ...     success = await env.setup()
        ...     if not success:
        ...         raise SessionSetupError("Session setup timed out")
        ... except SessionSetupError as e:
        ...     logger.warning("Setup failed, retrying...", error=str(e))
        ...     await asyncio.sleep(5)
        ...     success = await env.setup()
    """
    pass


class ExecutionError(RLEnvError):
    """
    Code execution failed.

    Base class - check subtype to determine if retryable.

    Subtypes:
        - InvalidCodeError (FatalError): Code has bugs
        - ExecutionTimeoutError (RetryableError): Execution timed out
        - VMCrashError (RetryableError): VM crashed during execution
    """
    pass


class ExecutionTimeoutError(TimeoutError, ExecutionError):
    """
    Code execution timed out.

    Retryable - code may be slow or VM may be overloaded.
    Consider increasing timeout or optimizing code.
    """
    pass


class VMCrashError(RetryableError, ExecutionError):
    """
    VM crashed during execution.

    Retryable - transient VM issue.
    """
    pass


class CheckpointError(RLEnvError):
    """
    Checkpoint operation failed.

    Base class for checkpoint-related errors.
    """
    pass


class CheckpointNotFoundError(ResourceNotFoundError, CheckpointError):
    """
    Checkpoint ID doesn't exist.

    Not retryable - checkpoint was never created or already deleted.
    """
    pass


class VerificationError(RLEnvError):
    """
    Verification operation failed.

    This doesn't mean the verification found errors - it means
    the verification process itself failed.
    """
    pass


class VerificationServiceError(ServiceUnavailableError, VerificationError):
    """
    Verification service unavailable.

    Retryable - service may be temporarily down.
    """
    pass


# ============================================================================
# Helpers
# ============================================================================

def is_retryable(error: Exception) -> bool:
    """
    Check if error is retryable.

    Args:
        error: Exception to check

    Returns:
        True if error is retryable, False otherwise

    Example:
        >>> try:
        ...     result = await operation()
        ... except RLEnvError as e:
        ...     if is_retryable(e):
        ...         logger.info("Retrying after error", error=str(e))
        ...         result = await operation()
        ...     else:
        ...         logger.error("Fatal error, not retrying", error=str(e))
        ...         raise
    """
    return isinstance(error, RetryableError)


def get_retry_delay(attempt: int, base: float = 1.0, max_delay: float = 60.0) -> float:
    """
    Calculate exponential backoff delay.

    Args:
        attempt: Current attempt number (0-indexed)
        base: Base delay in seconds
        max_delay: Maximum delay in seconds

    Returns:
        Delay in seconds

    Example:
        >>> for attempt in range(5):
        ...     try:
        ...         return await operation()
        ...     except RetryableError:
        ...         delay = get_retry_delay(attempt)
        ...         await asyncio.sleep(delay)
    """
    import random

    # Exponential backoff with jitter
    delay = min(base * (2 ** attempt), max_delay)
    jitter = random.uniform(0, delay * 0.1)  # 10% jitter
    return delay + jitter


# Export all
__all__ = [
    # Base
    "RLEnvError",
    "RetryableError",
    "FatalError",

    # Retryable
    "NetworkError",
    "ServiceUnavailableError",
    "RateLimitError",
    "TimeoutError",
    "SessionSetupError",
    "ExecutionTimeoutError",
    "VMCrashError",
    "VerificationServiceError",

    # Fatal
    "ConfigurationError",
    "AuthenticationError",
    "AuthorizationError",
    "InvalidCodeError",
    "ResourceNotFoundError",
    "ValidationError",
    "CheckpointNotFoundError",

    # Specific
    "ExecutionError",
    "CheckpointError",
    "VerificationError",

    # Helpers
    "is_retryable",
    "get_retry_delay",
]
