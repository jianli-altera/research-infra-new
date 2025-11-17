#!/usr/bin/env python3
"""
Aggregate passing tasks from multiple runs into a single folder.
Copies all files from step5_filtered/passing_tasks/ subdirectories preserving parent folder structure.
"""

import shutil
from pathlib import Path


def aggregate_passing_tasks(
    source_dirs: list[str],
    output_dir: str,
) -> None:
    """
    Aggregate passing tasks from multiple source directories.

    Args:
        source_dirs: List of directory paths containing run folders
        output_dir: Output directory for aggregated tasks
    """
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    copied_count = 0
    skipped_count = 0

    for source_dir in source_dirs:
        source_path = Path(source_dir)

        if not source_path.exists():
            print(f"⚠️  Source directory does not exist: {source_dir}")
            continue

        # Find all step5_filtered/passing_tasks directories
        for passing_tasks_dir in source_path.rglob("step5_filtered/passing_tasks"):
            # Get the parent run folder name (e.g., acre_20251029_041633)
            parent_run_name = passing_tasks_dir.parent.parent.name
            print(f"Processing: {passing_tasks_dir} -> {parent_run_name}")

            # Copy all subdirectories (task folders) with parent name suffix
            for item_path in passing_tasks_dir.iterdir():
                # Skip hidden files like .DS_Store
                if item_path.name.startswith("."):
                    continue

                if item_path.is_dir():
                    # Create new name: taskname__parentname
                    new_name = f"{item_path.name}__{parent_run_name}"
                    dest_path = output_path / new_name

                    if dest_path.exists():
                        print(f"⚠️  Skipping duplicate: {new_name}")
                        skipped_count += 1
                        continue

                    shutil.copytree(str(item_path), str(dest_path))
                    copied_count += 1

    print(f"\n✅ Copied {copied_count} task folders to {output_dir}")
    if skipped_count > 0:
        print(f"⚠️  Skipped {skipped_count} duplicate folders")


if __name__ == "__main__":
    source_directories = [
        "data/good_runs/20251029",
        "data/good_runs/20251030",
    ]

    output_directory = "data/good_runs/2025_1030_aggregated"

    aggregate_passing_tasks(source_directories, output_directory)
