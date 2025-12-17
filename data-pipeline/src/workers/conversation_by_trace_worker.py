"""
Modal worker for extracting conversations and writing to trace_init_data folders.

Each worker processes a single hour of trace data from GCS, extracts
conversations using the core extraction logic, and writes a conversation.jsonl
file to each trace's folder in trace_init_data.

Output structure (matches existing trace_init_data layout):
    gs://shortcut-training-data/langsmith-traces/trace_init_data/{date}/{trace_id}/
        ├── first_query.json      (existing)
        ├── initial.xlsx          (existing)
        ├── checkpoint_*.xlsx     (existing)
        └── conversation.jsonl    <-- NEW: conversation extracted from parquet

Usage:
    # Process a single date (both projects)
    modal run --env longdev -m src.workers.conversation_by_trace_worker --date 2025-12-05

    # Preview mode (don't write files)
    modal run --env longdev -m src.workers.conversation_by_trace_worker --date 2025-12-05 --preview

    # Check existing trace_init_data vs raw parquet
    modal run --env longdev -m src.workers.conversation_by_trace_worker --date 2025-12-05 --check-existing

    # Look up specific trace IDs (comma-separated)
    modal run --env longdev -m src.workers.conversation_by_trace_worker --date 2025-12-05 \\
        --trace-id abc123,def456
"""

from __future__ import annotations

import json
import os
from collections import defaultdict
from datetime import datetime
from typing import TYPE_CHECKING, Any, Dict, List

import modal

if TYPE_CHECKING:
    import pandas as pd

# Modal app for conversation extraction by trace
app = modal.App("conversation-by-trace-worker")

# Create image with all required dependencies
conversation_image = modal.Image.debian_slim(python_version="3.12").pip_install(
    "duckdb>=1.0.0",
    "pandas>=2.0.0",
    "pyarrow>=14.0.0",
    "pytz>=2024.1",
    "boto3>=1.34.0",
)

# GCS bucket for traces
TRACE_BUCKET = "shortcut-training-data"
PROJECTS = {
    "longcut": "langsmith-traces/production/longcut",
    "longcut-web": "langsmith-traces/production/longcut-web",
}

# Output path - matches existing trace_init_data structure
TRACE_INIT_DATA_PATH = "langsmith-traces/trace_init_data"

# GCS secret
GCS_SECRET = modal.Secret.from_name(
    "gcs-training-data-secret",
    required_keys=[
        "GOOGLE_ACCESS_KEY_ID",
        "GOOGLE_ACCESS_KEY_SECRET",
    ],
)


# =============================================================================
# Core Extraction Functions (self-contained, no external dependencies)
# =============================================================================


def get_messages_from_llm_run(run) -> List[Dict]:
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
    """Find maximal message sequences."""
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


def extract_conversations_for_trace(llm_runs) -> List[Dict]:
    """Extract conversations from LLM runs in a trace."""
    import pandas as pd

    llm_runs = llm_runs.sort_values("start_time")

    message_sequences = []
    for _, run in llm_runs.iterrows():
        messages = get_messages_from_llm_run(run)
        if messages:
            message_sequences.append(messages)

    maximal_sequences = find_maximal_sequences(message_sequences)

    conversations = []
    for conv_idx, messages in enumerate(maximal_sequences):
        num_turns = sum(1 for msg in messages if msg.get("type") in ["human", "ai"])

        conversation = {
            "conversation_id": conv_idx,
            "num_turns": num_turns,
            "num_messages": len(messages),
            "turns": messages,
            "metadata": {
                "num_llm_calls": len(llm_runs),
                "first_run_time": llm_runs.iloc[0]["start_time"].isoformat()
                if pd.notna(llm_runs.iloc[0]["start_time"])
                else None,
                "last_run_time": llm_runs.iloc[-1]["end_time"].isoformat()
                if pd.notna(llm_runs.iloc[-1]["end_time"])
                else None,
                "total_tokens": int(llm_runs["total_tokens"].sum())
                if "total_tokens" in llm_runs.columns
                and llm_runs["total_tokens"].notna().any()
                else None,
            },
        }
        conversations.append(conversation)

    return conversations


def extract_conversations_from_df(df, min_turns: int = 1) -> List[Dict]:
    """
    Extract conversations from DataFrame using core extraction logic.

    Returns list of conversation dicts with trace_id as key.
    """
    llm_runs = df[df["run_type"] == "llm"].copy()
    if len(llm_runs) == 0:
        return []

    llm_runs["parsed_inputs"] = llm_runs["inputs"].apply(
        lambda x: json.loads(x) if isinstance(x, str) else x
    )

    conversations = []
    for trace_id in llm_runs["trace_id"].unique():
        trace_llm_runs = llm_runs[llm_runs["trace_id"] == trace_id]
        trace_conversations = extract_conversations_for_trace(trace_llm_runs)

        for conv in trace_conversations:
            conv["trace_id"] = trace_id
            if conv["num_turns"] >= min_turns:
                conversations.append(conv)

    return conversations


# =============================================================================
# Data Loading Functions
# =============================================================================


def load_hour_traces(
    project_name: str,
    hour_path: str,
    access_key: str,
    secret_key: str,
):
    """Load traces for a single hour from GCS."""
    import duckdb

    base_path = PROJECTS[project_name]
    s3_path = f"s3://{TRACE_BUCKET}/{base_path}/{hour_path}/**/*.parquet"

    con = duckdb.connect(":memory:")
    con.execute(f"""
        SET s3_endpoint='storage.googleapis.com';
        SET s3_access_key_id='{access_key}';
        SET s3_secret_access_key='{secret_key}';
        SET s3_url_style='path';
        SET s3_use_ssl=true;
        SET s3_region='auto';
    """)

    required_cols = [
        "run_type",
        "inputs",
        "outputs",
        "trace_id",
        "start_time",
        "end_time",
        "status",
        "total_tokens",
    ]

    try:
        query = f"""
            SELECT {", ".join(required_cols)}
            FROM read_parquet('{s3_path}', union_by_name=true)
        """
        df = con.execute(query).fetchdf()
        con.close()
        return df
    except Exception as e:
        con.close()
        if "No files found" in str(e) or "does not exist" in str(e).lower():
            return None
        raise


def load_traces_for_date(
    project_name: str,
    date_str: str,
    trace_ids: List[str],
    access_key: str,
    secret_key: str,
):
    """Load specific trace_ids from all parquet files for a date."""
    import duckdb

    base_path = PROJECTS[project_name]
    s3_path = f"s3://{TRACE_BUCKET}/{base_path}/{date_str}_*/**/*.parquet"

    con = duckdb.connect(":memory:")
    con.execute(f"""
        SET s3_endpoint='storage.googleapis.com';
        SET s3_access_key_id='{access_key}';
        SET s3_secret_access_key='{secret_key}';
        SET s3_url_style='path';
        SET s3_use_ssl=true;
        SET s3_region='auto';
    """)

    required_cols = [
        "run_type",
        "inputs",
        "outputs",
        "trace_id",
        "start_time",
        "end_time",
        "status",
        "total_tokens",
    ]

    trace_ids_str = ", ".join(f"'{tid}'" for tid in trace_ids)

    try:
        query = f"""
            SELECT {", ".join(required_cols)}
            FROM read_parquet('{s3_path}', union_by_name=true)
            WHERE trace_id IN ({trace_ids_str})
        """
        df = con.execute(query).fetchdf()
        con.close()
        return df
    except Exception as e:
        con.close()
        if "No files found" in str(e) or "does not exist" in str(e).lower():
            return None
        raise


# =============================================================================
# Output Writing Functions
# =============================================================================


def write_conversations_to_trace_folders(
    conversations: List[Dict],
    date: str,
    access_key: str,
    secret_key: str,
) -> int:
    """
    Write conversation.jsonl to each trace's folder in trace_init_data.

    Output path: gs://{TRACE_BUCKET}/langsmith-traces/trace_init_data/{date}/{trace_id}/conversation.jsonl
    """
    import boto3
    from botocore.config import Config

    # Group conversations by trace_id
    conversations_by_trace: Dict[str, List[Dict]] = defaultdict(list)
    for conv in conversations:
        trace_id = conv["trace_id"]
        conversations_by_trace[trace_id].append(conv)

    # Create S3 client for GCS
    client = boto3.client(
        "s3",
        endpoint_url="https://storage.googleapis.com",
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path", "payload_signing_enabled": False},
            request_checksum_calculation="when_required",
            response_checksum_validation="when_required",
        ),
    )

    files_written = 0
    for trace_id, trace_conversations in conversations_by_trace.items():
        output_key = f"{TRACE_INIT_DATA_PATH}/{date}/{trace_id}/conversation.jsonl"

        # Build JSONL content (one line per conversation in this trace)
        lines = []
        for conv in trace_conversations:
            conv_obj = {
                "trace_id": conv["trace_id"],
                "conversation_id": f"{conv['trace_id']}_{conv['conversation_id']}",
                "num_turns": conv["num_turns"],
                "num_messages": conv["num_messages"],
                "turns": conv["turns"],
                "metadata": conv["metadata"],
            }
            lines.append(json.dumps(conv_obj))

        content = "\n".join(lines) + "\n"

        client.put_object(
            Bucket=TRACE_BUCKET,
            Key=output_key,
            Body=content.encode("utf-8"),
            ContentType="application/x-ndjson",
        )
        files_written += 1

    return files_written


# =============================================================================
# Modal Functions
# =============================================================================


@app.function(
    image=conversation_image,
    secrets=[GCS_SECRET],
    timeout=1800,
    memory=4096,
    retries=2,
)
def process_hour_partition_conversations(
    project_name: str,
    hour_path: str,
    min_turns: int = 2,  # Default 2: requires at least 1 human + 1 AI message
) -> Dict[str, Any]:
    """
    Process a single hour of traces and write conversation.jsonl to each trace's folder.
    """
    access_key = os.environ.get("GOOGLE_ACCESS_KEY_ID")
    secret_key = os.environ.get("GOOGLE_ACCESS_KEY_SECRET")

    if not access_key or not secret_key:
        return {
            "status": "error",
            "hour_path": hour_path,
            "error": "GCS credentials not found",
        }

    print(f"[{hour_path}] Starting conversation extraction for {project_name}")

    try:
        df = load_hour_traces(
            project_name=project_name,
            hour_path=hour_path,
            access_key=access_key,
            secret_key=secret_key,
        )

        if df is None or len(df) == 0:
            print(f"[{hour_path}] No data found")
            return {
                "status": "success",
                "hour_path": hour_path,
                "trace_count": 0,
                "conversation_count": 0,
                "files_written": 0,
            }

        print(
            f"[{hour_path}] Loaded {len(df)} runs from {df['trace_id'].nunique()} traces"
        )

        conversations = extract_conversations_from_df(df, min_turns=min_turns)

        print(f"[{hour_path}] Extracted {len(conversations)} conversations")

        if len(conversations) == 0:
            return {
                "status": "success",
                "hour_path": hour_path,
                "trace_count": df["trace_id"].nunique(),
                "conversation_count": 0,
                "files_written": 0,
            }

        date_part = hour_path.split("_")[0]

        files_written = write_conversations_to_trace_folders(
            conversations=conversations,
            date=date_part,
            access_key=access_key,
            secret_key=secret_key,
        )

        print(f"[{hour_path}] Written {files_written} conversation.jsonl files")

        return {
            "status": "success",
            "hour_path": hour_path,
            "trace_count": df["trace_id"].nunique(),
            "conversation_count": len(conversations),
            "files_written": files_written,
        }

    except Exception as e:
        import traceback

        error_trace = traceback.format_exc()
        print(f"[{hour_path}] Error: {e}")
        print(f"[{hour_path}] {error_trace}")
        return {
            "status": "error",
            "hour_path": hour_path,
            "error": str(e),
            "traceback": error_trace,
        }


@app.function(
    image=conversation_image,
    secrets=[GCS_SECRET],
    timeout=600,
    memory=2048,
)
def get_trace_ids_with_conversations(
    project_name: str,
    hour_path: str,
    min_llm_runs: int = 2,
) -> Dict[str, Any]:
    """
    Get trace_ids that have >= min_llm_runs LLM runs (simple count, no extraction).
    """
    import duckdb

    access_key = os.environ.get("GOOGLE_ACCESS_KEY_ID")
    secret_key = os.environ.get("GOOGLE_ACCESS_KEY_SECRET")

    if not access_key or not secret_key:
        return {"status": "error", "error": "GCS credentials not found", "traces": {}}

    base_path = PROJECTS[project_name]
    s3_path = f"s3://{TRACE_BUCKET}/{base_path}/{hour_path}/**/*.parquet"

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
            SELECT trace_id, COUNT(*) as llm_run_count
            FROM read_parquet('{s3_path}', union_by_name=true)
            WHERE run_type = 'llm'
            GROUP BY trace_id
            HAVING COUNT(*) >= {min_llm_runs}
        """
        result = con.execute(query).fetchall()
        con.close()

        traces = {row[0]: row[1] for row in result}
        return {
            "status": "success",
            "hour_path": hour_path,
            "traces": traces,
        }
    except Exception as e:
        con.close()
        if "No files found" in str(e) or "does not exist" in str(e).lower():
            return {"status": "success", "hour_path": hour_path, "traces": {}}
        return {
            "status": "error",
            "hour_path": hour_path,
            "error": str(e),
            "traces": {},
        }


@app.function(
    image=conversation_image,
    secrets=[GCS_SECRET],
    timeout=600,
    memory=2048,
)
def extract_traces_from_hour(
    project_name: str,
    hour_path: str,
    trace_ids: List[str],
    min_turns: int = 2,
) -> Dict[str, Any]:
    """
    Extract conversations for specific trace_ids from a single hour partition.
    """
    import duckdb

    access_key = os.environ.get("GOOGLE_ACCESS_KEY_ID")
    secret_key = os.environ.get("GOOGLE_ACCESS_KEY_SECRET")

    if not access_key or not secret_key:
        return {
            "status": "error",
            "hour_path": hour_path,
            "error": "GCS credentials not found",
        }

    base_path = PROJECTS[project_name]
    s3_path = f"s3://{TRACE_BUCKET}/{base_path}/{hour_path}/**/*.parquet"

    con = duckdb.connect(":memory:")
    con.execute(f"""
        SET s3_endpoint='storage.googleapis.com';
        SET s3_access_key_id='{access_key}';
        SET s3_secret_access_key='{secret_key}';
        SET s3_url_style='path';
        SET s3_use_ssl=true;
        SET s3_region='auto';
    """)

    required_cols = [
        "run_type",
        "inputs",
        "outputs",
        "trace_id",
        "start_time",
        "end_time",
        "status",
        "total_tokens",
    ]

    trace_ids_str = ", ".join(f"'{tid}'" for tid in trace_ids)

    try:
        query = f"""
            SELECT {", ".join(required_cols)}
            FROM read_parquet('{s3_path}', union_by_name=true)
            WHERE trace_id IN ({trace_ids_str})
        """
        df = con.execute(query).fetchdf()
        con.close()

        if df is None or len(df) == 0:
            return {
                "status": "success",
                "hour_path": hour_path,
                "found_traces": [],
                "conversations": [],
            }

        conversations = extract_conversations_from_df(df, min_turns=min_turns)
        found_traces = list(df["trace_id"].unique())

        return {
            "status": "success",
            "hour_path": hour_path,
            "found_traces": found_traces,
            "conversations": conversations,
        }
    except Exception as e:
        con.close()
        if "No files found" in str(e) or "does not exist" in str(e).lower():
            return {
                "status": "success",
                "hour_path": hour_path,
                "found_traces": [],
                "conversations": [],
            }
        return {
            "status": "error",
            "hour_path": hour_path,
            "error": str(e),
        }


@app.function(
    image=conversation_image,
    secrets=[GCS_SECRET],
    timeout=600,
    memory=2048,
)
def list_trace_init_data_folders(date_str: str) -> Dict[str, Any]:
    """
    List all trace_id folders in trace_init_data for a given date.
    """
    import boto3
    from botocore.config import Config

    access_key = os.environ.get("GOOGLE_ACCESS_KEY_ID")
    secret_key = os.environ.get("GOOGLE_ACCESS_KEY_SECRET")

    if not access_key or not secret_key:
        return {"status": "error", "error": "GCS credentials not found"}

    client = boto3.client(
        "s3",
        endpoint_url="https://storage.googleapis.com",
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path", "payload_signing_enabled": False},
            request_checksum_calculation="when_required",
            response_checksum_validation="when_required",
        ),
    )

    prefix = f"{TRACE_INIT_DATA_PATH}/{date_str}/"
    trace_ids = set()

    try:
        paginator = client.get_paginator("list_objects_v2")
        for page in paginator.paginate(
            Bucket=TRACE_BUCKET, Prefix=prefix, Delimiter="/"
        ):
            for common_prefix in page.get("CommonPrefixes", []):
                folder = common_prefix["Prefix"]
                parts = folder.rstrip("/").split("/")
                if parts:
                    trace_ids.add(parts[-1])

        return {
            "status": "success",
            "date": date_str,
            "trace_ids": list(trace_ids),
            "count": len(trace_ids),
        }
    except Exception as e:
        return {"status": "error", "error": str(e)}


# =============================================================================
# Helper Functions
# =============================================================================


def generate_hour_partitions(
    start_date: datetime,
    end_date: datetime,
    start_hour: int = 0,
    end_hour: int = 23,
) -> List[str]:
    """Generate list of hour partition paths for date range."""
    from datetime import timedelta

    hour_paths = []
    current = start_date

    while current <= end_date:
        for hour in range(start_hour, end_hour + 1):
            next_hour = (hour + 1) % 24
            hour_str = f"{current.strftime('%Y-%m-%d')}_{hour:02d}-{next_hour:02d}"
            hour_paths.append(hour_str)
        current += timedelta(days=1)

    return hour_paths


# =============================================================================
# Entry Point
# =============================================================================


@app.local_entrypoint()
def main(
    project: str = None,
    date: str = None,
    start_date: str = None,
    end_date: str = None,
    start_hour: int = 0,
    end_hour: int = 23,
    min_turns: int = 2,
    preview: bool = False,
    check_existing: bool = False,
    trace_id: str = None,  # Comma-separated trace IDs
    dry_run: bool = False,
):
    """
    Extract conversations from raw parquet and write to trace_init_data folders.

    Modes:
        --preview: Extract and display conversations without writing files
        --check-existing: Compare raw parquet trace_ids against trace_init_data folders
        --trace-id: Look up and extract specific trace IDs

    By default, processes both 'longcut-web' and 'longcut' projects.
    """
    # Parse dates
    if date:
        start_dt = datetime.strptime(date, "%Y-%m-%d")
        end_dt = start_dt
    elif start_date and end_date:
        start_dt = datetime.strptime(start_date, "%Y-%m-%d")
        end_dt = datetime.strptime(end_date, "%Y-%m-%d")
    else:
        print("Error: Must provide --date or --start-date and --end-date")
        return

    # Determine which projects to process
    if project:
        projects = [project]
    else:
        projects = list(PROJECTS.keys())

    # Handle --trace-id mode
    if trace_id:
        # Split comma-separated trace IDs
        trace_ids_list = [tid.strip() for tid in trace_id.split(",") if tid.strip()]
        _run_trace_id_lookup(
            projects=projects,
            date_str=start_dt.strftime("%Y-%m-%d"),
            trace_ids=trace_ids_list,
            min_turns=min_turns,
            preview=preview,
        )
        return

    # Handle --check-existing mode
    if check_existing:
        _run_check_existing(
            projects=projects,
            date_str=start_dt.strftime("%Y-%m-%d"),
            min_llm_runs=min_turns,
        )
        return

    # Normal processing mode
    print("=" * 80)
    print("EXTRACT CONVERSATIONS TO TRACE INIT DATA")
    print("=" * 80)
    print(f"Projects: {', '.join(projects)}")
    print(f"Date range: {start_dt.date()} to {end_dt.date()}")
    print(f"Hours: {start_hour:02d}:00 to {end_hour:02d}:59")
    print(f"Min turns: {min_turns}")
    print(f"Preview mode: {preview}")
    print()

    all_hours = generate_hour_partitions(start_dt, end_dt, start_hour, end_hour)
    print(f"Total hour partitions per project: {len(all_hours)}")

    all_project_hours = []
    for proj in projects:
        for hour_path in all_hours:
            all_project_hours.append((proj, hour_path))

    print(f"Total partitions to process: {len(all_project_hours)}")

    if dry_run:
        print("\n[DRY RUN] Would process the following hours:")
        for i, (proj, h) in enumerate(all_project_hours[:20]):
            print(f"  {i + 1}. {proj}/{h}")
        if len(all_project_hours) > 20:
            print(f"  ... and {len(all_project_hours) - 20} more")
        return

    print("\nStarting extraction...")
    print()

    total_traces = 0
    total_conversations = 0
    total_files = 0
    errors = []

    for result in process_hour_partition_conversations.map(
        [ph[0] for ph in all_project_hours],
        [ph[1] for ph in all_project_hours],
        [min_turns] * len(all_project_hours),
    ):
        if result["status"] == "success":
            if result.get("conversation_count", 0) > 0:
                print(
                    f"  [SUCCESS] {result['hour_path']}: {result['trace_count']} traces, "
                    f"{result['conversation_count']} conversations, {result['files_written']} files"
                )
            total_traces += result.get("trace_count", 0)
            total_conversations += result.get("conversation_count", 0)
            total_files += result.get("files_written", 0)
        else:
            errors.append(result)
            print(
                f"  [ERROR] {result['hour_path']}: {result.get('error', 'Unknown error')}"
            )

    print()
    print("=" * 80)
    print("COMPLETE")
    print("=" * 80)
    print(f"Total traces processed: {total_traces}")
    print(f"Total conversations extracted: {total_conversations}")
    print(f"Total files written: {total_files}")
    if errors:
        print(f"Errors: {len(errors)}")


def _run_trace_id_lookup(
    projects: List[str],
    date_str: str,
    trace_ids: List[str],
    min_turns: int,
    preview: bool,
):
    """Look up specific trace IDs across all hours for a date."""
    print("=" * 80)
    print("TRACE ID LOOKUP")
    print("=" * 80)
    print(f"Projects: {', '.join(projects)}")
    print(f"Date: {date_str}")
    print(f"Trace IDs: {trace_ids}")
    print(f"Min turns: {min_turns}")
    print()

    # Generate all hours for the date
    all_hours = generate_hour_partitions(
        datetime.strptime(date_str, "%Y-%m-%d"),
        datetime.strptime(date_str, "%Y-%m-%d"),
    )

    # Search all project/hour combinations in parallel
    all_project_hours = []
    for proj in projects:
        for hour_path in all_hours:
            all_project_hours.append((proj, hour_path))

    print(f"Searching {len(all_project_hours)} hour partitions...")
    print()

    all_conversations = []
    found_trace_ids = set()

    for result in extract_traces_from_hour.map(
        [ph[0] for ph in all_project_hours],
        [ph[1] for ph in all_project_hours],
        [trace_ids] * len(all_project_hours),
        [min_turns] * len(all_project_hours),
    ):
        if result["status"] == "success":
            if result.get("found_traces"):
                found_trace_ids.update(result["found_traces"])
                all_conversations.extend(result.get("conversations", []))

    print(f"Found {len(found_trace_ids)} of {len(trace_ids)} trace IDs")
    print(f"Total conversations: {len(all_conversations)}")

    if not all_conversations:
        print("\nNo conversations found for the given trace IDs")
        return

    # Display conversations
    for conv in all_conversations:
        print()
        print("-" * 40)
        print(f"Trace ID: {conv['trace_id']}")
        print(f"Conversation ID: {conv['conversation_id']}")
        print(f"Num turns: {conv['num_turns']}")
        print(f"Num messages: {conv['num_messages']}")
        print()
        for i, turn in enumerate(conv["turns"][:10]):
            content = turn.get("content", "")
            if isinstance(content, list):
                content = str(content)[:200]
            elif isinstance(content, str):
                content = content[:200]
            print(f"  [{i}] {turn['type']}: {content}...")
        if len(conv["turns"]) > 10:
            print(f"  ... and {len(conv['turns']) - 10} more messages")

    if not preview:
        print()
        print("Writing conversation.jsonl files...")
        # Group by trace_id and write
        access_key = os.environ.get("GOOGLE_ACCESS_KEY_ID")
        secret_key = os.environ.get("GOOGLE_ACCESS_KEY_SECRET")
        if access_key and secret_key:
            files_written = write_conversations_to_trace_folders(
                conversations=all_conversations,
                date=date_str,
                access_key=access_key,
                secret_key=secret_key,
            )
            print(f"Written {files_written} files")


def _run_check_existing(
    projects: List[str],
    date_str: str,
    min_llm_runs: int,
):
    """Compare trace_ids in raw parquet vs trace_init_data folders."""
    print("=" * 80)
    print("CHECK EXISTING TRACE INIT DATA")
    print("=" * 80)
    print(f"Projects: {', '.join(projects)}")
    print(f"Date: {date_str}")
    print(f"Min LLM runs: {min_llm_runs}")
    print(f"Checking against: gs://{TRACE_BUCKET}/{TRACE_INIT_DATA_PATH}/{date_str}/")
    print()

    # Get trace_init_data folders
    print("Listing trace_init_data folders...")
    init_data_result = list_trace_init_data_folders.remote(date_str)

    if init_data_result["status"] != "success":
        print(f"Error listing init_data: {init_data_result.get('error')}")
        return

    init_data_trace_ids = set(init_data_result["trace_ids"])
    print(f"Found {len(init_data_trace_ids)} trace folders in trace_init_data")

    # Get trace_ids from raw parquet (with min_llm_runs filter)
    print(f"\nScanning raw parquet files (min_llm_runs >= {min_llm_runs})...")

    all_hours = generate_hour_partitions(
        datetime.strptime(date_str, "%Y-%m-%d"),
        datetime.strptime(date_str, "%Y-%m-%d"),
    )

    all_project_hours = []
    for proj in projects:
        for hour_path in all_hours:
            all_project_hours.append((proj, hour_path))

    parquet_trace_ids: Dict[str, int] = {}

    for result in get_trace_ids_with_conversations.map(
        [ph[0] for ph in all_project_hours],
        [ph[1] for ph in all_project_hours],
        [min_llm_runs] * len(all_project_hours),
    ):
        if result["status"] == "success":
            for tid, count in result.get("traces", {}).items():
                if tid in parquet_trace_ids:
                    parquet_trace_ids[tid] = max(parquet_trace_ids[tid], count)
                else:
                    parquet_trace_ids[tid] = count

    print(
        f"Found {len(parquet_trace_ids)} traces in raw parquet (with >= {min_llm_runs} LLM runs)"
    )

    # Compare
    parquet_set = set(parquet_trace_ids.keys())
    in_both = parquet_set & init_data_trace_ids
    only_in_parquet = parquet_set - init_data_trace_ids
    only_in_init_data = init_data_trace_ids - parquet_set

    print()
    print("=" * 40)
    print("COMPARISON RESULTS")
    print("=" * 40)
    print(f"Traces in BOTH (parquet & init_data): {len(in_both)}")
    print(f"Traces ONLY in parquet (not in init_data): {len(only_in_parquet)}")
    print(
        f"Traces ONLY in init_data (< {min_llm_runs} LLM runs in parquet): {len(only_in_init_data)}"
    )

    # Show samples
    if in_both:
        sample = list(in_both)[:5]
        print(f"\nSample traces in both: {sample}")

    if only_in_parquet:
        sample = list(only_in_parquet)[:5]
        print(f"\nSample traces only in parquet: {sample}")

    if only_in_init_data:
        sample = list(only_in_init_data)[:5]
        print(f"\nSample traces only in init_data: {sample}")
