"""Logging configuration utilities for benchmark verification."""

import logging


def suppress_verification_logging():
    """
    Suppress all logging output from programmatic verification modules.

    This sets all relevant module loggers to CRITICAL level, effectively
    silencing all INFO, WARNING, and ERROR messages while still allowing
    CRITICAL messages through (though these are rarely used).
    """
    # List of all modules that use logging in the programmatic verification system
    modules_to_suppress = [
        "run_task_verifier",
        "workbook_proxy",
        "load_verifier_by_id",
        "range_validator",
        "verifier_utils",
        "verifier_definitions",
        "spreadjs_to_ooxml",
        "download_file",
        "example_verifier_run",
        "download_benchmark_run_tasks",
    ]

    # Set each module's logger to CRITICAL level
    for module in modules_to_suppress:
        logger = logging.getLogger(module)
        logger.setLevel(logging.CRITICAL)

    # Prevent propagation from submodules
    logging.getLogger("verifier_utils").propagate = False
    logging.getLogger("verifier_definitions").propagate = False

    # Alternative: Completely disable ALL logging globally
    # Uncomment the line below for even more aggressive suppression
    # logging.disable(logging.CRITICAL)


def configure_logging(level="INFO"):
    """
    Configure logging with the specified level.

    Args:
        level: Logging level as string (DEBUG, INFO, WARNING, ERROR, CRITICAL)
    """
    log_level = getattr(logging, level)
    logging.basicConfig(
        level=log_level,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        force=True,  # Override any existing configuration
    )
