#!/usr/bin/env python3
"""
Modal worker for extracting benchmark task metadata and files.

This worker:
1. Fetches task details from the Benchmark API (description, tags, metadata)
2. Downloads initial_files, golden_files, supplementary_files
3. Uploads everything to GCS alongside the conversation data

Output structure:
    gs://shortcut-training-data/langsmith-traces/benchmark/{benchmark_id}/dataset/
    └── task_metadata/
        └── {task_id}/
            ├── task_metadata.json
            ├── initial_files/
            │   └── ...
            ├── golden_files/
            │   └── ...
            └── supplementary_files/
                └── ...

Usage:
    # Extract metadata for a single task
    cd data-pipeline && modal run --env longdev -m src.workers.benchmark_task_metadata_worker \
        --benchmark-id benchmark_20251205_ede9f9c5 \
        --benchmark-api-key YOUR_BENCHMARK_API_KEY \
        --task-ids "googlemeta_combination_turn3_creation"

    # Extract metadata for all tasks in the benchmark traces
    cd data-pipeline && modal run --env longdev -m src.workers.benchmark_task_metadata_worker \
        --benchmark-id benchmark_20251205_ede9f9c5 \
        --benchmark-api-key YOUR_BENCHMARK_API_KEY \
        --all-tasks

    # Preview mode (don't upload files)
    cd data-pipeline && modal run --env longdev -m src.workers.benchmark_task_metadata_worker \
        --benchmark-id benchmark_20251205_ede9f9c5 \
        --benchmark-api-key YOUR_BENCHMARK_API_KEY \
        --task-ids "googlemeta_combination_turn3_creation" \
        --preview
"""

import json
import os
from typing import Any, Dict, List, Optional

from src.workers.config import (
    GCS_SECRET,
    INPUT_BUCKET,
    app,
    trace_image,
)

# Image with additional dependencies
task_metadata_image = trace_image.pip_install("httpx>=0.27.0")

# GCS endpoint for S3-compatible access
GCS_ENDPOINT = "https://storage.googleapis.com"

# Benchmark API configuration
BENCHMARK_API_URL = (
    "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run"
)


# =============================================================================
# API Functions
# =============================================================================


def fetch_task_details(task_id: str, api_key: str) -> Optional[Dict]:
    """Fetch detailed task information from the benchmark API."""
    import httpx

    headers = {"Authorization": f"ApiKey {api_key}"}

    with httpx.Client(timeout=60) as client:
        response = client.get(
            f"{BENCHMARK_API_URL}/v1/tasks/{task_id}",
            headers=headers,
        )
        if response.status_code == 404:
            return None
        response.raise_for_status()
        return response.json()


def fetch_file_content(file_path: str, api_key: str) -> Optional[bytes]:
    """Fetch file content from the benchmark API."""
    import httpx

    headers = {"Authorization": f"ApiKey {api_key}"}

    with httpx.Client(timeout=120) as client:
        # Strip leading slash and add benchmarks/ prefix
        clean_path = file_path.lstrip("/")
        full_path = f"benchmarks/{clean_path}"
        response = client.get(
            f"{BENCHMARK_API_URL}/files/{full_path}",
            headers=headers,
        )
        if response.status_code == 404:
            return None
        response.raise_for_status()
        return response.content


def parse_client_id(client_id: str) -> Optional[Dict[str, str]]:
    """Parse client_id to extract task_id and trial_number."""
    import re

    if not client_id:
        return None

    # First, strip :sess_XXX suffix if present
    # Session IDs can contain alphanumeric characters, not just hex
    client_id_clean = re.sub(r":sess_[a-zA-Z0-9_-]+/?$", "", client_id)

    # Format 1/2: benchmark_id:task_id_run_N
    match = re.match(r"^(benchmark_[^:]+):(.+)_run_(\d+)$", client_id_clean)
    if match:
        return {
            "benchmark_id": match.group(1),
            "task_id": match.group(2),
            "trial_number": match.group(3),
        }

    # Format 3/4: task_id_run_N (no benchmark prefix)
    match = re.match(r"^(.+)_run_(\d+)$", client_id_clean)
    if match:
        return {
            "benchmark_id": None,
            "task_id": match.group(1),
            "trial_number": match.group(2),
        }

    # Fallback: benchmark_id:task_id (no run number)
    match = re.match(r"^(benchmark_[^:]+):(.+)$", client_id_clean)
    if match:
        return {
            "benchmark_id": match.group(1),
            "task_id": match.group(2),
            "trial_number": "0",
        }

    return None


# =============================================================================
# Modal Functions
# =============================================================================


@app.function(
    image=task_metadata_image,
    secrets=[GCS_SECRET],
    timeout=600,  # 10 minutes per task
    memory=1024,  # 1GB
    max_containers=20,
)
def extract_and_upload_task_metadata(
    task_id: str,
    benchmark_id: str,
    api_key: str,
    split: str = "training",
    preview: bool = False,
) -> Dict[str, Any]:
    """
    Extract task metadata and files from Benchmark API and upload to GCS.

    Output structure:
        gs://shortcut-training-data/langsmith-traces/benchmark/{benchmark_id}/dataset/
        └── {split}/
            └── {task_id}/
                ├── init.xlsx (copy of initial file)
                ├── golden.xlsx (copy of golden file)
                ├── first_query.json
                ├── task_metadata.json
                ├── initial_files/
                ├── golden_files/
                └── attachments/
    """
    import boto3
    from botocore.config import Config

    access_key = os.environ.get("GOOGLE_ACCESS_KEY_ID")
    secret_key = os.environ.get("GOOGLE_ACCESS_KEY_SECRET")

    if not access_key or not secret_key:
        return {
            "status": "error",
            "error": "GCS credentials not found",
            "task_id": task_id,
        }

    # Fetch task details
    task_details = fetch_task_details(task_id, api_key)
    if not task_details:
        return {
            "status": "error",
            "error": f"Task {task_id} not found",
            "task_id": task_id,
        }

    result = {
        "status": "success",
        "task_id": task_id,
        "description": task_details.get("description", ""),
        "tags": task_details.get("tags", []),
        "files_uploaded": {
            "initial_files": 0,
            "golden_files": 0,
            "supplementary_files": 0,
        },
    }

    if preview:
        result["status"] = "preview"
        result["initial_files"] = task_details.get("initial_files", [])
        result["golden_files"] = task_details.get("golden_files", [])
        result["supplementary_files"] = task_details.get("supplementary_files", [])
        return result

    # Setup GCS client
    client = boto3.client(
        "s3",
        endpoint_url=GCS_ENDPOINT,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path", "payload_signing_enabled": False},
            request_checksum_calculation="when_required",
            response_checksum_validation="when_required",
        ),
    )

    base_path = f"langsmith-traces/benchmark/{benchmark_id}/dataset/{split}/{task_id}"

    # Upload task metadata JSON
    metadata_json = json.dumps(
        {
            "task_id": task_id,
            "description": task_details.get("description", ""),
            "tags": task_details.get("tags", []),
            "metadata": task_details.get("metadata", {}),
            "initial_files": task_details.get("initial_files", []),
            "golden_files": task_details.get("golden_files", []),
            "supplementary_files": task_details.get("supplementary_files", []),
        },
        indent=2,
    )
    client.put_object(
        Bucket=INPUT_BUCKET,
        Key=f"{base_path}/task_metadata.json",
        Body=metadata_json.encode("utf-8"),
        ContentType="application/json",
    )

    # Upload first_query.json with the task description as the query
    first_query_json = json.dumps(
        {"query": task_details.get("description", "")},
        indent=2,
    )
    client.put_object(
        Bucket=INPUT_BUCKET,
        Key=f"{base_path}/first_query.json",
        Body=first_query_json.encode("utf-8"),
        ContentType="application/json",
    )

    # Upload files for each category
    # Map category names: supplementary_files -> attachments
    file_categories = [
        ("initial_files", "initial_files", task_details.get("initial_files", [])),
        ("golden_files", "golden_files", task_details.get("golden_files", [])),
        (
            "supplementary_files",
            "attachments",
            task_details.get("supplementary_files", []),
        ),
    ]

    for orig_category, dest_folder, file_paths in file_categories:
        for file_path in file_paths or []:
            if not file_path:
                continue

            # Fetch file content from Benchmark API
            content = fetch_file_content(file_path, api_key)
            if content is None:
                print(f"  Warning: Could not fetch {file_path}")
                continue

            # Determine filename and GCS key
            original_filename = os.path.basename(file_path)
            ext = os.path.splitext(original_filename)[1]  # e.g., ".xlsx"

            # For initial_files: copy as init.{ext}
            # For golden_files: copy as golden.{ext}
            # For attachments: keep original filename
            if orig_category == "initial_files":
                gcs_key_original = f"{base_path}/{dest_folder}/{original_filename}"
                gcs_key_renamed = f"{base_path}/init{ext}"
            elif orig_category == "golden_files":
                gcs_key_original = f"{base_path}/{dest_folder}/{original_filename}"
                gcs_key_renamed = f"{base_path}/golden{ext}"
            else:
                gcs_key_original = f"{base_path}/{dest_folder}/{original_filename}"
                gcs_key_renamed = None

            # Determine content type
            content_type = "application/octet-stream"
            if original_filename.endswith(".json"):
                content_type = "application/json"
            elif original_filename.endswith(".csv"):
                content_type = "text/csv"
            elif original_filename.endswith(".xlsx"):
                content_type = (
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                )
            elif original_filename.endswith(".txt"):
                content_type = "text/plain"
            elif original_filename.endswith(".pdf"):
                content_type = "application/pdf"

            # Upload original file to category folder
            client.put_object(
                Bucket=INPUT_BUCKET,
                Key=gcs_key_original,
                Body=content,
                ContentType=content_type,
            )
            print(f"  Uploaded: {gcs_key_original}")

            # Also upload renamed copy (init.xlsx or golden.xlsx) at task root
            if gcs_key_renamed:
                client.put_object(
                    Bucket=INPUT_BUCKET,
                    Key=gcs_key_renamed,
                    Body=content,
                    ContentType=content_type,
                )
                print(f"  Uploaded: {gcs_key_renamed}")

            result["files_uploaded"][orig_category] += 1

    return result


@app.function(
    image=task_metadata_image,
    secrets=[GCS_SECRET],
    timeout=3600,  # 1 hour for orchestration
    memory=2048,
)
def run_task_metadata_extraction(
    benchmark_id: str,
    task_ids: List[str],
    api_key: str,
    task_splits: Dict[str, str],  # task_id -> "training" or "testing"
    preview: bool = False,
) -> Dict[str, Any]:
    """
    Orchestrator to extract task metadata for multiple tasks.
    """
    print(f"Extracting metadata for {len(task_ids)} tasks...")

    function_calls = []
    for task_id in task_ids:
        split = task_splits.get(task_id, "training")
        fc = extract_and_upload_task_metadata.spawn(
            task_id,
            benchmark_id,
            api_key,
            split,
            preview,
        )
        function_calls.append((task_id, fc))

    print(f"Waiting for {len(function_calls)} workers to complete...")
    results = []
    for task_id, fc in function_calls:
        result = fc.get()
        results.append(result)
        if result["status"] == "success":
            print(
                f"  ✓ {task_id}: uploaded {sum(result['files_uploaded'].values())} files"
            )
        elif result["status"] == "preview":
            total_files = (
                len(result.get("initial_files", []))
                + len(result.get("golden_files", []))
                + len(result.get("supplementary_files", []))
            )
            print(f"  [preview] {task_id}: {total_files} files")
        else:
            print(f"  ✗ {task_id}: {result.get('error', 'unknown error')}")

    # Aggregate results
    total_files = {"initial_files": 0, "golden_files": 0, "supplementary_files": 0}
    errors = []
    for r in results:
        if r["status"] == "error":
            errors.append(r.get("error", "unknown"))
        elif r["status"] == "success":
            for cat in total_files:
                total_files[cat] += r["files_uploaded"].get(cat, 0)

    return {
        "status": "success",
        "total_tasks": len(task_ids),
        "total_files": total_files,
        "errors": errors,
        "preview": preview,
    }


@app.function(
    image=task_metadata_image,
    secrets=[GCS_SECRET],
    timeout=600,
    memory=2048,
)
def get_task_ids_from_benchmark_traces(
    benchmark_id: str,
) -> List[str]:
    """Get unique task_ids from benchmark traces in GCS."""
    import duckdb

    access_key = os.environ.get("GOOGLE_ACCESS_KEY_ID")
    secret_key = os.environ.get("GOOGLE_ACCESS_KEY_SECRET")

    if not access_key or not secret_key:
        raise ValueError("GCS credentials not found")

    gcs_path = f"langsmith-traces/benchmark/{benchmark_id}"
    s3_path = f"s3://{INPUT_BUCKET}/{gcs_path}/**/*.parquet"

    con = duckdb.connect(":memory:")
    con.execute(f"""
        SET s3_endpoint='storage.googleapis.com';
        SET s3_access_key_id='{access_key}';
        SET s3_secret_access_key='{secret_key}';
        SET s3_url_style='path';
        SET s3_use_ssl=true;
        SET s3_region='auto';
    """)

    try:
        query = f"""
            SELECT DISTINCT extra
            FROM read_parquet('{s3_path}', union_by_name=true)
            WHERE extra IS NOT NULL
        """
        rows = con.execute(query).fetchall()
        con.close()

        task_ids = set()
        for row in rows:
            extra = row[0]
            if extra:
                try:
                    extra_dict = json.loads(extra) if isinstance(extra, str) else extra
                    client_id = extra_dict.get("metadata", {}).get("client_id")
                    if client_id:
                        parsed = parse_client_id(client_id)
                        if parsed and parsed.get("task_id"):
                            task_ids.add(parsed["task_id"])
                except (json.JSONDecodeError, TypeError, AttributeError):
                    pass

        return sorted(task_ids)

    except Exception as e:
        con.close()
        raise e


def fetch_tasks_by_tag(tag: str, api_key: str) -> Dict[str, Dict]:
    """Fetch all tasks with a specific tag from the benchmark API."""
    import httpx

    headers = {"Authorization": f"ApiKey {api_key}"}
    tasks = {}
    page = 1
    page_size = 100

    with httpx.Client(timeout=60) as client:
        while True:
            response = client.get(
                f"{BENCHMARK_API_URL}/v1/tasks",
                headers=headers,
                params={
                    "tags": tag,
                    "include_inactive": "false",
                    "page": page,
                    "page_size": page_size,
                },
            )
            response.raise_for_status()
            data = response.json()

            for task in data.get("tasks", []):
                task_id = task.get("task_id")
                if task_id:
                    tasks[task_id] = task

            if not data.get("has_more", False):
                break
            page += 1

    return tasks


def extract_prefix_from_tag(tag: str) -> str:
    """Extract version prefix from a tag like 'pv_release_v21' -> 'v21_'."""
    import re

    match = re.search(r"_(v\d+)$", tag)
    if match:
        return f"{match.group(1)}_"
    return ""


@app.local_entrypoint()
def main(
    benchmark_id: str,
    benchmark_api_key: str,
    task_ids: str = None,
    test_tag: str = None,
    all_tasks: bool = False,
    preview: bool = False,
):
    """
    CLI entrypoint for benchmark task metadata extraction.

    Example:
        # Extract metadata for specific tasks (all go to training)
        modal run --env longdev -m src.workers.benchmark_task_metadata_worker \\
            --benchmark-id benchmark_20251205_ede9f9c5 \\
            --benchmark-api-key YOUR_KEY \\
            --task-ids "googlemeta_combination_turn3_creation,another_task"

        # Extract with train/test split using test tag
        modal run --env longdev -m src.workers.benchmark_task_metadata_worker \\
            --benchmark-id benchmark_20251205_ede9f9c5 \\
            --benchmark-api-key YOUR_KEY \\
            --task-ids "googlemeta_combination_turn3_creation" \\
            --test-tag pv_release_v21

        # Extract metadata for all tasks in the benchmark
        modal run --env longdev -m src.workers.benchmark_task_metadata_worker \\
            --benchmark-id benchmark_20251205_ede9f9c5 \\
            --benchmark-api-key YOUR_KEY \\
            --all-tasks

        # Preview mode
        modal run --env longdev -m src.workers.benchmark_task_metadata_worker \\
            --benchmark-id benchmark_20251205_ede9f9c5 \\
            --benchmark-api-key YOUR_KEY \\
            --task-ids "googlemeta_combination_turn3_creation" \\
            --preview
    """
    print("=" * 80)
    print("BENCHMARK TASK METADATA EXTRACTION")
    print("=" * 80)
    print(f"Benchmark: {benchmark_id}")
    print(f"Test tag: {test_tag or 'None'}")
    print(f"Preview mode: {preview}")
    print()

    # Build task splits from test tag
    task_splits: Dict[str, str] = {}  # task_id -> "training" or "testing"

    if test_tag:
        print(f"Fetching tasks with tag '{test_tag}' from API...")
        test_tasks = fetch_tasks_by_tag(test_tag, benchmark_api_key)
        prefix = extract_prefix_from_tag(test_tag)
        print(f"  Found {len(test_tasks)} test tasks")
        print(f"  Using prefix '{prefix}' for matching")

        # Map test task IDs (with prefix stripped) to "testing" split
        for test_task_id in test_tasks.keys():
            if prefix and test_task_id.startswith(prefix):
                original_task_id = test_task_id[len(prefix) :]
            else:
                original_task_id = test_task_id
            task_splits[original_task_id] = "testing"
    else:
        print("No test tag provided - all tasks will go to 'training' split")

    # Determine task IDs to process
    task_id_list: List[str] = []

    if all_tasks:
        print("\nFetching task IDs from benchmark traces...")
        task_id_list = get_task_ids_from_benchmark_traces.remote(benchmark_id)
        print(f"  Found {len(task_id_list)} unique tasks")
    elif task_ids:
        task_id_list = [t.strip() for t in task_ids.split(",") if t.strip()]
        print(f"Processing {len(task_id_list)} specified tasks")
    else:
        print("ERROR: Must specify --task-ids or --all-tasks")
        return

    if not task_id_list:
        print("No tasks to process")
        return

    print(
        f"\nTasks to process: {task_id_list[:10]}{'...' if len(task_id_list) > 10 else ''}"
    )
    print()

    # Run extraction
    print("Starting extraction in Modal...")
    result = run_task_metadata_extraction.remote(
        benchmark_id=benchmark_id,
        task_ids=task_id_list,
        api_key=benchmark_api_key,
        task_splits=task_splits,
        preview=preview,
    )

    # Print summary
    print()
    print("=" * 80)
    print("SUMMARY")
    print("=" * 80)
    print(f"Total tasks processed: {result['total_tasks']}")

    if result.get("errors"):
        print(f"Errors: {len(result['errors'])}")
        for e in result["errors"][:5]:
            print(f"  - {e}")

    if not preview:
        print("\nFiles uploaded:")
        for category, count in result["total_files"].items():
            print(f"  {category}: {count}")

    output_path = (
        f"gs://{INPUT_BUCKET}/langsmith-traces/benchmark/{benchmark_id}/dataset/"
    )
    print(f"\nOutput location: {output_path}")
