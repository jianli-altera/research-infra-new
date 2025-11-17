#!/usr/bin/env python3
"""
Standardize naming and structure for programmatically verifiable tasks.

Rules:
- Remove intermediate nested folders (flatten structure)
- Init files → init.xlsx
- Golden files → golden.xlsx
- Init OOXML files → init_ooxml.xlsx
- Golden OOXML files → golden_ooxml.xlsx
- Delete all output_colored_*.xlsx files
- Delete all golden_query.txt files
"""

import shutil
from pathlib import Path


def flatten_directory(parent_dir: Path, dry_run: bool = True):
    """
    Flatten directory structure by moving files from nested subdirectory to parent.

    Returns list of changes made.
    """
    changes = []

    # Find subdirectories
    subdirs = [d for d in parent_dir.iterdir() if d.is_dir()]

    # Should only have one subdirectory
    if len(subdirs) != 1:
        return changes

    nested_dir = subdirs[0]

    # Move all files from nested directory to parent (except golden_query.txt)
    for item in nested_dir.iterdir():
        if item.is_file():
            # Delete golden_query.txt files instead of moving them
            if item.name == "golden_query.txt":
                changes.append(("DELETE", item, None))
                if not dry_run:
                    item.unlink()
            else:
                target = parent_dir / item.name
                changes.append(("MOVE", item, target))
                if not dry_run:
                    shutil.move(str(item), str(target))

    # Remove empty nested directory
    if changes and not dry_run:
        nested_dir.rmdir()
        changes.append(("RMDIR", nested_dir, None))

    return changes


def standardize_task_directory(task_dir: Path, dry_run: bool = True):
    """Standardize file names in a task directory."""

    changes = []
    init_path = None
    golden_path = None
    init_ooxml_path = None
    golden_ooxml_path = None

    # Delete golden_query.txt files if they exist
    golden_query_file = task_dir / "golden_query.txt"
    if golden_query_file.exists():
        changes.append(("DELETE", golden_query_file, None))

    # Find all xlsx files
    xlsx_files = list(task_dir.glob("*.xlsx"))

    for file in xlsx_files:
        name_lower = file.name.lower()

        # Skip temp files
        if file.name.startswith("~$"):
            continue

        # Delete output_colored files
        if "output_colored" in name_lower:
            changes.append(("DELETE", file, None))
            continue

        # Identify OOXML files first (more specific)
        if "ooxml" in name_lower:
            if "init" in name_lower or name_lower.startswith("empty"):
                init_ooxml_path = file
            elif "golden" in name_lower or name_lower.startswith("complete"):
                golden_ooxml_path = file
        # Then identify regular init/golden files
        elif "init" in name_lower or name_lower.startswith("empty"):
            init_path = file
        elif "golden" in name_lower or name_lower.startswith("complete"):
            golden_path = file

    # Plan renames
    if init_path and init_path.name != "init.xlsx":
        target = task_dir / "init.xlsx"
        changes.append(("RENAME", init_path, target))

    if golden_path and golden_path.name != "golden.xlsx":
        target = task_dir / "golden.xlsx"
        changes.append(("RENAME", golden_path, target))

    if init_ooxml_path and init_ooxml_path.name != "init_ooxml.xlsx":
        target = task_dir / "init_ooxml.xlsx"
        changes.append(("RENAME", init_ooxml_path, target))

    if golden_ooxml_path and golden_ooxml_path.name != "golden_ooxml.xlsx":
        target = task_dir / "golden_ooxml.xlsx"
        changes.append(("RENAME", golden_ooxml_path, target))

    # Apply changes
    if not dry_run:
        for action, source, target in changes:
            if action == "DELETE":
                if source.exists():
                    print(f"  DELETE: {source.name}")
                    source.unlink()
            elif action == "RENAME":
                print(f"  RENAME: {source.name} → {target.name}")
                source.rename(target)

    return changes


def main():
    base_dir = Path(
        "/Users/pwang/Desktop/WORK/shortcut-data/data/sources/programmatically_verifiable_tasks"
    )

    # Find all parent task directories (1 level deep)
    parent_dirs = [d for d in base_dir.iterdir() if d.is_dir()]

    print(f"Found {len(parent_dirs)} parent task directories")
    print("\n" + "=" * 80)
    print("DRY RUN - No changes will be made")
    print("=" * 80 + "\n")

    total_changes = 0
    dirs_with_changes = 0

    for parent_dir in sorted(parent_dirs):
        # First, flatten the directory structure
        flatten_changes = flatten_directory(parent_dir, dry_run=True)

        # After flattening, the task files will be in parent_dir
        # So we standardize names in parent_dir
        standardize_changes = standardize_task_directory(parent_dir, dry_run=True)

        all_changes = flatten_changes + standardize_changes

        if all_changes:
            dirs_with_changes += 1
            total_changes += len(all_changes)
            print(f"\n{parent_dir.name}:")
            for action, source, target in all_changes:
                if action == "DELETE":
                    print(f"  DELETE: {source.name}")
                elif action == "RENAME":
                    print(f"  RENAME: {source.name} → {target.name}")
                elif action == "MOVE":
                    print(f"  MOVE: {source.relative_to(parent_dir)} → {target.name}")
                elif action == "RMDIR":
                    print(f"  RMDIR: {source.name}/")

    print("\n" + "=" * 80)
    print(f"Summary: {total_changes} changes in {dirs_with_changes} directories")
    print("=" * 80)
    print("\nTo apply these changes, run with --execute flag")


if __name__ == "__main__":
    import sys

    if "--execute" in sys.argv:
        base_dir = Path(
            "/Users/pwang/Desktop/WORK/shortcut-data/data/sources/programmatically_verifiable_tasks"
        )
        parent_dirs = [d for d in base_dir.iterdir() if d.is_dir()]

        print(f"EXECUTING changes on {len(parent_dirs)} parent directories...\n")

        for parent_dir in sorted(parent_dirs):
            # First flatten
            flatten_changes = flatten_directory(parent_dir, dry_run=False)

            # Then standardize names
            standardize_changes = standardize_task_directory(parent_dir, dry_run=False)

            all_changes = flatten_changes + standardize_changes

            if all_changes:
                print(f"\n{parent_dir.name}:")

        print("\n✓ Done!")
    else:
        main()
