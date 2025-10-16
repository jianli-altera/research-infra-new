#!/usr/bin/env python3
"""
GCS-based benchmark retrieval utilities for shortcut benchmarks.
"""

import json
from typing import Dict, List, Optional

from fundamental_ocean.migration.programmatic_migration_utils.gcs_benchmark_utils import (
    find_task_run_folders,
)
from fundamental_ocean.migration.utils.db_utils import model_to_dict
from fundamental_ocean.migration.utils.gcs_utils import (
    create_gcs_client,
    read_json_from_gcs,
)
from fundamental_ocean.models import (
    AgentTrace,
    BenchmarkExecution,
    VerificationResult,
)


def retrieve_shortcut_benchmark_from_gcs(
    bucket_name: str, benchmark_id: str, conn, dry_run: bool = False
) -> int:
    """
    Retrieve and save shortcut benchmark traces directly from GCS.

    Args:
        bucket_name: GCS bucket name
        benchmark_id: Benchmark ID
        conn: Database connection
        dry_run: If True, only show what would be done

    Returns:
        Number of traces successfully imported
    """
    benchmark_folder = f"task/{benchmark_id}"
    storage_client = create_gcs_client()

    print(
        f"\n📂 Retrieving shortcut benchmark from GCS: {bucket_name}/{benchmark_folder}"
    )

    # Find all task run folders
    run_folders = find_task_run_folders(bucket_name, benchmark_folder)

    if not run_folders:
        print(f"❌ No task run folders found in {benchmark_folder}")
        return 0

    print(f"📁 Found {len(run_folders)} task runs to process")

    if dry_run:
        print("🔍 DRY RUN - Would process these task runs:")
        for run_info in run_folders[:5]:  # Show first 5
            print(f"   - {run_info['task_folder']}")
        if len(run_folders) > 5:
            print(f"   ... and {len(run_folders) - 5} more")
        return 0

    successful = 0
    failed = 0

    for i, run_info in enumerate(run_folders):
        task_folder = run_info["task_folder"]
        print(f"\n[{i + 1}/{len(run_folders)}] Processing: {task_folder}")

        try:
            # Check if already exists
            task_id = run_info.get("task_id", "")
            if task_already_exists(conn, benchmark_id, task_id):
                print("  ⏭️  Task already exists, skipping")
                successful += 1  # Count as successful since it's already there
                continue

            # Get trace data from GCS
            trace_data = get_trace_data_from_gcs(
                bucket_name, task_folder, benchmark_id, storage_client
            )

            if not trace_data:
                print("  ❌ Failed to extract trace data")
                failed += 1
                continue

            # Insert into database
            if insert_trace_data(conn, trace_data):
                print("  ✅ Successfully imported trace")
                successful += 1
            else:
                print("  ❌ Failed to insert trace data")
                failed += 1

        except Exception as e:
            print(f"  ❌ Error processing task: {e}")
            failed += 1
            conn.rollback()
            continue

    print(f"\n📊 GCS import complete: {successful} successful, {failed} failed")
    return successful


def task_already_exists(conn, benchmark_run_id: str, task_id: str) -> bool:
    """Check if a task already exists in the database."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT COUNT(*) FROM traces
            WHERE benchmark_run_id = %s AND task_id = %s
            """,
            (benchmark_run_id, task_id),
        )
        count = cur.fetchone()[0]
        return count > 0


def get_trace_data_from_gcs(
    bucket_name: str, task_folder: str, benchmark_id: str, storage_client
) -> Optional[Dict]:
    """Extract trace data from GCS for a task folder."""
    try:
        # Read task definition and result
        task_def_path = f"{task_folder}/task_definition.json"
        task_result_path = f"{task_folder}/task_result.json"

        task_def = read_json_from_gcs(bucket_name, task_def_path, storage_client)
        task_result = read_json_from_gcs(bucket_name, task_result_path, storage_client)

        if not task_def or not task_result:
            return None

        # Skip failed tasks
        if not task_result.get("success", True) or task_result.get("error"):
            print("  ⚠️  Skipping failed task")
            return None

        # Read metadata
        metadata_path = f"{task_folder}/metadata.json"
        metadata = read_json_from_gcs(bucket_name, metadata_path, storage_client) or {}

        # Extract verification results
        verification_results = extract_verifications_from_gcs(
            bucket_name, task_folder, task_def, storage_client
        )

        # Create trace data structure
        return create_trace_from_gcs_data(
            task_def, task_result, verification_results, metadata, benchmark_id
        )

    except Exception as e:
        print(f"  ❌ Error extracting trace data: {e}")
        return None


def extract_verifications_from_gcs(
    bucket_name: str, task_folder: str, task_def: Dict, storage_client
) -> List[VerificationResult]:
    """Extract verification results from GCS."""
    verification_results = []

    # Read verification summary
    summary_path = f"{task_folder}/verifications/summary.json"
    summary_data = read_json_from_gcs(bucket_name, summary_path, storage_client) or {}

    # List verification directories
    bucket = storage_client.bucket(bucket_name)
    verification_blobs = bucket.list_blobs(
        prefix=f"{task_folder}/verifications/verification_"
    )

    verification_dirs = set()
    for blob in verification_blobs:
        path_parts = blob.name.split("/")
        if "verification_" in blob.name:
            for i, part in enumerate(path_parts):
                if part.startswith("verification_"):
                    ver_path = "/".join(path_parts[: i + 1])
                    verification_dirs.add(ver_path)
                    break

    for i, ver_dir in enumerate(sorted(verification_dirs)):
        ver_name = ver_dir.split("/")[-1]  # e.g., "verification_0"
        result_path = f"{ver_dir}/result.json"

        result_data = read_json_from_gcs(bucket_name, result_path, storage_client)
        if not result_data:
            continue

        # Skip failed verifications
        if not result_data.get("success", True) or result_data.get("error"):
            continue

        # Get verification output files
        output_files = []
        output_blobs = bucket.list_blobs(prefix=f"{ver_dir}/outputs/")
        for blob in output_blobs:
            if not blob.name.endswith("/"):
                output_files.append(f"gs://{bucket_name}/{blob.name}")

        # Extract score and reason from summary
        score = None
        reason = None
        if "results" in summary_data and i < len(summary_data["results"]):
            result_entry = summary_data["results"][i]
            score = result_entry.get("score")
            reason = result_entry.get("reason")
        elif "scores" in summary_data and i < len(summary_data["scores"]):
            score = summary_data["scores"][i]

        # Create verifier AgentTrace
        verifier_trace = AgentTrace()
        verifier_trace.agent_name = "verifier"
        verifier_trace.trace_id = f"{task_def.get('run_id', '')}_{ver_name}"
        verifier_trace.message_history = result_data.get("conversation_parts", [])
        verifier_trace.model = "claude-sonnet-4-20250514"

        # Generate unique verification ID
        task_id = task_def.get("task_id", "")
        verification_index = ver_name.split("_")[-1]
        unique_verification_id = f"agent-verification-{task_def.get('run_id', '')}_{task_id}_{verification_index}"

        verification_result = VerificationResult()
        verification_result.verification_id = unique_verification_id
        verification_result.trace_id = ""  # Will be set when we know the trace UUID
        verification_result.task_id = task_id
        verification_result.benchmark_run_id = task_def.get("run_id", "")
        verification_result.type = "agent"
        verification_result.score = score
        verification_result.reason = reason
        verification_result.output_files = output_files
        verification_result.verifier_trace = verifier_trace
        verification_result.duration_ms = result_data.get("total_time_ms")
        verification_result.metadata = {}

        verification_results.append(verification_result)

    return verification_results


def create_trace_from_gcs_data(
    task_def: Dict,
    task_result: Dict,
    verification_results: List[VerificationResult],
    metadata: Dict,
    benchmark_id: str,
) -> Dict:
    """Create trace data structure from GCS data."""
    # Create AgentTrace
    agent_trace = AgentTrace()
    agent_trace.agent_name = "shortcut"
    agent_trace.trace_id = f"{benchmark_id}_{task_def.get('task_id', '')}"
    agent_trace.message_history = task_result.get("conversation_parts", [])
    agent_trace.tools = task_def.get("tools", {})
    agent_trace.model = task_def.get("model", "claude-sonnet-4-20250514")

    # Get output files
    output_files = []
    if task_result.get("output_file"):
        output_files = [f"gs://{task_result['output_file']}"]

    # Create BenchmarkExecution
    trace = BenchmarkExecution()
    trace.benchmark_run_id = benchmark_id
    trace.task_id = task_def.get("task_id", "")
    trace.agent_trace = agent_trace
    trace.output_files = output_files
    trace.code_execution_environment = task_def.get(
        "code_execution_environment", "excel"
    )
    trace.duration_ms = task_result.get("total_time_ms")
    trace.metadata = {
        "share_link": task_result.get("share_link"),
        "video_file": task_result.get("video_file"),
        "network_trace": task_result.get("network_trace"),
    }

    # Set execution_context
    execution_context = {}
    if metadata:
        if metadata.get("target_url"):
            execution_context["shortcut_deployment_url"] = metadata["target_url"]
        if metadata.get("pr_link"):
            execution_context["pr_link"] = metadata["pr_link"]
        if metadata.get("agent_commit_id"):
            execution_context["agent_commit_id"] = metadata["agent_commit_id"]
    trace.execution_context = execution_context if execution_context else None

    # Store verification IDs
    trace.verification_ids = [vr.verification_id for vr in verification_results]
    trace.source = "benchmark"

    return {
        "agent_trace": agent_trace,
        "trace": trace,
        "verification_results": verification_results,
    }


def insert_trace_data(conn, trace_data: Dict) -> bool:
    """Insert trace data into the database."""
    try:
        # Insert agent trace
        agent_trace_uuid = insert_agent_trace(conn, trace_data["agent_trace"])

        # Insert main trace
        trace_uuid = insert_trace(conn, trace_data["trace"], agent_trace_uuid)

        # Insert verification results
        for verification in trace_data["verification_results"]:
            # Set the trace_id now that we have the UUID
            verification.trace_id = trace_uuid

            # Insert verifier trace
            verifier_trace_uuid = insert_agent_trace(conn, verification.verifier_trace)

            # Insert verification result
            insert_verification_result(
                conn, verification, trace_uuid, verifier_trace_uuid
            )

        conn.commit()
        return True

    except Exception as e:
        conn.rollback()
        print(f"  ❌ Error inserting trace data: {e}")
        return False


def insert_agent_trace(conn, agent_trace: AgentTrace) -> str:
    """Insert agent trace and return UUID."""
    trace_dict = model_to_dict(agent_trace)

    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO agent_traces (agent_name, trace_id, message_history, tools, model)
            VALUES (%(agent_name)s, %(trace_id)s, %(message_history)s, %(tools)s, %(model)s)
            ON CONFLICT (trace_id) DO NOTHING
            RETURNING id
            """,
            {
                "agent_name": trace_dict["agent_name"],
                "trace_id": trace_dict["trace_id"],
                "message_history": json.dumps(trace_dict["message_history"]),
                "tools": json.dumps(trace_dict.get("tools"))
                if trace_dict.get("tools")
                else None,
                "model": trace_dict["model"],
            },
        )
        result = cur.fetchone()
        if result:
            return result[0]
        else:
            # Get existing UUID
            cur.execute(
                "SELECT id FROM agent_traces WHERE trace_id = %s",
                (trace_dict["trace_id"],),
            )
            return cur.fetchone()[0]


def insert_trace(conn, trace: BenchmarkExecution, agent_trace_uuid: str) -> str:
    """Insert trace and return UUID."""
    trace_dict = model_to_dict(trace)

    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO traces (
                trace_type, agent_trace_id, output_files, code_execution_environment,
                started_at, ended_at, duration_ms, metadata, execution_context,
                source, benchmark_run_id, task_id, verification_ids
            )
            VALUES (
                'benchmark', %(agent_trace_id)s, %(output_files)s,
                %(code_execution_environment)s, %(started_at)s, %(ended_at)s,
                %(duration_ms)s, %(metadata)s, %(execution_context)s,
                %(source)s, %(benchmark_run_id)s, %(task_id)s, %(verification_ids)s
            )
            ON CONFLICT (benchmark_run_id, task_id) DO NOTHING
            RETURNING id
            """,
            {
                "agent_trace_id": agent_trace_uuid,
                "output_files": trace_dict.get("output_files", []),
                "code_execution_environment": trace_dict.get(
                    "code_execution_environment"
                ),
                "started_at": trace_dict.get("started_at"),
                "ended_at": trace_dict.get("ended_at"),
                "duration_ms": trace_dict.get("duration_ms"),
                "metadata": json.dumps(trace_dict.get("metadata"))
                if trace_dict.get("metadata")
                else None,
                "execution_context": json.dumps(trace_dict.get("execution_context"))
                if trace_dict.get("execution_context")
                else None,
                "source": trace_dict["source"],
                "benchmark_run_id": trace_dict.get("benchmark_run_id"),
                "task_id": trace_dict.get("task_id"),
                "verification_ids": trace_dict.get("verification_ids", []),
            },
        )
        result = cur.fetchone()
        if result:
            return result[0]
        else:
            # Get existing UUID
            cur.execute(
                "SELECT id FROM traces WHERE benchmark_run_id = %s AND task_id = %s",
                (trace_dict.get("benchmark_run_id"), trace_dict.get("task_id")),
            )
            existing = cur.fetchone()
            return existing[0] if existing else None


def insert_verification_result(
    conn,
    verification: VerificationResult,
    trace_uuid: str,
    verifier_trace_uuid: str,
):
    """Insert verification result."""
    verification_dict = model_to_dict(verification)

    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO verification_results (
                verification_id, trace_id, task_id, benchmark_run_id, type, score, reason,
                output_files, verifier_trace_id, started_at, ended_at, duration_ms, metadata
            )
            VALUES (
                %(verification_id)s, %(trace_id)s, %(task_id)s, %(benchmark_run_id)s, %(type)s,
                %(score)s, %(reason)s, %(output_files)s, %(verifier_trace_id)s, %(started_at)s,
                %(ended_at)s, %(duration_ms)s, %(metadata)s
            )
            ON CONFLICT (trace_id, verification_id) DO NOTHING
            """,
            {
                "verification_id": verification_dict["verification_id"],
                "trace_id": trace_uuid,
                "task_id": verification_dict["task_id"],
                "benchmark_run_id": verification_dict["benchmark_run_id"],
                "type": verification_dict.get("type"),
                "score": verification_dict.get("score"),
                "reason": verification_dict.get("reason"),
                "output_files": verification_dict.get("output_files", []),
                "verifier_trace_id": verifier_trace_uuid,
                "started_at": verification_dict.get("started_at"),
                "ended_at": verification_dict.get("ended_at"),
                "duration_ms": verification_dict.get("duration_ms"),
                "metadata": json.dumps(verification_dict.get("metadata"))
                if verification_dict.get("metadata")
                else None,
            },
        )
