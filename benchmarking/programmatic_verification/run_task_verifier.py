#!/usr/bin/env python3
"""
Main test runner for programmatic verification.
Accepts Golden File path, Agent Output File path, and test_id.
Converts files to OOXML standard and runs the appropriate test.
"""

import logging
from typing import Tuple

from benchmarking.programmatic_verification.load_verifier_by_id import (
    load_verifier_definition,
)
from benchmarking.programmatic_verification.workbook_proxy import WorkbookProxy

# Setup logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


def run_task_verifier(
    input_file_path: str, golden_file_path: str, agent_output_path: str, test_id: str
) -> Tuple[float, str]:
    """
    Main test runner function.

    Args:
        input_file_path: Path to the input file
        golden_file_path: Path to the golden/expected output file
        agent_output_path: Path to the agent's output file
        test_id: Identifier for the test to run

    Returns:
        Tuple of (test score, verification_type)
        Score is typically between 0.0 and 10.0
        verification_type is either "from_script" or "from_fallback"

    Raises:
        Exception: If test fails to run
    """
    logger.info(f"Starting test run for test_id: {test_id}")

    input_workbook = None
    golden_workbook = None
    agent_workbook = None

    try:
        # Load the test verify function and get the verification type
        verify_function, verification_type = load_verifier_definition(test_id)

        # Initialize input file WorkbookProxy
        logger.info("Initializing input file WorkbookProxy...")
        input_workbook = WorkbookProxy(input_file_path)

        # Initialize golden file WorkbookProxy
        logger.info("Initializing golden file WorkbookProxy...")
        golden_workbook = WorkbookProxy(golden_file_path)

        # Initialize agent output file WorkbookProxy
        logger.info("Initializing agent output file WorkbookProxy...")
        agent_workbook = WorkbookProxy(agent_output_path)

        # Run the test function directly
        logger.info(f"Running test with verification type: {verification_type}...")
        score = verify_function(
            input_workbook=input_workbook,
            golden_workbook=golden_workbook,
            agent_workbook=agent_workbook,
        )

        logger.info(f"Test completed with score: {score}, type: {verification_type}")

        return score, verification_type

    except Exception as e:
        logger.error(f"Test failed with error: {e}")
        raise

    finally:
        # Clean up resources
        if input_workbook:
            input_workbook.close()
        if golden_workbook:
            golden_workbook.close()
        if agent_workbook:
            agent_workbook.close()
