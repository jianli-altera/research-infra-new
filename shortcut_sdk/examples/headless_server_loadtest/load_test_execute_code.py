#!/usr/bin/env python3
"""
Load test tool for execute_code endpoint using async concurrent sessions.

This script reads execute_code traces and replays them across multiple concurrent
sessions using asyncio for efficient parallel HTTP requests.

Usage:
    # Run 10 concurrent sessions
    python3 load_test_execute_code.py \
        --input execute_code_traces.json \
        --base-url https://shortcut-headless.fly.dev \
        --concurrent-sessions 10

    # With staggered session starts (0.5s delay between session starts)
    python3 load_test_execute_code.py \
        --input execute_code_traces.json \
        --base-url https://shortcut-headless.fly.dev \
        --concurrent-sessions 20 \
        --session-start-delay 0.5

    # Load test with specific traces and execution delay
    python3 load_test_execute_code.py \
        --input execute_code_traces.json \
        --base-url https://shortcut-headless.fly.dev \
        --concurrent-sessions 5 \
        --trace-indices 6 7 8 9 \
        --execution-delay 0.3 \
        --output load_test_results.json
"""

import argparse
import asyncio
import csv
import json
import ssl
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import aiohttp

# Import and initialize zstandard for aiohttp decompression
import zstandard as zstd

# Ensure zstandard is available to aiohttp by touching the module
_ = zstd.ZstdDecompressor()


@dataclass
class SessionResult:
    """Result from a single session's execution."""

    session_id: str
    session_index: int
    server_id: str | None
    total_traces: int
    successful_traces: int
    failed_traces: int
    total_duration_ms: int
    trace_results: list[dict[str, Any]]
    error: str | None = None
    # Detailed timing
    session_creation_ms: int = 0
    first_trace_execution_ms: int = 0
    last_trace_execution_ms: int = 0
    session_deletion_ms: int = 0
    start_timestamp: float = 0.0
    end_timestamp: float = 0.0


async def create_session(base_url: str, http_session: aiohttp.ClientSession) -> dict[str, Any]:
    """Create a new workbook session."""
    url = f"{base_url}/sessions"
    payload = {"spreadsheet_type": "spreadjs"}

    async with http_session.post(
        url, json=payload, timeout=aiohttp.ClientTimeout(total=120)
    ) as response:
        response.raise_for_status()
        data = await response.json()
        return data


async def execute_code(
    base_url: str,
    session_id: str,
    code: str,
    http_session: aiohttp.ClientSession,
    server_id: str | None = None,
) -> dict[str, Any]:
    """Execute code in a session."""
    url = f"{base_url}/sessions/{session_id}/execute_code"
    payload = {"code": code}
    headers = {}
    if server_id:
        headers["fly-force-instance-id"] = server_id

    async with http_session.post(
        url, json=payload, headers=headers, timeout=aiohttp.ClientTimeout(total=30)
    ) as response:
        response.raise_for_status()
        data = await response.json()
        return data


async def close_session(
    base_url: str,
    session_id: str,
    http_session: aiohttp.ClientSession,
    server_id: str | None = None,
):
    """Close a workbook session."""
    url = f"{base_url}/sessions/{session_id}"
    headers = {}
    if server_id:
        headers["fly-force-instance-id"] = server_id

    try:
        async with http_session.delete(
            url, headers=headers, timeout=aiohttp.ClientTimeout(total=10)
        ) as response:
            response.raise_for_status()
    except Exception:
        pass  # Best effort cleanup


async def execute_session(
    session_index: int,
    traces: list[dict[str, Any]],
    base_url: str,
    execution_delay: float,
    http_session: aiohttp.ClientSession,
    verbose: bool,
) -> SessionResult:
    """
    Execute all traces in a single session asynchronously.

    Args:
        session_index: Index of this session (for tracking)
        traces: List of traces to execute
        base_url: Base URL of the headless server
        execution_delay: Delay between individual code executions
        http_session: Shared aiohttp ClientSession
        verbose: Whether to print detailed output

    Returns:
        SessionResult with execution details
    """
    trace_results = []
    successful = 0
    failed = 0
    start_time = time.time()
    session_id = None
    server_id = None

    # Detailed timing
    session_creation_start = start_time
    session_creation_ms = 0
    first_trace_execution_ms = 0
    last_trace_execution_ms = 0
    session_deletion_ms = 0

    try:
        # Create session and time it
        session_data = await create_session(base_url, http_session)
        session_creation_end = time.time()
        session_creation_ms = int((session_creation_end - session_creation_start) * 1000)

        session_id = session_data.get("sessionId")
        server_id = session_data.get("serverId")

        if not session_id:
            raise Exception("Server did not return a session ID")

        if verbose:
            print(
                f"[Session {session_index}] Started - ID: {session_id}, Server: {server_id} (creation: {session_creation_ms}ms)"
            )

        # Execute traces
        for trace_idx, trace in enumerate(traces):
            trace_start = time.time()

            result = await _execute_trace(
                base_url=base_url,
                session_id=session_id,
                server_id=server_id,
                trace=trace,
                trace_idx=trace_idx,
                session_idx=session_index,
                http_session=http_session,
                verbose=verbose,
            )

            trace_end = time.time()
            result["trace_execution_ms"] = int((trace_end - trace_start) * 1000)
            result["trace_start_timestamp"] = trace_start
            result["trace_end_timestamp"] = trace_end

            trace_results.append(result)

            # Track first and last trace execution times
            if trace_idx == 0:
                first_trace_execution_ms = result["trace_execution_ms"]
            if trace_idx == len(traces) - 1:
                last_trace_execution_ms = result["trace_execution_ms"]

            if result["success"]:
                successful += 1
            else:
                failed += 1

            # Delay after receiving response before next request
            if execution_delay > 0 and trace_idx < len(traces) - 1:
                await asyncio.sleep(execution_delay)

        traces_end_time = time.time()

        # Clean up session and time it
        deletion_start = time.time()
        if session_id:
            await close_session(base_url, session_id, http_session, server_id)
        deletion_end = time.time()
        session_deletion_ms = int((deletion_end - deletion_start) * 1000)

        end_time = time.time()
        total_duration = int((end_time - start_time) * 1000)

        if verbose:
            print(
                f"[Session {session_index}] Completed - {successful}/{len(traces)} successful "
                f"(total: {total_duration}ms, creation: {session_creation_ms}ms, "
                f"first_trace: {first_trace_execution_ms}ms, last_trace: {last_trace_execution_ms}ms, "
                f"deletion: {session_deletion_ms}ms)"
            )

        return SessionResult(
            session_id=session_id or "UNKNOWN",
            session_index=session_index,
            server_id=server_id,
            total_traces=len(traces),
            successful_traces=successful,
            failed_traces=failed,
            total_duration_ms=total_duration,
            trace_results=trace_results,
            session_creation_ms=session_creation_ms,
            first_trace_execution_ms=first_trace_execution_ms,
            last_trace_execution_ms=last_trace_execution_ms,
            session_deletion_ms=session_deletion_ms,
            start_timestamp=start_time,
            end_timestamp=end_time,
        )

    except Exception as e:
        end_time = time.time()
        total_duration = int((end_time - start_time) * 1000)
        error_msg = f"Session failed: {e}"

        if verbose:
            print(f"[Session {session_index}] Failed - {error_msg}")

        # Clean up session on error
        if session_id:
            try:
                await close_session(base_url, session_id, http_session, server_id)
            except Exception:
                pass  # Best effort cleanup

        return SessionResult(
            session_id=session_id or "FAILED",
            session_index=session_index,
            server_id=server_id,
            total_traces=len(traces),
            successful_traces=successful,
            failed_traces=failed,
            total_duration_ms=total_duration,
            trace_results=trace_results,
            error=error_msg,
            session_creation_ms=session_creation_ms,
            first_trace_execution_ms=first_trace_execution_ms,
            last_trace_execution_ms=last_trace_execution_ms,
            session_deletion_ms=session_deletion_ms,
            start_timestamp=start_time,
            end_timestamp=end_time,
        )


async def _execute_trace(
    base_url: str,
    session_id: str,
    server_id: str | None,
    trace: dict[str, Any],
    trace_idx: int,
    session_idx: int,
    http_session: aiohttp.ClientSession,
    verbose: bool,
) -> dict[str, Any]:
    """Execute a single trace and return the result."""
    code = trace["code"]
    description = trace.get("description", "No description")

    result = {
        "trace_index": trace_idx,
        "turn_index": trace.get("turn_index", -1),
        "description": description,
        "success": False,
        "result": None,
        "error": None,
    }

    try:
        start_time = time.time()
        execution_result = await execute_code(base_url, session_id, code, http_session, server_id)
        duration_ms = int((time.time() - start_time) * 1000)

        result["success"] = execution_result.get("success", False)
        result["result"] = execution_result.get("result")
        result["duration_ms"] = duration_ms

        if not result["success"]:
            result["error"] = execution_result.get("error", "Unknown error")

        if verbose:
            status = "✓" if result["success"] else "✗"
            print(f"[Session {session_idx}] Trace {trace_idx}: {status} {duration_ms}ms")

    except Exception as e:
        result["error"] = str(e)
        if verbose:
            print(f"[Session {session_idx}] Trace {trace_idx}: ✗ {e}")

    return result


async def run_load_test(
    traces: list[dict[str, Any]],
    base_url: str,
    concurrent_sessions: int,
    session_start_delay: float = 0.0,
    execution_delay: float = 0.0,
    verbose: bool = True,
) -> dict[str, Any]:
    """
    Run load test with concurrent sessions using asyncio.

    Args:
        traces: List of traces to execute per session
        base_url: Base URL of the headless server
        concurrent_sessions: Number of concurrent sessions to run
        session_start_delay: Delay in seconds between starting each session
        execution_delay: Delay in seconds between executions within a session
        verbose: Whether to print detailed output

    Returns:
        Dictionary with aggregated load test results
    """
    if verbose:
        print(f"\n{'=' * 60}")
        print("LOAD TEST CONFIGURATION")
        print(f"{'=' * 60}")
        print(f"Target URL:           {base_url}")
        print(f"Concurrent sessions:  {concurrent_sessions}")
        print(f"Traces per session:   {len(traces)}")
        print(f"Total executions:     {concurrent_sessions * len(traces)}")
        print(f"Session start delay:  {session_start_delay}s")
        print(f"Execution delay:      {execution_delay}s")
        print(f"{'=' * 60}\n")

    start_time = time.time()

    # Create shared aiohttp session with SSL context
    ssl_context = ssl.create_default_context()
    ssl_context.check_hostname = False
    ssl_context.verify_mode = ssl.CERT_NONE

    connector = aiohttp.TCPConnector(ssl=ssl_context)

    # Configure to auto-decompress all encoding types including zstd
    async with aiohttp.ClientSession(connector=connector, auto_decompress=True) as http_session:
        # Create tasks for all sessions
        tasks = []
        for i in range(concurrent_sessions):
            # Add stagger delay if configured
            if session_start_delay > 0 and i > 0:
                await asyncio.sleep(session_start_delay)

            task = asyncio.create_task(
                execute_session(
                    session_index=i,
                    traces=traces,
                    base_url=base_url,
                    execution_delay=execution_delay,
                    http_session=http_session,
                    verbose=verbose,
                )
            )
            tasks.append(task)

        # Wait for all sessions to complete
        session_results = await asyncio.gather(*tasks, return_exceptions=True)

    # Handle any exceptions
    processed_results = []
    for result in session_results:
        if isinstance(result, Exception):
            if verbose:
                print(f"Session raised exception: {result}")
        else:
            processed_results.append(result)

    total_duration = time.time() - start_time

    # Aggregate results
    total_sessions = len(processed_results)
    successful_sessions = sum(1 for r in processed_results if r.error is None)
    failed_sessions = total_sessions - successful_sessions

    total_traces = sum(r.total_traces for r in processed_results)
    successful_traces = sum(r.successful_traces for r in processed_results)
    failed_traces = sum(r.failed_traces for r in processed_results)

    # Calculate statistics
    session_durations = [r.total_duration_ms for r in processed_results if r.error is None]
    avg_session_duration = (
        sum(session_durations) / len(session_durations) if session_durations else 0
    )
    min_session_duration = min(session_durations) if session_durations else 0
    max_session_duration = max(session_durations) if session_durations else 0

    # Calculate throughput
    traces_per_second = total_traces / total_duration if total_duration > 0 else 0

    # Server distribution
    server_distribution = {}
    for result in processed_results:
        if result.server_id:
            server_distribution[result.server_id] = server_distribution.get(result.server_id, 0) + 1

    return {
        "test_duration_seconds": round(total_duration, 2),
        "concurrent_sessions": concurrent_sessions,
        "total_sessions": total_sessions,
        "successful_sessions": successful_sessions,
        "failed_sessions": failed_sessions,
        "total_traces": total_traces,
        "successful_traces": successful_traces,
        "failed_traces": failed_traces,
        "traces_per_session": len(traces),
        "statistics": {
            "avg_session_duration_ms": round(avg_session_duration, 2),
            "min_session_duration_ms": min_session_duration,
            "max_session_duration_ms": max_session_duration,
            "traces_per_second": round(traces_per_second, 2),
        },
        "server_distribution": server_distribution,
        "session_results": [
            {
                "session_id": r.session_id,
                "session_index": r.session_index,
                "server_id": r.server_id,
                "total_traces": r.total_traces,
                "successful_traces": r.successful_traces,
                "failed_traces": r.failed_traces,
                "duration_ms": r.total_duration_ms,
                "session_creation_ms": r.session_creation_ms,
                "first_trace_execution_ms": r.first_trace_execution_ms,
                "last_trace_execution_ms": r.last_trace_execution_ms,
                "session_deletion_ms": r.session_deletion_ms,
                "start_timestamp": r.start_timestamp,
                "end_timestamp": r.end_timestamp,
                "error": r.error,
            }
            for r in processed_results
        ],
        "detailed_session_results": processed_results,  # Keep full objects for CSV export
    }


def export_session_timing_csv(session_results: list[SessionResult], output_path: Path):
    """Export per-session timing data to CSV."""
    csv_path = output_path.parent / f"{output_path.stem}_session_timing.csv"

    with open(csv_path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "session_index",
                "session_id",
                "server_id",
                "start_timestamp",
                "end_timestamp",
                "session_creation_ms",
                "first_trace_execution_ms",
                "last_trace_execution_ms",
                "session_deletion_ms",
                "total_duration_ms",
                "successful_traces",
                "failed_traces",
                "error",
            ]
        )

        for result in session_results:
            writer.writerow(
                [
                    result.session_index,
                    result.session_id,
                    result.server_id or "",
                    result.start_timestamp,
                    result.end_timestamp,
                    result.session_creation_ms,
                    result.first_trace_execution_ms,
                    result.last_trace_execution_ms,
                    result.session_deletion_ms,
                    result.total_duration_ms,
                    result.successful_traces,
                    result.failed_traces,
                    result.error or "",
                ]
            )

    return csv_path


def export_trace_timing_csv(session_results: list[SessionResult], output_path: Path):
    """Export per-trace timing data to CSV."""
    csv_path = output_path.parent / f"{output_path.stem}_trace_timing.csv"

    with open(csv_path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "session_index",
                "session_id",
                "server_id",
                "trace_index",
                "turn_index",
                "trace_start_timestamp",
                "trace_end_timestamp",
                "trace_execution_ms",
                "success",
                "description",
                "error",
            ]
        )

        for session_result in session_results:
            for trace in session_result.trace_results:
                writer.writerow(
                    [
                        session_result.session_index,
                        session_result.session_id,
                        session_result.server_id or "",
                        trace["trace_index"],
                        trace["turn_index"],
                        trace.get("trace_start_timestamp", ""),
                        trace.get("trace_end_timestamp", ""),
                        trace.get("trace_execution_ms", ""),
                        trace["success"],
                        trace["description"],
                        trace.get("error", ""),
                    ]
                )

    return csv_path


def main():
    parser = argparse.ArgumentParser(
        description="Load test execute_code endpoint with async concurrent sessions",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Run 10 concurrent sessions
  %(prog)s \\
    --input execute_code_traces.json \\
    --base-url https://shortcut-headless.fly.dev \\
    --concurrent-sessions 10

  # Run 20 sessions with staggered starts (500ms delay)
  %(prog)s \\
    --input execute_code_traces.json \\
    --base-url https://shortcut-headless.fly.dev \\
    --concurrent-sessions 20 \\
    --session-start-delay 0.5

  # Load test with specific traces
  %(prog)s \\
    --input execute_code_traces.json \\
    --base-url https://shortcut-headless.fly.dev \\
    --concurrent-sessions 5 \\
    --trace-indices 6 7 8 9 \\
    --execution-delay 0.3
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
        "--concurrent-sessions",
        type=int,
        default=1,
        help="Number of concurrent sessions to run (default: 1)",
    )
    parser.add_argument(
        "--session-start-delay",
        type=float,
        default=0.0,
        help="Delay in seconds between starting each session (default: 0)",
    )
    parser.add_argument(
        "--execution-delay",
        type=float,
        default=0.1,
        help="Delay in seconds after receiving response before sending next request (default: 0.1)",
    )
    parser.add_argument(
        "--trace-indices",
        type=int,
        nargs="+",
        help="Specific trace indices to replay (default: all traces)",
    )
    parser.add_argument(
        "--output",
        help="Optional output file to save load test results as JSON",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress verbose output",
    )

    args = parser.parse_args()

    # Read traces
    print(f"Reading traces from {args.input}...")
    with open(args.input) as f:
        data = json.load(f)

    all_traces = data["execute_code_traces"]

    # Filter traces if indices specified
    if args.trace_indices is not None:
        traces = [all_traces[i] for i in args.trace_indices if i < len(all_traces)]
        print(f"Selected {len(traces)} traces (indices: {args.trace_indices})")
    else:
        traces = all_traces
        print(f"Using all {len(traces)} traces")

    # Run load test
    results = asyncio.run(
        run_load_test(
            traces=traces,
            base_url=args.base_url,
            concurrent_sessions=args.concurrent_sessions,
            session_start_delay=args.session_start_delay,
            execution_delay=args.execution_delay,
            verbose=not args.quiet,
        )
    )

    # Print summary
    print(f"\n{'=' * 60}")
    print("LOAD TEST RESULTS")
    print(f"{'=' * 60}")
    print(f"Test duration:        {results['test_duration_seconds']}s")
    print(f"Concurrent sessions:  {results['concurrent_sessions']}")
    print(f"Successful sessions:  {results['successful_sessions']}/{results['total_sessions']}")
    print(f"Failed sessions:      {results['failed_sessions']}")
    print()
    print(f"Total traces:         {results['total_traces']}")
    print(f"Successful traces:    {results['successful_traces']}")
    print(f"Failed traces:        {results['failed_traces']}")
    print(
        f"Success rate:         {results['successful_traces'] / results['total_traces'] * 100:.1f}%"
    )
    print()
    print("Performance Metrics:")
    print(f"  Traces/second:      {results['statistics']['traces_per_second']}")
    print(f"  Avg session time:   {results['statistics']['avg_session_duration_ms']}ms")
    print(f"  Min session time:   {results['statistics']['min_session_duration_ms']}ms")
    print(f"  Max session time:   {results['statistics']['max_session_duration_ms']}ms")

    if results["server_distribution"]:
        print()
        print("Server Distribution:")
        for server_id, count in results["server_distribution"].items():
            print(f"  {server_id}: {count} sessions")

    # Save results if requested
    if args.output:
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # Export CSV files with detailed timing
        detailed_results = results.pop("detailed_session_results", [])

        if detailed_results:
            session_csv = export_session_timing_csv(detailed_results, output_path)
            trace_csv = export_trace_timing_csv(detailed_results, output_path)
            print(f"\n✓ Exported session timing CSV to {session_csv}")
            print(f"✓ Exported trace timing CSV to {trace_csv}")

        # Save JSON summary
        with open(output_path, "w") as f:
            json.dump(results, f, indent=2)

        print(f"✓ Saved load test summary to {output_path}")


if __name__ == "__main__":
    main()
