#!/usr/bin/env python3
"""Select benchmark tasks with multiple constraints using greedy top-K sampling."""

import json
import random
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np


def load_metadata(file_path: Path) -> dict:
    """Load the labeling metadata JSON file."""
    with open(file_path) as f:
        return json.load(f)


def load_category_weights(file_path: Path) -> dict[str, float]:
    """Load category weights from JSON."""
    with open(file_path) as f:
        return json.load(f)


def load_source_weights(file_path: Path) -> dict:
    """Load source weights from JSON."""
    with open(file_path) as f:
        return json.load(f)


def flatten_source_weights(source_weights: dict) -> dict[str, float]:
    """Flatten nested source weights structure."""
    flat_weights = {}
    for key, value in source_weights.items():
        if isinstance(value, dict):
            # Nested structure (ACRE, tts_drills, tts_tasks)
            for sub_key, sub_value in value.items():
                flat_weights[sub_key] = sub_value
        else:
            # Flat value (big_models, wsp_accounting)
            flat_weights[key] = value
    return flat_weights


def extract_source_from_task_id(
    task_id: str, source_weights_flat: dict[str, float] | None = None
) -> str:
    """Extract source template/folder name from task ID.

    Task ID format: {template_name}_run_{X}_run_{Y}__{source_folder}_{timestamp}_run_{Z}
    Examples:
      - valuation_fundamentals_drill_1_run_8_run_1__tts_drills_20251029_144105_run_1
      - GS_PLTR_run_3_run_1__big_models_modular_20251031_133159_run_1

    Strategy:
      1. Check if source folder matches source_weights keys (big_models, wsp_accounting)
      2. Otherwise, return template name (for tts_drills, tts_tasks)
    """
    # Split on __ to get folder part
    if "__" in task_id:
        parts = task_id.split("__")
        folder_part = parts[1] if len(parts) > 1 else ""

        # Check if any source weight key is in the folder name
        if source_weights_flat:
            for source_key in source_weights_flat.keys():
                if source_key.lower() in folder_part.lower():
                    return source_key

    # Fallback: extract template name from beginning
    parts = task_id.split("_run_")
    if parts:
        template_name = parts[0]
        return template_name

    return "unknown"


def load_valid_categories(domains_file: Path) -> set[str]:
    """Load valid categories from domains.json (excluding tools)."""
    with open(domains_file) as f:
        domains = json.load(f)

    valid_categories = set()
    for domain, categories in domains.items():
        if domain != "tools":
            valid_categories.update(categories)

    return valid_categories


def calculate_target_counts(weights: dict[str, float], n_tasks: int) -> dict[str, float]:
    """Calculate target counts from weights."""
    total_weight = sum(weights.values())
    return {key: (weight / total_weight) * n_tasks for key, weight in weights.items()}


def check_hard_caps(
    task_data: dict,
    task_id: str,
    category_counts: dict[str, int],
    category_targets: dict[str, float],
    source_counts: dict[str, int],
    source_targets: dict[str, float],
    valid_categories: set[str],
    source_weights_flat: dict[str, float],
    category_cap_multiplier: float = 1.5,
    source_cap_multiplier: float = 1.5,
) -> bool:
    """Check if selecting this task would violate hard caps.

    Returns True if valid (no violations), False if would violate caps.
    """
    labels = task_data.get("labels", [])
    source = extract_source_from_task_id(task_id, source_weights_flat)
    valid_labels = [label for label in labels if label in valid_categories]

    # Check category caps
    for label in valid_labels:
        target = category_targets.get(label, 0)
        current = category_counts.get(label, 0)
        cap = target * category_cap_multiplier
        if current >= cap:
            return False  # Would violate category cap

    # Check source cap
    source_target = source_targets.get(source, 0)
    source_current = source_counts.get(source, 0)
    source_cap = source_target * source_cap_multiplier
    if source_target > 0 and source_current >= source_cap:
        return False  # Would violate source cap

    return True


def calculate_task_score(
    task_id: str,
    task_data: dict,
    category_targets: dict[str, float],
    category_counts: dict[str, int],
    source_targets: dict[str, float],
    source_counts: dict[str, int],
    valid_categories: set[str],
    source_weights_flat: dict[str, float],
    difficulty_exponent: float = 2.0,
) -> float:
    """Calculate selection score considering constraints and difficulty.

    Score = difficulty^exp × category_deficit_score × source_deficit_score

    Deficit score: How much this selection helps meet targets (>1 means under-allocated)
    Multi-label normalization: Divide contribution by number of labels per task
    """
    difficulty = task_data.get("difficulty", 1)
    labels = task_data.get("labels", [])
    source = extract_source_from_task_id(task_id, source_weights_flat)

    # Filter to valid categories
    valid_labels = [label for label in labels if label in valid_categories]
    if not valid_labels:
        return 0.0

    # Difficulty component
    difficulty_score = difficulty**difficulty_exponent

    # Category deficit: average across all labels
    # Normalized by number of labels (multi-label tasks contribute fractionally)
    category_deficits = []
    num_labels = len(valid_labels)

    for label in valid_labels:
        target = category_targets.get(label, 0)
        current = category_counts.get(label, 0)
        if target > 0:
            deficit = max(0, target - current) / target  # 0 to 1
            category_deficits.append(1 + deficit)  # 1 to 2 (boosts under-allocated)
        else:
            category_deficits.append(0.5)  # Penalize zero-target categories

    # Normalize by number of labels - tasks with many labels get lower category score
    category_score = (np.mean(category_deficits) if category_deficits else 0.5) / np.sqrt(
        num_labels
    )

    # Source deficit
    source_target = source_targets.get(source, 0)
    source_current = source_counts.get(source, 0)
    if source_target > 0:
        source_deficit = max(0, source_target - source_current) / source_target
        source_score = 1 + source_deficit
    else:
        source_score = 0.1  # Heavily penalize unknown sources

    return difficulty_score * category_score * source_score


def select_tasks_greedy(
    metadata: dict,
    category_targets: dict[str, float],
    source_targets: dict[str, float],
    valid_categories: set[str],
    source_weights_flat: dict[str, float],
    n_tasks: int,
    difficulty_exponent: float = 2.0,
    top_k: int = 50,
    category_cap_multiplier: float = 1.5,
    source_cap_multiplier: float = 1.5,
    seed: int | None = None,
) -> list[str]:
    """Select tasks using greedy top-K sampling with hard caps.

    Args:
        metadata: Task metadata
        category_targets: Target counts per category
        source_targets: Target counts per source
        valid_categories: Valid category set
        n_tasks: Number of tasks to select
        difficulty_exponent: Difficulty bias
        top_k: Sample from top K candidates (higher = more randomness)
        category_cap_multiplier: Max category count = target × multiplier
        source_cap_multiplier: Max source count = target × multiplier
        seed: Random seed

    Returns:
        List of selected task IDs
    """
    if seed is not None:
        random.seed(seed)

    metadata_by_task = metadata.get("metadata_by_task", {})

    # Initialize counters
    category_counts = defaultdict(int)
    source_counts = defaultdict(int)
    selected_tasks = []
    remaining_task_ids = set(metadata_by_task.keys())

    # Filter to valid tasks (have difficulty and valid labels)
    valid_task_ids = []
    for task_id in remaining_task_ids:
        task_data = metadata_by_task[task_id]
        difficulty = task_data.get("difficulty")
        labels = task_data.get("labels", [])
        valid_labels = [l for l in labels if l in valid_categories]

        if difficulty is not None and valid_labels:
            valid_task_ids.append(task_id)

    remaining_task_ids = set(valid_task_ids)
    print(f"Found {len(remaining_task_ids)} valid tasks")

    iteration = 0
    skipped_count = 0

    while len(selected_tasks) < n_tasks and remaining_task_ids:
        iteration += 1

        # Score all remaining tasks that don't violate hard caps
        scored_tasks = []
        for task_id in remaining_task_ids:
            task_data = metadata_by_task[task_id]

            # Check hard caps first
            if not check_hard_caps(
                task_data,
                task_id,
                category_counts,
                category_targets,
                source_counts,
                source_targets,
                valid_categories,
                source_weights_flat,
                category_cap_multiplier,
                source_cap_multiplier,
            ):
                continue  # Skip tasks that would violate caps

            score = calculate_task_score(
                task_id,
                task_data,
                category_targets,
                category_counts,
                source_targets,
                source_counts,
                valid_categories,
                source_weights_flat,
                difficulty_exponent,
            )
            scored_tasks.append((score, task_id))

        if not scored_tasks:
            print(f"  Warning: No valid tasks remaining at iteration {iteration}. Stopping early.")
            break

        # Sort by score
        scored_tasks.sort(reverse=True, key=lambda x: x[0])

        # Sample from top K
        k = min(top_k, len(scored_tasks))
        top_candidates = scored_tasks[:k]
        _, selected_task_id = random.choice(top_candidates)

        # Add to selection
        selected_tasks.append(selected_task_id)
        remaining_task_ids.remove(selected_task_id)

        # Update counters
        task_data = metadata_by_task[selected_task_id]
        labels = task_data.get("labels", [])
        source = extract_source_from_task_id(selected_task_id, source_weights_flat)

        for label in labels:
            if label in valid_categories:
                category_counts[label] += 1

        source_counts[source] += 1

        if iteration % 20 == 0:
            print(f"  Selected {len(selected_tasks)}/{n_tasks} tasks...")

    print(f"✓ Selected {len(selected_tasks)} tasks")
    return selected_tasks


def analyze_selection(
    selected_tasks: list[str],
    metadata: dict,
    category_targets: dict[str, float],
    source_targets: dict[str, float],
    valid_categories: set[str],
    source_weights_flat: dict[str, float],
):
    """Analyze selected tasks."""
    metadata_by_task = metadata.get("metadata_by_task", {})

    difficulties = []
    category_counts = Counter()
    source_counts = Counter()

    for task_id in selected_tasks:
        task_data = metadata_by_task.get(task_id, {})
        difficulty = task_data.get("difficulty")
        labels = task_data.get("labels", [])
        source = extract_source_from_task_id(task_id, source_weights_flat)

        if difficulty is not None:
            difficulties.append(difficulty)

        valid_labels = [label for label in labels if label in valid_categories]
        for label in valid_labels:
            category_counts[label] += 1

        source_counts[source] += 1

    print("\n" + "=" * 60)
    print("BENCHMARK SELECTION ANALYSIS")
    print("=" * 60)

    print(f"\nSelected {len(selected_tasks)} tasks")
    print("\nDifficulty distribution:")
    for diff, count in sorted(Counter(difficulties).items()):
        pct = (count / len(difficulties)) * 100
        print(f"  Difficulty {diff}: {count} tasks ({pct:.1f}%)")

    print(f"\nMean difficulty: {sum(difficulties) / len(difficulties):.2f}")

    print("\nTop 10 categories:")
    for cat, count in category_counts.most_common(10):
        target = category_targets.get(cat, 0)
        print(f"  {cat}: {count} (target: {target:.1f})")

    print("\nTop 10 sources:")
    for source, count in source_counts.most_common(10):
        target = source_targets.get(source, 0)
        print(f"  {source}: {count} (target: {target:.1f})")

    print("=" * 60 + "\n")

    return category_counts, source_counts


def main():
    """Main selection function."""
    # Paths
    script_dir = Path(__file__).parent
    input_dir = script_dir / "input"
    output_dir = script_dir / "output"

    # Input files
    metadata_file = Path(
        "/Users/pwang/Desktop/WORK/shortcut-data/data/good_runs/2025_1030_aggregated_labeling_output/_labeling_metadata.json"
    )
    category_weights_file = input_dir / "category_weights.json"
    source_weights_file = input_dir / "source_weights_ssb_v2.json"
    domains_file = Path(__file__).parent.parent.parent / "src" / "task_labeling" / "domains.json"

    # Configuration
    N_TASKS = 300
    DIFFICULTY_EXPONENT = 2.0
    TOP_K = 50  # Sample from top 50 candidates (increased for more randomness)
    CATEGORY_CAP_MULTIPLIER = 5.0  # Max category count = target × 5.0
    SOURCE_CAP_MULTIPLIER = 10.0  # Max source count = target × 10.0 (effectively unlimited)
    SEED = 42

    print("Loading constraints...")
    category_weights = load_category_weights(category_weights_file)
    source_weights = load_source_weights(source_weights_file)
    source_weights_flat = flatten_source_weights(source_weights)
    valid_categories = load_valid_categories(domains_file)

    print(f"  {len(category_weights)} category weights")
    print(f"  {len(source_weights_flat)} source weights")

    # Calculate target counts
    category_targets = calculate_target_counts(category_weights, N_TASKS)
    source_targets = calculate_target_counts(source_weights_flat, N_TASKS)

    print(f"\nLoading metadata from: {metadata_file}")
    metadata = load_metadata(metadata_file)

    print(f"\nSelecting {N_TASKS} tasks...")
    print(f"  Difficulty exponent: {DIFFICULTY_EXPONENT}")
    print(f"  Top-K sampling: {TOP_K}")
    print(f"  Category cap multiplier: {CATEGORY_CAP_MULTIPLIER}x")
    print(f"  Source cap multiplier: {SOURCE_CAP_MULTIPLIER}x")
    print(f"  Multi-label normalization: Enabled (sqrt penalty)")
    print(f"  Random seed: {SEED}")

    selected_tasks = select_tasks_greedy(
        metadata=metadata,
        category_targets=category_targets,
        source_targets=source_targets,
        valid_categories=valid_categories,
        source_weights_flat=source_weights_flat,
        n_tasks=N_TASKS,
        difficulty_exponent=DIFFICULTY_EXPONENT,
        top_k=TOP_K,
        category_cap_multiplier=CATEGORY_CAP_MULTIPLIER,
        source_cap_multiplier=SOURCE_CAP_MULTIPLIER,
        seed=SEED,
    )

    analyze_selection(
        selected_tasks,
        metadata,
        category_targets,
        source_targets,
        valid_categories,
        source_weights_flat,
    )

    # Save selected tasks
    output_path = output_dir / "selected_benchmark_tasks_constrained.json"
    with open(output_path, "w") as f:
        json.dump({"task_ids": selected_tasks}, f, indent=2)
    print(f"\n✓ Saved selected task IDs to {output_path}")


if __name__ == "__main__":
    main()
