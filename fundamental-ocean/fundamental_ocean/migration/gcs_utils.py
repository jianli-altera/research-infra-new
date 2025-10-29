#!/usr/bin/env python3
"""
GCS utility functions for reading benchmark data.
"""

import json
import os
import sys
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional

from dotenv import load_dotenv  # type: ignore
from google.cloud import storage  # type: ignore
from google.cloud.exceptions import NotFound  # type: ignore
from google.oauth2 import service_account  # type: ignore

from fundamental_ocean.models import (
    AgentTrace,
    BenchmarkExecution,
    Task,
    VerificationResult,
)

load_dotenv()


def download_folder_from_gcs(gcs_uri, local_destination):
    """
    Download all files from a GCS bucket folder to a local directory.

    Args:
        gcs_uri (str): GCS URI (e.g., 'gs://bucket/folder/subfolder/')
        local_destination (str): Local directory to save files
    """
    try:
        # Parse GCS URI
        if not gcs_uri.startswith("gs://"):
            raise ValueError(f"Invalid GCS URI: {gcs_uri}. Must start with 'gs://'")

        # Remove gs:// prefix and split into bucket and prefix
        uri_parts = gcs_uri[5:].rstrip("/").split("/", 1)
        bucket_name = uri_parts[0]
        folder_prefix = uri_parts[1] + "/" if len(uri_parts) > 1 else ""

        # Initialize the GCS client
        client = create_gcs_client()
        bucket = client.bucket(bucket_name)

        # Ensure local destination directory exists
        Path(local_destination).mkdir(parents=True, exist_ok=True)

        # List all blobs with the specified prefix
        blobs = bucket.list_blobs(prefix=folder_prefix)

        downloaded_count = 0
        total_size = 0

        print(f"Starting download from gs://{bucket_name}/{folder_prefix}")
        print(f"Local destination: {local_destination}")
        print("-" * 60)

        for blob in blobs:
            # Skip if it's just a folder marker (ends with /)
            if blob.name.endswith("/"):
                continue

            # Create the local file path, preserving folder structure
            relative_path = blob.name
            if folder_prefix and blob.name.startswith(folder_prefix):
                relative_path = blob.name[len(folder_prefix) :].lstrip("/")

            local_file_path = Path(local_destination) / relative_path

            # Create parent directories if they don't exist
            local_file_path.parent.mkdir(parents=True, exist_ok=True)

            try:
                print(f"Downloading: {blob.name} -> {local_file_path}")
                blob.download_to_filename(str(local_file_path))

                downloaded_count += 1
                total_size += blob.size or 0

                print(f"  ✓ Downloaded ({blob.size or 0:,} bytes)")

            except Exception as e:
                print(f"  ✗ Error downloading {blob.name}: {e}")
                continue

        print("-" * 60)
        print("Download complete!")
        print(f"Files downloaded: {downloaded_count}")
        print(f"Total size: {total_size:,} bytes ({total_size / 1024 / 1024:.2f} MB)")

        if downloaded_count == 0:
            print(
                f"⚠️  No files found with prefix '{folder_prefix}' in bucket '{bucket_name}'"
            )
            print("Please check:")
            print("  - Bucket name is correct")
            print("  - Folder path exists")
            print("  - You have proper permissions")

    except NotFound:
        print(f"❌ Error: Bucket '{bucket_name}' not found.")
        print("Please check the bucket name and your permissions.")
        sys.exit(1)

    except Exception as e:
        print(f"❌ Error: {e}")
        sys.exit(1)


@lru_cache(maxsize=1)
def create_gcs_client() -> storage.Client:
    """Create a GCS storage client with appropriate credentials.

    This function checks for GCS_CREDENTIALS_JSON environment variable first,
    which should contain a JSON string with service account credentials.
    If not found, falls back to default authentication methods:
    - GOOGLE_APPLICATION_CREDENTIALS environment variable
    - Application Default Credentials (ADC)

    Note: This function is cached using lru_cache to avoid creating multiple
    client instances. The same client instance will be reused across all calls.
    To clear the cache (e.g., after changing environment variables), use
    create_gcs_client.cache_clear()

    Returns:
        storage.Client: Configured GCS storage client
    """
    # Check for GCS_CREDENTIALS_JSON environment variable
    creds_json = os.getenv("GCS_CREDENTIALS_JSON", "")
    if not creds_json:
        creds_json = os.getenv("GCP_CREDENTIALS_JSON", "")
    if not creds_json:
        raise Exception("no google credentials json found")

    if creds_json:
        try:
            # Parse the JSON string
            creds_dict = json.loads(creds_json)
            if isinstance(creds_dict, str):
                creds_dict = json.loads(creds_dict)

            # Create credentials from the service account info
            credentials = service_account.Credentials.from_service_account_info(
                creds_dict
            )

            return storage.Client(credentials=credentials)
        except json.JSONDecodeError as e:
            print(f"⚠️ Failed to parse GCS_CREDENTIALS_JSON: {e}")
            print("Falling back to default authentication...")
        except Exception as e:
            print(f"⚠️ Failed to create credentials from GCS_CREDENTIALS_JSON: {e}")
            print("Falling back to default authentication...")

    # Fall back to default authentication (GOOGLE_APPLICATION_CREDENTIALS or ADC)
    # Note: Removed print statement that was corrupting JSON output to stdout
    # If debugging is needed, use: print("...", file=sys.stderr)
    return storage.Client()


def read_json_from_gcs(
    bucket_name: str, blob_path: str, storage_client: Optional[storage.Client] = None
) -> Optional[Dict]:
    """Read JSON file directly from GCS."""
    try:
        client = storage_client or create_gcs_client()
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
    bucket_name: str,
    folder_prefix: str = "task/",
    days_back: Optional[int] = None,
    storage_client: Optional[storage.Client] = None,
) -> List[str]:
    """List all task folders in the GCS bucket, optionally filtered by date."""
    from datetime import datetime, timedelta

    client = storage_client or create_gcs_client()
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


def list_request_folders(
    bucket_name: str,
    folder_prefix: str = "task/",
    cutoff_date: Optional[datetime] = None,
    storage_client: Optional[storage.Client] = None,
    verbose: bool = False,
) -> List[str]:
    """List all request folders in the GCS bucket, optionally filtered by creation time.

    This function looks for request folders (e.g., task/{request-id}/) rather than
    individual task folders (e.g., task/{request-id}/task_{task-id}/).
    """

    client = storage_client or create_gcs_client()
    bucket = client.bucket(bucket_name)
    blobs = bucket.list_blobs(prefix=folder_prefix)

    # Get unique request folders (not individual task folders)
    request_folders = set()
    request_folder_times = {}  # Track earliest blob time for each request folder

    if verbose:
        print(f"🔍 Scanning bucket '{bucket_name}' with prefix '{folder_prefix}'")
        if cutoff_date:
            print(f"📅 Filtering for traces created after: {cutoff_date.isoformat()}")

    blob_count = 0
    filtered_count = 0

    for blob in blobs:
        blob_count += 1

        # Check if blob is within timeframe
        if cutoff_date and blob.time_created:
            if blob.time_created < cutoff_date:
                filtered_count += 1
                continue

        if verbose and blob_count <= 10:  # Show first 10 blobs for debugging
            print(f"  Found blob: {blob.name} (created: {blob.time_created})")
        elif verbose and blob_count == 11:
            print("  ... (showing first 10 of many blobs)")

        # Extract request folder from path like "task/{request-id}/task_{task-uuid}.json"
        path_parts = blob.name.split("/")

        # Look for request folders (second level after "task/")
        if len(path_parts) >= 2 and path_parts[0] == "task":
            request_id = path_parts[1]
            request_folder = f"task/{request_id}"

            # Track the earliest blob time for this request folder
            if (
                request_folder not in request_folder_times
                or blob.time_created < request_folder_times[request_folder]
            ):
                request_folder_times[request_folder] = blob.time_created

            request_folders.add(request_folder)
            if (
                verbose and len(request_folders) <= 5
            ):  # Show first few request folders found
                print(f"  📁 Found request folder: {request_folder}")

    if verbose:
        print(f"📊 Total blobs scanned: {blob_count}")
        if cutoff_date:
            print(f"🚫 Filtered out {filtered_count} blobs older than cutoff date")
        print(f"📁 Total request folders found: {len(request_folders)}")

    # Sort by creation time if we have timeframe filtering
    if cutoff_date and request_folder_times:
        sorted_folders = sorted(
            request_folder_times.items(), key=lambda x: x[1], reverse=True
        )
        return [folder for folder, _ in sorted_folders]
    else:
        return sorted(list(request_folders))


def extract_task_from_gcs(bucket_name: str, task_folder: str) -> Optional[Task]:
    """Extract task definition from GCS."""
    print(f"    Extracting task from: {task_folder}")

    # Find the task definition file in the folder
    # Structure: task/{uuid}/task_{task_uuid}.json
    client = create_gcs_client()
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
    from fundamental_ocean.models import UserExecution

    # Find task definition and result files
    client = create_gcs_client()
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
    client = create_gcs_client()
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
