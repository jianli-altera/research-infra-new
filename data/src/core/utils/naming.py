"""Naming utilities for task ID sanitization and validation.

Task IDs must conform to API requirements: only letters, numbers, underscores, and dashes.
"""


def sanitize_task_name(name: str) -> str:
    """Sanitize task name to only contain alphanumeric, underscores, and dashes.

    API requirement: Task IDs can only contain letters, numbers, underscores, and dashes.
    Spaces are converted to underscores, and all other characters are removed.

    Args:
        name: Raw task name to sanitize

    Returns:
        Sanitized task name safe for use as API task ID

    Examples:
        >>> sanitize_task_name("My Task #1")
        'My_Task_1'
        >>> sanitize_task_name("task-2024 (v2)")
        'task-2024_v2'
    """
    # Replace spaces with underscores
    sanitized = name.replace(" ", "_")
    # Keep only alphanumeric, underscore, and dash characters
    sanitized = "".join(c for c in sanitized if c.isalnum() or c in "_-")
    return sanitized
