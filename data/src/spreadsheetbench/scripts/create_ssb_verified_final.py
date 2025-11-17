#!/usr/bin/env python3
"""Create ssb_verified_final by combining v2 and ssb, then removing CF tasks and discarded tasks."""

import csv
import json
import shutil
from pathlib import Path

# Paths
sources_dir = Path("data/sources")
ssb_v2_dir = sources_dir / "ssb_verified_v2"
ssb_dir = sources_dir / "ssb"
final_dir = sources_dir / "ssb_verified_final"
dataset_json = Path("src/spreadsheetbench/spreadsheetbench_dataset.json")
discarded_csv = Path("src/spreadsheetbench/scripts/discarded_tasks.csv")

# Load the dataset to get CF task IDs
with open(dataset_json) as f:
    dataset = json.load(f)

# Extract CF task IDs (strip "CF_" prefix to get the actual folder names)
cf_task_ids = set()
for task in dataset:
    task_id = str(task["id"])  # Convert to string in case it's an int
    if task_id.startswith("CF_"):
        # Strip "CF_" to get the folder name (e.g., "CF_357" -> "357")
        folder_name = task_id.replace("CF_", "")
        cf_task_ids.add(folder_name)

print(f"Found {len(cf_task_ids)} CF tasks to exclude from dataset")

# Load discarded tasks
discarded_task_ids = set()
with open(discarded_csv) as f:
    reader = csv.DictReader(f)
    for row in reader:
        folder_name = row["Folder Name"]
        # Strip "DISCARD_" or "Discard_" prefix (case insensitive)
        if folder_name.upper().startswith("DISCARD_"):
            task_id = folder_name[8:]  # Remove "DISCARD_" (8 characters)
            discarded_task_ids.add(task_id)

print(f"Found {len(discarded_task_ids)} discarded tasks to exclude")

# Create final directory (remove if exists)
if final_dir.exists():
    print(f"Removing existing {final_dir}")
    shutil.rmtree(final_dir)

final_dir.mkdir(parents=True)
print(f"Created {final_dir}")

# Get all tasks from v2 and ssb
v2_tasks = set(d.name for d in ssb_v2_dir.iterdir() if d.is_dir())
ssb_tasks = set(d.name for d in ssb_dir.iterdir() if d.is_dir())

print(f"\nFound {len(v2_tasks)} tasks in ssb_verified_v2")
print(f"Found {len(ssb_tasks)} tasks in ssb")

# Step 1: Copy all tasks from v2
copied_from_v2 = 0
excluded_cf_v2 = 0
excluded_discarded_v2 = 0
cf_tasks_v2 = []

for task_id in sorted(v2_tasks):
    # Check if it's a CF task (either starts with CF or matches a CF task ID)
    is_cf = task_id in cf_task_ids or task_id.startswith("CF")

    # Check if it's a discarded task
    is_discarded = task_id in discarded_task_ids

    # Skip CF tasks first (priority)
    if is_cf:
        excluded_cf_v2 += 1
        cf_tasks_v2.append(task_id)
        continue

    # Skip discarded tasks
    if is_discarded:
        excluded_discarded_v2 += 1
        continue

    src = ssb_v2_dir / task_id
    dst = final_dir / task_id
    shutil.copytree(src, dst)
    copied_from_v2 += 1

print(f"\nCopied {copied_from_v2} tasks from v2")
print(f"Excluded {excluded_cf_v2} CF tasks from v2: {cf_tasks_v2}")
print(f"Excluded {excluded_discarded_v2} discarded tasks from v2")

# Step 2: Copy tasks from ssb that are not in v2
copied_from_ssb = 0
excluded_cf_ssb = 0
excluded_discarded_ssb = 0
cf_tasks_ssb = []
skipped_in_v2 = 0

for task_id in sorted(ssb_tasks):
    # Skip if already in v2 (regardless of whether it was excluded in v2)
    if task_id in v2_tasks:
        skipped_in_v2 += 1
        continue

    # Check if it's a CF task (either starts with CF or matches a CF task ID)
    is_cf = task_id in cf_task_ids or task_id.startswith("CF")

    # Check if it's a discarded task
    is_discarded = task_id in discarded_task_ids

    # Skip CF tasks first (priority)
    if is_cf:
        excluded_cf_ssb += 1
        cf_tasks_ssb.append(task_id)
        continue

    # Skip discarded tasks
    if is_discarded:
        excluded_discarded_ssb += 1
        continue

    src = ssb_dir / task_id
    dst = final_dir / task_id
    shutil.copytree(src, dst)
    copied_from_ssb += 1

print(f"\nCopied {copied_from_ssb} tasks from ssb (not in v2)")
print(f"Skipped {skipped_in_v2} tasks from ssb (already in v2)")
print(f"Excluded {excluded_cf_ssb} CF tasks from ssb (not in v2)")
print(f"Excluded {excluded_discarded_ssb} discarded tasks from ssb (not in v2)")

# Summary
total_final = copied_from_v2 + copied_from_ssb
total_cf_excluded = excluded_cf_v2 + excluded_cf_ssb
total_discarded_excluded = excluded_discarded_v2 + excluded_discarded_ssb
total_excluded = total_cf_excluded + total_discarded_excluded

print("\n" + "=" * 60)
print("Summary:")
print("=" * 60)
print(f"Total tasks in ssb_verified_final: {total_final}")
print(f"  - From v2: {copied_from_v2}")
print(f"  - From ssb (not in v2): {copied_from_ssb}")
print("\nExclusions from unique tasks:")
print(f"  - CF tasks excluded: {total_cf_excluded}")
print(f"    • From v2: {excluded_cf_v2}")
print(f"    • From ssb (not in v2): {excluded_cf_ssb}")
print(f"  - Discarded tasks excluded: {total_discarded_excluded}")
print(f"    • From v2: {excluded_discarded_v2}")
print(f"    • From ssb (not in v2): {excluded_discarded_ssb}")
print("\nNote: CF task counts are from unique tasks in each source.")
print(
    f"v2 had {len(cf_tasks_v2)} CF tasks, ssb had {len(cf_tasks_ssb)} additional CF tasks not in v2."
)
