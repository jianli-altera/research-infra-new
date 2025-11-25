#!/usr/bin/env python3
"""
Read and inspect Parquet files from LangSmith exports.

Usage:
    ./read_parquet.py <parquet_file> [options]

Examples:
    # Show summary
    ./read_parquet.py trace.parquet --summary

    # Show first 5 LLM runs
    ./read_parquet.py trace.parquet --limit 5

    # Show specific run by ID
    ./read_parquet.py trace.parquet --run-id abc123

    # Show only tool calls
    ./read_parquet.py trace.parquet --only-tools --limit 3

    # Export to JSON
    ./read_parquet.py trace.parquet --limit 10 --output runs.json
"""

import argparse
import json
import sys

import pandas as pd


def print_summary(df):
    """Print summary statistics of the Parquet file."""
    print(f"\n{'=' * 80}")
    print("PARQUET FILE SUMMARY")
    print(f"{'=' * 80}")
    print(f"Total rows: {len(df)}")
    print("\nRun types:")
    print(df["run_type"].value_counts().to_string())

    if "status" in df.columns:
        print("\nRun status:")
        print(df["status"].value_counts().to_string())

    # LLM runs
    llm_runs = df[df["run_type"] == "llm"]
    if len(llm_runs) > 0:
        print(f"\nLLM Runs: {len(llm_runs)}")
        if "total_tokens" in llm_runs.columns:
            print(f"  Avg tokens: {llm_runs['total_tokens'].mean():.0f}")
        if "total_cost" in llm_runs.columns:
            print(f"  Avg cost: ${llm_runs['total_cost'].mean():.4f}")

    print(f"\nColumns ({len(df.columns)}):")
    for col in df.columns:
        print(f"  - {col}")
    print()


def format_run(run, show_full=False):
    """Format a run for display."""
    print(f"\n{'─' * 80}")
    print(f"Run ID: {run['id']}")
    print(f"Type: {run['run_type']}")
    print(f"Status: {run.get('status', 'N/A')}")
    if "name" in run:
        print(f"Name: {run['name']}")

    # Parse inputs
    try:
        inputs = (
            json.loads(run["inputs"])
            if isinstance(run["inputs"], str)
            else run["inputs"]
        )
        print(f"\n{'─' * 40}")
        print("INPUTS:")

        if isinstance(inputs, dict) and "messages" in inputs:
            messages = inputs["messages"]
            print(f"  Messages: {len(messages) if isinstance(messages, list) else 1}")

            if show_full and isinstance(messages, list):
                for i, msg in enumerate(messages[:3]):  # Show first 3
                    if isinstance(msg, dict) and "kwargs" in msg:
                        role = "unknown"
                        msg_type = msg.get("id", [])
                        if isinstance(msg_type, list) and len(msg_type) > 0:
                            msg_class = msg_type[-1]
                            if "System" in msg_class:
                                role = "system"
                            elif "Human" in msg_class or "User" in msg_class:
                                role = "user"

                        content = msg["kwargs"].get("content", "")
                        if isinstance(content, str):
                            preview = content[:100].replace("\n", " ")
                            print(f"\n  Message {i + 1} ({role}):")
                            print(f"    {preview}...")
        else:
            preview = str(inputs)[:200]
            print(f"  {preview}...")
    except Exception as e:
        print(f"  Error parsing inputs: {e}")

    # Parse outputs
    try:
        outputs = (
            json.loads(run["outputs"])
            if isinstance(run["outputs"], str)
            else run["outputs"]
        )
        print(f"\n{'─' * 40}")
        print("OUTPUTS:")

        if isinstance(outputs, dict) and "generations" in outputs:
            gens = outputs["generations"]
            if isinstance(gens, list) and len(gens) > 0:
                gen = gens[0][0] if isinstance(gens[0], list) else gens[0]

                if "message" in gen and "kwargs" in gen["message"]:
                    content = gen["message"]["kwargs"].get("content", [])

                    if isinstance(content, list):
                        print(f"  Content parts: {len(content)}")

                        for i, part in enumerate(content):
                            if isinstance(part, dict):
                                part_type = part.get("type", "unknown")
                                print(f"\n  Part {i + 1}: {part_type}")

                                if part_type == "text":
                                    text = part.get("text", "")
                                    preview = text[:100].replace("\n", " ")
                                    print(f"    {preview}...")

                                elif part_type == "tool_use":
                                    print(f"    Tool: {part.get('name', 'N/A')}")
                                    print(f"    ID: {part.get('id', 'N/A')}")

                                    # Check for input
                                    tool_input = part.get("input", {})
                                    partial_json = part.get("partial_json", "")

                                    if tool_input:
                                        print(
                                            f"    Input keys: {list(tool_input.keys())}"
                                        )
                                        if show_full:
                                            print(
                                                f"    Input: {json.dumps(tool_input, indent=6)}"
                                            )
                                    elif partial_json:
                                        print("    Has partial_json: Yes")
                                        if show_full:
                                            try:
                                                parsed = json.loads(partial_json)
                                                print(
                                                    f"    Parsed keys: {list(parsed.keys())}"
                                                )
                                                print(
                                                    f"    Parsed: {json.dumps(parsed, indent=6)}"
                                                )
                                            except:
                                                print(
                                                    f"    Partial JSON (raw): {partial_json[:200]}..."
                                                )
                                    else:
                                        print("    ⚠️  No input or partial_json!")

                    elif isinstance(content, str):
                        preview = content[:150].replace("\n", " ")
                        print(f"  Text: {preview}...")
        else:
            preview = str(outputs)[:200]
            print(f"  {preview}...")

    except Exception as e:
        print(f"  Error parsing outputs: {e}")

    # Metadata
    if show_full:
        print(f"\n{'─' * 40}")
        print("METADATA:")
        if "total_tokens" in run:
            print(f"  Total tokens: {run['total_tokens']}")
        if "prompt_tokens" in run:
            print(f"  Prompt tokens: {run['prompt_tokens']}")
        if "completion_tokens" in run:
            print(f"  Completion tokens: {run['completion_tokens']}")
        if "total_cost" in run:
            print(f"  Total cost: ${run['total_cost']:.4f}")
        if "start_time" in run:
            print(f"  Start time: {run['start_time']}")


def has_tool_calls(run):
    """Check if run has tool calls."""
    try:
        outputs = (
            json.loads(run["outputs"])
            if isinstance(run["outputs"], str)
            else run["outputs"]
        )

        if isinstance(outputs, dict) and "generations" in outputs:
            gens = outputs["generations"]
            if isinstance(gens, list) and len(gens) > 0:
                gen = gens[0][0] if isinstance(gens[0], list) else gens[0]

                if "message" in gen and "kwargs" in gen["message"]:
                    content = gen["message"]["kwargs"].get("content", [])

                    if isinstance(content, list):
                        return any(
                            isinstance(part, dict) and part.get("type") == "tool_use"
                            for part in content
                        )
    except:
        pass

    return False


def main():
    parser = argparse.ArgumentParser(
        description="Read and inspect Parquet files from LangSmith exports"
    )
    parser.add_argument("parquet_file", help="Path to Parquet file")
    parser.add_argument(
        "-s", "--summary", action="store_true", help="Show summary only"
    )
    parser.add_argument(
        "-l", "--limit", type=int, help="Limit number of runs to display"
    )
    parser.add_argument("-f", "--full", action="store_true", help="Show full details")
    parser.add_argument("--run-id", help="Show specific run by ID")
    parser.add_argument("--run-type", help="Filter by run type (e.g., 'llm')")
    parser.add_argument(
        "--only-tools", action="store_true", help="Only show runs with tool calls"
    )
    parser.add_argument("-o", "--output", help="Export to JSON file")

    args = parser.parse_args()

    # Load Parquet file
    try:
        df = pd.read_parquet(args.parquet_file)
    except FileNotFoundError:
        print(f"Error: File not found: {args.parquet_file}", file=sys.stderr)
        return 1
    except Exception as e:
        print(f"Error reading Parquet file: {e}", file=sys.stderr)
        return 1

    print(f"\nLoaded: {args.parquet_file}")
    print(f"Rows: {len(df)}")

    # Show summary
    if args.summary:
        print_summary(df)
        return 0

    # Filter by run type
    if args.run_type:
        df = df[df["run_type"] == args.run_type]
        print(f"Filtered to {args.run_type}: {len(df)} rows")

    # Filter by run ID
    if args.run_id:
        df = df[df["id"] == args.run_id]
        if len(df) == 0:
            print(f"Error: Run ID not found: {args.run_id}", file=sys.stderr)
            return 1

    # Filter by tool calls
    if args.only_tools:
        original_len = len(df)
        df = df[df.apply(has_tool_calls, axis=1)]
        print(f"Filtered to runs with tool calls: {len(df)}/{original_len}")

    # Limit results
    if args.limit:
        df = df.head(args.limit)

    # Parse JSON fields
    df["parsed_inputs"] = df["inputs"].apply(
        lambda x: json.loads(x) if isinstance(x, str) else x
    )
    df["parsed_outputs"] = df["outputs"].apply(
        lambda x: json.loads(x) if isinstance(x, str) else x
    )

    # Export to JSON
    if args.output:
        output_data = []
        for idx, run in df.iterrows():
            output_data.append(
                {
                    "id": run["id"],
                    "run_type": run["run_type"],
                    "status": run.get("status", "N/A"),
                    "inputs": run["parsed_inputs"],
                    "outputs": run["parsed_outputs"],
                    "metadata": {
                        "total_tokens": int(run["total_tokens"])
                        if pd.notna(run.get("total_tokens"))
                        else None,
                        "total_cost": float(run["total_cost"])
                        if pd.notna(run.get("total_cost"))
                        else None,
                        "start_time": str(run["start_time"])
                        if pd.notna(run.get("start_time"))
                        else None,
                    },
                }
            )

        with open(args.output, "w") as f:
            json.dump(output_data, f, indent=2)

        print(f"\n✅ Exported {len(output_data)} runs to {args.output}")
        return 0

    # Display runs
    print(f"\nShowing {len(df)} run(s):\n")

    for idx, run in df.iterrows():
        format_run(run, show_full=args.full)

    print(f"\n{'─' * 80}\n")

    if not args.limit and len(df) > 10:
        print(f"Showing all {len(df)} runs. Use --limit to show fewer.")

    return 0


if __name__ == "__main__":
    exit(main())
