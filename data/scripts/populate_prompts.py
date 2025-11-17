"""
Script to populate prompt.txt files in aggregated folder from aggregated_labeled metadata.

Deletes all txt files in aggregated, then extracts queries from metadata.json
in aggregated_labeled task folders and writes them as prompt.txt in corresponding
aggregated folders.
"""

import json
from pathlib import Path


def main():
    aggregated_dir = Path("/Users/pwang/Desktop/WORK/shortcut-data/data/good_runs/aggregated")
    aggregated_labeled_dir = Path(
        "/Users/pwang/Desktop/WORK/shortcut-data/data/good_runs/aggregated_labeled"
    )

    # Step 1: Delete all txt files in aggregated directory
    print("Deleting all txt files in aggregated directory...")
    txt_files = list(aggregated_dir.rglob("*.txt"))
    for txt_file in txt_files:
        txt_file.unlink()
        print(f"  Deleted: {txt_file.relative_to(aggregated_dir)}")
    print(f"Deleted {len(txt_files)} txt files\n")

    # Step 2: Process aggregated_labeled tasks
    print("Processing aggregated_labeled tasks...")
    archive_dir = aggregated_labeled_dir / "Archive"

    if not archive_dir.exists():
        print(f"Error: {archive_dir} does not exist")
        return

    task_folders = [d for d in archive_dir.iterdir() if d.is_dir()]
    success_count = 0
    error_count = 0

    for task_folder in task_folders:
        metadata_file = task_folder / "metadata.json"

        if not metadata_file.exists():
            print(f"  Warning: No metadata.json in {task_folder.name}")
            error_count += 1
            continue

        # Read metadata and extract prompt
        try:
            with open(metadata_file) as f:
                metadata = json.load(f)

            prompt = metadata.get("prompt")
            if not prompt:
                print(f"  Warning: No 'prompt' field in {task_folder.name}/metadata.json")
                error_count += 1
                continue

            # Map to aggregated folder (remove _run_1 suffix)
            task_name = task_folder.name
            if task_name.endswith("_run_1"):
                aggregated_task_name = task_name[:-6]  # Remove "_run_1"
            else:
                aggregated_task_name = task_name

            aggregated_task_dir = aggregated_dir / "Archive" / aggregated_task_name

            if not aggregated_task_dir.exists():
                print(
                    f"  Warning: Corresponding aggregated folder not found: {aggregated_task_name}"
                )
                error_count += 1
                continue

            # Write prompt.txt
            prompt_file = aggregated_task_dir / "prompt.txt"
            with open(prompt_file, "w") as f:
                f.write(prompt)

            print(f"  ✓ {aggregated_task_name}")
            success_count += 1

        except Exception as e:
            print(f"  Error processing {task_folder.name}: {e}")
            error_count += 1

    print("\nComplete:")
    print(f"  Success: {success_count}")
    print(f"  Errors: {error_count}")
    print(f"  Total: {len(task_folders)}")


if __name__ == "__main__":
    main()
