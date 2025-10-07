"""Path sanitization utilities for secure file operations."""

from pathlib import Path


class PathSanitizationError(Exception):
    """Raised when a path traversal attempt is detected."""

    pass


def sanitize_path(user_input: str, base_dir: str | Path) -> Path:
    """
    Safely resolve paths without allowing directory traversal.

    Args:
        user_input: User-provided path component
        base_dir: Base directory to restrict access to

    Returns:
        Resolved safe path within base_dir

    Raises:
        PathSanitizationError: If path would escape base_dir
    """
    base_dir = Path(base_dir).resolve()

    # Remove any null bytes or other dangerous characters
    cleaned_input = user_input.replace("\x00", "").replace("\n", "").replace("\r", "")

    # Resolve the combined path
    requested_path = (base_dir / cleaned_input).resolve()

    # Check if the resolved path is within the base directory
    try:
        requested_path.relative_to(base_dir)
    except ValueError:
        raise PathSanitizationError(
            f"Path traversal attempt detected: '{user_input}' would escape base directory"
        )

    return requested_path
