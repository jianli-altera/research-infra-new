#!/usr/bin/env python3
"""Standardize ssb_verified_final folder structure to: init.xlsx, golden.xlsx, prompt.txt"""

import shutil
from pathlib import Path

final_dir = Path("data/sources/ssb_verified_final")

# Counters
processed = 0
errors = []

for task_dir in sorted(final_dir.iterdir()):
    if not task_dir.is_dir():
        continue

    task_id = task_dir.name
    files = list(task_dir.iterdir())

    try:
        # Find init file (handle various naming patterns)
        init_files = [
            f
            for f in files
            if f.suffix == ".xlsx" and ("init" in f.name.lower() or "initial" in f.name.lower())
        ]
        if len(init_files) != 1:
            errors.append(f"{task_id}: Found {len(init_files)} init files")
            continue
        init_file = init_files[0]

        # Find golden file (prefer non-ooxml)
        golden_ooxml_files = [
            f for f in files if f.suffix == ".xlsx" and "golden_ooxml" in f.name.lower()
        ]
        golden_files = [
            f
            for f in files
            if f.suffix == ".xlsx" and "golden" in f.name.lower() and "ooxml" not in f.name.lower()
        ]

        if len(golden_files) == 1:
            golden_file = golden_files[0]
        elif len(golden_ooxml_files) == 1:
            golden_file = golden_ooxml_files[0]
        else:
            errors.append(
                f"{task_id}: Found {len(golden_files)} golden, {len(golden_ooxml_files)} golden_ooxml"
            )
            continue

        # Find prompt.txt (case insensitive)
        prompt_files = [f for f in files if f.suffix == ".txt" and "prompt" in f.name.lower()]
        if len(prompt_files) != 1:
            errors.append(f"{task_id}: Found {len(prompt_files)} prompt files")
            continue
        prompt_file = prompt_files[0]

        # Standardize names
        new_init = task_dir / "init.xlsx"
        new_golden = task_dir / "golden.xlsx"
        new_prompt = task_dir / "prompt.txt"

        # Rename files
        if init_file.name != "init.xlsx":
            init_file.rename(new_init)

        if golden_file.name != "golden.xlsx":
            golden_file.rename(new_golden)

        if prompt_file.name != "prompt.txt":
            prompt_file.rename(new_prompt)

        # Delete all other files (ooxml, annotations, diff, etc.)
        for f in task_dir.iterdir():
            if f.name not in ["init.xlsx", "golden.xlsx", "prompt.txt"]:
                if f.is_file():
                    f.unlink()
                elif f.is_dir():
                    shutil.rmtree(f)

        processed += 1

    except Exception as e:
        errors.append(f"{task_id}: {str(e)}")

# Summary
print("=" * 60)
print("Standardization Complete")
print("=" * 60)
print(f"Successfully processed: {processed} tasks")
print(f"Errors: {len(errors)}")

if errors:
    print("\nErrors encountered:")
    for error in errors[:20]:  # Show first 20 errors
        print(f"  - {error}")
    if len(errors) > 20:
        print(f"  ... and {len(errors) - 20} more errors")
