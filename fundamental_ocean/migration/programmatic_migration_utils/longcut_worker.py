"""
Worker functions for parallel longcut benchmark processing.
"""

import threading
import time
from threading import Lock
from typing import Any, Dict, List, Optional, Tuple

from fundamental_ocean.core.ocean import Ocean
from fundamental_ocean.migration.programmatic_migration_utils import (
    db_utils,
    gcs_benchmark_utils,
)
from fundamental_ocean.models import AgentTrace, BenchmarkExecution


class Statistics:
    """Thread-safe statistics tracker."""

    def __init__(self):
        self.lock = Lock()
        self.stats = {
            "linked": 0,
            "not_found": 0,
            "already_benchmark": 0,
            "no_run_id": 0,
            "errors": 0,
            "total_runs_checked": 0,
        }

    def increment(self, key, value=1):
        with self.lock:
            self.stats[key] += value

    def get_stats(self):
        with self.lock:
            return self.stats.copy()


def process_verification_results(
    conn,
    verification_results: List[Dict],
    trace_id: str,
    benchmark_run_id: str,
    dry_run: bool = False,
) -> List[str]:
    """Process and insert verification results."""
    verification_ids = []

    for vr in verification_results:
        # Create verifier AgentTrace
        verifier_trace = AgentTrace(
            agent_name="verifier",
            trace_id=f"{vr['verification_id']}_verifier",
            message_history=vr.get("conversation_parts", []),
            model="claude-sonnet-4-20250514",
        )

        if dry_run:
            verification_ids.append(vr["verification_id"])
        else:
            verifier_trace_uuid = db_utils.insert_verifier_trace(conn, verifier_trace)
            db_utils.insert_verification_result(
                conn, vr, trace_id, benchmark_run_id, verifier_trace_uuid
            )
            verification_ids.append(vr["verification_id"])

    return verification_ids


def process_single_task_run(
    conn,
    bucket_name: str,
    benchmark_id: str,
    run_info: Dict,
    dry_run: bool = False,
    verbose: bool = False,
) -> Tuple[Optional[Dict], str]:
    """Process a single task run, checking if it exists in PostgreSQL."""
    task_name = run_info["task_name"]
    run_folder = run_info["run_folder_name"]

    # Get run_id from metadata
    run_id = gcs_benchmark_utils.get_run_id_from_metadata(
        bucket_name, run_info["metadata_path"]
    )

    if not run_id:
        if verbose:
            print(f"      ⚠️  {task_name}/{run_folder}: No run_id in metadata")
        return None, "no_run_id"

    if verbose:
        print(f"      🔍 {task_name}/{run_folder}: Checking client_id={run_id}")

    # Check if trace exists in PostgreSQL
    trace = db_utils.find_trace_by_client_id(conn, run_id)

    # Extract task_id from metadata or use task_name
    task_id = run_info["task_name"]

    if not trace:
        if verbose:
            print(
                f"      ❌ {task_name}/{run_folder}: No trace found for client_id={run_id}"
            )
        benchmark_execution = BenchmarkExecution(
            benchmark_run_id=benchmark_id,
            task_id=task_id,
            agent_trace=AgentTrace(
                trace_id=run_id, agent_name="longcut", model="", message_history=[]
            ),
            metadata={
                **run_info,
                "run_id": run_id,
            },
        )
        with Ocean() as ocean:
            execution = ocean.executions.create(execution=benchmark_execution)
            benchmark_execution_id = execution.id
            if verbose:
                print(
                    f"      ✅ {task_name}/{run_folder}: Created benchmark execution {benchmark_execution_id} without trace"
                )
            trace = {
                "trace_id": benchmark_execution_id,
                "source": "benchmark",
                "trace_type": "benchmark",
                "task_id": task_id,
                "benchmark_run_id": benchmark_id,
                "verification_ids": [],
                "output_files": [],
            }

    # Get verification results
    verification_results = gcs_benchmark_utils.extract_verification_results_for_folder(
        bucket_name, run_info["folder"], task_id, run_id
    )

    # Get output file from task result
    output_file = gcs_benchmark_utils.get_output_file_from_task_result(
        bucket_name, run_info["folder"], task_name
    )
    output_files = [output_file] if output_file else []

    if dry_run:
        if verbose:
            print(
                f"      🔸 {task_name}/{run_folder}: DRY-RUN - Would link trace {trace['trace_id']} "
                f"with {len(verification_results)} verifications"
            )
        return trace, "dry_run"

    try:
        # Process verification results
        verification_ids = process_verification_results(
            conn, verification_results, trace["trace_id"], benchmark_id, dry_run
        )

        # Update the trace to be a benchmark trace
        db_utils.update_trace_as_benchmark(
            conn,
            trace_id=trace["trace_id"],
            task_id=task_id,
            benchmark_run_id=benchmark_id,
            verification_ids=verification_ids,
            output_files=output_files,
        )

        conn.commit()
        if verbose:
            print(
                f"      ✅ {task_name}/{run_folder}: Linked trace {trace['trace_id']} "
                f"with {len(verification_results)} verifications"
            )
        return trace, "success"

    except Exception as e:
        conn.rollback()
        if verbose:
            print(f"      ❌ {task_name}/{run_folder}: Error updating trace: {e}")
        return None, "error"


def process_benchmark_folder(
    benchmark_folder: str,
    bucket_name: str,
    connection_pool,
    dry_run: bool,
    stats: Statistics,
    verbose: bool = False,
) -> Dict[str, Any]:
    """
    Process a single benchmark folder. This function will be executed in parallel.
    Each worker gets a connection from the pool.
    """
    thread_id = threading.get_ident()
    start_time = time.time()

    benchmark_id = benchmark_folder.split("/")[-1]
    local_stats: Dict[str, Any] = {"processed": 0, "linked": 0}
    timings: Dict[str, float] = {}

    if verbose:
        print(f"[Thread {thread_id:5d}] 🚀 START {benchmark_id} at {start_time:.2f}s")

    conn = None
    try:
        # Get a connection from the pool
        t0 = time.time()
        conn = connection_pool.getconn()
        conn.autocommit = False
        timings["db_connect"] = time.time() - t0

        # Find task run folders
        t1 = time.time()
        run_folders = gcs_benchmark_utils.find_task_run_folders(
            bucket_name, benchmark_folder
        )
        timings["gcs_list"] = time.time() - t1

        if not run_folders:
            end_time = time.time()
            total_time = end_time - start_time
            if verbose:
                timing_str = ", ".join(f"{k}={v:.2f}s" for k, v in timings.items())
                print(f"📁 {benchmark_id}: No task runs found ({timing_str})")
            local_stats["summary"] = "no tasks"
            local_stats["total_time"] = total_time
            return local_stats

        if verbose:
            print(
                f"[Thread {thread_id:5d}] 📁 {benchmark_id}: Processing {len(run_folders)} task runs"
            )

        # Track detailed stats for this benchmark
        local_detailed = {
            "linked": 0,
            "already_benchmark": 0,
            "not_found": 0,
            "no_run_id": 0,
            "errors": 0,
        }

        # Process each run sequentially within this benchmark
        for run_info in run_folders:
            stats.increment("total_runs_checked")
            local_stats["processed"] += 1

            trace, status = process_single_task_run(
                conn, bucket_name, benchmark_id, run_info, dry_run, verbose=verbose
            )

            # Update global statistics
            if status == "success" or status == "dry_run":
                stats.increment("linked")
                local_stats["linked"] += 1
                local_detailed["linked"] += 1
            elif status == "not_found":
                stats.increment("not_found")
                local_detailed["not_found"] += 1
            elif status == "already_benchmark":
                stats.increment("already_benchmark")
                local_detailed["already_benchmark"] += 1
            elif status == "no_run_id":
                stats.increment("no_run_id")
                local_detailed["no_run_id"] += 1
            elif status == "error":
                stats.increment("errors")
                local_detailed["errors"] += 1

        end_time = time.time()
        total_time = end_time - start_time

        # Build summary message
        summary_parts = []
        if local_detailed["linked"] > 0:
            summary_parts.append(f"✅ {local_detailed['linked']} linked")
        if local_detailed["already_benchmark"] > 0:
            summary_parts.append(f"⏭️  {local_detailed['already_benchmark']} already")
        if local_detailed["not_found"] > 0:
            summary_parts.append(f"❌ {local_detailed['not_found']} not_found")
        if local_detailed["no_run_id"] > 0:
            summary_parts.append(f"⚠️  {local_detailed['no_run_id']} no_run_id")
        if local_detailed["errors"] > 0:
            summary_parts.append(f"🔥 {local_detailed['errors']} errors")

        summary = ", ".join(summary_parts) if summary_parts else "no actions needed"

        if verbose:
            timing_str = ", ".join(f"{k}={v:.2f}s" for k, v in timings.items())
            print(
                f"[Thread {thread_id:5d}] ✅ END {benchmark_id}: "
                f"{local_stats['processed']} tasks ({summary}) "
                f"[{total_time:.2f}s total, {timing_str}]"
            )

        # Store summary for return
        local_stats["summary"] = summary
        local_stats["total_time"] = total_time

    except Exception as e:
        end_time = time.time()
        total_time = end_time - start_time
        print(
            f"[Thread {thread_id:5d}] ❌ Error processing {benchmark_id} after {total_time:.2f}s: {e}"
        )
        import traceback

        traceback.print_exc()
    finally:
        if conn:
            connection_pool.putconn(conn)

    return local_stats
