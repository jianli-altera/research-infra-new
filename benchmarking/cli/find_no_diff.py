"""
Find tests where verifier fails on golden files

Usage:
    python find_no_diff.py --tag train --limit 100 --workers 10

- No tags will include ALL tests
- No limit will process ALL tests which fit the criteria
- Increase batch size to process more tests at once (default: 20)
"""

import argparse
import csv
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, List, Optional

import requests

from benchmarking.deployment.modal_constants import BENCHMARK_SERVICE, VERIFICATION_API
from benchmarking.deployment.modal_utils import get_modal_url

TEST_API_URL = get_modal_url(BENCHMARK_SERVICE, "benchmark-api")
VERIFY_API_URL = get_modal_url(VERIFICATION_API, "verification-api")


def get_tests(
    tags: Optional[List[str]] = None, limit: Optional[int] = None
) -> List[Dict]:
    """Fetch test cases from the API, optionally filtered by tags and limited."""
    try:
        if tags:
            # Use /benchmark/tasks endpoint with tag filtering and pagination
            all_tests = []
            page = 1
            page_size = 500  # API max page size

            while True:
                params = [("page", page), ("page_size", page_size)] + [
                    ("tags", tag) for tag in tags
                ]
                response = requests.get(
                    f"{TEST_API_URL}/benchmark/tasks", params=params
                )
                response.raise_for_status()
                data = response.json()

                tests = data.get("tests", [])
                all_tests.extend(tests)

                # Check if there are more pages
                pagination = data.get("pagination", {})
                has_next = pagination.get("has_next", False)

                print(
                    f"  Fetched page {page}: {len(tests)} tests (total so far: {len(all_tests)})"
                )

                if not has_next or (limit and len(all_tests) >= limit):
                    break

                page += 1

            # Apply limit if specified
            if limit:
                all_tests = all_tests[:limit]

            tag_str = ", ".join(tags)
            print(f"✓ Fetched {len(all_tests)} tests with tags: {tag_str}")
            return all_tests
        else:
            # Use /tests endpoint for all tests
            response = requests.get(f"{TEST_API_URL}/tests")
            response.raise_for_status()
            tests = response.json()
            if limit:
                tests = tests[:limit]
            print(f"✓ Fetched {len(tests)} tests from API")
            return tests
    except Exception as e:
        print(f"✗ Error fetching tests: {e}")
        return []


def verify_test(test: Dict) -> Dict:
    """
    Verify a test by calling /learning/verify with the golden file as output.

    Returns verification response data including score, success, error, etc.
    """
    task_id = test.get("task_id")
    reference_file = test.get("reference_file")

    if not reference_file:
        return {
            "task_id": task_id,
            "score": 0.0,
            "expected_score": 10.0,
            "verification_type": "N/A",
            "success": False,
            "error": "Missing reference_file (golden file)",
            "reference_file": None,
            "tags": test.get("tags", []),
        }

    # Build verification request payload
    payload = {
        "output_file": reference_file,
        "task_id": task_id,
        "summarize": False,  # Avoid expensive AI summaries
    }

    try:
        response = requests.post(
            f"{VERIFY_API_URL}/learning/verify",
            json=payload,
            timeout=1800,
        )
        response.raise_for_status()
        result = response.json()

        # Extract verification data
        return {
            "task_id": task_id,
            "score": result.get("score", 0.0),
            "expected_score": 10.0,
            "verification_type": result.get("verification_type", "unknown"),
            "success": result.get("success", False),
            "error": result.get("error"),
            "reference_file": reference_file,
            "tags": test.get("tags", []),
        }
    except Exception as e:
        return {
            "task_id": task_id,
            "score": 0.0,
            "expected_score": 10.0,
            "verification_type": "error",
            "success": False,
            "error": str(e),
            "reference_file": reference_file,
            "tags": test.get("tags", []),
        }


def main():
    """Main function to process all tests and save failed verifications to CSV."""
    parser = argparse.ArgumentParser(
        description="Find tests where verifier fails on golden files"
    )
    parser.add_argument("--limit", type=int, help="Limit number of tests to process")
    parser.add_argument(
        "--tag", action="append", help="Filter by tag (can be repeated)"
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=20,
        help="Number of parallel workers (default: 20)",
    )
    args = parser.parse_args()

    print("=" * 60)
    print("Finding tests where verifier doesn't return perfect score")
    print("=" * 60)

    tests = get_tests(tags=args.tag, limit=args.limit)
    if not tests:
        print("No tests to process. Exiting.")
        return

    # Open CSV file for writing before starting verification
    csv_filename = "failed_verifications.csv"
    csvfile = open(csv_filename, "w", newline="", encoding="utf-8")
    fieldnames = [
        "task_id",
        "score",
        "expected_score",
        "verification_type",
        "success",
        "error",
        "reference_file",
        "tags",
    ]
    writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
    writer.writeheader()
    csvfile.flush()  # Ensure header is written to disk

    failed_tests = []
    processed_count = 0
    print(f"\nProcessing {len(tests)} tests with {args.workers} parallel workers...")

    try:
        # Process all tests with continuous worker pool
        with ThreadPoolExecutor(max_workers=args.workers) as executor:
            future_to_test = {
                executor.submit(verify_test, test): test for test in tests
            }

            for idx, future in enumerate(as_completed(future_to_test), 1):
                test = future_to_test[future]
                task_id = test.get("task_id", "unknown")
                result = future.result()
                processed_count = idx

                # Check if verification failed (score != 10.0 or success != True)
                if not result["success"] or result["score"] != 10.0:
                    failed_tests.append(result)

                    # Write to CSV immediately
                    result_copy = result.copy()
                    result_copy["tags"] = ", ".join(result_copy.get("tags", []))
                    writer.writerow(result_copy)
                    csvfile.flush()  # Force write to disk

                    print(
                        f"  [{idx}/{len(tests)}] {task_id}: ✗ FAILED (score: {result['score']}, error: {result.get('error', 'N/A')})"
                    )
                else:
                    print(f"  [{idx}/{len(tests)}] {task_id}: ✓ OK")

    except KeyboardInterrupt:
        print("\n\n⚠️  Interrupted by user! Saving collected data...")
    finally:
        csvfile.close()
        print(f"\n{'=' * 60}")
        print(f"Results: {len(failed_tests)} failed out of {processed_count} processed")
        print(f"✓ Saved to '{csv_filename}'")
        print(f"{'=' * 60}")


if __name__ == "__main__":
    main()
