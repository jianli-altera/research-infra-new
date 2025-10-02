#!/usr/bin/env python3
"""
Example Ocean Processor Script

Shows how to use the clean process(dataset, output_path) interface.

Usage:
    ocean process submit \
        --manifest my-data.jsonl \
        --script example_processor.py \
        --out gs://my-bucket/output/
"""

import json
from pathlib import Path
from typing import List, Dict, Any


def process(dataset: List[Dict[str, Any]], output_path: str) -> Dict[str, Any]:
    """
    Example processing function that demonstrates the clean interface.

    Args:
        dataset: List of records from database (same format as 'ocean db --format json')
        output_path: Directory where outputs should be written

    Returns:
        Processing results metadata
    """
    print(f"🎯 Processing {len(dataset)} records")

    # Prepare output directory
    output_dir = Path(output_path)
    output_dir.mkdir(parents=True, exist_ok=True)

    # Example: Group traces by task_id
    traces_by_task = {}
    for entry in dataset:
        task_id = entry.get("task_id", "unknown")
        if task_id not in traces_by_task:
            traces_by_task[task_id] = []
        traces_by_task[task_id].append(entry)

    print(f"📊 Found {len(traces_by_task)} unique tasks")

    # Example: Calculate statistics
    stats = {
        "total_traces": len(dataset),
        "unique_tasks": len(traces_by_task),
        "traces_per_task": {},
        "avg_scores": {},
    }

    for task_id, traces in traces_by_task.items():
        stats["traces_per_task"][task_id] = len(traces)

        # Calculate average score for this task
        scores = [
            t.get("avg_verification_score", 0)
            for t in traces
            if t.get("avg_verification_score") is not None
        ]
        if scores:
            stats["avg_scores"][task_id] = sum(scores) / len(scores)

    # Write statistics
    stats_file = output_dir / "processing_stats.json"
    with open(stats_file, "w") as f:
        json.dump(stats, f, indent=2)

    # Example: Write high-scoring traces
    high_score_file = output_dir / "high_score_traces.jsonl"
    high_score_count = 0

    with open(high_score_file, "w") as f:
        for entry in dataset:
            if entry.get("avg_verification_score", 0) >= 9:
                f.write(
                    json.dumps(
                        {
                            "trace_id": entry["trace_id"],
                            "task_id": entry.get("task_id"),
                            "score": entry.get("avg_verification_score"),
                            "agent": entry.get("agent_trace", {}).get("agent_name"),
                        }
                    )
                    + "\n"
                )
                high_score_count += 1

    print("✅ Processing complete!")
    print(f"   - Wrote statistics to {stats_file.name}")
    print(f"   - Found {high_score_count} high-scoring traces")

    return {
        "status": "success",
        "processed": len(dataset),
        "unique_tasks": len(traces_by_task),
        "high_score_traces": high_score_count,
        "output_files": ["processing_stats.json", "high_score_traces.jsonl"],
    }
