"""
Modal worker function for processing hour partitions.

Each worker processes a single hour of trace data from GCS, extracts
conversations, and writes the output to the destination bucket.
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from typing import TYPE_CHECKING, Any, Dict, List, Optional

import modal

if TYPE_CHECKING:
    import pandas as pd

from .config import GCS_SECRET, INPUT_BUCKET, OUTPUT_BUCKET, app, trace_image


@app.function(
    image=trace_image,
    secrets=[GCS_SECRET],
    timeout=1800,  # 30 min per hour-partition
    memory=4096,  # 4GB for DuckDB + pandas
    retries=2,  # Retry on transient failures
)
def process_hour_partition(
    project_name: str,
    hour_path: str,
    min_turns: int = 1,
    only_successful: bool = False,
) -> Dict[str, Any]:
    """
    Process a single hour of traces and extract conversations.

    Args:
        project_name: Project name (e.g., 'longcut-web', 'longcut')
        hour_path: Hour directory name (e.g., '2025-11-10_11-12')
        min_turns: Minimum number of turns per conversation
        only_successful: Only include successful runs

    Returns:
        Dict with processing results including:
        - status: "success" or "error"
        - hour_path: The processed hour
        - conversations_count: Number of conversations extracted
        - output_path: GCS path where output was written
        - stats: Statistics about the extraction
        - error: Error message if failed
    """
    import duckdb
    import pandas as pd
    from google.cloud import storage

    # Get GCS credentials from environment (set by Modal secret)
    access_key = os.environ.get("GOOGLE_ACCESS_KEY_ID")
    secret_key = os.environ.get("GOOGLE_ACCESS_KEY_SECRET")

    if not access_key or not secret_key:
        return {
            "status": "error",
            "hour_path": hour_path,
            "error": "GCS credentials not found in environment",
        }

    print(f"[{hour_path}] Starting processing for {project_name}")

    try:
        # Load trace data using DuckDB
        df = load_hour_traces(
            project_name=project_name,
            hour_path=hour_path,
            bucket=INPUT_BUCKET,
            access_key=access_key,
            secret_key=secret_key,
        )

        if df is None or len(df) == 0:
            print(f"[{hour_path}] No data found, skipping")
            return {
                "status": "success",
                "hour_path": hour_path,
                "conversations_count": 0,
                "output_path": None,
                "stats": {"total_conversations": 0, "total_turns": 0},
                "message": "No data found for this hour",
            }

        print(
            f"[{hour_path}] Loaded {len(df)} runs from {df['trace_id'].nunique()} traces"
        )

        # Extract conversations
        conversations = extract_conversations(
            df=df,
            min_turns=min_turns,
            only_successful=only_successful,
        )

        print(f"[{hour_path}] Extracted {len(conversations)} conversations")

        if len(conversations) == 0:
            return {
                "status": "success",
                "hour_path": hour_path,
                "conversations_count": 0,
                "output_path": None,
                "stats": {"total_conversations": 0, "total_turns": 0},
                "message": "No conversations extracted after filtering",
            }

        # Calculate statistics
        stats = calculate_stats(conversations)

        # Write output to GCS
        output_path = write_conversations_to_gcs(
            conversations=conversations,
            project_name=project_name,
            hour_path=hour_path,
            bucket=OUTPUT_BUCKET,
            access_key=access_key,
            secret_key=secret_key,
        )

        print(f"[{hour_path}] Written to {output_path}")

        return {
            "status": "success",
            "hour_path": hour_path,
            "conversations_count": len(conversations),
            "output_path": output_path,
            "stats": stats,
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


def load_hour_traces(
    project_name: str,
    hour_path: str,
    bucket: str,
    access_key: str,
    secret_key: str,
) -> Optional[pd.DataFrame]:
    """
    Load traces for a specific hour from GCS using DuckDB.

    Args:
        project_name: Project name
        hour_path: Hour directory (e.g., '2025-11-10_11-12')
        bucket: GCS bucket name
        access_key: GCS HMAC access key
        secret_key: GCS HMAC secret key

    Returns:
        DataFrame with trace runs, or None if no data found
    """
    import duckdb

    con = duckdb.connect(":memory:")

    # Configure DuckDB for GCS (S3-compatible API)
    con.execute(f"""
        SET s3_endpoint='storage.googleapis.com';
        SET s3_access_key_id='{access_key}';
        SET s3_secret_access_key='{secret_key}';
        SET s3_url_style='path';
        SET s3_use_ssl=true;
    """)

    # Build path to hour directory
    s3_path = f"s3://{bucket}/production/{project_name}/{hour_path}/**/*.parquet"

    try:
        query = f"SELECT * FROM read_parquet('{s3_path}')"
        df = con.execute(query).fetchdf()
        con.close()
        return df
    except Exception as e:
        con.close()
        # Check if it's a "no files found" error (expected for some hours)
        if "No files found" in str(e) or "does not exist" in str(e).lower():
            return None
        raise


def extract_conversations(
    df: pd.DataFrame,
    min_turns: int = 1,
    only_successful: bool = False,
) -> List[Dict]:
    """
    Extract conversations from trace DataFrame.

    This implements the same logic as core/extraction.py but inline
    to avoid import issues in Modal worker.
    """
    import json

    # Filter to LLM runs
    llm_runs = df[df["run_type"] == "llm"].copy()

    if len(llm_runs) == 0:
        return []

    # Parse JSON fields
    llm_runs["parsed_inputs"] = llm_runs["inputs"].apply(
        lambda x: json.loads(x) if isinstance(x, str) else x
    )

    # Extract conversations by trace
    all_conversations = []

    for trace_id in llm_runs["trace_id"].unique():
        trace_runs = llm_runs[llm_runs["trace_id"] == trace_id]

        if only_successful:
            trace_runs = trace_runs[trace_runs["status"] == "success"]
            if len(trace_runs) == 0:
                continue

        conversations = extract_conversations_for_trace(trace_runs)
        all_conversations.extend(conversations)

    # Apply min_turns filter
    if min_turns > 1:
        all_conversations = [
            c for c in all_conversations if c["num_turns"] >= min_turns
        ]

    return all_conversations


def extract_conversations_for_trace(llm_runs: pd.DataFrame) -> List[Dict]:
    """
    Extract conversations from LLM runs in a single trace.
    Uses maximal sequence detection.
    """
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
                "trace_id": llm_runs.iloc[0]["trace_id"],
                "num_llm_calls": len(llm_runs),
                "first_run_time": llm_runs.iloc[0]["start_time"].isoformat()
                if pd.notna(llm_runs.iloc[0]["start_time"])
                else None,
                "last_run_time": llm_runs.iloc[-1]["end_time"].isoformat()
                if pd.notna(llm_runs.iloc[-1]["end_time"])
                else None,
                "total_tokens": int(llm_runs["total_tokens"].sum())
                if "total_tokens" in llm_runs.columns
                else None,
                "total_cost": float(llm_runs["total_cost"].sum())
                if "total_cost" in llm_runs.columns
                else None,
            },
        }
        conversations.append(conversation)

    return conversations


def get_messages_from_llm_run(run: pd.Series) -> List[Dict]:
    """Extract conversation messages from an LLM run."""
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

    type_map = {
        "HumanMessage": "human",
        "AIMessage": "ai",
        "ToolMessage": "tool",
        "SystemMessage": "system",
    }

    for msg in raw_messages:
        if isinstance(msg, dict) and "kwargs" in msg:
            kwargs = msg.get("kwargs", {})
            content = kwargs.get("content", "")

            msg_id = msg.get("id", [])
            msg_type = msg_id[-1] if msg_id else "unknown"
            simple_type = type_map.get(msg_type, msg_type.lower())

            message = {
                "type": simple_type,
                "content": content,
            }

            if "id" in kwargs:
                message["id"] = kwargs["id"]
            if "tool_calls" in kwargs:
                message["tool_calls"] = kwargs["tool_calls"]
            if "tool_call_id" in kwargs:
                message["tool_call_id"] = kwargs["tool_call_id"]

            messages.append(message)

    return messages


def find_maximal_sequences(message_sequences: List[List[Dict]]) -> List[List[Dict]]:
    """Find maximal (longest) message sequences."""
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


def is_prefix_of(smaller: List[Dict], larger: List[Dict]) -> bool:
    """Check if smaller sequence is a prefix of larger."""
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


def calculate_stats(conversations: List[Dict]) -> Dict[str, Any]:
    """Calculate statistics for conversations."""
    if not conversations:
        return {"total_conversations": 0, "total_turns": 0, "avg_turns": 0.0}

    total_turns = sum(c["num_turns"] for c in conversations)
    total_tokens = sum(c["metadata"].get("total_tokens", 0) or 0 for c in conversations)
    total_cost = sum(c["metadata"].get("total_cost", 0) or 0 for c in conversations)

    return {
        "total_conversations": len(conversations),
        "total_turns": total_turns,
        "avg_turns": total_turns / len(conversations),
        "total_tokens": total_tokens,
        "total_cost": total_cost,
    }


def write_conversations_to_gcs(
    conversations: List[Dict],
    project_name: str,
    hour_path: str,
    bucket: str,
    access_key: str,
    secret_key: str,
) -> str:
    """
    Write conversations to GCS as a parquet file.

    Output path: gs://{bucket}/production/{project_name}/conversations/{date}/{hour}.parquet
    """
    import io

    import pandas as pd
    from google.cloud import storage

    # Parse date from hour_path (e.g., "2025-11-10_11-12" -> "2025-11-10")
    date_part = hour_path.split("_")[0]
    hour_part = hour_path.replace(date_part + "_", "")

    # Build output path
    output_prefix = (
        f"production/{project_name}/conversations/{date_part}/{hour_part}.parquet"
    )

    # Convert conversations to flat rows
    # Field names aligned with tokenize_conversations.py expectations
    rows = []
    for conv in conversations:
        trace_id = conv["metadata"]["trace_id"]
        conv_id = conv["conversation_id"]

        for turn_idx, turn in enumerate(conv["turns"]):
            row = {
                "trace_id": trace_id,
                "conversation_id": f"{trace_id}_{conv_id}",
                "turn_index": turn_idx,
                "type": turn.get("type", ""),
                "content": json.dumps(turn.get("content", [])),
                "tool_calls": json.dumps(turn.get("tool_calls"))
                if turn.get("tool_calls")
                else None,
                "tool_call_id": turn.get("tool_call_id"),
                "num_turns": conv["num_turns"],
                "metadata": json.dumps(conv.get("metadata", {})),
            }
            rows.append(row)

    # Create DataFrame and write to parquet bytes
    df = pd.DataFrame(rows)
    parquet_buffer = io.BytesIO()
    df.to_parquet(parquet_buffer, compression="snappy", index=False)
    parquet_buffer.seek(0)

    # Upload to GCS using HMAC credentials
    # Note: We use the XML API compatible method via boto3-style access
    import base64
    import hashlib
    import hmac

    # Create a temporary local file
    import tempfile
    import urllib.parse
    import urllib.request
    from datetime import datetime, timezone

    # Use simpler approach: write to temp file and use gsutil-style upload
    # Actually, let's use the google-cloud-storage library with HMAC auth
    # For HMAC credentials, we need to use the XML API
    # The google-cloud-storage library doesn't directly support HMAC
    # So we'll use a workaround via the S3-compatible interface
    import duckdb

    with tempfile.NamedTemporaryFile(suffix=".parquet", delete=False) as tmp:
        tmp_path = tmp.name
        df.to_parquet(tmp_path, compression="snappy", index=False)

    # Use DuckDB to copy to GCS (it already has credentials configured)
    con = duckdb.connect(":memory:")
    con.execute(f"""
        SET s3_endpoint='storage.googleapis.com';
        SET s3_access_key_id='{access_key}';
        SET s3_secret_access_key='{secret_key}';
        SET s3_url_style='path';
        SET s3_use_ssl=true;
    """)

    # Read local parquet and write to GCS
    gcs_path = f"s3://{bucket}/{output_prefix}"
    con.execute(
        f"COPY (SELECT * FROM read_parquet('{tmp_path}')) TO '{gcs_path}' (FORMAT PARQUET, COMPRESSION 'snappy')"
    )

    # Write success marker file to separate conversations_job/ directory
    success_marker_path = f"s3://{bucket}/production/{project_name}/conversations_job/{date_part}/{hour_part}._SUCCESS"
    con.execute(f"COPY (SELECT 1 as done) TO '{success_marker_path}' (FORMAT CSV)")

    con.close()

    # Clean up temp file
    import os

    os.unlink(tmp_path)

    return f"gs://{bucket}/{output_prefix}"
