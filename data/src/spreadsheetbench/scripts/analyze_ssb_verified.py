"""
Analyze SSB verified results and compare against original SSB benchmark.

Provides:
- Performance statistics (average scores, pass rates, distribution)
- Per-run analysis
- Prompt modification analysis (checksum comparison)
"""

import hashlib
from pathlib import Path

import pandas as pd

# Configuration
SCORES_PATH = Path("data/sources/ssb_verified/_ssb_verified_scores.csv")
VERIFIED_DIR = Path("data/sources/ssb_verified")
SSB_DIR = Path("data/sources/ssb/ssb")


def compute_prompt_checksum(task_dir: Path) -> str | None:
    """Compute MD5 checksum of prompt.txt in task directory."""
    prompt_path = task_dir / "prompt.txt"
    if not prompt_path.exists():
        return None

    with open(prompt_path, "rb") as f:
        return hashlib.md5(f.read()).hexdigest()


def get_task_ids(directory: Path) -> set[str]:
    """Get all task IDs (subdirectories) in a directory."""
    if not directory.exists():
        return set()

    return {
        item.name
        for item in directory.iterdir()
        if item.is_dir() and not item.name.startswith("_")
    }


def analyze_scores(scores_path: Path) -> dict:
    """Analyze scores CSV and return task counts by success rate."""
    df = pd.read_csv(scores_path)

    # Count tasks by success rate
    score_counts = df["average"].value_counts().sort_index(ascending=False)
    tasks_no_scores = df["average"].isna().sum()

    return {
        "score_counts": score_counts,
        "tasks_no_scores": tasks_no_scores,
    }


def compare_prompts(verified_dir: Path, ssb_dir: Path) -> dict:
    """Compare prompts between verified and original SSB using checksums."""
    verified_tasks = get_task_ids(verified_dir)
    ssb_tasks = get_task_ids(ssb_dir)

    # Task set comparison
    tasks_in_both = verified_tasks & ssb_tasks
    tasks_only_verified = verified_tasks - ssb_tasks
    tasks_only_ssb = ssb_tasks - verified_tasks

    # Prompt comparison for tasks in both
    identical_prompts = 0
    modified_prompts = 0
    missing_prompts = 0
    modified_tasks = []

    for task_id in sorted(tasks_in_both):
        verified_checksum = compute_prompt_checksum(verified_dir / task_id)
        ssb_checksum = compute_prompt_checksum(ssb_dir / task_id)

        if verified_checksum is None or ssb_checksum is None:
            missing_prompts += 1
        elif verified_checksum == ssb_checksum:
            identical_prompts += 1
        else:
            modified_prompts += 1
            modified_tasks.append(task_id)

    return {
        "verified_tasks": len(verified_tasks),
        "ssb_tasks": len(ssb_tasks),
        "tasks_in_both": len(tasks_in_both),
        "tasks_only_verified": len(tasks_only_verified),
        "tasks_only_ssb": len(tasks_only_ssb),
        "identical_prompts": identical_prompts,
        "modified_prompts": modified_prompts,
        "missing_prompts": missing_prompts,
        "modified_tasks": modified_tasks,
    }


def print_analysis(scores_stats: dict, prompt_stats: dict):
    """Print task counts by success rate and modification analysis."""
    print("Task counts by success rate:")
    for score, count in scores_stats["score_counts"].items():
        print(f"{score:.2f}: {count}")
    if scores_stats["tasks_no_scores"] > 0:
        print(f"No scores: {scores_stats['tasks_no_scores']}")

    print("\nTask modifications (compared to original SSB):")
    print(f"Total verified tasks: {prompt_stats['verified_tasks']}")
    print(f"Identical prompts: {prompt_stats['identical_prompts']}")
    print(f"Modified prompts: {prompt_stats['modified_prompts']}")
    print(f"Tasks deleted from SSB: {prompt_stats['tasks_only_ssb']}")


def main():
    # Validate inputs
    if not SCORES_PATH.exists():
        print(f"Error: Scores file not found: {SCORES_PATH}")
        return 1

    if not VERIFIED_DIR.exists():
        print(f"Error: Verified directory not found: {VERIFIED_DIR}")
        return 1

    if not SSB_DIR.exists():
        print(f"Error: SSB directory not found: {SSB_DIR}")
        return 1

    # Perform analysis
    scores_stats = analyze_scores(SCORES_PATH)
    prompt_stats = compare_prompts(VERIFIED_DIR, SSB_DIR)

    # Print results
    print_analysis(scores_stats, prompt_stats)

    return 0


if __name__ == "__main__":
    exit(main())
