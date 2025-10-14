#!/usr/bin/env python3
"""
Module for loading test definitions by test_id using a static mapping.
"""

import logging
from typing import Callable, Tuple

from openpyxl import Workbook

# Import all verify functions from verifier_definitions
from benchmarking.programmatic_verification.verifier_definitions.fallback_verifier import (
    verify,
)

# Setup logging
logger = logging.getLogger(__name__)

# Mapping of test_id to verify functions
TEST_DEFINITIONS = {
    # "lone_peak_medium_2": lone_peak_medium_2_verify,
    # Add more test definitions here as needed:
    # "test_id": verify_function,
}


def load_verifier_definition(
    test_id: str,
) -> Tuple[Callable[[Workbook, Workbook, Workbook], float], str]:
    """
    Load a test verifier function using the static mapping.

    Args:
        test_id: The test identifier

    Returns:
        Tuple of (verify function, verification_type)
        verification_type is either "from_script" or "from_fallback"

    Raises:
        KeyError: If test_id is not found in the mapping
    """
    if test_id not in TEST_DEFINITIONS:
        logger.info(f"No script found for test_id: {test_id}, using fallback verifier")
        return verify, "from_fallback"

    logger.info(f"Loading test definition for: {test_id}")
    return TEST_DEFINITIONS[test_id], "from_script"
