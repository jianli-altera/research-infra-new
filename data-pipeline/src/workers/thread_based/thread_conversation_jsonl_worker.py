"""
Modal worker for extracting conversations as JSONL files per thread (pre-merge).

This worker extracts conversation data from hourly parquet partitions and saves
them as per-hour JSONL files organized by thread_id. A separate merge script
will combine these hour files and apply maximal sequence compaction.

Fans out by project × hour for efficient parquet reads.

Output structure:
    gs://shortcut-training-data/langsmith-traces/thread_init_data/
    └── {date}/
        └── {thread_id}/
            ├── conversation_2025-12-15_09-10.ndjson
            ├── conversation_2025-12-15_14-15.ndjson
            └── conversation_2025-12-15_23-00.ndjson

Each .ndjson file contains a single JSON object (the full conversation):
    {
        "trace_id": "...",
        "conversation_id": "{thread_id}_1",
        "num_turns": 14,
        "num_messages": 28,
        "turns": [
            {"type": "system", "content": [...]},
            {"type": "human", "content": [...]},
            {"type": "ai", "content": "..."},
            ...
        ],
        "metadata": {"thread_id": "..."}
    }

Usage:
    # Single date, all hours, all projects
    modal run --env longdev data-pipeline/src/workers/thread_based/thread_conversation_jsonl_worker.py --date 2025-11-24

    # Single project
    modal run --env longdev data-pipeline/src/workers/thread_based/thread_conversation_jsonl_worker.py --date 2025-11-24 --project longcut-web

    # Date range
    modal run --env longdev data-pipeline/src/workers/thread_based/thread_conversation_jsonl_worker.py \\
        --start-date 2025-11-20 --end-date 2025-11-24

    # Dry run
    modal run --env longdev data-pipeline/src/workers/thread_based/thread_conversation_jsonl_worker.py \\
        --date 2025-11-24 --dry-run
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import modal

# Modal app for thread conversation JSONL extraction
app = modal.App("thread-conversation-jsonl-worker")

# Create image with all required dependencies
conversation_image = modal.Image.debian_slim(python_version="3.12").pip_install(
    "duckdb>=1.0.0",
    "pandas>=2.0.0",
    "pyarrow>=14.0.0",
    "requests>=2.28.0",
)

# GCS bucket
TRACE_BUCKET = "shortcut-training-data"

# Input paths for raw traces
PROJECTS = {
    "longcut": "langsmith-traces/production/longcut",
    "longcut-web": "langsmith-traces/production/longcut-web",
}

# Output path for thread data
THREAD_INIT_PATH = "langsmith-traces/thread_init_data"

# Combined secret for GCS access
DATA_PIPELINE_SECRET = modal.Secret.from_name(
    "data-pipeline-secret-prod-data",
    required_keys=[
        "GCS_ACCESS_KEY_ID",
        "GCS_SECRET_ACCESS_KEY",
    ],
)


# =============================================================================
# Shared Utilities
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


def upload_to_gcs(
    data: bytes,
    bucket_name: str,
    blob_path: str,
    access_key: str,
    secret_key: str,
    content_type: str = "application/json",
):
    """Upload binary data to GCS using HMAC authentication."""
    import requests

    host = "storage.googleapis.com"
    url = f"https://{host}/{bucket_name}/{blob_path}"

    date_str = datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S GMT")

    string_to_sign = f"PUT\n\n{content_type}\n{date_str}\n/{bucket_name}/{blob_path}"

    signature = base64.b64encode(
        hmac.new(
            secret_key.encode("utf-8"),
            string_to_sign.encode("utf-8"),
            hashlib.sha1,
        ).digest()
    ).decode("utf-8")

    headers = {
        "Date": date_str,
        "Content-Type": content_type,
        "Authorization": f"AWS {access_key}:{signature}",
    }

    response = requests.put(url, data=data, headers=headers)
    response.raise_for_status()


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
    # e.g., "2025-12-15_23-00" -> ("2025-12-15", "23-00")
    date_str = hour_path.split("_")[0]
    hour_part = hour_path.split("_")[1]
    return date_str, hour_part


# =============================================================================
# Conversation Extraction Logic
# =============================================================================


def get_messages_from_llm_run(parsed_inputs: Dict) -> List[Dict]:
    """
    Extract full conversation from an LLM run's parsed inputs.

    LLM runs contain the FULL conversation history passed to the LLM in LangChain format.

    CRITICAL structure:
    inputs.messages is [[msg1, msg2, msg3, ...]]  <- Note the double array!
    Each message has structure:
    {
        "lc": 1,
        "type": "constructor",
        "id": ["langchain", "schema", "messages", "HumanMessage"],
        "kwargs": {
            "content": [{"type": "text", "text": "..."}, ...] or "string"
        }
    }

    Returns list of message dicts with type and content (preserving content format).
    """
    messages = []

    if not parsed_inputs or not isinstance(parsed_inputs, dict):
        return messages

    # CRITICAL: messages is [[msg1, msg2, ...]], get the inner array
    messages_array = parsed_inputs.get("messages", [[]])
    if not messages_array or len(messages_array) == 0:
        return messages

    raw_messages = messages_array[0]  # Get the actual messages list
    if not raw_messages:
        return messages

    # Extract kwargs.content from each LangChain message
    for msg in raw_messages:
        if isinstance(msg, dict) and "kwargs" in msg:
            kwargs = msg.get("kwargs", {})
            content = kwargs.get("content", "")

            # Determine message type from id
            msg_id = msg.get("id", [])
            msg_type = (
                msg_id[-1] if msg_id else "unknown"
            )  # e.g., "HumanMessage", "AIMessage"

            # Map LangChain types to simple types
            type_map = {
                "HumanMessage": "human",
                "AIMessage": "ai",
                "ToolMessage": "tool",
                "SystemMessage": "system",
            }
            simple_type = type_map.get(msg_type, msg_type.lower())

            # Normalize content to list-of-blocks format
            if isinstance(content, str):
                content = [{"type": "text", "text": content}]

            message = {
                "type": simple_type,
                "content": content,
            }

            # Add other kwargs fields if present
            if "tool_calls" in kwargs:
                message["tool_calls"] = kwargs["tool_calls"]
            if "tool_call_id" in kwargs:
                message["tool_call_id"] = kwargs["tool_call_id"]

            messages.append(message)

    return messages


def get_output_message(parsed_outputs: Dict) -> Optional[Dict]:
    """
    Extract the AI response message from LLM run outputs.

    LLM outputs have structure:
    {
        "generations": [[{
            "message": {
                "kwargs": {
                    "content": "..." or [...],
                    "tool_calls": [...]
                }
            }
        }]]
    }

    Returns a message dict with type="ai" and the content.
    """
    if not parsed_outputs or not isinstance(parsed_outputs, dict):
        return None

    generations = parsed_outputs.get("generations", [[]])
    if not generations or len(generations) == 0:
        return None

    first_gen_list = generations[0]
    if not first_gen_list or len(first_gen_list) == 0:
        return None

    first_gen = first_gen_list[0]
    if not isinstance(first_gen, dict):
        return None

    message_obj = first_gen.get("message", {})
    if not isinstance(message_obj, dict):
        return None

    kwargs = message_obj.get("kwargs", {})
    content = kwargs.get("content", "")
    tool_calls = kwargs.get("tool_calls", [])

    # Check if this is an empty response (no text content and no tool calls)
    has_text_content = False
    if isinstance(content, str) and content.strip():
        has_text_content = True
    elif isinstance(content, list):
        for block in content:
            if isinstance(block, dict):
                if block.get("type") == "text" and block.get("text", "").strip():
                    has_text_content = True
                    break
                elif block.get("type") == "tool_use":
                    has_text_content = True  # tool_use in content counts
                    break

    # Skip empty responses (no text and no tool calls)
    if not has_text_content and not tool_calls:
        return None

    # Normalize content to list-of-blocks format
    if isinstance(content, str):
        content = [{"type": "text", "text": content}]

    msg = {
        "type": "ai",
        "content": content,
    }

    # Add tool_calls if present
    if tool_calls:
        msg["tool_calls"] = tool_calls

    return msg


def extract_hour_conversations(
    project_name: str,
    hour_path: str,
    access_key: str,
    secret_key: str,
) -> Dict[str, List[Dict]]:
    """
    Extract conversations grouped by thread_id from a single hour partition.

    Queries LLM runs (run_type='llm') which contain the full conversation history.
    Groups by thread_id and extracts messages from each LLM run.

    Returns dict mapping thread_id -> list of conversation turns for this hour.
    No compaction applied - that happens in the merge step.
    """
    import duckdb

    con = duckdb.connect(":memory:")
    setup_duckdb_gcs(con, access_key, secret_key)

    base_path = PROJECTS[project_name]
    partition_path = f"s3://{TRACE_BUCKET}/{base_path}/{hour_path}/**/*.parquet"

    # thread_id -> list of message sequences (one per LLM run)
    thread_sequences: Dict[str, List[List[Dict]]] = {}

    # Query LLM runs - they contain full conversation history
    # Only include runs that have a thread_id in metadata
    query = f"""
    SELECT
        trace_id,
        json_extract_string(extra, '$.metadata.thread_id') AS thread_id,
        json_extract_string(extra, '$.metadata.user_id') AS user_id,
        name,
        inputs,
        outputs,
        start_time,
        end_time,
        prompt_tokens,
        completion_tokens,
        status
    FROM read_parquet('{partition_path}', union_by_name=true)
    WHERE run_type = 'llm'
      AND json_extract_string(extra, '$.metadata.thread_id') IS NOT NULL
    ORDER BY thread_id, start_time
    """

    try:
        result = con.execute(query).fetchall()
        columns = [desc[0] for desc in con.description]

        for row in result:
            row_dict = dict(zip(columns, row))
            thread_id = row_dict["thread_id"]
            trace_id = row_dict["trace_id"]

            if thread_id not in thread_sequences:
                thread_sequences[thread_id] = {"trace_id": trace_id, "sequences": []}

            # Parse inputs to get conversation messages
            inputs_str = row_dict["inputs"]
            outputs_str = row_dict["outputs"]
            if inputs_str:
                try:
                    parsed_inputs = (
                        json.loads(inputs_str)
                        if isinstance(inputs_str, str)
                        else inputs_str
                    )
                    messages = get_messages_from_llm_run(parsed_inputs)

                    # Also parse outputs to get the AI response
                    if outputs_str:
                        parsed_outputs = (
                            json.loads(outputs_str)
                            if isinstance(outputs_str, str)
                            else outputs_str
                        )
                        output_msg = get_output_message(parsed_outputs)
                        if output_msg:
                            messages.append(output_msg)

                    if messages:
                        thread_sequences[thread_id]["sequences"].append(messages)

                except (json.JSONDecodeError, TypeError):
                    pass

    except Exception as e:
        if "No files found" not in str(e) and "does not exist" not in str(e).lower():
            raise

    con.close()

    # For each thread, find maximal sequences and build conversation objects
    # Each thread may have multiple maximal conversations (non-prefix of each other)
    thread_conversations: Dict[str, List[Dict]] = {}

    for thread_id, data in thread_sequences.items():
        sequences = data["sequences"]
        if not sequences:
            continue

        # Find maximal sequences (conversations that aren't prefixes of others)
        maximal = find_maximal_sequences(sequences)

        conversations = []
        for idx, turns in enumerate(maximal):
            # Count turns (human + ai messages)
            num_turns = sum(1 for msg in turns if msg.get("type") in ["human", "ai"])

            # Build conversation object matching the expected format
            conversation = {
                "trace_id": data["trace_id"],
                "conversation_id": f"{thread_id}_{idx + 1}",
                "num_turns": num_turns,
                "num_messages": len(turns),
                "turns": turns,
                "metadata": {
                    "thread_id": thread_id,
                },
            }
            conversations.append(conversation)

        if conversations:
            thread_conversations[thread_id] = conversations

    return thread_conversations


def extract_text_from_content(content) -> str:
    """
    Extract plain text from content (handles both string and list formats).

    LangChain sometimes stores content as:
    - A plain string: "Hello world"
    - A list of blocks: [{"type": "text", "text": "Hello world"}]

    This normalizes both to the same string for comparison.
    """
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        # Concatenate all text blocks
        texts = []
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                texts.append(block.get("text", ""))
            elif isinstance(block, str):
                texts.append(block)
        return "".join(texts)
    return str(content)


def normalize_content(content) -> str:
    """
    Normalize content for comparison by extracting plain text.

    Handles LangChain format inconsistencies where the same content
    may be stored as a string or as a list of text blocks.
    Also ignores metadata like cache_control.
    """
    return extract_text_from_content(content)


def is_prefix_of(smaller: List[Dict], larger: List[Dict]) -> bool:
    """
    Check if smaller message sequence is a prefix of larger.

    Compares message types and content to determine if smaller
    is contained at the beginning of larger. Content comparison
    ignores metadata fields like cache_control that vary between
    LLM calls.
    """
    if len(smaller) > len(larger):
        return False

    if len(smaller) == 0:
        return True

    try:
        for i in range(len(smaller)):
            # Compare types
            smaller_type = smaller[i].get("type", "")
            larger_type = larger[i].get("type", "")

            if smaller_type != larger_type:
                return False

            # Compare content (normalized to ignore metadata like cache_control)
            smaller_content = smaller[i].get("content", "")
            larger_content = larger[i].get("content", "")

            if normalize_content(smaller_content) != normalize_content(larger_content):
                return False

        return True
    except (IndexError, KeyError, TypeError):
        return False


def find_maximal_sequences(message_sequences: List[List[Dict]]) -> List[List[Dict]]:
    """
    Find maximal message sequences that aren't prefixes of other sequences.

    This filters out sub-conversations, keeping only the longest unique
    conversation paths.
    """
    maximal = []

    for messages in message_sequences:
        if not messages:
            continue

        # Check if this sequence is a prefix of any maximal sequence
        is_contained = False
        for max_msgs in maximal:
            if is_prefix_of(messages, max_msgs):
                is_contained = True
                break

        if not is_contained:
            # Check if any maximal sequence is a prefix of this sequence
            to_remove = []
            for j, max_msgs in enumerate(maximal):
                if is_prefix_of(max_msgs, messages):
                    to_remove.append(j)

            # Remove sequences that are prefixes (in reverse to maintain indices)
            for j in reversed(to_remove):
                maximal.pop(j)

            # Add this sequence to maximal
            maximal.append(messages)

    return maximal


# =============================================================================
# Core Worker Function
# =============================================================================


@app.function(
    image=conversation_image,
    secrets=[DATA_PIPELINE_SECRET],
    timeout=1800,  # 30 min per hour partition
    memory=4096,
    retries=2,
)
def process_hour_partition(
    project_name: str,
    hour_path: str,
) -> Dict[str, Any]:
    """
    Process a single hour partition and write per-thread JSONL files.

    Output files are named with full hour partition for unambiguous merging:
    thread_init_data/{date}/{thread_id}/conversation_{hour_path}.jsonl

    Args:
        project_name: Project name (e.g., 'longcut-web', 'longcut')
        hour_path: Hour partition (e.g., '2025-12-15_23-00')

    Returns:
        Dict with processing results
    """
    import traceback

    try:
        access_key = os.environ.get("GCS_ACCESS_KEY_ID")
        secret_key = os.environ.get("GCS_SECRET_ACCESS_KEY")

        if not access_key or not secret_key:
            return {
                "status": "error",
                "project": project_name,
                "hour_path": hour_path,
                "error": "GCS credentials not found",
            }

        date_str, hour_part = parse_hour_path(hour_path)

        print(f"[{project_name}/{hour_path}] Extracting conversations...")

        # Extract conversations for this hour
        thread_conversations = extract_hour_conversations(
            project_name, hour_path, access_key, secret_key
        )

        if not thread_conversations:
            return {
                "status": "success",
                "project": project_name,
                "hour_path": hour_path,
                "threads_written": 0,
                "total_turns": 0,
            }

        print(f"[{project_name}/{hour_path}] Found {len(thread_conversations)} threads")

        # Write JSONL file for each thread
        threads_written = 0
        total_turns = 0
        errors = []

        for thread_id, conversations in thread_conversations.items():
            if not conversations:
                continue

            # Write each conversation as a separate line in NDJSON
            jsonl_lines = []
            for conv in conversations:
                jsonl_lines.append(json.dumps(conv, ensure_ascii=False))
                total_turns += conv.get("num_turns", 0)

            jsonl_content = "\n".join(jsonl_lines)

            # Upload to GCS with hour partition in filename
            # e.g., thread_init_data/2025-12-15/{thread_id}/conversation_2025-12-15_23-00.ndjson
            output_path = f"{THREAD_INIT_PATH}/{date_str}/{thread_id}/conversation_{hour_path}.ndjson"

            try:
                upload_to_gcs(
                    data=jsonl_content.encode("utf-8"),
                    bucket_name=TRACE_BUCKET,
                    blob_path=output_path,
                    access_key=access_key,
                    secret_key=secret_key,
                    content_type="application/x-ndjson",
                )
                threads_written += 1
            except Exception as e:
                errors.append(
                    {
                        "thread_id": thread_id,
                        "error": str(e),
                    }
                )

        print(
            f"[{project_name}/{hour_path}] Written {threads_written} files "
            f"with {total_turns} total turns"
        )

        # Show example thread_ids
        example_thread_ids = list(thread_conversations.keys())[:5]
        if example_thread_ids:
            print(f"[{project_name}/{hour_path}] Example thread_ids:")
            for tid in example_thread_ids:
                convs = thread_conversations[tid]
                num_convs = len(convs)
                total_msgs = sum(c.get("num_messages", 0) for c in convs)
                print(f"  - {tid} ({num_convs} conversations, {total_msgs} messages)")

        return {
            "status": "success",
            "project": project_name,
            "hour_path": hour_path,
            "threads_written": threads_written,
            "total_turns": total_turns,
            "example_thread_ids": example_thread_ids,
            "errors": errors if errors else None,
        }

    except Exception as e:
        error_trace = traceback.format_exc()
        print(f"[{project_name}/{hour_path}] Fatal error: {e}")
        return {
            "status": "error",
            "project": project_name,
            "hour_path": hour_path,
            "error": str(e),
            "traceback": error_trace,
        }


@app.local_entrypoint()
def main(
    project: str = None,
    date: str = None,
    start_date: str = None,
    end_date: str = None,
    start_hour: int = 0,
    end_hour: int = 23,
    dry_run: bool = False,
):
    """
    Extract thread conversations as per-hour JSONL files (pre-merge).

    Usage:
        # Single date, all hours, all projects
        modal run --env longdev data-pipeline/src/workers/thread_based/thread_conversation_jsonl_worker.py --date 2025-11-24

        # Single project
        modal run --env longdev data-pipeline/src/workers/thread_based/thread_conversation_jsonl_worker.py --date 2025-11-24 --project longcut-web

        # Date range
        modal run --env longdev data-pipeline/src/workers/thread_based/thread_conversation_jsonl_worker.py \\
            --start-date 2025-11-20 --end-date 2025-11-24

        # Specific hours
        modal run --env longdev data-pipeline/src/workers/thread_based/thread_conversation_jsonl_worker.py \\
            --date 2025-11-24 --start-hour 9 --end-hour 17

        # Dry run
        modal run --env longdev data-pipeline/src/workers/thread_based/thread_conversation_jsonl_worker.py \\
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

    # Determine which projects to process
    if project:
        if project not in PROJECTS:
            print(
                f"Error: Unknown project '{project}'. Available: {list(PROJECTS.keys())}"
            )
            return
        projects_to_process = [project]
    else:
        projects_to_process = list(PROJECTS.keys())

    # Generate hour partitions
    all_hours = generate_hour_partitions(start_dt, end_dt, start_hour, end_hour)

    print("=" * 80)
    print("EXTRACT THREAD CONVERSATIONS (PRE-MERGE JSONL)")
    print("=" * 80)
    print(f"Projects: {projects_to_process}")
    print(f"Date range: {start_dt.date()} to {end_dt.date()}")
    print(f"Hours: {start_hour:02d}:00 to {end_hour:02d}:59")
    print(f"Total hour partitions per project: {len(all_hours)}")
    print()
    print(
        f"Output: gs://{TRACE_BUCKET}/{THREAD_INIT_PATH}/{{date}}/{{thread_id}}/conversation_{{hour_path}}.ndjson"
    )
    print()

    if dry_run:
        print("[DRY RUN] Would process the following:")
        for proj in projects_to_process:
            print(f"\n  Project: {proj}")
            for i, h in enumerate(all_hours[:5]):
                print(f"    {i + 1}. {h}")
            if len(all_hours) > 5:
                print(f"    ... and {len(all_hours) - 5} more hours")
        return

    # Build list of (project, hour) pairs for parallel processing
    work_items = []
    for proj in projects_to_process:
        for hour in all_hours:
            work_items.append((proj, hour))

    print(
        f"Submitting {len(work_items)} workers ({len(projects_to_process)} projects × {len(all_hours)} hours)..."
    )
    print()

    total_threads = 0
    total_turns = 0
    errors = []

    for result in process_hour_partition.starmap(work_items):
        if result["status"] == "success":
            total_threads += result.get("threads_written", 0)
            total_turns += result.get("total_turns", 0)
            if result.get("threads_written", 0) > 0:
                print(
                    f"  [SUCCESS] {result['project']}/{result['hour_path']}: "
                    f"{result.get('threads_written', 0)} threads, "
                    f"{result.get('total_turns', 0)} turns"
                )
            if result.get("errors"):
                errors.extend(result["errors"])
        else:
            errors.append(result)
            print(
                f"  [ERROR] {result.get('project', '?')}/{result.get('hour_path', '?')}: "
                f"{result.get('error', 'Unknown error')}"
            )

    print()
    print("=" * 80)
    print("COMPLETE")
    print("=" * 80)
    print(f"Total thread files written: {total_threads}")
    print(f"Total conversation turns: {total_turns}")
    if errors:
        print(f"Errors: {len(errors)}")
    print(f"\nOutput: gs://{TRACE_BUCKET}/{THREAD_INIT_PATH}/")
    print("\nNext step: Run conversation merge script to combine hour files per thread")
