#!/usr/bin/env python3
"""
Extract execute_code tool calls from conversation JSON.

This script reads a conversation JSON file (output from parquet_to_json.py)
and extracts all execute_code tool calls, saving them to a separate JSON file.

Usage:
    python3 extract_execute_code_traces.py --input example.json --output execute_code_traces.json
"""

import argparse
import json
from pathlib import Path
from typing import Any


def extract_execute_code_traces(conversation: dict[str, Any]) -> dict[str, Any]:
    """
    Extract all execute_code tool calls from a conversation.

    Args:
        conversation: Conversation data from parquet_to_json

    Returns:
        Dictionary containing conversation metadata and extracted traces
    """
    traces = []

    for turn_idx, turn in enumerate(conversation["turns"]):
        # Check if this turn has tool_calls
        if "tool_calls" not in turn:
            continue

        # Iterate through all tool calls in this turn
        for tool_call in turn["tool_calls"]:
            # Only extract execute_code tool calls
            if tool_call.get("name") == "execute_code":
                trace = {
                    "turn_index": turn_idx,
                    "tool_call_id": tool_call.get("id"),
                    "code": tool_call.get("args", {}).get("code", ""),
                    "description": tool_call.get("args", {}).get("description", ""),
                }
                traces.append(trace)

    return {
        "conversation_id": conversation["conversation_id"],
        "trace_id": conversation["trace_id"],
        "num_execute_code_traces": len(traces),
        "execute_code_traces": traces,
    }


def main():
    parser = argparse.ArgumentParser(
        description="Extract execute_code traces from conversation JSON",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    parser.add_argument(
        "--input",
        required=True,
        help="Input conversation JSON file (from parquet_to_json.py)",
    )
    parser.add_argument(
        "--output",
        required=True,
        help="Output JSON file for execute_code traces",
    )

    args = parser.parse_args()

    # Read input conversation
    print(f"Reading conversation from {args.input}...")
    with open(args.input, "r") as f:
        conversation = json.load(f)

    # Extract execute_code traces
    print("Extracting execute_code traces...")
    result = extract_execute_code_traces(conversation)

    # Write output
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "w") as f:
        json.dump(result, f, indent=2)

    print(f"\n✓ Saved {result['num_execute_code_traces']} execute_code traces to {output_path}")
    print(f"  Conversation ID: {result['conversation_id']}")
    print(f"  Trace ID: {result['trace_id']}")


if __name__ == "__main__":
    main()
