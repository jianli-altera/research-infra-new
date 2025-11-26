#!/usr/bin/env python3
"""
Analyze raw Parquet data to see what's in tool_use structures.
"""

import glob
import json
import sys
from pathlib import Path

import pandas as pd

# Check if we have local parquet files
temp_dirs = list(Path("/tmp").glob("langsmith_traces_*"))

if not temp_dirs:
    print("No temporary parquet directories found in /tmp")
    print(
        "Please run the batch conversion script first, or provide a path to parquet files"
    )
    sys.exit(1)

# Use the most recent one
temp_dir = max(temp_dirs, key=lambda p: p.stat().st_mtime)
parquet_files = list(temp_dir.rglob("*.parquet"))

if not parquet_files:
    print(f"No parquet files found in {temp_dir}")
    sys.exit(1)

print(f"Found {len(parquet_files)} Parquet files in {temp_dir}")
print("=" * 80)

# Read first parquet file
df = pd.read_parquet(parquet_files[0])
llm_runs = df[df["run_type"] == "llm"]

print(f"Total LLM runs in first file: {len(llm_runs)}")
print()

# Parse and inspect first few runs
for idx, run in llm_runs.head(5).iterrows():
    print(f"\nRun {idx}:")
    print("-" * 80)

    # Parse outputs
    try:
        outputs = (
            json.loads(run["outputs"])
            if isinstance(run["outputs"], str)
            else run["outputs"]
        )

        if "generations" in outputs:
            gens = outputs["generations"]
            if isinstance(gens, list) and len(gens) > 0:
                gen_group = gens[0]
                if isinstance(gen_group, list) and len(gen_group) > 0:
                    gen = gen_group[0]
                    if "message" in gen:
                        msg = gen["message"]
                        if "kwargs" in msg and "content" in msg["kwargs"]:
                            content = msg["kwargs"]["content"]

                            if isinstance(content, list):
                                print("Content is a list with items:")
                                for i, item in enumerate(content):
                                    if isinstance(item, dict):
                                        print(f"\n  Item {i}:")
                                        print(f"    Type: {item.get('type', 'N/A')}")

                                        if item.get("type") == "tool_use":
                                            print(
                                                f"    Tool name: {item.get('name', 'N/A')}"
                                            )
                                            print(
                                                f"    Keys in item: {list(item.keys())}"
                                            )

                                            # Check for input field
                                            if "input" in item:
                                                print(f"    'input' field exists:")
                                                print(
                                                    f"      Type: {type(item['input'])}"
                                                )
                                                print(f"      Value: {item['input']}")
                                            else:
                                                print(f"    'input' field MISSING!")
                                                print(
                                                    f"    Full item: {json.dumps(item, indent=6)}"
                                                )

                                            # Check for other potential field names
                                            for field in [
                                                "arguments",
                                                "args",
                                                "params",
                                                "parameters",
                                                "tool_input",
                                            ]:
                                                if field in item:
                                                    print(
                                                        f"    Found '{field}' field: {item[field]}"
                                                    )

                            elif isinstance(content, str):
                                print(f"Content is string: {content[:200]}")
    except Exception as e:
        print(f"Error: {e}")
        import traceback

        traceback.print_exc()

print("\n" + "=" * 80)
