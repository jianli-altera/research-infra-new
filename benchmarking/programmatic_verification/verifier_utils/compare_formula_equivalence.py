"""
Utility to compare if two Excel formulas are functionally equivalent
by testing them with various inputs.
"""

import re
from typing import Dict, List, Optional, Tuple

import formulas
import numpy as np


def extract_cell_references(formula: str) -> List[str]:
    """Extract unique cell references from a formula."""
    # Match Excel cell references (A1, AB123, etc.)
    pattern = r"([A-Z]+[0-9]+)"
    matches = re.findall(pattern, formula.upper())
    # Keep unique, preserve order
    seen = set()
    result = []
    for match in matches:
        if match not in seen:
            seen.add(match)
            result.append(match)
    return result


def generate_test_inputs(num_tests: int = 10) -> List[Dict[str, float]]:
    """Generate random test values between 0 and 100."""
    np.random.seed(42)  # Reproducible
    test_values = np.random.uniform(0.0, 100.0, num_tests)
    return test_values.tolist()


def compare_formula_equivalence(
    formula1: str,
    formula2: str,
    num_tests: int = 2,
    tolerance: float = 1e-10,
) -> Tuple[bool, Optional[str]]:
    """
    Test if two Excel formulas produce equivalent results.

    Each unique cell gets a different test value.
    Returns (is_equivalent, error_msg or None).

    Examples:
        compare_formulas("=A1+B1", "=A2+B2")  # False (different cells)
        compare_formulas("=A1+B1", "=B1+A1")  # True (commutative)
    """
    # Early return if formulas are identical strings
    if formula1.strip() == formula2.strip():
        return True, None

    try:
        parser = formulas.Parser()

        try:
            ast1 = parser.ast(formula1)
            func1 = ast1[1].compile()
        except Exception as e:
            return False, f"Formula 1 is not valid: {formula1}. Error: {str(e)}"

        try:
            ast2 = parser.ast(formula2)
            func2 = ast2[1].compile()
        except Exception as e:
            return False, f"Formula 2 is not valid: {formula2}. Error: {str(e)}"

        # Get cells from formulas
        cells1 = list(func1.inputs)
        cells2 = list(func2.inputs)

        # Get unique cells preserving order
        all_cells = list(cells1) + list(cells2)
        unique_cells = list(dict.fromkeys(all_cells))

        test_values = generate_test_inputs(num_tests=num_tests)
        num_unique_cells = len(unique_cells)

        # Test with various inputs
        test_count = 0
        for test_case in range(min(len(test_values) ** num_unique_cells, num_tests)):
            # Assign unique value to each cell
            cell_values = {}
            temp_case = test_case
            for i, cell in enumerate(unique_cells):
                idx = (temp_case + i) % len(test_values)
                cell_values[cell] = test_values[idx]
                temp_case = (temp_case // len(test_values)) + 1

            inputs1 = {cell: cell_values[cell] for cell in cells1}
            inputs2 = {cell: cell_values[cell] for cell in cells2}

            try:
                result1 = func1(**inputs1)
                result2 = func2(**inputs2)

                val1 = float(result1)
                val2 = float(result2)
                if not np.isclose(val1, val2, rtol=tolerance, atol=tolerance):
                    error_msg = (
                        f"Different results for test case {test_count + 1}:\n"
                        f"  Cell values: {cell_values}\n"
                        f"  Formula 1 ({formula1}): {val1}\n"
                        f"  Formula 2 ({formula2}): {val2}\n"
                        f"  Difference: {abs(val1 - val2)}"
                    )
                    return False, error_msg

            except Exception as e:
                error_msg = (
                    f"Error evaluating formulas in test case {test_count + 1}:\n"
                    f"  Cell values: {cell_values}\n"
                    f"  Error: {str(e)}"
                )
                return False, error_msg

            test_count += 1

        return True, None

    except Exception as e:
        return False, f"Error parsing formulas: {str(e)}"


def compare_formulas_simple(formula1: str, formula2: str) -> bool:
    """Simple wrapper that returns True if formulas are equivalent."""
    result, _ = compare_formulas(formula1, formula2)
    return result
