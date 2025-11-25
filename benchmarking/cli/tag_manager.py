#!/usr/bin/env python3
"""
CSV-based tag management system for benchmark tests.

Maintains a bidirectional sync between database tags and a CSV file where:
- Columns: task_id, user_query, tag1, tag2, tag3, ...
- Values: "1" if test has that tag, empty otherwise

Usage:
    # upload tags from tags.csv to benchmark db
    BENCHMARK_API_KEY=your_api_key uv run python bg_agent/cli/benchmark_cli/tag_manager.py upload new_tags.csv

    # download tags into tags.csv
    BENCHMARK_API_KEY=your_api_key uv run python bg_agent/cli/benchmark_cli/tag_manager.py download
"""

import argparse
import csv
import os
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, List

import requests

MODAL_BASE_URL = "https://shortcut-staging--shortcut-runner-benchmark-api.modal.run"
CSV_FILENAME = "tags.csv"
BATCH_SIZE = 10  # Number of concurrent updates per batch


class TagCSVManager:
    """Manages bidirectional sync between database tags and CSV files"""

    def __init__(self, api_key: str | None = None):
        self.api_url = MODAL_BASE_URL.rstrip("/")
        self.headers = {}
        if api_key:
            # Support both JWT tokens (Bearer) and API keys (ApiKey)
            if api_key.startswith("ey"):  # JWT tokens typically start with "ey"
                self.headers["Authorization"] = f"Bearer {api_key}"
            else:
                self.headers["Authorization"] = f"ApiKey {api_key}"

    def _fetch_tests(self) -> List[Dict]:
        """Fetch all test cases from the API"""
        try:
            response = requests.get(f"{self.api_url}/tests", headers=self.headers)
            response.raise_for_status()
            return response.json()
        except Exception as e:
            print(f"❌ Error fetching tests: {e}")
            sys.exit(1)

    def _fetch_tags(self) -> List[str]:
        """Fetch all unique tags from the API"""
        try:
            response = requests.get(f"{self.api_url}/tags", headers=self.headers)
            response.raise_for_status()
            return sorted(response.json())
        except Exception as e:
            print(f"❌ Error fetching tags: {e}")
            sys.exit(1)

    def _update_test_tags(self, task_id: str, tags: List[str]) -> bool:
        """Set (replace) tags for a specific test via API"""
        try:
            # Use dedicated set-test-tags endpoint with JSON body
            # This properly handles empty lists (to clear all tags)
            response = requests.put(
                f"{self.api_url}/set-test-tags/{task_id}",
                json={"tags": tags},
                headers=self.headers,
            )
            response.raise_for_status()
            return True
        except Exception as e:
            print(f"❌ Error setting tags for test '{task_id}': {e}")
            return False

    def download_into_csv(self, output_file: str) -> None:
        """
        Download all tests and their tags to a CSV file.

        CSV Format:
            task_id,user_query,tag1,tag2,tag3,...
            test_1,Query text,1,,1,...
            test_2,Another query,,1,,...
        """
        print(f"📤 Exporting tags to {output_file}...")

        # Fetch data from API
        tests = self._fetch_tests()
        all_tags = self._fetch_tags()

        if not tests:
            print("⚠️  No tests found in database")
            return

        print(f"✅ Found {len(tests)} tests and {len(all_tags)} unique tags")

        # Write CSV
        try:
            with open(output_file, "w", newline="", encoding="utf-8") as f:
                # Create header: task_id, user_query, then all tags
                fieldnames = ["task_id", "user_query"] + all_tags
                writer = csv.DictWriter(f, fieldnames=fieldnames)

                writer.writeheader()

                # Write each test
                for test in tests:
                    task_id = test.get("task_id", "")
                    user_query = test.get("user_query", "")
                    test_tags = set(test.get("tags", []))

                    # Build row
                    row = {
                        "task_id": task_id,
                        "user_query": user_query,
                    }

                    # Set "1" for tags this test has, empty otherwise
                    for tag in all_tags:
                        row[tag] = "1" if tag in test_tags else ""

                    writer.writerow(row)

            print(f"✅ Successfully downloaded to {output_file}")

        except Exception as e:
            print(f"❌ Error writing CSV: {e}")
            sys.exit(1)

    def upload_from_csv(self, input_file: str) -> None:
        """
        Upload tags from CSV into benchmark database.

        Reads the CSV file and updates each test's tags in the database
        based on which columns have "1" values. Only updates tests where
        tags have actually changed.
        """
        print(f"📥 downloading tags from {input_file}...")

        # Fetch current database state
        print("📡 Fetching current database state...")
        current_tests = self._fetch_tests()
        current_tags_map = {
            test.get("task_id"): set(test.get("tags", [])) for test in current_tests
        }
        print(f"✅ Found {len(current_tests)} tests in database")

        # Read CSV
        try:
            with open(input_file, "r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                rows = list(reader)

                if not rows:
                    print("⚠️  CSV file is empty")
                    return

                # Extract tag columns (everything except task_id and user_query)
                fieldnames = reader.fieldnames or []
                if "task_id" not in fieldnames or "user_query" not in fieldnames:
                    print("❌ Error: CSV must have 'task_id' and 'user_query' columns")
                    sys.exit(1)

                tag_columns = [
                    col for col in fieldnames if col not in ["task_id", "user_query"]
                ]

                print(
                    f"✅ Found {len(rows)} tests and {len(tag_columns)} tag columns in CSV"
                )

        except FileNotFoundError:
            print(f"❌ Error: File '{input_file}' not found")
            sys.exit(1)
        except Exception as e:
            print(f"❌ Error reading CSV: {e}")
            sys.exit(1)

        # Calculate diff and collect updates to perform
        updates_to_perform = []
        skipped_count = 0

        for i, row in enumerate(rows, 1):
            task_id = row.get("task_id", "").strip()

            if not task_id:
                print(f"⚠️  Skipping row {i}: missing task_id")
                continue

            # Determine which tags are set (value == "1")
            csv_tags = set(
                tag
                for tag in tag_columns
                if row.get(tag, "").strip() in ["1", "x", "X"]
            )

            # Get current tags from database
            current_tags = current_tags_map.get(task_id, set())

            # Calculate diff
            if csv_tags == current_tags:
                # No changes needed
                skipped_count += 1
                continue

            added_tags = csv_tags - current_tags
            removed_tags = current_tags - csv_tags

            # Build diff string for display
            diff_str = []
            if added_tags:
                diff_str.append(f"+{','.join(sorted(added_tags))}")
            if removed_tags:
                diff_str.append(f"-{','.join(sorted(removed_tags))}")

            updates_to_perform.append(
                {
                    "index": i,
                    "task_id": task_id,
                    "tags": list(csv_tags),
                    "diff_str": " ".join(diff_str),
                }
            )

        if not updates_to_perform:
            print(
                f"\n✅ Upload complete: 0 updated, {skipped_count} unchanged, 0 failed"
            )
            return

        print(
            f"\n📤 Processing {len(updates_to_perform)} updates in batches of {BATCH_SIZE}...\n"
        )

        # Process updates in batches with concurrent requests
        success_count = 0
        fail_count = 0

        def update_single_test(update_info):
            """Update a single test and return result"""
            task_id = update_info["task_id"]
            tags = update_info["tags"]
            diff_str = update_info["diff_str"]
            index = update_info["index"]

            print(
                f"[{index}/{len(rows)}] Updating '{task_id}' ({diff_str})...",
                end=" ",
                flush=True,
            )

            try:
                if self._update_test_tags(task_id, tags):
                    print("✅")
                    return True
                else:
                    print("❌")
                    return False
            except Exception as e:
                print(f"❌ {e}")
                return False

        # Process in batches of BATCH_SIZE
        for batch_start in range(0, len(updates_to_perform), BATCH_SIZE):
            batch = updates_to_perform[batch_start : batch_start + BATCH_SIZE]

            with ThreadPoolExecutor(max_workers=len(batch)) as executor:
                futures = {
                    executor.submit(update_single_test, update): update
                    for update in batch
                }

                for future in as_completed(futures):
                    if future.result():
                        success_count += 1
                    else:
                        fail_count += 1

        print(
            f"\n✅ Upload complete: {success_count} updated, {skipped_count} unchanged, {fail_count} failed"
        )


def main():
    parser = argparse.ArgumentParser(
        description="CSV-based tag management for benchmark tests",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # download tags into tags.csv
  %(prog)s download

  # Upload tags from tags.csv to benchmark db
  %(prog)s upload
        """,
    )

    subparsers = parser.add_subparsers(dest="command", help="Command to execute")

    # upload command
    upload_parser = subparsers.add_parser(
        "upload", help="upload tags from tags.csv to benchmark db"
    )
    upload_parser.add_argument(
        "input_file",
        nargs="?",
        help="CSV file to upload",
        default=CSV_FILENAME,
    )

    # download command
    subparsers.add_parser("download", help="download tags into tags.csv")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(1)

    # Get API key from environment
    api_key = os.getenv("BENCHMARK_API_KEY")
    if not api_key:
        print(
            "⚠️  Warning: BENCHMARK_API_KEY environment variable not set. Authentication may fail."
        )

    # Create manager
    manager = TagCSVManager(api_key=api_key)

    # Execute command
    if args.command == "download":
        manager.download_into_csv(CSV_FILENAME)
    elif args.command == "upload":
        response = input(
            "This will overwrite all test definitions in the database with the content of your CSV file.\nAre you sure you want to continue? (y/n) "
        )
        if response.lower() != "y" and response.lower() != "yes":
            sys.exit(1)
        manager.upload_from_csv(args.input_file)


if __name__ == "__main__":
    main()
