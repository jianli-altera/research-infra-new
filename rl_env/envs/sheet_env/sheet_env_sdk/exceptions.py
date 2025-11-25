"""Exception hierarchy for Sheet Environment SDK."""


class SheetEnvError(Exception):
    """Base exception for all SDK errors.

    All exceptions raised by the SDK inherit from this base class,
    making it easy to catch all SDK-related errors.
    """

    pass


class ConfigError(SheetEnvError):
    """Configuration or validation errors.

    Raised when:
    - Required configuration is missing
    - Configuration values are invalid
    - Environment variables are malformed
    """

    pass


class SessionError(SheetEnvError):
    """Session creation, management, or state errors.

    Raised when:
    - Session creation fails
    - Session not found
    - Session is not ready
    - Session deletion fails
    """

    pass


class ExecutionError(SheetEnvError):
    """Code execution or tool call errors.

    Raised when:
    - JavaScript code execution fails
    - Checkpoint restore fails
    - Invalid code or parameters
    """

    pass


class TimeoutError(SheetEnvError):
    """Timeout errors for tool calls and code execution.

    Raised when:
    - Tool call exceeds timeout
    - Code execution exceeds timeout
    - Session readiness polling times out
    """

    pass


class VerificationError(SheetEnvError):
    """Output verification errors.

    Raised when:
    - Verification service is unavailable
    - Output file is invalid
    - Verification fails unexpectedly
    """

    pass


class NetworkError(SheetEnvError):
    """Network connectivity or HTTP errors.

    Raised when:
    - HTTP request fails (4xx, 5xx)
    - Connection timeout
    - Network is unreachable
    - Too many retries exhausted
    """

    pass
