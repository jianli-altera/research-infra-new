#!/usr/bin/env python3
"""
Script to process new format graph_io JSON files and generate notebooks/conversations for each trace_id
using final_sft_data_generator.py

New format: Directory containing individual JSON files, each with:
- trace_id: unique identifier
- turns: number of turns
- runs: array of execution steps with node_name, start_time, inputs, outputs, etc.
"""

import json
import os
import tempfile
import sys
import argparse
import multiprocessing as mp
from concurrent.futures import ProcessPoolExecutor, as_completed
from typing import Dict, List, Tuple, Optional
import threading
import glob

# Import the generator functions from final_sft_data_generator
from fundamental_ocean.processing.scripts.orchestrator_processor.final_sft_data_generator import (
    generate_notebook_and_conversation,
)

# Thread-safe print lock
print_lock = threading.Lock()


def safe_print(*args, **kwargs):
    """Thread-safe print function"""
    with print_lock:
        print(*args, **kwargs)


def convert_new_format_to_expected_format(trace_data: Dict) -> List[Dict]:
    """
    Convert new format to the expected format for final_sft_data_generator

    New format structure:
    {
        "trace_id": "uuid",
        "turns": int,
        "runs": [
            {
                "node_name": "agent",
                "start_time": "timestamp",
                "inputs": {...},
                "outputs": {...},
                ...
            }
        ]
    }

    Expected format: List of dicts with "name" field (converted from "node_name")
    """
    converted_trace = []

    # Extract runs from the new format
    runs = trace_data.get("runs", [])

    for i, run in enumerate(runs):
        converted_entry = run.copy()

        # Convert node_name to name if it exists
        if "node_name" in converted_entry:
            converted_entry["name"] = converted_entry.pop("node_name")

        # Ensure we have a name field (fallback)
        if "name" not in converted_entry:
            converted_entry["name"] = "unknown"

        # Add step number if not present
        if "step" not in converted_entry:
            converted_entry["step"] = i + 1

        converted_trace.append(converted_entry)

    return converted_trace


def process_single_trace_id(
    trace_id: str,
    trace_data: Dict,
    graph_file: str,
    auto_generated_file: str,
    output_dir: str,
) -> Tuple[str, bool, str]:
    """
    Process a single trace_id - designed to be called by multiprocessing workers

    Args:
        trace_id: str
        trace_data: Dict
        graph_file: str
        auto_generated_file: str
        output_dir: str

    Returns:
        Tuple of (trace_id, success, error_message)
    """

    try:
        # Convert format from new format to expected format
        converted_trace = convert_new_format_to_expected_format(trace_data)

        # Create a temporary file for this trace
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False
        ) as temp_file:
            json.dump(converted_trace, temp_file, indent=2)
            temp_trace_file = temp_file.name

        try:
            # Generate notebook and conversation using the existing function
            notebook_data, conversation_data = generate_notebook_and_conversation(
                temp_trace_file, graph_file, auto_generated_file
            )

            # Generate output filenames
            notebook_file = os.path.join(
                output_dir, "notebook", f"notebook_{trace_id}.ipynb"
            )
            conversation_file = os.path.join(
                output_dir, "conversation", f"conversation_{trace_id}.json"
            )

            os.makedirs(os.path.dirname(notebook_file), exist_ok=True)
            os.makedirs(os.path.dirname(conversation_file), exist_ok=True)

            # Write notebook file
            with open(notebook_file, "w") as f:
                json.dump(notebook_data, f, indent=2)

            # Write conversation file
            with open(conversation_file, "w") as f:
                json.dump(conversation_data, f, indent=2)

            return (trace_id, True, "")

        finally:
            # Clean up temporary file
            if os.path.exists(temp_trace_file):
                os.unlink(temp_trace_file)

    except Exception as e:
        return (trace_id, False, str(e))


def load_trace_data_from_json(json_path: str) -> Dict[str, Dict]:
    """
    Load trace data from a single JSON file containing multiple agent executions

    Args:
        json_path: Path to the JSON file

    Returns:
        Dictionary mapping trace_id to trace data (in same format as load_trace_data_from_directory)
    """
    with open(json_path, "r", encoding="utf-8") as f:
        content = f.read()

    # Clean any problematic control characters while preserving valid unicode
    trace_data = {}
    import re

    # Remove control characters except for newlines, tabs, and carriage returns
    content = re.sub(r"[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]", "", content)
    try:
        agent_executions = json.loads(content)
        for agent_execution in agent_executions:
            # Extract trace_id from the data
            agent_trace = agent_execution.get("agent_trace", {})
            trace_id = agent_trace.get("trace_id")

            if trace_id and "langgraph_trace" in agent_trace:
                # Store the langgraph_trace data in the same format as directory loading
                # The langgraph_trace should contain the runs, turns, etc.
                trace_data[trace_id] = agent_trace.get("langgraph_trace")

    except Exception as e:
        print(f"❌ Error loading {json_path}: {e}")

    return trace_data


def load_trace_data_from_directory(directory_path: str) -> Dict[str, Dict]:
    """
    Load all trace data from a directory containing individual JSON files

    Args:
        directory_path: Path to directory containing JSON files

    Returns:
        Dictionary mapping trace_id to trace data
    """
    trace_data = {}

    # Find all JSON files in the directory
    json_pattern = os.path.join(directory_path, "*.json")
    json_files = glob.glob(json_pattern)

    print(f"📁 Found {len(json_files)} JSON files in directory: {directory_path}")

    for json_file in json_files:
        try:
            with open(json_file, "r", encoding="utf-8") as f:
                content = f.read()

            # Clean any problematic control characters while preserving valid unicode
            import re

            # Remove control characters except for newlines, tabs, and carriage returns
            content = re.sub(r"[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]", "", content)

            data = json.loads(content)

            # Extract trace_id from the data
            trace_id = data.get("trace_id")
            if not trace_id:
                # Fallback: use filename without extension
                trace_id = os.path.splitext(os.path.basename(json_file))[0]
                print(
                    f"⚠️  No trace_id found in {json_file}, using filename: {trace_id}"
                )

            trace_data[trace_id] = data

        except json.JSONDecodeError as e:
            print(f"❌ JSON parsing error in {json_file}: {e}")
            print("🔧 Attempting to fix JSON with more aggressive cleaning...")
            # More aggressive cleaning - remove all non-printable characters except basic whitespace
            content = re.sub(r"[^\x20-\x7E\x0A\x0D\x09\u0080-\uFFFF]", "", content)
            try:
                data = json.loads(content)
                trace_id = data.get(
                    "trace_id", os.path.splitext(os.path.basename(json_file))[0]
                )
                trace_data[trace_id] = data
            except json.JSONDecodeError as e2:
                print(f"❌ Still failing after cleaning {json_file}: {e2}")
                continue
        except Exception as e:
            print(f"❌ Error loading {json_file}: {e}")
            continue

    return trace_data


def process_graph_io_data_v2(
    data_path: str,
    graph_file: str,
    auto_generated_file: str,
    output_dir: str,
    max_workers: Optional[int] = None,
):
    """
    Process the new format graph_io data and generate notebook/conversation files for each trace_id

    Args:
        data_path: Path to either a directory containing individual JSON files or a single JSON file
        graph_file: Path to the graph.py file for analysis
        output_dir: Directory to save the generated files
        max_workers: Maximum number of worker processes (None for CPU count)
    """

    # Create output directory if it doesn't exist
    os.makedirs(output_dir, exist_ok=True)

    # Check if data_path is a directory or file
    if os.path.isdir(data_path):
        # Load the trace data from directory
        print(f"📖 Loading trace data from directory: {data_path}")
        trace_data = load_trace_data_from_directory(data_path)
    elif os.path.isfile(data_path):
        # Load the trace data from JSON file
        print(f"📖 Loading trace data from JSON file: {data_path}")
        trace_data = load_trace_data_from_json(data_path)
    else:
        print(f"❌ Error: Path does not exist: {data_path}")
        return

    if not trace_data:
        print("❌ No valid trace data found")
        return

    print(f"✅ Found {len(trace_data)} trace_ids to process")

    # Set default max_workers if not specified
    if max_workers is None:
        max_workers = min(mp.cpu_count(), len(trace_data))

    print(f"🔧 Using {max_workers} worker processes")

    successful_runs = 0
    failed_runs = 0

    # Prepare arguments for multiprocessing
    process_args = [
        (trace_id, data, graph_file, auto_generated_file, output_dir)
        for trace_id, data in trace_data.items()
    ]

    # Process trace_ids in parallel
    total_runs = len(process_args)
    completed_runs = 0

    with ProcessPoolExecutor(max_workers=max_workers) as executor:
        # Submit all tasks
        future_to_trace_id = {
            executor.submit(
                process_single_trace_id, args[0], args[1], args[2], args[3], args[4]
            ): args[0]
            for args in process_args
        }

        # Process completed tasks
        for future in as_completed(future_to_trace_id):
            trace_id = future_to_trace_id[future]
            completed_runs += 1

            try:
                trace_id_result, success, error_msg = future.result()

                if success:
                    safe_print(
                        f"✅ [{completed_runs}/{total_runs}] Completed trace_id: {trace_id}"
                    )
                    successful_runs += 1
                else:
                    safe_print(
                        f"❌ [{completed_runs}/{total_runs}] Failed trace_id {trace_id}: {error_msg}"
                    )
                    failed_runs += 1

            except Exception as e:
                safe_print(
                    f"❌ [{completed_runs}/{total_runs}] Exception processing trace_id {trace_id}: {e}"
                )
                failed_runs += 1

    # Print summary
    print("\n📊 Processing Summary:")
    print(f"✅ Successful: {successful_runs}")
    print(f"❌ Failed: {failed_runs}")
    print(f"📁 Output directory: {output_dir}")

    if successful_runs > 0:
        print("\n🔧 Generated files contain:")
        print("• Jupyter notebooks with executable code cells")
        print("• Conversation JSON files with role-based structure")
        print(
            "• Dynamic extraction of user queries, file uploads, and workbook summaries"
        )
        print("• Real function names from graph.py")
        print("• Official LangGraph channel usage")


def main():
    """Main function with command line argument parsing"""
    parser = argparse.ArgumentParser(
        description="Process new format graph_io JSON files and generate notebooks/conversations for each trace_id"
    )
    parser.add_argument(
        "--data-path",
        default="/home/tianhangzhu/gcs_view/home/tianhangzhu/tianhang_scripts/longcut/threads_longcut-benchmark_20250929_163815/threads_longcut-benchmark_20250929_163815",
        help="Path to either a directory containing individual JSON files or a single JSON file with trace data",
    )
    parser.add_argument(
        "--graph-file",
        default="/Users/melissadu/altera/longcut/agent/graph.py",
        help="Path to the graph.py file for analysis",
    )
    parser.add_argument(
        "--auto-generated-file",
        default="/Users/melissadu/altera/longcut/agent/auto_generated_script.py",
        help="Path to the auto_generated_script.py file for analysis",
    )
    parser.add_argument(
        "--output-dir",
        default="/home/tianhangzhu/gcs_view/home/tianhangzhu/tianhang_scripts/longcut/output_data_dir_new_format",
        help="Directory to save the generated files",
    )
    parser.add_argument(
        "--max-workers",
        type=int,
        default=None,
        help="Maximum number of worker processes (default: CPU count)",
    )

    args = parser.parse_args()

    print("🚀 Starting new format graph_io data processing...")
    print(f"📥 Data path: {args.data_path}")
    print(f"📋 Graph file: {args.graph_file}")
    print(f"📤 Output directory: {args.output_dir}")
    print(f"🔧 Max workers: {args.max_workers or 'auto (CPU count)'}")

    # Verify input path exists
    if not os.path.exists(args.data_path):
        print(f"❌ Error: Data path not found: {args.data_path}")
        sys.exit(1)

    if not os.path.exists(args.graph_file):
        print(f"❌ Error: Graph file not found: {args.graph_file}")
        sys.exit(1)

    # Process the data
    process_graph_io_data_v2(
        args.data_path,
        args.graph_file,
        args.auto_generated_file,
        args.output_dir,
        args.max_workers,
    )

    print("\n🎉 Processing complete!")


if __name__ == "__main__":
    main()
