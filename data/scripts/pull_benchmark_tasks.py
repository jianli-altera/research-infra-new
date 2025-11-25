"""
Pull benchmark task folders and combine data from multiple sources.

This script:
1. Reads task IDs from selected_benchmark_tasks_constrained.json
2. Extracts original init.xlsx and golden.xlsx from aggregated/Archive.zip
3. Extracts prompt from aggregated_labeled/{task_id}/metadata.json
4. Combines all files into data/sources/pv_public_v1/
"""

import json
import shutil
import zipfile
from pathlib import Path


def main():
    # Paths
    script_dir = Path(__file__).parent
    repo_root = script_dir.parent
    tasks_json = script_dir / "label/output/selected_benchmark_tasks_constrained.json"

    # Source directories
    aggregated_zip = repo_root / "data/good_runs/aggregated/Archive.zip"
    aggregated_labeled_dir = repo_root / "data/good_runs/aggregated_labeled"

    # Output directory
    output_dir = repo_root / "data/sources/pv_public_v1"
    output_dir.mkdir(parents=True, exist_ok=True)

    # Load task IDs
    with open(tasks_json) as f:
        data = json.load(f)
        task_ids = data["task_ids"]

    print(f"Processing {len(task_ids)} tasks...")

    # Extract all tasks from aggregated zip first
    temp_extract_dir = output_dir / "_temp_extract"
    temp_extract_dir.mkdir(parents=True, exist_ok=True)

    print("Extracting aggregated archive...")
    with zipfile.ZipFile(aggregated_zip, "r") as zf:
        zf.extractall(temp_extract_dir)

    # Process tasks
    copied_count = 0
    failed_count = 0

    for task_id in task_ids:
        # Find the base task name (without the final _run_1 suffix)
        # Example: "oip_coupon_deftax_run_14_run_1__wsp_accounting_20251029_025655_run_1"
        # Base name in aggregated: "oip_coupon_deftax_run_14_run_1__wsp_accounting_20251029_025655"

        # Try to find matching directory in temp extract
        # The aggregated archive has tasks without the final _run_1 suffix
        base_task_name = task_id.rsplit("_run_", 1)[0]  # Remove final _run_1

        # Look for the task in extracted files
        extracted_task_dir = temp_extract_dir / base_task_name

        if not extracted_task_dir.exists():
            print(f"  ✗ Task not found in aggregated: {task_id}")
            failed_count += 1
            continue

        # Get metadata from aggregated_labeled
        labeled_task_dir = aggregated_labeled_dir / task_id
        metadata_file = labeled_task_dir / "metadata.json"

        if not metadata_file.exists():
            print(f"  ✗ Metadata not found: {task_id}")
            failed_count += 1
            continue

        # Read metadata
        with open(metadata_file) as f:
            metadata = json.load(f)

        # Create output task directory
        dest_task_dir = output_dir / task_id
        dest_task_dir.mkdir(parents=True, exist_ok=True)

        # Copy files from aggregated (init.xlsx, golden.xlsx, golden_data_only.xlsx)
        try:
            # Copy init.xlsx
            init_file = extracted_task_dir / "init.xlsx"
            if init_file.exists():
                shutil.copy(init_file, dest_task_dir / "init.xlsx")

            # Copy golden.xlsx
            golden_file = extracted_task_dir / "golden.xlsx"
            if golden_file.exists():
                shutil.copy(golden_file, dest_task_dir / "golden.xlsx")

            # Copy golden_data_only.xlsx
            golden_data_only = extracted_task_dir / "golden_data_only.xlsx"
            if golden_data_only.exists():
                shutil.copy(golden_data_only, dest_task_dir / "golden_data_only.xlsx")

            # Copy query.txt if exists
            query_file = extracted_task_dir / "query.txt"
            if query_file.exists():
                shutil.copy(query_file, dest_task_dir / "query.txt")

            # Save metadata
            with open(dest_task_dir / "metadata.json", "w") as f:
                json.dump(metadata, f, indent=2)

            copied_count += 1
            print(f"  ✓ Copied: {task_id}")

        except Exception as e:
            print(f"  ✗ Error copying {task_id}: {e}")
            failed_count += 1

    # Cleanup temp directory
    print("Cleaning up temporary files...")
    shutil.rmtree(temp_extract_dir)

    print(f"\n{'=' * 60}")
    print("Summary:")
    print(f"  Total tasks: {len(task_ids)}")
    print(f"  Copied: {copied_count}")
    print(f"  Failed: {failed_count}")
    print(f"  Output directory: {output_dir}")
    print(f"{'=' * 60}")


if __name__ == "__main__":
    main()
