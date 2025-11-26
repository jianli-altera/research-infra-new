#!/usr/bin/env python3
"""
Replay execute_code traces using shortcut_sdk.

This script reads execute_code traces (output from extract_execute_code_traces.py)
and replays them by sending the code to a session's execute_code endpoint using
the shortcut_sdk WorkbookClient.

Usage:
    # Replay with default settings (localhost)
    python3 replay_execute_code_traces.py --input execute_code_traces.json

    # Replay with custom server URL
    python3 replay_execute_code_traces.py \\
        --input execute_code_traces.json \\
        --base-url http://localhost:3000/api

    # Replay with session reuse and delay between executions
    python3 replay_execute_code_traces.py \\
        --input execute_code_traces.json \\
        --reuse-session \\
        --delay 2.0

    # Replay specific traces only (by index)
    python3 replay_execute_code_traces.py \\
        --input execute_code_traces.json \\
        --trace-indices 0 1 2
"""

import argparse
import json
import time
from pathlib import Path
from typing import Any

from shortcut_sdk import WorkbookClient, WorkbookClientError


def replay_traces(
    traces: list[dict[str, Any]],
    base_url: str,
    reuse_session: bool = False,
    delay: float = 0.0,
    verbose: bool = True,
    trace_indices: list[int] | None = None,
) -> dict[str, Any]:
    """
    Replay execute_code traces.

    Args:
        traces: List of execute_code traces to replay
        base_url: Base URL of the headless server
        reuse_session: Whether to reuse the same session for all traces
        delay: Delay in seconds between executions
        verbose: Whether to print detailed output
        trace_indices: Optional list of trace indices to replay (None = all)

    Returns:
        Dictionary with replay results
    """
    results = {
        "total_traces": len(traces),
        "executed_traces": 0,
        "successful_traces": 0,
        "failed_traces": 0,
        "trace_results": [],
    }

    # Filter traces if indices specified
    if trace_indices is not None:
        traces_to_replay = [traces[i] for i in trace_indices if i < len(traces)]
        if verbose:
            print(f"Replaying {len(traces_to_replay)} selected traces (indices: {trace_indices})")
    else:
        traces_to_replay = traces
        if verbose:
            print(f"Replaying all {len(traces_to_replay)} traces")

    if reuse_session:
        # Create one session for all traces
        if verbose:
            print(f"\nCreating session at {base_url}...")

        with WorkbookClient(base_url) as client:
            if verbose:
                print(f"Session created: {client.session_id}")
                if client.server_id:
                    print(f"Server ID: {client.server_id}")

            for idx, trace in enumerate(traces_to_replay):
                result = _execute_trace(client, trace, idx, verbose)
                results["trace_results"].append(result)
                results["executed_traces"] += 1

                if result["success"]:
                    results["successful_traces"] += 1
                else:
                    results["failed_traces"] += 1

                # Delay between executions
                if delay > 0 and idx < len(traces_to_replay) - 1:
                    if verbose:
                        print(f"  Waiting {delay}s before next execution...")
                    time.sleep(delay)

    else:
        # Create new session for each trace
        for idx, trace in enumerate(traces_to_replay):
            if verbose:
                print(f"\n[Trace {idx + 1}/{len(traces_to_replay)}] Creating new session...")

            with WorkbookClient(base_url) as client:
                if verbose:
                    print(f"  Session: {client.session_id}")

                result = _execute_trace(client, trace, idx, verbose)
                results["trace_results"].append(result)
                results["executed_traces"] += 1

                if result["success"]:
                    results["successful_traces"] += 1
                else:
                    results["failed_traces"] += 1

            # Delay between executions
            if delay > 0 and idx < len(traces_to_replay) - 1:
                if verbose:
                    print(f"  Waiting {delay}s before next execution...")
                time.sleep(delay)

    return results


def _execute_trace(
    client: WorkbookClient,
    trace: dict[str, Any],
    idx: int,
    verbose: bool,
) -> dict[str, Any]:
    """Execute a single trace and return the result."""
    code = trace["code"]
    description = trace.get("description", "No description")
    turn_index = trace.get("turn_index", -1)

    if verbose:
        print(f"\n[Trace {idx}] Turn {turn_index}: {description}")
        print(f"  Code length: {len(code)} characters")

    result = {
        "trace_index": idx,
        "turn_index": turn_index,
        "description": description,
        "success": False,
        "result": None,
        "error": None,
    }

    try:
        start_time = time.time()
        execution_result = client.execute(code)
        duration_ms = int((time.time() - start_time) * 1000)

        result["success"] = True
        result["result"] = execution_result
        result["duration_ms"] = duration_ms

        if verbose:
            print(f"  ✓ Success ({duration_ms}ms)")
            if execution_result is not None:
                result_str = str(execution_result)
                if len(result_str) > 200:
                    print(f"  Result: {result_str[:200]}...")
                else:
                    print(f"  Result: {result_str}")

    except WorkbookClientError as e:
        result["error"] = str(e)
        if verbose:
            print(f"  ✗ Failed: {e}")
    except Exception as e:
        result["error"] = f"Unexpected error: {e}"
        if verbose:
            print(f"  ✗ Unexpected error: {e}")

    return result


def main():
    parser = argparse.ArgumentParser(
        description="Replay execute_code traces using shortcut_sdk",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Replay all traces with default settings
  %(prog)s --input execute_code_traces.json

  # Replay with custom server and session reuse
  %(prog)s \\
    --input execute_code_traces.json \\
    --base-url http://localhost:3000/api \\
    --reuse-session

  # Replay specific traces with delay
  %(prog)s \\
    --input execute_code_traces.json \\
    --trace-indices 0 1 2 \\
    --delay 1.5

  # Save results to file
  %(prog)s \\
    --input execute_code_traces.json \\
    --output results.json
        """,
    )

    parser.add_argument(
        "--input",
        required=True,
        help="Input execute_code traces JSON file",
    )
    parser.add_argument(
        "--base-url",
        default="http://localhost:3000/api",
        help="Base URL of the headless server (default: http://localhost:3000/api)",
    )
    parser.add_argument(
        "--reuse-session",
        action="store_true",
        help="Reuse the same session for all traces (default: create new session per trace)",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.0,
        help="Delay in seconds between executions (default: 0)",
    )
    parser.add_argument(
        "--trace-indices",
        type=int,
        nargs="+",
        help="Specific trace indices to replay (default: all traces)",
    )
    parser.add_argument(
        "--output",
        help="Optional output file to save replay results as JSON",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress verbose output",
    )

    args = parser.parse_args()

    # Read traces
    print(f"Reading traces from {args.input}...")
    with open(args.input, "r") as f:
        data = json.load(f)

    traces = data["execute_code_traces"]
    print(f"Loaded {len(traces)} traces from conversation {data['conversation_id']}")

    # Replay traces
    print(f"\nReplaying traces to {args.base_url}...")
    print(f"Mode: {'Session reuse' if args.reuse_session else 'New session per trace'}")

    results = replay_traces(
        traces=traces,
        base_url=args.base_url,
        reuse_session=args.reuse_session,
        delay=args.delay,
        verbose=not args.quiet,
        trace_indices=args.trace_indices,
    )

    # Print summary
    print(f"\n{'=' * 60}")
    print("REPLAY SUMMARY")
    print(f"{'=' * 60}")
    print(f"Total traces:      {results['total_traces']}")
    print(f"Executed traces:   {results['executed_traces']}")
    print(f"Successful traces: {results['successful_traces']}")
    print(f"Failed traces:     {results['failed_traces']}")

    if results["failed_traces"] > 0:
        print(f"\nFailed trace details:")
        for result in results["trace_results"]:
            if not result["success"]:
                print(
                    f"  - Trace {result['trace_index']} (Turn {result['turn_index']}): {result['error']}"
                )

    # Save results if requested
    if args.output:
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        with open(output_path, "w") as f:
            json.dump(results, f, indent=2)

        print(f"\n✓ Saved replay results to {output_path}")


if __name__ == "__main__":
    main()
