#!/usr/bin/env python3
"""
Delete all OOXML files from programmatically verifiable tasks.

OOXML files are XML representations of Excel files that we no longer need.
"""

from pathlib import Path


def find_ooxml_files(base_dir: Path) -> list[Path]:
    """Find all files containing 'ooxml' in their name."""
    ooxml_files = []

    for task_dir in base_dir.iterdir():
        if task_dir.is_dir():
            for file in task_dir.iterdir():
                if file.is_file() and "ooxml" in file.name.lower():
                    ooxml_files.append(file)

    return ooxml_files


def main():
    base_dir = Path(
        "/Users/pwang/Desktop/WORK/shortcut-data/data/sources/programmatically_verifiable_tasks"
    )

    print("Searching for OOXML files...")
    ooxml_files = find_ooxml_files(base_dir)

    print(f"\nFound {len(ooxml_files)} OOXML files")
    print("=" * 80)
    print("DRY RUN - No files will be deleted")
    print("=" * 80)

    # Group by task directory
    by_task = {}
    for file in ooxml_files:
        task_name = file.parent.name
        if task_name not in by_task:
            by_task[task_name] = []
        by_task[task_name].append(file.name)

    for task_name in sorted(by_task.keys()):
        files = by_task[task_name]
        print(f"\n{task_name}:")
        for file_name in sorted(files):
            print(f"  {file_name}")

    print("\n" + "=" * 80)
    print(f"Total: {len(ooxml_files)} files will be deleted")
    print("=" * 80)
    print("\nTo delete these files, run with --execute flag")


if __name__ == "__main__":
    import sys

    base_dir = Path(
        "/Users/pwang/Desktop/WORK/shortcut-data/data/sources/programmatically_verifiable_tasks"
    )

    if "--execute" in sys.argv:
        print("Finding OOXML files...")
        ooxml_files = find_ooxml_files(base_dir)

        print(f"Deleting {len(ooxml_files)} OOXML files...\n")

        for file in ooxml_files:
            print(f"Deleting: {file.parent.name}/{file.name}")
            file.unlink()

        print(f"\n✓ Deleted {len(ooxml_files)} OOXML files!")
    else:
        main()
