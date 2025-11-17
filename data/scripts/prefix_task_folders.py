#!/usr/bin/env python3
"""
Prefix all task directories with 'v2_'.

Example:
- Agios_Trading_Analysis → v2_Agios_Trading_Analysis
- LBO_60min → v2_LBO_60min
"""

from pathlib import Path


def main():
    base_dir = Path(
        "/Users/pwang/Desktop/WORK/shortcut-data/data/sources/programmatically_verifiable_tasks"
    )

    # Find all directories
    task_dirs = [d for d in base_dir.iterdir() if d.is_dir()]

    print(f"Prefixing {len(task_dirs)} task directories with 'v2_'...")
    print("=" * 80)
    print("DRY RUN - No directories will be renamed")
    print("=" * 80)

    renames = []
    for task_dir in sorted(task_dirs):
        # Skip if already prefixed
        if task_dir.name.startswith("v2_"):
            continue

        new_name = f"v2_{task_dir.name}"
        new_path = base_dir / new_name
        renames.append((task_dir, new_path))

    # Show what will be renamed
    for old_path, new_path in renames:
        print(f"{old_path.name} → {new_path.name}")

    print("\n" + "=" * 80)
    print(f"Total: {len(renames)} directories will be renamed")
    print("=" * 80)
    print("\nTo apply these changes, run with --execute flag")


if __name__ == "__main__":
    import sys

    base_dir = Path(
        "/Users/pwang/Desktop/WORK/shortcut-data/data/sources/programmatically_verifiable_tasks"
    )

    if "--execute" in sys.argv:
        task_dirs = [d for d in base_dir.iterdir() if d.is_dir()]

        print(f"EXECUTING prefix on {len(task_dirs)} task directories...\n")

        renamed_count = 0
        for task_dir in sorted(task_dirs):
            # Skip if already prefixed
            if task_dir.name.startswith("v2_"):
                continue

            new_name = f"v2_{task_dir.name}"
            new_path = base_dir / new_name

            print(f"Renaming: {task_dir.name} → {new_name}")
            task_dir.rename(new_path)
            renamed_count += 1

        print(f"\n✓ Renamed {renamed_count} directories!")
    else:
        main()
