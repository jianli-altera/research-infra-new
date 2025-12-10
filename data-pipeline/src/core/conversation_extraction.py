"""
Core extraction logic for converting trace parquet files to conversations.

This module provides reusable functions for extracting conversations from
LangSmith trace data. It handles the LangChain message format with double-array
structure and implements maximal sequence detection to find complete conversations.

Key concepts:
- LLM runs contain the FULL conversation history in LangChain format
- Messages are in a double-array: inputs.messages = [[msg1, msg2, ...]]
- Maximal sequence detection filters out sub-conversations
"""

import json
from typing import Any, Dict, List, Optional

import pandas as pd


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
            if "tool_call_id" in kwargs:
                message["tool_call_id"] = kwargs["tool_call_id"]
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

        # Calculate conversation-level stats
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


def extract_conversations_from_dataframe(
    df: pd.DataFrame,
    min_turns: Optional[int] = None,
    only_successful: bool = False,
) -> List[Dict]:
    """
    Extract conversations from a DataFrame of trace runs.

    This is the main entry point for conversation extraction. It filters to LLM runs,
    parses JSON fields, extracts conversations by trace, and applies filters.

    Args:
        df: DataFrame with trace runs (from DuckDB query or parquet read)
        min_turns: Minimum number of turns per conversation (optional filter)
        only_successful: Only include successful runs

    Returns:
        List of conversation dicts with turns and metadata
    """
    # Filter to LLM runs (they contain full conversation history)
    llm_runs = df[df["run_type"] == "llm"].copy()

    if len(llm_runs) == 0:
        return []

    # Parse JSON fields for LLM runs
    llm_runs["parsed_inputs"] = llm_runs["inputs"].apply(
        lambda x: json.loads(x) if isinstance(x, str) else x
    )
    llm_runs["parsed_outputs"] = llm_runs["outputs"].apply(
        lambda x: json.loads(x) if isinstance(x, str) else x
    )

    # Extract conversations by trace
    all_conversations = []

    for trace_id in llm_runs["trace_id"].unique():
        trace_llm_runs = llm_runs[llm_runs["trace_id"] == trace_id]

        # Filter by success if requested
        if only_successful:
            trace_llm_runs = trace_llm_runs[trace_llm_runs["status"] == "success"]
            if len(trace_llm_runs) == 0:
                continue

        conversations = extract_conversations_for_trace(trace_llm_runs)
        all_conversations.extend(conversations)

    # Apply filters
    if min_turns > 1:
        all_conversations = [
            c for c in all_conversations if c["num_turns"] >= min_turns
        ]

    return all_conversations


def calculate_statistics(conversations: List[Dict]) -> Dict[str, Any]:
    """
    Calculate statistics for a list of conversations.

    Args:
        conversations: List of conversation dicts

    Returns:
        Dictionary with statistics (total_conversations, total_turns, etc.)
    """
    if not conversations:
        return {
            "total_conversations": 0,
            "total_turns": 0,
            "avg_turns": 0.0,
            "total_tokens": 0,
            "total_cost": 0.0,
        }

    total_turns = sum(conv["num_turns"] for conv in conversations)
    avg_turns = total_turns / len(conversations) if conversations else 0
    total_tokens = sum(
        conv["metadata"].get("total_tokens", 0) or 0 for conv in conversations
    )
    total_cost = sum(
        conv["metadata"].get("total_cost", 0) or 0 for conv in conversations
    )

    return {
        "total_conversations": len(conversations),
        "total_turns": total_turns,
        "avg_turns": avg_turns,
        "total_tokens": total_tokens,
        "total_cost": total_cost,
    }


def conversations_to_parquet_rows(conversations: List[Dict]) -> List[Dict]:
    """
    Convert conversations to flat rows suitable for Parquet output.

    Each row represents one turn in a conversation.

    Field names are aligned with tokenize_conversations.py expectations:
    - type: Message type (system, human, ai, tool)
    - content: Message content (string or list)
    - tool_calls: Tool calls from AI messages (list of {id, name, args})
    - tool_call_id: Tool call ID for tool response messages

    Args:
        conversations: List of conversation dicts

    Returns:
        List of flat row dicts
    """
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

    return rows
