#!/usr/bin/env python3
"""
Update tags.txt files in programmatically verifiable tasks.

Changes all instances of "programmatically verifiable tasks" to "pv tasks v2"
"""

from pathlib import Path


def update_tags_file(tags_file: Path, dry_run: bool = True) -> dict:
    """
    Update a single tags.txt file.

    Returns dict with update info.
    """
    if not tags_file.exists():
        return {"updated": False, "reason": "file_not_found"}

    try:
        # Read current content
        current_content = tags_file.read_text()

        # Replace the tag (handles both underscore and space versions)
        new_content = current_content.replace(
            "programmatically_verifiable_tasks", "pv_tasks_v2"
        )
        new_content = new_content.replace(
            "programmatically verifiable tasks", "pv tasks v2"
        )

        # Check if anything changed
        if current_content == new_content:
            return {
                "updated": False,
                "reason": "no_change",
                "current_content": current_content.strip(),
            }

        # Apply change if not dry run
        if not dry_run:
            tags_file.write_text(new_content)

        return {
            "updated": True,
            "old_content": current_content.strip(),
            "new_content": new_content.strip(),
        }

    except Exception as e:
        return {"updated": False, "reason": "error", "error": str(e)}


def main():
    base_dir = Path(
        "/Users/pwang/Desktop/WORK/shortcut-data/data/sources/programmatically_verifiable_tasks"
    )

    # Find all task directories
    task_dirs = [d for d in base_dir.iterdir() if d.is_dir()]

    print(f"Updating tags.txt in {len(task_dirs)} task directories...")
    print("=" * 80)
    print("DRY RUN - No files will be modified")
    print("=" * 80)

    results = []
    updated_count = 0
    no_change_count = 0
    error_count = 0
    not_found_count = 0

    for task_dir in sorted(task_dirs):
        tags_file = task_dir / "tags.txt"
        result = update_tags_file(tags_file, dry_run=True)
        result["task_id"] = task_dir.name
        results.append(result)

        if result["updated"]:
            updated_count += 1
        elif result.get("reason") == "no_change":
            no_change_count += 1
        elif result.get("reason") == "file_not_found":
            not_found_count += 1
        elif result.get("reason") == "error":
            error_count += 1

    # Print changes
    print("\nTasks that will be updated:")
    for result in results:
        if result["updated"]:
            print(f"\n{result['task_id']}:")
            print(f"  Old: {result['old_content']}")
            print(f"  New: {result['new_content']}")

    # Print tasks with no changes (if any)
    if no_change_count > 0:
        print(f"\n\nTasks with no changes ({no_change_count}):")
        for result in results:
            if result.get("reason") == "no_change":
                print(f"  {result['task_id']}: {result['current_content']}")

    # Print tasks with missing tags.txt
    if not_found_count > 0:
        print(f"\n\nTasks missing tags.txt ({not_found_count}):")
        for result in results:
            if result.get("reason") == "file_not_found":
                print(f"  {result['task_id']}")

    # Print tasks with errors
    if error_count > 0:
        print(f"\n\nTasks with errors ({error_count}):")
        for result in results:
            if result.get("reason") == "error":
                print(f"  {result['task_id']}: {result['error']}")

    # Print summary
    print("\n" + "=" * 80)
    print("SUMMARY")
    print("=" * 80)
    print(f"Total tasks: {len(task_dirs)}")
    print(f"Will be updated: {updated_count}")
    print(f"No change needed: {no_change_count}")
    print(f"Missing tags.txt: {not_found_count}")
    print(f"Errors: {error_count}")
    print("=" * 80)
    print("\nTo apply these changes, run with --execute flag")


if __name__ == "__main__":
    import sys

    base_dir = Path(
        "/Users/pwang/Desktop/WORK/shortcut-data/data/sources/programmatically_verifiable_tasks"
    )

    if "--execute" in sys.argv:
        task_dirs = [d for d in base_dir.iterdir() if d.is_dir()]

        print(f"EXECUTING updates on {len(task_dirs)} task directories...\n")

        updated_count = 0
        for task_dir in sorted(task_dirs):
            tags_file = task_dir / "tags.txt"
            result = update_tags_file(tags_file, dry_run=False)

            if result["updated"]:
                updated_count += 1
                print(f"{task_dir.name}: Updated")

        print(f"\n✓ Updated {updated_count} tags.txt files!")
    else:
        main()
