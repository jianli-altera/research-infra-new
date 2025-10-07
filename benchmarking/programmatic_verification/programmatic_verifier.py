#!/usr/bin/env python3
"""
Type definition for programmatic verification functions.
"""

from typing import Protocol

from openpyxl import Workbook


class VerifierFunction(Protocol):
    """
    Protocol defining the signature for verifier functions.

    All verifier implementations should follow this function signature.
    """

    def __call__(
        self,
        input_workbook: Workbook,
        golden_workbook: Workbook,
        agent_workbook: Workbook,
    ) -> float:
        """
        Execute the verification and return a score.

        Args:
            input_workbook: Input workbook (openpyxl Workbook)
            golden_workbook: Golden/expected output workbook (openpyxl Workbook)
            agent_workbook: Agent's output workbook (openpyxl Workbook)

        Returns:
            Score between 0.0 and 10.0, where:
            - 0.0 indicates complete failure
            - 10.0 indicates perfect match
        """
        ...
