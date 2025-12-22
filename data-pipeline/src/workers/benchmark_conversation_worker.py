#!/usr/bin/env python3
"""
Modal worker for extracting conversations from benchmark traces.

This worker:
1. Loads benchmark traces from GCS parquet files
2. Extracts client_id from trace metadata to get task_id and trial_number
3. Looks up task_id in the train/test split (from API tag)
4. Extracts conversations using maximal sequence logic (parallelized)
5. Writes to GCS dataset folder with train/test split

Output structure:
    gs://shortcut-training-data/langsmith-traces/benchmark/{benchmark_id}/dataset/
    ├── training/
    │   └── {task_id}/
    │       └── conversation_{trace_id}.jsonl
    └── testing/
        └── {task_id}/
            └── conversation_{trace_id}.jsonl

Usage:
    # Process a benchmark with test tag
    cd data-pipeline && modal run --env longdev -m src.workers.benchmark_conversation_worker \
        --benchmark-id benchmark_20251205_ede9f9c5 \
        --test-tag pv_release_v21 \
        --benchmark-api-key YOUR_BENCHMARK_API_KEY

    # Preview mode (don't write files)
    cd data-pipeline && modal run --env longdev -m src.workers.benchmark_conversation_worker \
        --benchmark-id benchmark_20251205_ede9f9c5 \
        --test-tag pv_release_v21 \
        --benchmark-api-key YOUR_BENCHMARK_API_KEY \
        --preview

    # Without test tag (all tasks go to training)
    cd data-pipeline && modal run --env longdev -m src.workers.benchmark_conversation_worker \
        --benchmark-id benchmark_20251205_ede9f9c5
"""

import json
import os
import re
from collections import defaultdict
from typing import Any, Dict, List, Optional

from src.workers.config import (
    GCS_SECRET,
    INPUT_BUCKET,
    app,
    trace_image,
)

# Image with additional dependencies
conversation_image = trace_image.pip_install("httpx>=0.27.0")

# GCS endpoint for S3-compatible access
GCS_ENDPOINT = "https://storage.googleapis.com"

# Benchmark API configuration
BENCHMARK_API_URL = (
    "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run"
)


# =============================================================================
# Core Extraction Functions
# =============================================================================


def get_messages_from_llm_run(run: Dict) -> List[Dict]:
    """Extract messages from an LLM run."""
    messages = []

    inputs = run.get("parsed_inputs")
    if not inputs or not isinstance(inputs, dict):
        return messages

    messages_array = inputs.get("messages", [[]])
    if not messages_array or len(messages_array) == 0:
        return messages

    raw_messages = messages_array[0]
    if not raw_messages:
        return messages

    for msg in raw_messages:
        if isinstance(msg, dict) and "kwargs" in msg:
            kwargs = msg.get("kwargs", {})
            content = kwargs.get("content", "")

            msg_id = msg.get("id", [])
            msg_type = msg_id[-1] if msg_id else "unknown"

            type_map = {
                "HumanMessage": "human",
                "AIMessage": "ai",
                "ToolMessage": "tool",
                "SystemMessage": "system",
            }
            simple_type = type_map.get(msg_type, msg_type.lower())

            message = {
                "type": simple_type,
                "content": content,
            }

            if "tool_calls" in kwargs:
                message["tool_calls"] = kwargs["tool_calls"]
            if "tool_call_id" in kwargs:
                message["tool_call_id"] = kwargs["tool_call_id"]

            messages.append(message)

    return messages


def is_prefix_of(smaller: List[Dict], larger: List[Dict]) -> bool:
    """Check if smaller is a prefix of larger."""
    if len(smaller) > len(larger):
        return False
    if len(smaller) == 0:
        return True

    try:
        for i in range(len(smaller)):
            if smaller[i].get("type") != larger[i].get("type"):
                return False
            smaller_content = smaller[i].get("content", [])
            larger_content = larger[i].get("content", [])
            if isinstance(smaller_content, list) and isinstance(larger_content, list):
                if len(smaller_content) != len(larger_content):
                    return False
            elif isinstance(smaller_content, str) and isinstance(larger_content, str):
                if smaller_content != larger_content:
                    return False
        return True
    except (IndexError, KeyError, TypeError):
        return False


def find_maximal_sequences(message_sequences: List[List[Dict]]) -> List[List[Dict]]:
    """Find maximal message sequences (remove prefixes)."""
    maximal = []
    for messages in message_sequences:
        if not messages:
            continue

        is_contained = False
        for max_msgs in maximal:
            if is_prefix_of(messages, max_msgs):
                is_contained = True
                break

        if not is_contained:
            to_remove = []
            for j, max_msgs in enumerate(maximal):
                if is_prefix_of(max_msgs, messages):
                    to_remove.append(j)

            for j in reversed(to_remove):
                maximal.pop(j)
            maximal.append(messages)

    return maximal


def extract_conversations_from_runs(runs: List[Dict]) -> List[Dict]:
    """Extract conversations from a list of LLM run dicts."""
    # Sort by start_time
    runs = sorted(runs, key=lambda x: x.get("start_time", ""))

    message_sequences = []
    for run in runs:
        messages = get_messages_from_llm_run(run)
        if messages:
            message_sequences.append(messages)

    maximal_sequences = find_maximal_sequences(message_sequences)

    conversations = []
    for conv_idx, messages in enumerate(maximal_sequences):
        num_turns = sum(1 for msg in messages if msg.get("type") in ["human", "ai"])

        # Calculate total tokens
        total_tokens = sum(
            run.get("total_tokens", 0) or 0
            for run in runs
            if run.get("total_tokens") is not None
        )

        conversation = {
            "conversation_id": conv_idx,
            "num_turns": num_turns,
            "num_messages": len(messages),
            "turns": messages,
            "metadata": {
                "num_llm_calls": len(runs),
                "first_run_time": runs[0].get("start_time") if runs else None,
                "last_run_time": runs[-1].get("end_time") if runs else None,
                "total_tokens": total_tokens if total_tokens > 0 else None,
            },
        }
        conversations.append(conversation)

    return conversations


# =============================================================================
# Client ID Parsing
# =============================================================================


def parse_client_id(client_id: str) -> Optional[Dict[str, str]]:
    """
    Parse client_id to extract task_id and trial_number.

    Formats supported:
    1. {benchmark_id}:{task_id}_run_{trial_number}:sess_{session_id}
       Example: benchmark_20251205_ede9f9c5:create_holiday_planner_run_1:sess_abc123
    2. {benchmark_id}:{task_id}_run_{trial_number}
       Example: benchmark_20251205_ede9f9c5:create_holiday_planner_run_1
    3. {task_id}_run_{trial_number}:sess_{session_id}
       Example: extracting_historicals_pdf_deere_run_0:sess_7e5143254fb3
    4. {task_id}_run_{trial_number}
       Example: create_holiday_planner_run_1
    """
    if not client_id:
        return None

    # First, strip :sess_XXX suffix if present (can appear in any format)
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


def extract_client_id_from_runs(runs: List[Dict]) -> Optional[str]:
    """Extract client_id from runs by looking at the extra/metadata field."""
    for run in runs:
        extra = run.get("extra")
        if extra:
            try:
                if isinstance(extra, str):
                    extra = json.loads(extra)
                metadata = extra.get("metadata", {})
                client_id = metadata.get("client_id")
                if client_id:
                    return client_id
            except (json.JSONDecodeError, TypeError, AttributeError):
                continue

        metadata = run.get("metadata")
        if metadata:
            try:
                if isinstance(metadata, str):
                    metadata = json.loads(metadata)
                client_id = metadata.get("client_id")
                if client_id:
                    return client_id
            except (json.JSONDecodeError, TypeError, AttributeError):
                continue

    return None


# =============================================================================
# API Functions (run locally or in Modal)
# =============================================================================


def fetch_tasks_by_tag(tag: str, api_key: str) -> Dict[str, Dict]:
    """Fetch task IDs from the benchmark API by tag."""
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
    """Extract the version prefix from a tag name."""
    if "_v" in tag:
        version = tag.split("_v")[-1]
        return f"v{version}_"
    return ""


def build_task_metadata(test_tag: str, api_key: str) -> Dict[str, Dict]:
    """Build task metadata dict from test tag."""
    if not test_tag or not api_key:
        return {}

    test_tasks = fetch_tasks_by_tag(test_tag, api_key)
    prefix = extract_prefix_from_tag(test_tag)

    task_metadata: Dict[str, Dict] = {}
    for test_task_id in test_tasks.keys():
        if prefix and test_task_id.startswith(prefix):
            original_task_id = test_task_id[len(prefix) :]
        else:
            original_task_id = test_task_id

        task_metadata[original_task_id] = {
            "split": "testing",
            "is_test": True,
            "test_task_id": test_task_id,
        }

    return task_metadata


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


def extract_task_files(
    task_id: str,
    api_key: str,
    output_dir: str,
) -> Dict[str, Any]:
    """
    Extract task details and files from the benchmark API.

    Returns a dict with task metadata and file paths.
    """
    import os

    # Fetch task details
    task_details = fetch_task_details(task_id, api_key)
    if not task_details:
        return {"status": "error", "error": f"Task {task_id} not found"}

    result = {
        "status": "success",
        "task_id": task_id,
        "description": task_details.get("description", ""),
        "tags": task_details.get("tags", []),
        "metadata": task_details.get("metadata", {}),
        "files": {
            "initial_files": [],
            "golden_files": [],
            "supplementary_files": [],
        },
    }

    # Create output directory
    task_dir = os.path.join(output_dir, task_id)
    os.makedirs(task_dir, exist_ok=True)

    # Download files for each category
    file_categories = [
        ("initial_files", task_details.get("initial_files", [])),
        ("golden_files", task_details.get("golden_files", [])),
        ("supplementary_files", task_details.get("supplementary_files", [])),
    ]

    for category, file_paths in file_categories:
        category_dir = os.path.join(task_dir, category)
        if file_paths:
            os.makedirs(category_dir, exist_ok=True)

        for file_path in file_paths:
            if not file_path:
                continue

            # Fetch file content
            content = fetch_file_content(file_path, api_key)
            if content is None:
                print(f"  Warning: Could not fetch {file_path}")
                continue

            # Determine local filename (use basename or full path structure)
            # Keep directory structure for nested files
            local_path = os.path.join(category_dir, os.path.basename(file_path))

            # Write file
            with open(local_path, "wb") as f:
                f.write(content)

            result["files"][category].append(
                {
                    "remote_path": file_path,
                    "local_path": local_path,
                    "size": len(content),
                }
            )

    # Write task metadata as JSON
    metadata_path = os.path.join(task_dir, "task_metadata.json")
    with open(metadata_path, "w") as f:
        json.dump(
            {
                "task_id": task_id,
                "description": task_details.get("description", ""),
                "tags": task_details.get("tags", []),
                "metadata": task_details.get("metadata", {}),
                "initial_files": task_details.get("initial_files", []),
                "golden_files": task_details.get("golden_files", []),
                "supplementary_files": task_details.get("supplementary_files", []),
            },
            f,
            indent=2,
        )
    result["metadata_path"] = metadata_path

    return result


# =============================================================================
# Modal Functions
# =============================================================================


@app.function(
    image=conversation_image,
    secrets=[GCS_SECRET],
    timeout=3600,  # 1 hour for orchestration
    memory=2048,  # 2GB - just needs to hold trace IDs
)
def run_extraction(
    benchmark_id: str,
    task_metadata: Dict[str, Dict],
    min_turns: int = 1,
    preview: bool = False,
    batch_size: int = 50,  # kept for API compat but not used
    filter_task_ids: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Orchestrator function that runs entirely within Modal.

    Gets list of trace_ids, then spawns one worker per trace for maximum parallelism
    and minimum memory per worker.
    """
    import duckdb

    access_key = os.environ.get("GOOGLE_ACCESS_KEY_ID")
    secret_key = os.environ.get("GOOGLE_ACCESS_KEY_SECRET")

    if not access_key or not secret_key:
        return {"status": "error", "error": "GCS credentials not found"}

    gcs_path = f"langsmith-traces/benchmark/{benchmark_id}"
    s3_path = f"s3://{INPUT_BUCKET}/{gcs_path}/**/*.parquet"

    print(f"Scanning traces from: gs://{INPUT_BUCKET}/{gcs_path}/")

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
        # Get distinct trace_ids with one sample extra per trace for client_id extraction
        # Use FIRST with filter to get non-null extra values
        query = f"""
            SELECT trace_id, FIRST(extra) FILTER (WHERE extra IS NOT NULL) as extra
            FROM read_parquet('{s3_path}', union_by_name=true)
            GROUP BY trace_id
        """
        trace_rows = con.execute(query).fetchall()

        # Get total count for stats
        count_query = f"""
            SELECT COUNT(*) as total_runs
            FROM read_parquet('{s3_path}', union_by_name=true)
        """
        total_runs = con.execute(count_query).fetchone()[0]
        con.close()

        # Extract trace_ids and filter by task_id if specified
        trace_ids = []
        sample_client_ids = []  # Debug: collect samples
        all_task_ids_found = set()  # Debug: collect all parsed task_ids

        for row in trace_rows:
            trace_id, extra = row[0], row[1]

            # Extract client_id from extra.metadata.client_id
            client_id = None
            if extra:
                try:
                    extra_dict = json.loads(extra) if isinstance(extra, str) else extra
                    client_id = extra_dict.get("metadata", {}).get("client_id")
                except (json.JSONDecodeError, TypeError, AttributeError):
                    pass

            # Debug: collect sample client_ids
            if client_id and len(sample_client_ids) < 5:
                sample_client_ids.append(client_id)

            # Parse client_id to get task_id
            if filter_task_ids:
                if not client_id:
                    continue  # No client_id, skip when filtering
                parsed = parse_client_id(client_id)
                if parsed:
                    task_id = parsed["task_id"]
                    all_task_ids_found.add(task_id)  # Debug
                    if task_id not in filter_task_ids:
                        continue  # Skip this trace
                else:
                    continue  # Can't parse, skip when filtering

            trace_ids.append(trace_id)

        # Debug output
        if sample_client_ids:
            print(f"Sample client_ids found: {sample_client_ids}")
        if filter_task_ids and all_task_ids_found:
            print(
                f"All unique task_ids found (first 20): {list(all_task_ids_found)[:20]}"
            )

        unique_traces = len(trace_ids)
        print(f"Found {total_runs} runs across {len(trace_rows)} traces")
        if filter_task_ids:
            print(
                f"Filtered to {unique_traces} traces matching task_ids: {filter_task_ids}"
            )

    except Exception as e:
        con.close()
        if "No files found" in str(e) or "does not exist" in str(e).lower():
            return {"status": "error", "error": f"No parquet files found at {s3_path}"}
        raise

    # Spawn one worker per trace - maximum parallelism, minimum memory
    if filter_task_ids:
        print(f"Filtering to task_ids: {filter_task_ids}")
    print(f"Spawning {unique_traces} parallel workers (one per trace)...")

    function_calls = []
    for trace_id in trace_ids:
        fc = process_single_trace.spawn(
            trace_id,
            benchmark_id,
            task_metadata,
            min_turns,
            preview,
            filter_task_ids,
        )
        function_calls.append(fc)

    # Wait for all results
    print(f"Waiting for {len(function_calls)} workers to complete...")
    results = [fc.get() for fc in function_calls]

    # Aggregate results
    total_files = {"training": 0, "testing": 0}
    total_conversations = {"training": 0, "testing": 0}
    all_task_counts: Dict[str, int] = defaultdict(int)
    errors = []

    for result in results:
        if result["status"] == "error":
            errors.append(result.get("error", "Unknown error"))
            continue

        if preview:
            total_conversations["training"] += result.get("training_count", 0)
            total_conversations["testing"] += result.get("testing_count", 0)
        else:
            total_files["training"] += result.get("training_files", 0)
            total_files["testing"] += result.get("testing_files", 0)
            total_conversations["training"] += result.get("training_count", 0)
            total_conversations["testing"] += result.get("testing_count", 0)

        task_id = result.get("task_id")
        conv_count = result.get("conversation_count", 0)
        if task_id and conv_count > 0:
            all_task_counts[task_id] += conv_count

    return {
        "status": "success",
        "total_traces": unique_traces,
        "total_runs": total_runs,
        "num_workers": unique_traces,
        "errors": errors,
        "total_files": total_files,
        "total_conversations": total_conversations,
        "task_counts": dict(all_task_counts),
        "preview": preview,
    }


@app.function(
    image=conversation_image,
    secrets=[GCS_SECRET],
    timeout=300,  # 5 minutes per trace
    memory=512,  # 512MB per worker - single trace is tiny
    max_containers=50,  # Max 50 concurrent containers
)
def process_single_trace(
    trace_id: str,
    benchmark_id: str,
    task_metadata: Dict[str, Dict],
    min_turns: int,
    preview: bool,
    filter_task_ids: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Process a single trace - load its runs, extract conversations, write to GCS.

    Minimal memory footprint since we only load one trace at a time.
    """
    import boto3
    import duckdb
    from botocore.config import Config

    access_key = os.environ.get("GOOGLE_ACCESS_KEY_ID")
    secret_key = os.environ.get("GOOGLE_ACCESS_KEY_SECRET")

    if not access_key or not secret_key:
        return {
            "status": "error",
            "error": "GCS credentials not found",
            "trace_id": trace_id,
        }

    gcs_path = f"langsmith-traces/benchmark/{benchmark_id}"
    s3_path = f"s3://{INPUT_BUCKET}/{gcs_path}/**/*.parquet"

    # Load only the runs for this single trace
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
        # Check available columns (cached by DuckDB across queries)
        schema_query = f"""
            SELECT column_name
            FROM (DESCRIBE SELECT * FROM read_parquet('{s3_path}', union_by_name=true) LIMIT 1)
        """
        available_cols = [row[0] for row in con.execute(schema_query).fetchall()]

        required_cols = [
            "run_type",
            "inputs",
            "trace_id",
            "start_time",
            "end_time",
            "total_tokens",
        ]

        select_cols = [col for col in required_cols if col in available_cols]

        metadata_cols = ["metadata", "extra"]
        for col in metadata_cols:
            if col in available_cols and col not in select_cols:
                select_cols.append(col)

        # Load only this trace's runs
        query = f"""
            SELECT {", ".join(select_cols)}
            FROM read_parquet('{s3_path}', union_by_name=true)
            WHERE trace_id = '{trace_id}'
        """
        rows = con.execute(query).fetchall()
        col_names = select_cols
        con.close()

    except Exception as e:
        con.close()
        return {"status": "error", "error": str(e), "trace_id": trace_id}

    # Convert rows to dicts
    all_runs = []
    for row in rows:
        run_dict = dict(zip(col_names, row))
        if "start_time" in run_dict and run_dict["start_time"] is not None:
            run_dict["start_time"] = str(run_dict["start_time"])
        if "end_time" in run_dict and run_dict["end_time"] is not None:
            run_dict["end_time"] = str(run_dict["end_time"])
        all_runs.append(run_dict)

    if not all_runs:
        return {
            "status": "success",
            "trace_id": trace_id,
            "task_id": "unknown",
            "conversation_count": 0,
            "training_count": 0,
            "testing_count": 0,
            "training_files": 0,
            "testing_files": 0,
        }

    # Extract client_id to get task_id
    client_id = extract_client_id_from_runs(all_runs)
    parsed = parse_client_id(client_id) if client_id else None

    if parsed:
        task_id = parsed["task_id"]
        trial_number = parsed["trial_number"]
    else:
        task_id = "unknown"
        trial_number = "0"

    # Filter by task_ids if specified
    if filter_task_ids and task_id not in filter_task_ids:
        return {
            "status": "skipped",
            "trace_id": trace_id,
            "task_id": task_id,
            "reason": "not in filter_task_ids",
            "conversation_count": 0,
            "training_count": 0,
            "testing_count": 0,
            "training_files": 0,
            "testing_files": 0,
        }

    # Determine split
    task_meta = task_metadata.get(task_id, {})
    split = task_meta.get("split", "training")

    # Debug: log matching info
    is_in_metadata = task_id in task_metadata
    print(
        f"  trace={trace_id[:8]}... task_id='{task_id}' in_metadata={is_in_metadata} split={split}"
    )

    if split == "train":
        split = "training"
    elif split == "test":
        split = "testing"
    elif split not in ["training", "testing"]:
        split = "training"

    # Filter to LLM runs and parse inputs
    llm_runs = []
    for run in all_runs:
        if run.get("run_type") == "llm":
            inputs = run.get("inputs")
            if isinstance(inputs, str):
                try:
                    run["parsed_inputs"] = json.loads(inputs)
                except json.JSONDecodeError:
                    run["parsed_inputs"] = None
            else:
                run["parsed_inputs"] = inputs
            llm_runs.append(run)

    if not llm_runs:
        return {
            "status": "success",
            "trace_id": trace_id,
            "task_id": task_id,
            "conversation_count": 0,
            "training_count": 0,
            "testing_count": 0,
            "training_files": 0,
            "testing_files": 0,
        }

    # Extract conversations
    conversations = extract_conversations_from_runs(llm_runs)

    # Filter by min_turns
    valid_conversations = [c for c in conversations if c["num_turns"] >= min_turns]

    if not valid_conversations:
        return {
            "status": "success",
            "trace_id": trace_id,
            "task_id": task_id,
            "conversation_count": 0,
            "training_count": 0,
            "testing_count": 0,
            "training_files": 0,
            "testing_files": 0,
        }

    training_count = len(valid_conversations) if split == "training" else 0
    testing_count = len(valid_conversations) if split == "testing" else 0

    if preview:
        return {
            "status": "preview",
            "trace_id": trace_id,
            "task_id": task_id,
            "conversation_count": len(valid_conversations),
            "training_count": training_count,
            "testing_count": testing_count,
        }

    # Write to GCS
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

    base_path = f"langsmith-traces/benchmark/{benchmark_id}/dataset"
    output_key = f"{base_path}/{split}/{task_id}/conversation_{trace_id}.jsonl"

    lines = []
    for conv in valid_conversations:
        conv_obj = {
            "trace_id": trace_id,
            "task_id": task_id,
            "trial_number": trial_number,
            "benchmark_id": benchmark_id,
            "conversation_id": f"{trace_id}_{conv['conversation_id']}",
            "num_turns": conv["num_turns"],
            "num_messages": conv["num_messages"],
            "turns": conv["turns"],
            "metadata": conv["metadata"],
        }
        if task_meta:
            conv_obj["task_metadata"] = {
                "is_test": task_meta.get("is_test", False),
                "test_task_id": task_meta.get("test_task_id", ""),
            }
        lines.append(json.dumps(conv_obj))

    content = "\n".join(lines) + "\n"

    client.put_object(
        Bucket=INPUT_BUCKET,
        Key=output_key,
        Body=content.encode("utf-8"),
        ContentType="application/x-ndjson",
    )

    return {
        "status": "success",
        "trace_id": trace_id,
        "task_id": task_id,
        "conversation_count": len(valid_conversations),
        "training_count": training_count,
        "testing_count": testing_count,
        "training_files": 1 if split == "training" else 0,
        "testing_files": 1 if split == "testing" else 0,
    }


@app.local_entrypoint()
def main(
    benchmark_id: str,
    test_tag: str = None,
    benchmark_api_key: str = None,
    min_turns: int = 1,
    preview: bool = False,
    batch_size: int = 50,
    task_ids: str = None,
):
    """
    CLI entrypoint for benchmark conversation extraction.

    Runs the orchestrator function in Modal which spawns parallel workers.

    Example:
        # With test tag
        modal run --env longdev -m src.workers.benchmark_conversation_worker \\
            --benchmark-id benchmark_20251205_ede9f9c5 \\
            --test-tag pv_release_v21 \\
            --benchmark-api-key YOUR_BENCHMARK_API_KEY

        # Preview mode
        modal run --env longdev -m src.workers.benchmark_conversation_worker \\
            --benchmark-id benchmark_20251205_ede9f9c5 \\
            --test-tag pv_release_v21 \\
            --benchmark-api-key YOUR_BENCHMARK_API_KEY \\
            --preview

        # Without test tag (all to training)
        modal run --env longdev -m src.workers.benchmark_conversation_worker \\
            --benchmark-id benchmark_20251205_ede9f9c5

        # Filter to specific tasks (comma-separated)
        modal run --env longdev -m src.workers.benchmark_conversation_worker \\
            --benchmark-id benchmark_20251205_ede9f9c5 \\
            --task-ids "extracting_historicals_pdf_deere,ey_ipo_global_trends"
    """
    # Parse task_ids filter
    filter_task_ids = None
    if task_ids:
        filter_task_ids = [t.strip() for t in task_ids.split(",") if t.strip()]

    print("=" * 80)
    print("BENCHMARK CONVERSATION EXTRACTION")
    print("=" * 80)
    print(f"Benchmark: {benchmark_id}")
    print(f"Test tag: {test_tag or 'None'}")
    print(f"Min turns: {min_turns}")
    print(f"Preview mode: {preview}")
    if filter_task_ids:
        print(f"Filtering to tasks: {filter_task_ids}")
    print()

    # Build task metadata from test tag (runs locally, small data)
    task_metadata: Dict[str, Dict] = {}

    if test_tag:
        if not benchmark_api_key:
            print("ERROR: --benchmark-api-key required when using --test-tag")
            return

        print(f"Fetching tasks with tag '{test_tag}' from API...")
        task_metadata = build_task_metadata(test_tag, benchmark_api_key)
        prefix = extract_prefix_from_tag(test_tag)
        print(f"  Found {len(task_metadata)} test tasks")
        print(f"  Using prefix '{prefix}' for matching")
        # Debug: show first 10 test task IDs
        test_task_ids = list(task_metadata.keys())[:10]
        print(f"  Sample test task IDs (original): {test_task_ids}")
    else:
        print("No test tag provided - all tasks will go to 'training' split")

    # Run extraction entirely in Modal
    print()
    print("Starting extraction in Modal...")
    result = run_extraction.remote(
        benchmark_id=benchmark_id,
        task_metadata=task_metadata,
        min_turns=min_turns,
        preview=preview,
        batch_size=batch_size,
        filter_task_ids=filter_task_ids,
    )

    if result["status"] != "success":
        print(f"ERROR: {result.get('error', 'Unknown error')}")
        return

    # Print summary
    print()
    print("=" * 80)
    print("SUMMARY")
    print("=" * 80)
    print(f"Total traces: {result['total_traces']}")
    print(f"Total runs: {result['total_runs']}")
    print(f"Workers spawned: {result['num_workers']}")

    if result.get("errors"):
        print(f"Errors: {len(result['errors'])}")
        for e in result["errors"][:5]:
            print(f"  - {e}")

    print("\nConversations extracted:")
    print(f"  training: {result['total_conversations']['training']}")
    print(f"  testing: {result['total_conversations']['testing']}")

    if not preview:
        print("\nFiles written:")
        print(f"  training: {result['total_files']['training']}")
        print(f"  testing: {result['total_files']['testing']}")

    output_path = (
        f"gs://{INPUT_BUCKET}/langsmith-traces/benchmark/{benchmark_id}/dataset/"
    )
    print(f"\nOutput location: {output_path}")

    print("\nTop 10 tasks by conversation count:")
    task_counts = result.get("task_counts", {})
    for task_id, count in sorted(task_counts.items(), key=lambda x: -x[1])[:10]:
        print(f"  {task_id}: {count}")

    # Extract task metadata and files for all tasks that had conversations
    if benchmark_api_key and task_counts and not preview:
        print()
        print("=" * 80)
        print("TASK METADATA EXTRACTION")
        print("=" * 80)
        tasks_to_extract = list(task_counts.keys())
        print(f"Extracting metadata for {len(tasks_to_extract)} tasks...")

        metadata_result = run_task_metadata_extraction.remote(
            benchmark_id=benchmark_id,
            task_ids=tasks_to_extract,
            api_key=benchmark_api_key,
            task_metadata=task_metadata,
            preview=False,
        )

        print(f"\nTask metadata extraction complete:")
        print(f"  Tasks processed: {metadata_result.get('total_tasks', 0)}")
        print(
            f"  Files uploaded: {sum(metadata_result.get('total_files', {}).values())}"
        )
        if metadata_result.get("errors"):
            print(f"  Errors: {len(metadata_result['errors'])}")


# =============================================================================
# Task Metadata Extraction Functions
# =============================================================================


@app.function(
    image=conversation_image,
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
                ├── task_metadata.json
                ├── first_query.json
                ├── initial_files/
                │   └── ...
                ├── golden_files/
                │   └── ...
                └── supplementary_files/
                    └── ...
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
        for idx, file_path in enumerate(file_paths or []):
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

            # For initial_files: copy as init.xlsx (or init.{ext})
            # For golden_files: copy as golden.xlsx (or golden.{ext})
            # For attachments: keep original filename
            if orig_category == "initial_files":
                # Upload with original name and also as init.{ext}
                gcs_key_original = f"{base_path}/{dest_folder}/{original_filename}"
                gcs_key_renamed = f"{base_path}/init{ext}"
            elif orig_category == "golden_files":
                # Upload with original name and also as golden.{ext}
                gcs_key_original = f"{base_path}/{dest_folder}/{original_filename}"
                gcs_key_renamed = f"{base_path}/golden{ext}"
            else:
                # Attachments: just keep original filename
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

            # Also upload renamed copy (init.xlsx or golden.xlsx) at task root
            if gcs_key_renamed:
                client.put_object(
                    Bucket=INPUT_BUCKET,
                    Key=gcs_key_renamed,
                    Body=content,
                    ContentType=content_type,
                )

            result["files_uploaded"][orig_category] += 1

    return result


@app.function(
    image=conversation_image,
    secrets=[GCS_SECRET],
    timeout=3600,  # 1 hour for orchestration
    memory=2048,
)
def run_task_metadata_extraction(
    benchmark_id: str,
    task_ids: List[str],
    api_key: str,
    task_metadata: Dict[str, Dict],
    preview: bool = False,
) -> Dict[str, Any]:
    """
    Orchestrator to extract task metadata for multiple tasks.
    """
    print(f"Extracting metadata for {len(task_ids)} tasks...")

    function_calls = []
    for task_id in task_ids:
        # Determine split from task_metadata (default to training)
        split = task_metadata.get(task_id, {}).get("split", "training")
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


def get_task_ids_from_benchmark_traces(
    benchmark_id: str,
    access_key: str,
    secret_key: str,
) -> List[str]:
    """Get unique task_ids from benchmark traces in GCS."""
    import duckdb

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
