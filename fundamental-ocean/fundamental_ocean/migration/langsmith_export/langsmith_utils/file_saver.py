#!/usr/bin/env python3
"""
File saving utilities for LangSmith trace data.
"""

import json
import os
from datetime import datetime
from typing import Dict, List


def save_threads_to_files(threads: Dict[str, List[Dict]], project: str) -> str:
    """Save conversation threads to individual JSON files."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = f"data/threads_{project}_{timestamp}"

    os.makedirs(output_dir, exist_ok=True)
    print(f"📁 Created directory: {output_dir}")

    # Save each trace to its own file
    for trace_id, runs in threads.items():
        # Clean trace_id for filename (remove any problematic characters)
        safe_trace_id = trace_id.replace("/", "_").replace("\\", "_").replace(":", "_")
        trace_file = os.path.join(output_dir, f"{safe_trace_id}.json")

        with open(trace_file, "w") as f:
            json.dump(
                {"trace_id": trace_id, "turns": len(runs), "runs": runs},
                f,
                indent=2,
                default=str,
            )

        print(f"  🧵 {safe_trace_id}.json: {len(runs)} turns")

    print(f"📝 Saved {len(threads)} traces to {output_dir}/")
    return output_dir
