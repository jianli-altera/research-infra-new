#!/usr/bin/env python3
"""
Extract conversations from benchmark traces by finding chat chains.

This script processes benchmark traces from Parquet files. It extracts
conversations from "chat" chain runs, which contain the full conversation history
(system, user, assistant, and tool messages). Each trace typically has multiple
chat chains representing the conversation's evolution.

Key insight: Chat chains contain the FULL conversation (100+ messages), while
LLM runs only contain the system prompt. We extract from chat chains and use
the maximal sequence algorithm to find the longest conversation paths.

Usage:
    # Extract to JSONL with scores
    python extract_benchmark_conversations.py \
        --benchmark-id benchmark_20251123_060004_fd128b73 \
        --output conversations.jsonl \
        --add-scores

    # Extract to Parquet for analysis
    python extract_benchmark_conversations.py \
        --benchmark-id benchmark_20251123_060004_fd128b73 \
        --output conversations.parquet \
        --format parquet

    # Extract both formats
    python extract_benchmark_conversations.py \
        --benchmark-id benchmark_20251123_060004_fd128b73 \
        --output conversations \
        --format both \
        --add-scores
"""

import argparse
import gzip
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq


def get_messages_from_llm_run(run: pd.Series) -> List[Dict]:
    """
    Extract full conversation from an LLM run.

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

    Returns list of message dicts with extracted kwargs.content.
    """
    messages = []

    # Parse inputs
    inputs = run.get("parsed_inputs")
    if not inputs or not isinstance(inputs, dict):
        return messages

    # CRITICAL: messages is [[msg1, msg2, ...]], get the inner array
    messages_array = inputs.get("messages", [[]])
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

            message = {
                "type": simple_type,
                "content": content,  # Keep as-is (list or string)
            }

            # Add other kwargs fields if present
            if "id" in kwargs:
                message["id"] = kwargs["id"]
            if "tool_calls" in kwargs:
                message["tool_calls"] = kwargs["tool_calls"]
            if "response_metadata" in kwargs:
                message["response_metadata"] = kwargs["response_metadata"]
            if "usage_metadata" in kwargs:
                message["usage_metadata"] = kwargs["usage_metadata"]

            messages.append(message)

    return messages


def is_prefix_of(smaller: List[Dict], larger: List[Dict]) -> bool:
    """
    Check if smaller message sequence is a prefix of larger.

    Compares message types and content structure to determine if smaller
    is contained at the beginning of larger.
    """
    if len(smaller) > len(larger):
        return False

    if len(smaller) == 0:
        return True

    try:
        for i in range(len(smaller)):
            # Compare message types
            smaller_type = smaller[i].get("type", "")
            larger_type = larger[i].get("type", "")

            if smaller_type != larger_type:
                return False

            # Compare content structure
            smaller_content = smaller[i].get("content", [])
            larger_content = larger[i].get("content", [])

            # Check content length for lists
            if isinstance(smaller_content, list) and isinstance(larger_content, list):
                if len(smaller_content) != len(larger_content):
                    return False
            # Check content equality for strings
            elif isinstance(smaller_content, str) and isinstance(larger_content, str):
                if smaller_content != larger_content:
                    return False

        return True
    except (IndexError, KeyError, TypeError):
        return False


def find_maximal_sequences(message_sequences: List[List[Dict]]) -> List[List[Dict]]:
    """
    Find maximal message sequences that aren't prefixes of other sequences.

    This filters out sub-conversations, keeping only the longest unique
    conversation paths through the trace.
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


def extract_conversations_for_trace(llm_runs: pd.DataFrame) -> List[Dict]:
    """
    Extract conversations from LLM runs in a trace using maximal sequence detection.

    LLM runs contain the full conversation history. We extract message sequences
    from each LLM run, then find the maximal (longest) sequences to get the
    complete conversation without duplicates.

    Args:
        llm_runs: DataFrame of LLM runs for this trace

    Returns list of conversation dicts with turns and metadata.
    """
    # Sort by start time to get chronological order
    llm_runs = llm_runs.sort_values("start_time")

    # Extract message sequences from each LLM run
    message_sequences = []

    for _, run in llm_runs.iterrows():
        messages = get_messages_from_llm_run(run)
        if messages:
            message_sequences.append(messages)

    # Find maximal sequences (longest conversation paths)
    maximal_sequences = find_maximal_sequences(message_sequences)

    # Build conversation objects
    conversations = []
    for conv_idx, messages in enumerate(maximal_sequences):
        # Count actual turns (human-ai pairs, excluding system and tool messages)
        num_turns = sum(1 for msg in messages if msg.get("type") in ["human", "ai"])

        conversation = {
            "conversation_id": conv_idx,
            "num_turns": num_turns,
            "num_messages": len(messages),
            "turns": messages,
            "metadata": {
                "trace_id": llm_runs.iloc[0]["trace_id"],
                "num_llm_calls": len(llm_runs),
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


def parse_run_name(run_name: str) -> Tuple[str, int]:
    """
    Parse run name in format: {original_task_id}_run_{trial_number}

    Example: googlemeta_combination_turn5_creation_run_1
    Returns: ('googlemeta_combination_turn5_creation', 1)
    """
    if "_run_" not in run_name:
        return None, None

    parts = run_name.rsplit("_run_", 1)
    try:
        original_task_id = parts[0]
        trial_number = int(parts[1])
        return original_task_id, trial_number
    except (IndexError, ValueError):
        return None, None


def fetch_programmatic_scores(benchmark_id: str, cache_dir: Path) -> Optional[Dict]:
    """
    Fetch programmatic scores for a benchmark using the CLI tool.
    Uses cache if available.
    """
    cache_file = cache_dir / benchmark_id / "programmatic_scores.json"

    # Check cache first
    if cache_file.exists():
        try:
            with open(cache_file, "r") as f:
                return json.load(f)
        except Exception as e:
            print(f"  ⚠️  Error reading cache: {e}")

    # Fetch using CLI tool
    script_path = (
        Path(__file__).parent.parent / "benchmark" / "fetch_programmatic_scores.py"
    )

    if not script_path.exists():
        print(f"  ⚠️  Score fetching script not found: {script_path}")
        return None

    try:
        print(f"  📊 Fetching programmatic scores via CLI...")
        result = subprocess.run(
            [sys.executable, str(script_path), benchmark_id],
            capture_output=True,
            text=True,
            check=True,
        )

        # Check if cache was created
        if cache_file.exists():
            with open(cache_file, "r") as f:
                return json.load(f)
    except Exception as e:
        print(f"  ⚠️  Error fetching scores: {e}")

    return None


def match_score_to_trace(
    benchmark_scores: Dict, trace_metadata: Dict, trace_id: str
) -> Optional[Dict]:
    """
    Match programmatic score to a trace using client_id from metadata.
    """
    # Get client_id from trace metadata
    client_ids = trace_metadata.get(trace_id, {}).get("client_ids", [])
    if not client_ids:
        return None

    client_id = client_ids[0]

    # Parse client_id format: benchmark_id:task_id_run_trial_number
    if ":" not in client_id:
        return None

    _, run_name = client_id.split(":", 1)
    original_task_id, trial_number = parse_run_name(run_name)

    if not original_task_id:
        return None

    # Find matching score
    programmatic_scores = benchmark_scores.get("programmatic_scores", [])
    for score in programmatic_scores:
        if (
            score.get("original_task_id") == original_task_id
            and score.get("trial_number") == trial_number
        ):
            return {
                "score": score.get("score"),
                "verification_type": score.get("verification_type"),
                "timestamp": score.get("timestamp"),
                "original_task_id": original_task_id,
                "trial_number": trial_number,
            }

    return None


def load_benchmark_traces(
    benchmark_id: str, bucket: str = "shortcut-trace-staging"
) -> pd.DataFrame:
    """Load benchmark traces from S3/GCS Parquet files."""
    import s3fs

    print(f"📥 Loading traces from s3://{bucket}/benchmarks/{benchmark_id}...")

    s3 = s3fs.S3FileSystem(anon=False)
    s3_path = f"{bucket}/benchmarks/{benchmark_id}/**/*.parquet"

    # Read all Parquet files
    df = pd.read_parquet(f"s3://{s3_path}", filesystem=s3)

    print(f"  ✓ Loaded {len(df)} runs from {df['trace_id'].nunique()} traces")

    return df


def load_trace_metadata(benchmark_id: str, cache_dir: Path) -> Optional[Dict]:
    """Load trace metadata from cached fetch results."""
    metadata_file = cache_dir / benchmark_id / "metadata.json"

    if metadata_file.exists():
        try:
            with open(metadata_file, "r") as f:
                metadata = json.load(f)
                return metadata.get("traces", {})
        except Exception as e:
            print(f"  ⚠️  Error loading metadata: {e}")

    return None


def save_to_jsonl(conversations: List[Dict], output_path: Path, compress: bool = False):
    """Save conversations to JSONL format (optionally compressed)."""
    if compress and not str(output_path).endswith(".gz"):
        output_path = Path(str(output_path) + ".gz")

    open_func = gzip.open if compress else open
    mode = "wt" if compress else "w"

    with open_func(output_path, mode) as f:
        for conv in conversations:
            f.write(json.dumps(conv) + "\n")

    print(f"  ✓ Saved {len(conversations)} conversations to {output_path}")


def save_to_parquet(conversations: List[Dict], output_path: Path):
    """Save conversations to Parquet format for efficient analysis."""
    # Flatten conversations into rows (one row per turn)
    rows = []
    for conv in conversations:
        trace_id = conv["metadata"]["trace_id"]
        conv_id = conv["conversation_id"]

        for turn_idx, turn in enumerate(conv["turns"]):
            row = {
                "trace_id": trace_id,
                "conversation_id": f"{trace_id}_{conv_id}",
                "turn_index": turn_idx,
                "turn_type": turn.get("type", ""),
                "turn_content": json.dumps(turn.get("content", [])),
                "num_turns": conv["num_turns"],
                "metadata": json.dumps(conv.get("metadata", {})),
            }

            # Add score if present
            if "programmatic_score" in conv:
                row["score"] = conv["programmatic_score"].get("score")
                row["verification_type"] = conv["programmatic_score"].get(
                    "verification_type"
                )
                row["original_task_id"] = conv["programmatic_score"].get(
                    "original_task_id"
                )
                row["trial_number"] = conv["programmatic_score"].get("trial_number")

            rows.append(row)

    # Convert to DataFrame and save
    df = pd.DataFrame(rows)
    df.to_parquet(output_path, compression="snappy", index=False)

    print(
        f"  ✓ Saved {len(conversations)} conversations ({len(rows)} turns) to {output_path}"
    )


def extract_benchmark_conversations(
    benchmark_id: str,
    output_path: str,
    format: str = "jsonl",
    add_scores: bool = True,
    compress: bool = False,
    bucket: str = "shortcut-trace-staging",
    cache_dir: str = "benchmark_traces",
):
    """
    Extract conversations from benchmark traces.

    Args:
        benchmark_id: Benchmark ID
        output_path: Output file path (extension added based on format)
        format: Output format ('jsonl', 'parquet', or 'both')
        add_scores: Whether to fetch and add programmatic scores
        compress: Whether to gzip compress JSONL output
        bucket: S3 bucket name
        cache_dir: Directory for cached metadata and scores
    """
    print("=" * 80)
    print("BENCHMARK CONVERSATION EXTRACTION")
    print("=" * 80)
    print(f"Benchmark: {benchmark_id}")
    print(f"Format: {format}")
    print(f"Add scores: {add_scores}")
    print()

    # Load benchmark traces from Parquet
    df = load_benchmark_traces(benchmark_id, bucket)

    # Filter to LLM runs (they contain full conversation history)
    llm_runs = df[df["run_type"] == "llm"].copy()
    print(
        f"  ✓ Found {len(llm_runs)} LLM runs from {llm_runs['trace_id'].nunique()} traces"
    )

    if len(llm_runs) == 0:
        print("\n⚠️  No LLM runs found in benchmark")
        return

    # Parse JSON fields for LLM runs
    print(f"  📝 Parsing inputs and outputs...")
    llm_runs["parsed_inputs"] = llm_runs["inputs"].apply(
        lambda x: json.loads(x) if isinstance(x, str) else x
    )
    llm_runs["parsed_outputs"] = llm_runs["outputs"].apply(
        lambda x: json.loads(x) if isinstance(x, str) else x
    )

    # Load metadata and scores if requested
    trace_to_score = {}
    if add_scores:
        cache_path = Path(cache_dir)

        # Load trace metadata
        print(f"  📋 Loading trace metadata...")
        trace_metadata = load_trace_metadata(benchmark_id, cache_path)

        if trace_metadata:
            # Fetch programmatic scores
            benchmark_scores = fetch_programmatic_scores(benchmark_id, cache_path)

            if benchmark_scores:
                # Match scores to traces
                for trace_id in llm_runs["trace_id"].unique():
                    score_data = match_score_to_trace(
                        benchmark_scores, trace_metadata, trace_id
                    )
                    if score_data:
                        trace_to_score[trace_id] = score_data

                print(
                    f"  ✓ Loaded scores for {len(trace_to_score)}/{len(llm_runs['trace_id'].nunique())} traces"
                )

    # Extract conversations by trace
    print(
        f"\n🔍 Extracting conversations from {llm_runs['trace_id'].nunique()} traces..."
    )
    all_conversations = []

    for trace_id in llm_runs["trace_id"].unique():
        trace_llm_runs = llm_runs[llm_runs["trace_id"] == trace_id]
        conversations = extract_conversations_for_trace(trace_llm_runs)

        # Add scores if available
        if trace_id in trace_to_score:
            for conv in conversations:
                conv["programmatic_score"] = trace_to_score[trace_id]

        all_conversations.extend(conversations)

    print(f"  ✓ Extracted {len(all_conversations)} conversations")

    # Calculate statistics
    total_turns = sum(conv["num_turns"] for conv in all_conversations)
    avg_turns = total_turns / len(all_conversations) if all_conversations else 0

    print(f"\n📊 Statistics:")
    print(f"  Total conversations: {len(all_conversations)}")
    print(f"  Total turns: {total_turns}")
    print(f"  Average turns per conversation: {avg_turns:.1f}")

    if trace_to_score:
        scored_convs = sum(1 for c in all_conversations if "programmatic_score" in c)
        print(f"  Conversations with scores: {scored_convs}")

    # Save output
    print(f"\n💾 Saving output...")
    output_base = Path(output_path)

    if format in ["jsonl", "both"]:
        jsonl_path = output_base.with_suffix(".jsonl")
        save_to_jsonl(all_conversations, jsonl_path, compress=compress)

    if format in ["parquet", "both"]:
        parquet_path = output_base.with_suffix(".parquet")
        save_to_parquet(all_conversations, parquet_path)

    print()
    print("=" * 80)
    print("✅ EXTRACTION COMPLETE")
    print("=" * 80)


def main():
    parser = argparse.ArgumentParser(
        description="Extract conversations from benchmark traces",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Extract to JSONL with scores
  %(prog)s \\
    --benchmark-id benchmark_20251123_060004_fd128b73 \\
    --output benchmark_conversations.jsonl \\
    --add-scores

  # Extract to Parquet for analysis
  %(prog)s \\
    --benchmark-id benchmark_20251123_060004_fd128b73 \\
    --output benchmark_conversations.parquet \\
    --format parquet

  # Extract both formats with compression
  %(prog)s \\
    --benchmark-id benchmark_20251123_060004_fd128b73 \\
    --output benchmark_conversations \\
    --format both \\
    --add-scores \\
    --compress
        """,
    )

    parser.add_argument(
        "--benchmark-id",
        required=True,
        help="Benchmark ID to extract conversations from",
    )
    parser.add_argument(
        "--output",
        required=True,
        help="Output file path (extension added based on format)",
    )
    parser.add_argument(
        "--format",
        choices=["jsonl", "parquet", "both"],
        default="jsonl",
        help="Output format (default: jsonl)",
    )
    parser.add_argument(
        "--add-scores",
        action="store_true",
        help="Fetch and add programmatic scores",
    )
    parser.add_argument(
        "--compress",
        action="store_true",
        help="Compress JSONL output with gzip",
    )
    parser.add_argument(
        "--bucket",
        default="shortcut-trace-staging",
        help="S3 bucket name (default: shortcut-trace-staging)",
    )
    parser.add_argument(
        "--cache-dir",
        default="benchmark_traces",
        help="Cache directory for metadata and scores (default: benchmark_traces)",
    )

    args = parser.parse_args()

    extract_benchmark_conversations(
        benchmark_id=args.benchmark_id,
        output_path=args.output,
        format=args.format,
        add_scores=args.add_scores,
        compress=args.compress,
        bucket=args.bucket,
        cache_dir=args.cache_dir,
    )


if __name__ == "__main__":
    main()
