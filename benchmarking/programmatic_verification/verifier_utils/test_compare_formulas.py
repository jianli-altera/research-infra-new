#!/usr/bin/env python
"""
Test script for compare_formulas utility
"""

from compare_formulas import compare_formulas, compare_formulas_simple


def run_tests():
    """Run comprehensive tests for the formula comparison utility."""

    print("=" * 60)
    print("Testing Formula Comparison Utility")
    print("=" * 60)

    test_cases = [
        # (formula1, formula2, expected_result, description)
        ("=A1+B1", "=A2+B2", False, "Addition with different cell references"),
        ("=A1+B1", "=B1+A1", True, "Addition is commutative (same cells)"),
        ("=A1+B1", "=+A1+B1", True, "Leading + is equivalent"),
        ("=A1*B1", "=B1*A1", True, "Multiplication is commutative (same cells)"),
        ("=A1-B1", "=A1-B1", True, "Same subtraction formula"),
        ("=A1-B1", "=B1-A1", False, "Subtraction is not commutative"),
        ("=A1/B1", "=A1/B1", True, "Same division formula"),
        ("=A1+B1+C1", "=A1+B1+C1", True, "Same three-term addition"),
        ("=(A1+B1)*C1", "=(A1+B1)*C1", True, "Same nested operations"),
        ("=A1*2", "=A1*2", True, "Same multiplication by constant"),
        ("=A1*2", "=2*A1", True, "Commutative multiplication with constant"),
        ("=A1*2", "=A1+A1", True, "Equivalent expressions (same cell)"),
        ("=A1^2", "=A1*A1", True, "Power vs multiplication (same cell)"),
        ("=A1+B1", "=A1*B1", False, "Different operations"),
        ("=SUM(A1,B1)", "=A1+B1", True, "SUM function vs addition (same cells)"),
        ("=MAX(A1,B1)", "=MAX(A1,B1)", True, "Same MAX function"),
    ]

    passed = 0
    failed = 0

    for i, (formula1, formula2, expected, description) in enumerate(test_cases, 1):
        print(f"\nTest {i}: {description}")
        print(f"  Formula 1: {formula1}")
        print(f"  Formula 2: {formula2}")

        try:
            result, error_msg = compare_formulas(formula1, formula2, num_tests=10)

            if result == expected:
                print(
                    f"  ✓ PASSED (Result: {'Equivalent' if result else 'Not equivalent'})"
                )
                passed += 1
            else:
                print(
                    f"  ✗ FAILED (Expected: {'Equivalent' if expected else 'Not equivalent'}, "
                    f"Got: {'Equivalent' if result else 'Not equivalent'})"
                )
                if error_msg:
                    print(f"    Reason: {error_msg[:100]}...")
                failed += 1

        except Exception as e:
            print(f"  ✗ ERROR: {str(e)}")
            failed += 1

    print("\n" + "=" * 60)
    print(
        f"Test Results: {passed} passed, {failed} failed out of {len(test_cases)} total"
    )
    print("=" * 60)

    # Test the simple wrapper
    print("\n\nTesting simple wrapper function...")
    result1 = compare_formulas_simple("=A1+B1", "=B1+A1")  # Same cells, commutative
    result2 = compare_formulas_simple("=A1+B1", "=A1*B1")  # Different operations
    print(f"Simple test 1 (should be True): {result1}")
    print(f"Simple test 2 (should be False): {result2}")

    return passed == len(test_cases)


if __name__ == "__main__":
    success = run_tests()
    exit(0 if success else 1)
