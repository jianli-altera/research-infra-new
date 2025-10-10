"""
GCS utilities for reading benchmark run data.
"""

from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta, timezone
from fundamental_ocean.migration.utils.gcs_utils import (
    read_json_from_gcs,
    create_gcs_client,
)


def list_benchmark_folders(bucket_name: str, hours: Optional[int] = None) -> List[str]:
    """List all benchmark folder names without reading metadata.

    Args:
        bucket_name: GCS bucket name
        hours: If specified, only return folders modified within the last N hours
    """
    print(f"🔍 Listing benchmark folders from bucket: {bucket_name}")
    if hours:
        print(f"⏰ Filtering to folders modified in the last {hours} hours")

    client = create_gcs_client()
    bucket = client.bucket(bucket_name)

    prefix = "benchmark_runs/"
    blobs = bucket.list_blobs(prefix=prefix)

    benchmark_folders = set()
    cutoff_time = None
    if hours:
        # GCS blob timestamps are timezone-aware (UTC), so we use UTC time
        cutoff_time = datetime.now(timezone.utc) - timedelta(hours=hours)

    for blob in blobs:
        # Check if blob is recent enough
        if cutoff_time and blob.updated < cutoff_time:
            continue

        path_parts = blob.name.split("/")
        if len(path_parts) >= 2 and path_parts[0] == "benchmark_runs" and path_parts[1]:
            benchmark_folder = f"{path_parts[0]}/{path_parts[1]}"
            benchmark_folders.add(benchmark_folder)

    folders = sorted(list(benchmark_folders))
    print(
        f"📁 Found {len(folders)} benchmark folders"
        + (f" (from last {hours} hours)" if hours else "")
    )
    return folders


def find_task_run_folders(
    bucket_name: str, benchmark_folder: str
) -> List[Dict[str, str]]:
    """
    Find task run folders that contain metadata.json files.
    Returns list of dicts with folder path and basic info, without reading metadata.
    """
    client = create_gcs_client()
    bucket = client.bucket(bucket_name)

    # List all metadata.json files under benchmark folder
    prefix = f"{benchmark_folder}/"
    blobs = bucket.list_blobs(prefix=prefix)

    run_folders = []
    for blob in blobs:
        if blob.name.endswith("/metadata.json") and "_run_" in blob.name:
            # Extract folder path
            folder_path = blob.name.rsplit("/metadata.json", 1)[0]
            path_parts = folder_path.split("/")

            if len(path_parts) >= 4:  # benchmark_runs/id/task/run
                task_name = path_parts[2]
                run_folder_name = path_parts[3]

                run_folders.append(
                    {
                        "folder": folder_path,
                        "task_name": task_name,
                        "run_folder_name": run_folder_name,
                        "metadata_path": blob.name,
                    }
                )

    return run_folders


def get_run_id_from_metadata(bucket_name: str, metadata_path: str) -> Optional[str]:
    """Read just the run_id from a metadata file."""
    metadata = read_json_from_gcs(bucket_name, metadata_path)
    if metadata:
        return metadata.get("run_id")
    return None


def get_output_file_from_task_result(
    bucket_name: str, task_folder: str, task_name: str
) -> Optional[str]:
    """Extract output file from task result JSON."""
    # Look for task_*_result.json files
    client = create_gcs_client()
    bucket = client.bucket(bucket_name)

    # Find the result file
    blobs = bucket.list_blobs(prefix=f"{task_folder}/")
    for blob in blobs:
        if blob.name.endswith("_result.json") and task_name in blob.name:
            # Read the result file
            result_data = read_json_from_gcs(bucket_name, blob.name)
            if result_data and result_data.get("output_file"):
                # Convert to GCS path
                return f"gs://{bucket_name}/{result_data['output_file']}"

    return None


def extract_verification_results_for_folder(
    bucket_name: str, task_folder: str, task_id: str, run_id: str
) -> List[Dict[str, Any]]:
    """Extract verification results from a task folder in GCS."""
    verification_results = []
    client = create_gcs_client()
    bucket = client.bucket(bucket_name)

    # Find verification folders
    verification_dirs = set()

    # Look for direct verification folders (old structure)
    blobs = bucket.list_blobs(prefix=f"{task_folder}/")
    for blob in blobs:
        path_parts = blob.name.replace(task_folder + "/", "").split("/")
        if len(path_parts) > 1 and "_vf_" in path_parts[0]:
            ver_folder = f"{task_folder}/{path_parts[0]}"
            verification_dirs.add(ver_folder)

    # Look for verifications subfolder (new structure)
    verifications_path = f"{task_folder}/verifications"
    ver_blobs = bucket.list_blobs(prefix=f"{verifications_path}/verification_")
    for blob in ver_blobs:
        path_parts = blob.name.split("/")
        for i, part in enumerate(path_parts):
            if part.startswith("verification_"):
                ver_path = "/".join(path_parts[: i + 1])
                verification_dirs.add(ver_path)
                break

    # Read verification summary if exists
    summary_path = f"{verifications_path}/summary.json"
    summary_data = read_json_from_gcs(bucket_name, summary_path) or {}

    # Process each verification directory
    for i, ver_dir in enumerate(sorted(verification_dirs)):
        ver_name = ver_dir.split("/")[-1]

        # Read result.json
        result_path = f"{ver_dir}/result.json"
        result_data = read_json_from_gcs(bucket_name, result_path)

        if not result_data:
            continue

        # Skip failed verifications
        if not result_data.get("success", True) or result_data.get("error"):
            continue

        # Get output files
        output_files = []
        output_blobs = bucket.list_blobs(prefix=f"{ver_dir}/outputs/")
        for blob in output_blobs:
            if not blob.name.endswith("/"):
                output_files.append(f"gs://{bucket_name}/{blob.name}")

        # Extract score and reason
        score = None
        reason = None

        # Try summary first
        if "results" in summary_data and i < len(summary_data["results"]):
            result_entry = summary_data["results"][i]
            score = result_entry.get("score")
            reason = result_entry.get("reason")
        elif "scores" in summary_data and i < len(summary_data["scores"]):
            score = summary_data["scores"][i]

        # Fall back to result.json
        if score is None:
            score = result_data.get("score", -1)
        if reason is None:
            reason = result_data.get("reason")

        # Generate unique verification ID
        if "_vf_" in ver_name:
            verification_index = "0"
        else:
            verification_index = ver_name.split("_")[-1]

        unique_verification_id = f"{run_id}_{task_id}_{verification_index}"

        verification_results.append(
            {
                "verification_id": unique_verification_id,
                "task_id": task_id,
                "type": "agent",
                "score": score,
                "reason": reason,
                "output_files": output_files,
                "verifier_folder": ver_dir,
                "conversation_parts": result_data.get("conversation_parts", []),
                "duration_ms": result_data.get("total_time_ms"),
                "metadata": {},
            }
        )

    return verification_results


# Deprecated - kept for backwards compatibility
def list_benchmark_runs(bucket_name: str) -> List[Dict[str, Any]]:
    """
    DEPRECATED: Use list_benchmark_folders() instead.
    This function loads all metadata upfront which is inefficient.
    """
    print("⚠️  Warning: Using deprecated list_benchmark_runs function")
    folders = list_benchmark_folders(bucket_name)
    benchmark_runs = []

    for folder in folders:
        metadata_path = f"{folder}/metadata.json"
        metadata = read_json_from_gcs(bucket_name, metadata_path)
        if metadata:
            benchmark_runs.append(
                {
                    "folder": folder,
                    "benchmark_id": folder.split("/")[-1],
                    "metadata": metadata,
                }
            )

    return benchmark_runs


def list_task_folders_in_benchmark(
    bucket_name: str, benchmark_folder: str
) -> List[Dict[str, Any]]:
    """
    DEPRECATED: Use find_task_run_folders() and get_run_id_from_metadata() instead.
    This function loads all metadata upfront which is inefficient.
    """
    print("⚠️  Warning: Using deprecated list_task_folders_in_benchmark function")
    run_folders = find_task_run_folders(bucket_name, benchmark_folder)

    task_folders = []
    for run_info in run_folders:
        metadata = read_json_from_gcs(bucket_name, run_info["metadata_path"])
        if metadata and "run_id" in metadata:
            task_folders.append(
                {
                    "folder": run_info["folder"],
                    "task_name": run_info["task_name"],
                    "task_id": metadata.get("task_id", run_info["task_name"]),
                    "run_id": metadata["run_id"],
                    "metadata": metadata,
                }
            )

    return task_folders
