"""Logging utilities."""

import logging
import sys
from pathlib import Path


def setup_logger(name: str, log_file: str | None = None) -> logging.Logger:
    """
    Set up logger with file and console handlers.

    Args:
        name: Logger name (e.g., "cli", "preprocessing")
        log_file: Optional log file path (default: data/logs/{name}.log)

    Returns:
        Configured logger
    """
    logger = logging.getLogger(name)
    logger.setLevel(logging.DEBUG)

    # Avoid duplicate handlers
    if logger.handlers:
        return logger

    # Console handler (INFO level)
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)
    console_formatter = logging.Formatter(
        "[%(asctime)s] [%(levelname)s] [%(name)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    console_handler.setFormatter(console_formatter)
    logger.addHandler(console_handler)

    # File handler (DEBUG level)
    if log_file is None:
        log_dir = Path("data/logs")
        log_dir.mkdir(parents=True, exist_ok=True)
        log_file_path = log_dir / f"{name}.log"
    else:
        log_file_path = Path(log_file)
        log_file_path.parent.mkdir(parents=True, exist_ok=True)

    file_handler = logging.FileHandler(log_file_path)
    file_handler.setLevel(logging.DEBUG)
    file_formatter = logging.Formatter(
        "[%(asctime)s] [%(levelname)s] [%(name)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    file_handler.setFormatter(file_formatter)
    logger.addHandler(file_handler)

    return logger


def log_error(logger: logging.Logger, error: Exception, context: dict | None = None):
    """
    Log error with context.

    Args:
        logger: Logger instance
        error: Exception to log
        context: Additional context dict
    """
    import traceback

    error_msg = f"{type(error).__name__}: {str(error)}"

    if context:
        context_str = ", ".join([f"{k}={v}" for k, v in context.items()])
        error_msg = f"{error_msg} (Context: {context_str})"

    logger.error(error_msg)
    logger.debug(traceback.format_exc())
