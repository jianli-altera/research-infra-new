#!/usr/bin/env python3
"""
Validate programmatically verifiable tasks.

Checks that each task has:
- tags.txt
- prompt.txt
- init.xlsx
- golden.xlsx

Also reports:
- How many tasks have PDF files
- Any missing required files
"""

from collections import defaultdict
from pathlib import Path


def validate_task(task_dir: Path) -> dict:
    """
    Validate a single task directory.

    Returns dict with validation results.
    """
    result = {
        "task_id": task_dir.name,
        "has_tags": (task_dir / "tags.txt").exists(),
        "has_prompt": (task_dir / "prompt.txt").exists(),
        "has_init": (task_dir / "init.xlsx").exists(),
        "has_golden": (task_dir / "golden.xlsx").exists(),
        "pdf_files": list(task_dir.glob("*.pdf")),
        "has_pdf": len(list(task_dir.glob("*.pdf"))) > 0,
    }

    result["is_valid"] = all(
        [result["has_tags"], result["has_prompt"], result["has_init"], result["has_golden"]]
    )

    return result


def main():
    base_dir = Path(
        "/Users/pwang/Desktop/WORK/shortcut-data/data/sources/programmatically_verifiable_tasks"
    )

    # Find all task directories (1 level deep)
    task_dirs = [d for d in base_dir.iterdir() if d.is_dir()]

    print(f"Validating {len(task_dirs)} task directories...")
    print("=" * 80)

    results = []
    for task_dir in sorted(task_dirs):
        result = validate_task(task_dir)
        results.append(result)

    # Calculate statistics
    valid_count = sum(1 for r in results if r["is_valid"])
    invalid_count = len(results) - valid_count
    tasks_with_pdf = sum(1 for r in results if r["has_pdf"])

    missing_stats = defaultdict(int)
    for r in results:
        if not r["has_tags"]:
            missing_stats["tags.txt"] += 1
        if not r["has_prompt"]:
            missing_stats["prompt.txt"] += 1
        if not r["has_init"]:
            missing_stats["init.xlsx"] += 1
        if not r["has_golden"]:
            missing_stats["golden.xlsx"] += 1

    # Print summary
    print("\n" + "=" * 80)
    print("VALIDATION SUMMARY")
    print("=" * 80)
    print(f"Total tasks: {len(results)}")
    print(f"Valid tasks: {valid_count}")
    print(f"Invalid tasks: {invalid_count}")
    print(f"Tasks with PDF files: {tasks_with_pdf}")
    print()

    if missing_stats:
        print("Missing files:")
        for file_name, count in sorted(missing_stats.items()):
            print(f"  {file_name}: {count} tasks missing")
        print()

    # Print invalid tasks
    if invalid_count > 0:
        print("=" * 80)
        print("INVALID TASKS")
        print("=" * 80)

        for result in results:
            if not result["is_valid"]:
                missing = []
                if not result["has_tags"]:
                    missing.append("tags.txt")
                if not result["has_prompt"]:
                    missing.append("prompt.txt")
                if not result["has_init"]:
                    missing.append("init.xlsx")
                if not result["has_golden"]:
                    missing.append("golden.xlsx")

                print(f"\n{result['task_id']}:")
                print(f"  Missing: {', '.join(missing)}")

    # Print tasks with PDFs
    if tasks_with_pdf > 0:
        print("\n" + "=" * 80)
        print(f"TASKS WITH PDF FILES ({tasks_with_pdf} tasks)")
        print("=" * 80)

        for result in results:
            if result["has_pdf"]:
                pdf_names = [pdf.name for pdf in result["pdf_files"]]
                print(f"\n{result['task_id']}:")
                print(f"  PDFs: {', '.join(pdf_names)}")

    print("\n" + "=" * 80)


if __name__ == "__main__":
    main()
