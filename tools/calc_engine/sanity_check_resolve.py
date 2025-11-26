#!/usr/bin/env python3
"""
Simple sanity check: Upload golden -> calculate() -> download -> compare.
Validates that recalculation produces identical results.

Usage:
    python sanity_check_resolve.py --init <init_file> --golden <golden_file> --output <output_file>
"""

import os
import sys

from benchmarking.programmatic_verification.verifier_definitions.verifier_accuracy import (
    verify,
)
from shortcut_sdk import WorkbookClientConfig

# Configuration
HEADLESS_SERVER = "https://fairies-dev--spreadsheet-session-api-session-api.modal.run/"
TEST_INIT = "/Users/flint/Downloads/funky_dcf/init.xlsx"
TEST_GOLDEN = "/Users/flint/Downloads/funky_dcf/golden.xlsx"  # this should be a corrupted (uncalculated) xlsx
TEST_OUTPUT = "/Users/flint/Downloads/funky_dcf/output_20251114_173120.xlsx"


def main():
    print("=" * 60)
    print("SANITY CHECK: Compare OLD vs NEW Golden")
    print("=" * 60)

    # Verify files exist
    for path, name in [
        (TEST_INIT, "init"),
        (TEST_GOLDEN, "golden"),
        (TEST_OUTPUT, "output"),
    ]:
        if not os.path.exists(path):
            print(f"Error: {name} not found at {path}")
            sys.exit(1)

    print("\nFiles:")
    print(f"  Init:   {TEST_INIT}")
    print(f"  Golden: {TEST_GOLDEN}")
    print(f"  Output: {TEST_OUTPUT}")

    # Step 1: Verify with ORIGINAL golden
    print("\n" + "=" * 60)
    print("1. Baseline verification (init vs OLD golden vs output)")
    print("=" * 60)

    baseline_score = verify(
        input_path=TEST_INIT,
        golden_path=TEST_GOLDEN,
        agent_path=TEST_OUTPUT,
        color_output=False,
    )
    print(f"Baseline score: {baseline_score}")

    # Step 2: Generate NEW golden by calculating from init
    print("\n" + "=" * 60)
    print("2. Generate NEW golden (init -> calculate())")
    print("=" * 60)

    config = WorkbookClientConfig(base_url=HEADLESS_SERVER, spreadsheet_type="spreadjs")

    # Save new golden in same directory as the test files
    output_dir = os.path.dirname(TEST_GOLDEN)
    new_golden = os.path.join(output_dir, "new_golden_calculated1.xlsx")

    with config.create_client() as client:
        print(f"   Session: {client.session_id}")
        client.upload_file(TEST_GOLDEN)
        print("   Running calculate()...")
        client.execute("""
        async function execute(): Promise<void> {
  const restoreWorkbookState = () => {
          workbook.originalWorkbook.resumeCalcService(shouldRecalcAllFormulas);
          workbook.originalWorkbook.calculate(CalculationType.minimal);
          workbook.originalWorkbook.resumeEvent();
          workbook.originalWorkbook.resumePaint();
          workbook.originalWorkbook.repaint();
          workbook.originalWorkbook.options.calculationMode = GC.Spread.Sheets.CalculationMode.auto;
          restoreConsole();
        };
    restoreWorkbookState();
    workbook.calculate();
    }
        """)

        client.download_file(new_golden)
        print(f"   New golden saved to: {new_golden}")

    # Step 3: Verify with NEW golden
    print("\n" + "=" * 60)
    print("3. New verification (init vs NEW golden vs output)")
    print("=" * 60)

    new_score = verify(
        input_path=TEST_INIT,
        golden_path=new_golden,
        agent_path=TEST_OUTPUT,
        color_output=False,
    )
    print(f"New score: {new_score}")

    # Results
    print("\n" + "=" * 60)
    print("RESULTS")
    print("=" * 60)
    print(f"Baseline score (OLD golden): {baseline_score}")
    print(f"New score (NEW golden):      {new_score}")
    print(f"\nNew golden file saved to: {new_golden}")

    if baseline_score is not None and new_score is not None:
        diff = new_score - baseline_score
        print(f"Difference:                  {diff:+.4f}")

        if new_score >= baseline_score:
            print("\n✓ PASS - New golden maintains or improves verification")
        else:
            print(f"\n⚠ WARNING - New golden is worse by {abs(diff):.4f}")
    else:
        print("\n⚠ One or both scores returned None")


if __name__ == "__main__":
    main()
