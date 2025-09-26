#!/usr/bin/env python3
"""
GCS utility functions for reading benchmark data.
"""

import json
from google.cloud import storage
from typing import Dict, List, Optional
from fundamental_ocean.models.models import VerificationResult, AgentTrace, BenchmarkExecution, Task


def read_json_from_gcs(bucket_name: str, blob_path: str) -> Optional[Dict]:
    """Read JSON file directly from GCS."""
    try:
        client = storage.Client()
        bucket = client.bucket(bucket_name)
        blob = bucket.blob(blob_path)

        if not blob.exists():
            return None

        content = blob.download_as_text()
        return json.loads(content)
    except Exception as e:
        print(f"Error reading {blob_path}: {e}")
        return None


def list_task_folders(
    bucket_name: str, folder_prefix: str = "task/", days_back: int = None
) -> List[str]:
    """List all task folders in the GCS bucket, optionally filtered by date."""
    from datetime import datetime, timedelta

    client = storage.Client()
    bucket = client.bucket(bucket_name)
    blobs = bucket.list_blobs(prefix=folder_prefix, delimiter="/")

    # Calculate cutoff date if specified
    cutoff_date = None
    if days_back:
        cutoff_date = datetime.now() - timedelta(days=days_back)

    # Get task folders - structure is task/{uuid}/
    blobs = bucket.list_blobs(prefix=folder_prefix)
    task_folders = set()

    for blob in blobs:
        # Look for task result files to identify task folders
        if blob.name.endswith("_result.json") and "/task_" in blob.name:
            # Extract task folder from path like "task/uuid/task_xxx_result.json"
            path_parts = blob.name.split("/")
            if len(path_parts) >= 3:
                task_folder = "/".join(path_parts[:2])  # "task/uuid"

                # Check date filter using blob creation time
                if cutoff_date and blob.time_created:
                    # Convert to naive datetime for comparison
                    blob_date = blob.time_created.replace(tzinfo=None)
                    if blob_date < cutoff_date:
                        continue  # Skip old tasks

                task_folders.add(task_folder)

    return sorted(list(task_folders))


def extract_task_from_gcs(bucket_name: str, task_folder: str) -> Optional[Task]:
    """Extract task definition from GCS."""
    print(f"    Extracting task from: {task_folder}")

    # Find the task definition file in the folder
    # Structure: task/{uuid}/task_{task_uuid}.json
    client = storage.Client()
    bucket = client.bucket(bucket_name)

    # List all JSON files in the task folder
    print(f"    Looking for blobs with prefix: {task_folder}/task_")
    blobs = list(bucket.list_blobs(prefix=f"{task_folder}/task_"))
    print(f"    Found {len(blobs)} blobs")

    task_def_blob = None

    for blob in blobs:
        print(f"    Checking blob: {blob.name}")
        if blob.name.endswith(".json") and not blob.name.endswith("_result.json"):
            task_def_blob = blob
            print(f"    Found task definition: {blob.name}")
            break

    if not task_def_blob:
        print("    ❌ No task definition file found")
        return None

    # Read task definition
    try:
        print(f"    Reading task definition from: {task_def_blob.name}")
        content = task_def_blob.download_as_text()
        task_def = json.loads(content)
        print("    Task definition loaded successfully")
    except Exception as e:
        print(f"    ❌ Error reading task definition: {e}")
        return None

    # For UUID-based tasks, we'll use the request.json for task metadata
    print(f"    Reading request data from: {task_folder}/request.json")
    request_data = read_json_from_gcs(bucket_name, f"{task_folder}/request.json")
    if request_data:
        print("    Request data loaded successfully")
    else:
        print("    ⚠️ No request data found")

    task = Task()
    task.task_id = task_def.get(
        "task_id", task_def_blob.name.split("/")[-1].replace(".json", "")
    )
    task.description = request_data.get("description", "") if request_data else ""
    task.tags = request_data.get("tags", []) if request_data else []
    task.initial_files = []  # UUID tasks don't have template files like benchmarks
    task.reference_data_files = []
    task.golden_files = []
    task.golden_query = None
    task.golden_diff = None
    task.source = "user"  # UUID-based tasks are user tasks
    task.metadata = {}

    print(f"    ✅ Task extracted: {task.task_id}")
    return task


def extract_execution_from_gcs(bucket_name: str, task_folder: str) -> Optional[Dict]:
    """Extract execution data from GCS - auto-detects user vs benchmark execution."""
    from models import UserExecution

    # Find task definition and result files
    client = storage.Client()
    bucket = client.bucket(bucket_name)

    # Look for task files in the folder
    blobs = list(bucket.list_blobs(prefix=f"{task_folder}/task_"))

    task_def_blob = None
    task_result_blob = None

    for blob in blobs:
        if blob.name.endswith(".json") and not blob.name.endswith("_result.json"):
            task_def_blob = blob
        elif blob.name.endswith("_result.json"):
            task_result_blob = blob

    if not task_def_blob or not task_result_blob:
        print(f"  Missing task files in {task_folder}")
        return None

    # Read task definition and result
    try:
        task_def = json.loads(task_def_blob.download_as_text())
        task_result = json.loads(task_result_blob.download_as_text())
    except Exception as e:
        print(f"  Error reading task files: {e}")
        return None

    # Skip failed tasks
    if not task_result.get("success", True) or task_result.get("error"):
        print("  Skipping failed task")
        return None

    # Create main AgentTrace
    agent_trace = AgentTrace()
    agent_trace.agent_name = "shortcut"
    agent_trace.trace_id = task_def.get("request_id", task_def.get("task_id", ""))
    agent_trace.message_history = task_result.get("conversation_parts", [])
    agent_trace.model = task_def.get("model", "claude-sonnet-4-20250514")

    # Get output files from GCS
    output_files = []
    if task_result.get("output_file"):
        output_files = [f"gs://{bucket_name}/{task_result['output_file']}"]

    # Check if verification results exist
    verification_results = extract_verifications_from_gcs(
        bucket_name, task_folder, task_def
    )
    has_verifications = len(verification_results) > 0

    if has_verifications:
        # Create BenchmarkExecution
        execution = BenchmarkExecution()
        execution.benchmark_run_id = task_def.get("request_id", "")
        execution.task_id = task_def.get(
            "original_task_id", task_def.get("task_id", "")
        )
        execution.verification_ids = [vr.verification_id for vr in verification_results]
        execution.source = "benchmark"
        execution_type = "benchmark"
    else:
        # Create UserExecution
        execution = UserExecution()
        execution.initial_files = []  # UUID tasks don't have initial files like benchmarks
        execution.source = "user"
        execution_type = "user"

    # Common execution fields
    execution.agent_trace = agent_trace
    execution.output_files = output_files
    execution.code_execution_environment = "spreadjs"
    execution.duration_ms = task_result.get("total_time_ms")
    execution.metadata = {
        "share_link": task_result.get("share_link"),
        "video_file": f"gs://{bucket_name}/{task_result.get('video_file')}"
        if task_result.get("video_file")
        else None,
        "network_trace": task_result.get("network_trace"),
    }

    return {
        "agent_trace": agent_trace,
        "execution": execution,
        "execution_type": execution_type,
        "verification_results": verification_results,
    }


def extract_verifications_from_gcs(
    bucket_name: str, task_folder: str, task_def: Dict
) -> List[VerificationResult]:
    """Extract verification results directly from GCS."""
    verification_results = []

    # Read verification summary
    summary_path = f"{task_folder}/verifications/summary.json"
    summary_data = read_json_from_gcs(bucket_name, summary_path) or {}

    # List verification directories
    client = storage.Client()
    bucket = client.bucket(bucket_name)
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

        result_data = read_json_from_gcs(bucket_name, result_path)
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
        verifier_trace.trace_id = f"{task_def.get('request_id', '')}_{ver_name}"
        verifier_trace.message_history = result_data.get("conversation_parts", [])
        verifier_trace.model = "claude-sonnet-4-20250514"

        # Generate unique verification ID using timestamp and index
        import uuid

        task_id = task_def.get("original_task_id", "")
        verification_index = ver_name.split("_")[
            -1
        ]  # Extract "0" from "verification_0"
        unique_verification_id = f"ver_{uuid.uuid4().hex[:12]}_{verification_index}"

        verification_result = VerificationResult()
        verification_result.verification_id = unique_verification_id
        verification_result.trace_id = ""  # Will be set when we know the trace UUID
        verification_result.task_id = task_id
        verification_result.benchmark_run_id = task_def.get("request_id", "")
        verification_result.type = "agent"
        verification_result.score = score
        verification_result.reason = reason
        verification_result.output_files = output_files
        verification_result.verifier_trace = verifier_trace
        verification_result.duration_ms = result_data.get("total_time_ms")
        verification_result.metadata = {}

        verification_results.append(verification_result)

    return verification_results
