#!/usr/bin/env python3
"""
Tokenize conversation data for Kimi K2 Thinking model training.

This script:
1. Reads conversation JSONs from data_conversations directory
2. Filters based on score threshold and conversation length
3. Converts them to Kimi K2 chat format
4. Applies the official chat template
5. Tokenizes the conversations (parallelized)
6. Creates loss masks (only on assistant messages)
7. Saves to data_tokenized_* directory
"""

import argparse
import json
import os
import re
import sys
from functools import partial
from multiprocessing import Pool, cpu_count
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from transformers import AutoTokenizer


def convert_turn_to_kimi_message(turn: Dict[str, Any]) -> Dict[str, Any]:
    """Convert a turn from the conversation format to Kimi K2 message format."""
    turn_type = turn.get("type")
    content = turn.get("content", [])

    # Process content field
    # Content can be: string, list of dicts with type="text", or list with other types
    # Preserve list structure when present (chat template supports both string and list)
    if isinstance(content, str):
        processed_content = content
    elif isinstance(content, list):
        # Filter to only text items, preserving the list structure
        text_items = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                text_items.append({"type": "text", "text": item.get("text", "")})

        # If we have multiple text items, keep as list; if single item, can use string
        if len(text_items) > 1:
            processed_content = text_items
        elif len(text_items) == 1:
            # For single item, can use either format - let's keep as list for consistency
            processed_content = text_items
        else:
            processed_content = ""
    else:
        processed_content = ""

    # Map turn type to role
    if turn_type == "system":
        role = "system"
        return {"role": role, "content": processed_content}

    elif turn_type == "human":
        role = "user"
        return {"role": role, "content": processed_content}

    elif turn_type == "ai":
        role = "assistant"
        message = {"role": role, "content": processed_content}

        # Extract tool calls if present (from the tool_calls field, not content)
        tool_calls = turn.get("tool_calls", [])
        if tool_calls:
            # Convert tool calls to Kimi format
            formatted_tool_calls = []
            for tc in tool_calls:
                formatted_tc = {
                    "id": tc.get("id", ""),
                    "type": "function",
                    "function": {
                        "name": tc.get("name", ""),
                        "arguments": json.dumps(tc.get("args", {}))
                        if isinstance(tc.get("args"), dict)
                        else str(tc.get("args", "{}")),
                    },
                }
                formatted_tool_calls.append(formatted_tc)
            message["tool_calls"] = formatted_tool_calls

        return message

    elif turn_type == "tool":
        # Tool response messages
        role = "tool"
        tool_call_id = turn.get("tool_call_id", "")
        return {
            "role": role,
            "content": processed_content,
            "tool_call_id": tool_call_id,
        }

    else:
        # Default to user for unknown types
        role = "user"
        return {"role": role, "content": processed_content}


def convert_conversation_to_messages(
    conversation: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Convert entire conversation to list of Kimi K2 messages."""
    turns = conversation.get("turns", [])
    messages = []

    for turn in turns:
        message = convert_turn_to_kimi_message(turn)
        if message["content"] or message.get(
            "tool_calls"
        ):  # Only add non-empty messages
            messages.append(message)

    return messages


def create_loss_mask_from_messages(
    messages: List[Dict[str, Any]], tokenizer
) -> Tuple[List[int], List[int]]:
    """
    Create input_ids and loss_mask by processing messages incrementally.

    Loss mask = 1 for assistant (AI) message tokens, 0 for everything else.
    This creates an interleaved pattern: 00000 11111 0000 1111 etc.

    Returns:
        Tuple of (input_ids, loss_mask)
    """
    # Track cumulative tokens and masks
    all_input_ids = []
    all_loss_mask = []

    # Process messages incrementally to track boundaries
    for i, message in enumerate(messages):
        # Create a partial conversation up to this message
        partial_messages = messages[: i + 1]

        # Apply chat template (without generation prompt for training data)
        tokenized_text = tokenizer.apply_chat_template(
            partial_messages, tokenize=False, add_generation_prompt=False
        )

        # Tokenize
        current_input_ids = tokenizer.encode(tokenized_text, add_special_tokens=False)

        # Calculate how many new tokens this message added
        num_previous_tokens = len(all_input_ids)
        num_current_tokens = len(current_input_ids)
        num_new_tokens = num_current_tokens - num_previous_tokens

        # Determine if this is an assistant message
        # In the original format, assistant messages have role="assistant"
        is_assistant = message.get("role") == "assistant"

        # Create mask for the new tokens
        # 1 for assistant messages (compute loss), 0 for all others (no loss)
        mask_value = 1 if is_assistant else 0
        new_mask = [mask_value] * num_new_tokens

        # Update cumulative lists
        all_input_ids = current_input_ids
        all_loss_mask.extend(new_mask)

    return all_input_ids, all_loss_mask


def should_process_conversation(
    conversation_data: Dict[str, Any],
    score_threshold: Optional[float] = None,
    min_turns: Optional[int] = None,
) -> Tuple[bool, str]:
    """
    Check if a conversation should be processed based on filters.

    Returns:
        Tuple of (should_process, reason_if_skipped)
    """
    # Check score threshold
    if score_threshold is not None:
        prog_score = conversation_data.get("programmatic_score", {})
        score = prog_score.get("score")
        if score is None or score < score_threshold:
            return False, f"score={score} < {score_threshold}"

    # Check minimum turns
    num_turns = conversation_data.get(
        "num_turns", len(conversation_data.get("turns", []))
    )
    if min_turns is not None and num_turns < min_turns:
        return False, f"num_turns={num_turns} < {min_turns}"

    return True, ""


def tokenize_conversation_file(
    input_path: str,
    output_path: str,
    tokenizer_path: str,
    score_threshold: Optional[float] = None,
    min_turns: Optional[int] = None,
    verbose: bool = False,
) -> Tuple[bool, Optional[str]]:
    """
    Tokenize a single conversation file and save the result.

    Returns:
        Tuple of (success, error_or_skip_reason)
    """
    try:
        # Load conversation
        with open(input_path, "r") as f:
            conversation_data = json.load(f)

        # Check if we should process this conversation
        should_process, skip_reason = should_process_conversation(
            conversation_data, score_threshold, min_turns
        )
        if not should_process:
            return False, f"SKIP: {skip_reason}"

        # Load tokenizer (each process loads its own)
        tokenizer = AutoTokenizer.from_pretrained(
            tokenizer_path, trust_remote_code=True
        )

        # Convert to Kimi messages format
        messages = convert_conversation_to_messages(conversation_data)

        if verbose:
            num_assistant = sum(1 for m in messages if m.get("role") == "assistant")
            num_other = len(messages) - num_assistant
            print(
                f"  {Path(input_path).name}: {len(messages)} msgs ({num_assistant} asst, {num_other} other)"
            )

        # Create input_ids and loss_mask by processing messages incrementally
        # This ensures proper interleaved masking: 0000 1111 0000 1111 etc
        input_ids, loss_mask = create_loss_mask_from_messages(messages, tokenizer)

        if verbose:
            total_tokens = len(input_ids)
            masked_tokens = sum(loss_mask)
            print(
                f"    -> {total_tokens} tokens, {masked_tokens} masked ({masked_tokens / total_tokens * 100:.1f}%)"
            )

        # Save result
        output_data = {"input_ids": input_ids, "loss_mask": loss_mask}

        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        with open(output_path, "w") as f:
            json.dump(output_data, f)

        return True, None

    except Exception as e:
        return False, f"ERROR: {str(e)}"


def process_single_file(
    args: Tuple[str, str, str, Optional[float], Optional[int], bool],
) -> Tuple[str, bool, Optional[str]]:
    """
    Process a single conversation file (for parallel processing).

    Args:
        args: Tuple of (input_path, output_path, tokenizer_path, score_threshold, min_turns, verbose)

    Returns:
        Tuple of (input_path, success, error_or_skip_reason)
    """
    input_path, output_path, tokenizer_path, score_threshold, min_turns, verbose = args
    success, reason = tokenize_conversation_file(
        input_path,
        output_path,
        tokenizer_path,
        score_threshold,
        min_turns,
        verbose=False,
    )
    return input_path, success, reason


def process_all_conversations(
    input_root: str,
    output_root: str,
    tokenizer_path: str,
    score_threshold: Optional[float] = None,
    min_turns: Optional[int] = None,
    num_workers: Optional[int] = None,
    verbose: bool = True,
) -> None:
    """Process all conversation files in the input directory (parallelized)."""

    # Verify tokenizer exists
    if not os.path.exists(tokenizer_path):
        print(f"Error: Tokenizer not found at {tokenizer_path}")
        sys.exit(1)

    # Find all conversation files
    input_root_path = Path(input_root)
    conversation_files = sorted(input_root_path.rglob("conversation_*.json"))

    print(f"Found {len(conversation_files)} conversation files")
    print(f"Input directory: {input_root}")
    print(f"Output directory: {output_root}")
    if score_threshold is not None:
        print(f"Score threshold: >= {score_threshold}")
    if min_turns is not None:
        print(f"Minimum turns: >= {min_turns}")

    # Prepare arguments for parallel processing
    tasks = []
    for conv_file in conversation_files:
        # Extract benchmark_id and session_id from path
        parts = conv_file.parts
        session_id = parts[-2]
        benchmark_id = parts[-3]
        conv_filename = conv_file.name

        # Create output path
        output_path = Path(output_root) / benchmark_id / session_id / conv_filename

        tasks.append(
            (
                str(conv_file),
                str(output_path),
                tokenizer_path,
                score_threshold,
                min_turns,
                verbose,
            )
        )

    # Determine number of workers
    if num_workers is None:
        num_workers = max(1, cpu_count() - 1)  # Leave one CPU free

    print(f"Processing with {num_workers} workers...")
    print()

    # Process in parallel
    processed = 0
    skipped = 0
    errors = 0

    with Pool(processes=num_workers) as pool:
        results = pool.imap_unordered(process_single_file, tasks)

        for i, (input_path, success, reason) in enumerate(results, 1):
            if success:
                processed += 1
                if verbose and i % 100 == 0:
                    print(
                        f"  Processed {i}/{len(tasks)} files... ({processed} success, {skipped} skipped, {errors} errors)"
                    )
            elif reason and reason.startswith("SKIP"):
                skipped += 1
            else:
                errors += 1
                if verbose:
                    print(f"✗ {Path(input_path).name}: {reason}")

    print(f"\n{'=' * 70}")
    print(f"Processing complete!")
    print(f"  Successfully processed: {processed}")
    print(f"  Skipped (filters):      {skipped}")
    print(f"  Errors:                 {errors}")
    print(f"  Output directory:       {output_root}")
    print(f"{'=' * 70}")


def build_output_dir_name(
    base_name: str,
    score_threshold: Optional[float] = None,
    min_turns: Optional[int] = None,
) -> str:
    """Build output directory name reflecting the filtering options."""
    parts = [base_name]

    if score_threshold is not None:
        # Format score threshold as integer if it's a whole number
        if score_threshold == int(score_threshold):
            parts.append(f"score{int(score_threshold)}")
        else:
            parts.append(f"score{score_threshold}")

    if min_turns is not None:
        parts.append(f"minturns{min_turns}")

    return "_".join(parts)


def main():
    parser = argparse.ArgumentParser(
        description="Tokenize conversation data for Kimi K2 Thinking model training.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Process all conversations
  python tokenize_conversations.py
  
  # Only process conversations with score >= 8
  python tokenize_conversations.py --score-threshold 8
  
  # Ignore conversations with exactly 3 turns (require at least 4)
  python tokenize_conversations.py --min-turns 4
  
  # Combine filters
  python tokenize_conversations.py --score-threshold 10 --min-turns 4
  
  # Use specific number of workers
  python tokenize_conversations.py --score-threshold 8 --workers 32
        """,
    )

    parser.add_argument(
        "--input-root",
        type=str,
        default="/home/tianhangzhu/data_conversations",
        help="Input directory containing conversation files (default: /home/tianhangzhu/data_conversations)",
    )

    parser.add_argument(
        "--output-base",
        type=str,
        default="/home/tianhangzhu/data_tokenized",
        help="Base output directory (will be suffixed with filter options, default: /home/tianhangzhu/data_tokenized)",
    )

    parser.add_argument(
        "--tokenizer-path",
        type=str,
        default="/home/tianhangzhu/kimi_k2_tokenizer",
        help="Path to the tokenizer directory (default: /home/tianhangzhu/kimi_k2_tokenizer)",
    )

    parser.add_argument(
        "--score-threshold",
        type=float,
        default=None,
        help="Minimum programmatic_score.score value to include (e.g., 8 or 10)",
    )

    parser.add_argument(
        "--min-turns",
        type=int,
        default=None,
        help="Minimum number of turns to include (e.g., 4 to ignore conversations with 3 turns)",
    )

    parser.add_argument(
        "--workers",
        type=int,
        default=None,
        help="Number of parallel workers (default: CPU count - 1)",
    )

    parser.add_argument(
        "--verbose", action="store_true", help="Print detailed progress information"
    )

    args = parser.parse_args()

    # Build output directory name based on filters
    output_root = build_output_dir_name(
        args.output_base, args.score_threshold, args.min_turns
    )

    # Check if input directory exists
    if not os.path.exists(args.input_root):
        print(f"Error: Input directory not found: {args.input_root}")
        sys.exit(1)

    # Print configuration
    print("=" * 70)
    print("Kimi K2 Conversation Tokenization")
    print("=" * 70)

    # Process all conversations
    process_all_conversations(
        input_root=args.input_root,
        output_root=output_root,
        tokenizer_path=args.tokenizer_path,
        score_threshold=args.score_threshold,
        min_turns=args.min_turns,
        num_workers=args.workers,
        verbose=args.verbose,
    )


if __name__ == "__main__":
    main()
