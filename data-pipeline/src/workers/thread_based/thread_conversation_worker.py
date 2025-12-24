"""
Modal worker for extracting full conversations organized by thread_id.

This worker extracts complete conversation histories grouped by thread_id,
aggregating all traces within a thread into a cohesive conversation view.

Key difference from trace-based conversation_extraction:
- Groups all traces within a thread_id together
- Provides thread-level conversation context
- Outputs one parquet file per thread with all turns

Output structure:
    gs://shortcut-training-data/langsmith-traces/thread_conversation/
    └── {project}/
        └── {date}/
            └── {hour}.parquet

Each row in the parquet contains:
    - thread_id: str (primary key for grouping)
    - trace_id: str (individual trace within thread)
    - user_id: str
    - turn_index: int (turn number within the conversation)
    - role: str ("user", "assistant", "system", "tool")
    - content: str (message content as JSON)
    - timestamp: str
    - model_name: str
    - prompt_tokens: int
    - completion_tokens: int

Usage:
    # Single date, all hours
    modal run --env longdev data-pipeline/src/workers/thread_based/thread_conversation_worker.py --date 2025-11-24

    # Date range
    modal run --env longdev data-pipeline/src/workers/thread_based/thread_conversation_worker.py \\
        --start-date 2025-11-20 --end-date 2025-11-24

    # Dry run
    modal run --env longdev data-pipeline/src/workers/thread_based/thread_conversation_worker.py \\
        --date 2025-11-24 --dry-run
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

import modal

# Modal app for thread conversation extraction
app = modal.App("thread-conversation-worker")

# Create image with all required dependencies
conversation_image = modal.Image.debian_slim(python_version="3.12").pip_install(
    "duckdb>=1.0.0",
    "pandas>=2.0.0",
    "pyarrow>=14.0.0",
)

# GCS bucket
TRACE_BUCKET = "shortcut-training-data"

# Input paths for raw traces
PROJECTS = {
    "longcut": "langsmith-traces/production/longcut",
    "longcut-web": "langsmith-traces/production/longcut-web",
}

# Output path for thread conversations
OUTPUT_BASE_PATH = "langsmith-traces/thread_conversation"

# Combined secret for GCS access
DATA_PIPELINE_SECRET = modal.Secret.from_name(
    "data-pipeline-secret-prod-data",
    required_keys=[
        "GCS_ACCESS_KEY_ID",
        "GCS_SECRET_ACCESS_KEY",
    ],
)


# =============================================================================
# Shared Utilities (to be extracted to shared/ later)
# =============================================================================


def setup_duckdb_gcs(con, access_key: str, secret_key: str) -> None:
    """Configure DuckDB connection for GCS S3-compatible access."""
    con.execute(f"""
        SET s3_endpoint='storage.googleapis.com';
        SET s3_access_key_id='{access_key}';
        SET s3_secret_access_key='{secret_key}';
        SET s3_url_style='path';
        SET s3_use_ssl=true;
    """)


def generate_hour_partitions(
    start_date: datetime,
    end_date: datetime,
    start_hour: int = 0,
    end_hour: int = 23,
) -> List[str]:
    """Generate list of hour partition paths for date range."""
    hour_paths = []
    current = start_date

    while current <= end_date:
        for hour in range(start_hour, end_hour + 1):
            next_hour = (hour + 1) % 24
            hour_str = f"{current.strftime('%Y-%m-%d')}_{hour:02d}-{next_hour:02d}"
            hour_paths.append(hour_str)
        current += timedelta(days=1)

    return hour_paths


def parse_hour_path(hour_path: str) -> tuple[str, str]:
    """Parse hour_path into date and hour parts."""
    date_str = hour_path.split("_")[0]
    hour_part = hour_path.replace(date_str + "_", "")
    return date_str, hour_part


# =============================================================================
# Conversation Extraction Logic
# =============================================================================


def parse_message(msg: Dict) -> Optional[Dict]:
    """Parse a message from LangSmith trace format."""
    if not isinstance(msg, dict):
        return None

    msg_type = msg.get("type", "")
    result = {}

    # Map type to role
    if msg_type == "human":
        result["role"] = "user"
    elif msg_type == "ai":
        result["role"] = "assistant"
    elif msg_type == "system":
        result["role"] = "system"
    elif msg_type == "tool":
        result["role"] = "tool"
    else:
        return None

    # Extract content
    content = msg.get("content", "")
    if isinstance(content, str):
        result["content"] = content
    elif isinstance(content, list):
        result["content"] = json.dumps(content)
    else:
        result["content"] = str(content)

    return result


def extract_conversations_from_traces(traces_df) -> List[Dict]:
    """
    Extract conversation turns from traces DataFrame.

    Groups by thread_id and extracts all message turns.
    """
    import pandas as pd

    conversations = []

    # Parse JSON fields
    traces_df["parsed_inputs"] = traces_df["inputs"].apply(
        lambda x: json.loads(x) if isinstance(x, str) else x
    )
    traces_df["parsed_outputs"] = traces_df["outputs"].apply(
        lambda x: json.loads(x) if isinstance(x, str) else x
    )

    # Group by thread_id
    for thread_id, thread_traces in traces_df.groupby("thread_id"):
        # Sort by start_time within thread
        thread_traces = thread_traces.sort_values("start_time")

        turn_index = 0
        for _, trace in thread_traces.iterrows():
            trace_id = trace["trace_id"]
            user_id = trace.get("user_id", "")
            start_time = trace.get("start_time", "")

            # Extract input messages
            inputs = trace.get("parsed_inputs")
            if isinstance(inputs, dict):
                messages = inputs.get("messages", [])
                if isinstance(messages, list):
                    for msg in messages:
                        parsed = parse_message(msg)
                        if parsed:
                            conversations.append(
                                {
                                    "thread_id": thread_id,
                                    "trace_id": trace_id,
                                    "user_id": user_id,
                                    "turn_index": turn_index,
                                    "role": parsed["role"],
                                    "content": parsed["content"],
                                    "timestamp": str(start_time) if start_time else "",
                                    "model_name": trace.get("name", ""),
                                    "prompt_tokens": int(
                                        trace.get("prompt_tokens", 0) or 0
                                    ),
                                    "completion_tokens": int(
                                        trace.get("completion_tokens", 0) or 0
                                    ),
                                }
                            )
                            turn_index += 1

            # Extract output/response
            outputs = trace.get("parsed_outputs")
            if isinstance(outputs, dict):
                generations = outputs.get("generations", [])
                if isinstance(generations, list) and len(generations) > 0:
                    gen = generations[0]
                    if isinstance(gen, list) and len(gen) > 0:
                        gen = gen[0]
                    if isinstance(gen, dict) and "message" in gen:
                        msg = gen["message"]
                        if isinstance(msg, dict) and "kwargs" in msg:
                            kwargs = msg["kwargs"]
                            content = kwargs.get("content", "")
                            if isinstance(content, list):
                                content = json.dumps(content)

                            conversations.append(
                                {
                                    "thread_id": thread_id,
                                    "trace_id": trace_id,
                                    "user_id": user_id,
                                    "turn_index": turn_index,
                                    "role": "assistant",
                                    "content": content,
                                    "timestamp": str(start_time) if start_time else "",
                                    "model_name": trace.get("name", ""),
                                    "prompt_tokens": int(
                                        trace.get("prompt_tokens", 0) or 0
                                    ),
                                    "completion_tokens": int(
                                        trace.get("completion_tokens", 0) or 0
                                    ),
                                }
                            )
                            turn_index += 1

    return conversations


# =============================================================================
# Core Worker Functions
# =============================================================================


@app.function(
    image=conversation_image,
    secrets=[DATA_PIPELINE_SECRET],
    timeout=1800,  # 30 min per hour
    memory=4096,
    retries=2,
)
def process_hour_partition(
    project_name: str,
    hour_path: str,
) -> Dict[str, Any]:
    """
    Process a single hour of traces and extract thread conversations.

    Writes output to GCS at:
    gs://shortcut-training-data/langsmith-traces/thread_conversation/{project}/{date}/{hour}.parquet

    Args:
        project_name: Project name (e.g., 'longcut-web', 'longcut')
        hour_path: Hour directory name (e.g., '2025-11-10_11-12')

    Returns:
        Dict with processing results
    """
    import duckdb
    import pandas as pd
    import tempfile

    access_key = os.environ.get("GCS_ACCESS_KEY_ID")
    secret_key = os.environ.get("GCS_SECRET_ACCESS_KEY")

    if not access_key or not secret_key:
        return {
            "status": "error",
            "hour_path": hour_path,
            "error": "GCS credentials not found",
        }

    date_str, hour_part = parse_hour_path(hour_path)
    base_path = PROJECTS[project_name]
    partition_path = f"gs://{TRACE_BUCKET}/{base_path}/{hour_path}/**/*.parquet"

    print(f"[{hour_path}] Starting thread conversation extraction for {project_name}")

    try:
        con = duckdb.connect(":memory:")
        setup_duckdb_gcs(con, access_key, secret_key)

        # Query all runs with thread_id
        query = f"""
        SELECT
            id,
            trace_id,
            COALESCE(
                json_extract_string(extra, '$.metadata.thread_id'),
                trace_id
            ) AS thread_id,
            json_extract_string(extra, '$.metadata.user_id') AS user_id,
            run_type,
            name,
            inputs,
            outputs,
            start_time,
            end_time,
            prompt_tokens,
            completion_tokens,
            status,
            parent_run_id
        FROM read_parquet('{partition_path}', union_by_name=true)
        """

        try:
            df = con.execute(query).fetchdf()
        except Exception as e:
            con.close()
            if "No files found" in str(e) or "does not exist" in str(e).lower():
                return {
                    "status": "success",
                    "hour_path": hour_path,
                    "thread_count": 0,
                    "trace_count": 0,
                    "turn_count": 0,
                    "output_path": None,
                }
            raise

        con.close()

        if len(df) == 0:
            return {
                "status": "success",
                "hour_path": hour_path,
                "thread_count": 0,
                "trace_count": 0,
                "turn_count": 0,
                "output_path": None,
            }

        print(
            f"[{hour_path}] Loaded {len(df)} runs from {df['trace_id'].nunique()} traces"
        )

        # Extract conversations
        conversations = extract_conversations_from_traces(df)

        if len(conversations) == 0:
            return {
                "status": "success",
                "hour_path": hour_path,
                "thread_count": df["thread_id"].nunique(),
                "trace_count": df["trace_id"].nunique(),
                "turn_count": 0,
                "output_path": None,
            }

        print(f"[{hour_path}] Extracted {len(conversations)} conversation turns")

        # Create DataFrame and write to parquet
        conv_df = pd.DataFrame(conversations)

        # Write to temp file
        with tempfile.NamedTemporaryFile(suffix=".parquet", delete=False) as tmp:
            tmp_path = tmp.name
        conv_df.to_parquet(tmp_path, compression="snappy", index=False)

        # Upload to GCS
        output_path = (
            f"{OUTPUT_BASE_PATH}/{project_name}/{date_str}/{hour_part}.parquet"
        )
        gcs_path = f"s3://{TRACE_BUCKET}/{output_path}"

        con = duckdb.connect(":memory:")
        setup_duckdb_gcs(con, access_key, secret_key)
        con.execute(f"""
            COPY (SELECT * FROM read_parquet('{tmp_path}'))
            TO '{gcs_path}'
            (FORMAT PARQUET, COMPRESSION 'snappy')
        """)
        con.close()

        os.unlink(tmp_path)

        thread_count = conv_df["thread_id"].nunique()
        trace_count = conv_df["trace_id"].nunique()

        print(
            f"[{hour_path}] Written {len(conversations)} turns from {thread_count} threads to {output_path}"
        )

        return {
            "status": "success",
            "hour_path": hour_path,
            "thread_count": thread_count,
            "trace_count": trace_count,
            "turn_count": len(conversations),
            "output_path": f"gs://{TRACE_BUCKET}/{output_path}",
        }

    except Exception as e:
        import traceback

        error_trace = traceback.format_exc()
        print(f"[{hour_path}] Error: {e}")
        return {
            "status": "error",
            "hour_path": hour_path,
            "error": str(e),
            "traceback": error_trace,
        }


@app.local_entrypoint()
def main(
    project: str = "longcut-web",
    date: str = None,
    start_date: str = None,
    end_date: str = None,
    start_hour: int = 0,
    end_hour: int = 23,
    dry_run: bool = False,
):
    """
    Extract thread conversations from traces.

    Usage:
        # Single date, all hours
        modal run --env longdev data-pipeline/src/workers/thread_based/thread_conversation_worker.py --date 2025-11-24

        # Date range
        modal run --env longdev data-pipeline/src/workers/thread_based/thread_conversation_worker.py \\
            --start-date 2025-11-20 --end-date 2025-11-24

        # Dry run
        modal run --env longdev data-pipeline/src/workers/thread_based/thread_conversation_worker.py \\
            --date 2025-11-24 --dry-run
    """
    if date:
        start_dt = datetime.strptime(date, "%Y-%m-%d")
        end_dt = start_dt
    elif start_date and end_date:
        start_dt = datetime.strptime(start_date, "%Y-%m-%d")
        end_dt = datetime.strptime(end_date, "%Y-%m-%d")
    else:
        print("Error: Must provide --date or --start-date and --end-date")
        return

    print("=" * 80)
    print("EXTRACT THREAD CONVERSATIONS")
    print("=" * 80)
    print(f"Project: {project}")
    print(f"Date range: {start_dt.date()} to {end_dt.date()}")
    print(f"Hours: {start_hour:02d}:00 to {end_hour:02d}:59")
    print()
    print(
        f"Output: gs://{TRACE_BUCKET}/{OUTPUT_BASE_PATH}/{project}/{{date}}/{{hour}}.parquet"
    )
    print()

    all_hours = generate_hour_partitions(start_dt, end_dt, start_hour, end_hour)
    print(f"Total hour partitions: {len(all_hours)}")

    if dry_run:
        print("\n[DRY RUN] Would process the following hours:")
        for i, h in enumerate(all_hours[:20]):
            print(f"  {i + 1}. {h}")
        if len(all_hours) > 20:
            print(f"  ... and {len(all_hours) - 20} more")
        return

    print(f"\nSubmitting {len(all_hours)} workers...")
    print()

    total_threads = 0
    total_traces = 0
    total_turns = 0
    output_paths = []
    errors = []

    for result in process_hour_partition.map(
        [project] * len(all_hours),
        all_hours,
    ):
        if result["status"] == "success":
            total_threads += result.get("thread_count", 0)
            total_traces += result.get("trace_count", 0)
            total_turns += result.get("turn_count", 0)
            if result.get("output_path"):
                output_paths.append(result["output_path"])
            if result.get("turn_count", 0) > 0:
                print(
                    f"  [SUCCESS] {result['hour_path']}: "
                    f"{result.get('thread_count', 0)} threads, "
                    f"{result.get('turn_count', 0)} turns"
                )
        else:
            errors.append(result)
            print(
                f"  [ERROR] {result['hour_path']}: {result.get('error', 'Unknown error')}"
            )

    print()
    print("=" * 80)
    print("COMPLETE")
    print("=" * 80)
    print(f"Total threads: {total_threads}")
    print(f"Total traces: {total_traces}")
    print(f"Total conversation turns: {total_turns}")
    print(f"Output files written: {len(output_paths)}")
    if errors:
        print(f"Errors: {len(errors)}")
    print(f"\nOutput: gs://{TRACE_BUCKET}/{OUTPUT_BASE_PATH}/{project}/")
