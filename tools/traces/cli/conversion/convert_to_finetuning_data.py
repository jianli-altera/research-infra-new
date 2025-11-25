#!/usr/bin/env python3
"""
Convert exported LangSmith traces to LLM fine-tuning format.

Supports multiple fine-tuning formats:
- OpenAI (JSONL with messages)
- Anthropic Claude (JSONL with messages)
- Generic chat format (JSON)

Usage:
    python3 convert_to_finetuning_data.py \\
        --benchmark-id benchmark_20251123_060004_fd128b73 \\
        --output finetuning_data.jsonl \\
        --format openai

    # With filters
    python3 convert_to_finetuning_data.py \\
        --benchmark-id benchmark_id \\
        --output data.jsonl \\
        --format anthropic \\
        --only-successful \\
        --min-tokens 100 \\
        --max-tokens 50000
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd


def parse_langchain_message(raw_msg) -> Optional[Dict]:
    """Parse LangChain message format to standard format."""
    # Handle nested list
    if isinstance(raw_msg, list) and len(raw_msg) > 0:
        raw_msg = raw_msg[0]

    if not isinstance(raw_msg, dict):
        return None

    # LangChain format with kwargs
    if "kwargs" not in raw_msg:
        return None

    kwargs = raw_msg["kwargs"]
    msg = {}

    # Determine role from message class
    msg_type = raw_msg.get("id", [])
    if isinstance(msg_type, list) and len(msg_type) > 0:
        msg_class = msg_type[-1]
        if "System" in msg_class:
            msg["role"] = "system"
        elif "Human" in msg_class or "User" in msg_class:
            msg["role"] = "user"
        elif "AI" in msg_class or "Assistant" in msg_class:
            msg["role"] = "assistant"
        elif "Tool" in msg_class:
            msg["role"] = "tool"
        else:
            msg["role"] = "unknown"

    # Extract content
    if "content" in kwargs:
        content = kwargs["content"]

        if isinstance(content, list):
            # Multi-part content (text + tool calls/results)
            msg["content"] = []
            for item in content:
                if isinstance(item, dict):
                    if item.get("type") == "text":
                        msg["content"].append(
                            {"type": "text", "text": item.get("text", "")}
                        )
                    elif item.get("type") == "tool_use":
                        # Extract tool input - try 'input' first, then 'partial_json'
                        tool_input = item.get("input", {})

                        # If input is empty but partial_json exists, parse it
                        if not tool_input and "partial_json" in item:
                            try:
                                tool_input = json.loads(item["partial_json"])
                            except (json.JSONDecodeError, TypeError):
                                tool_input = {}

                        msg["content"].append(
                            {
                                "type": "tool_use",
                                "id": item.get("id", ""),
                                "name": item.get("name", ""),
                                "input": tool_input,
                            }
                        )
                    elif item.get("type") == "tool_result":
                        msg["content"].append(
                            {
                                "type": "tool_result",
                                "tool_use_id": item.get("tool_use_id", ""),
                                "content": item.get("content", ""),
                            }
                        )
        elif isinstance(content, str):
            msg["content"] = content
        else:
            msg["content"] = str(content)

    # Extract tool call ID if present (for tool responses)
    if "tool_call_id" in kwargs:
        msg["tool_call_id"] = kwargs["tool_call_id"]

    # Extract name if present (for tool responses)
    if "name" in kwargs:
        msg["name"] = kwargs["name"]

    return msg


def extract_conversation_from_llm_run(run: pd.Series) -> Optional[Dict]:
    """
    Extract conversation messages and response from an LLM run.

    Returns:
        Dictionary with 'messages' (input) and 'response' (output), or None if invalid
    """
    try:
        # Parse inputs
        inputs = run["parsed_inputs"]
        if not isinstance(inputs, dict) or "messages" not in inputs:
            return None

        # Extract input messages
        messages = []
        raw_messages = inputs["messages"]
        if isinstance(raw_messages, list):
            for raw_msg in raw_messages:
                msg = parse_langchain_message(raw_msg)
                if msg and msg.get("role") != "unknown":
                    messages.append(msg)

        if not messages:
            return None

        # Parse outputs
        outputs = run["parsed_outputs"]
        if not isinstance(outputs, dict) or "generations" not in outputs:
            return None

        # Extract response
        generations = outputs["generations"]
        if not isinstance(generations, list) or len(generations) == 0:
            return None

        gen_group = generations[0]
        if not isinstance(gen_group, list) or len(gen_group) == 0:
            return None

        gen = gen_group[0]
        if not isinstance(gen, dict) or "message" not in gen:
            return None

        # Parse response message
        response_msg = gen["message"]
        if isinstance(response_msg, dict) and "kwargs" in response_msg:
            kwargs = response_msg["kwargs"]
            response = {"role": "assistant"}

            if "content" in kwargs:
                content = kwargs["content"]

                if isinstance(content, list):
                    response["content"] = []
                    for item in content:
                        if isinstance(item, dict):
                            if item.get("type") == "text":
                                response["content"].append(
                                    {"type": "text", "text": item.get("text", "")}
                                )
                            elif item.get("type") == "tool_use":
                                # Extract tool input - try 'input' first, then 'partial_json'
                                tool_input = item.get("input", {})

                                # If input is empty but partial_json exists, parse it
                                if not tool_input and "partial_json" in item:
                                    try:
                                        tool_input = json.loads(item["partial_json"])
                                    except (json.JSONDecodeError, TypeError):
                                        tool_input = {}

                                response["content"].append(
                                    {
                                        "type": "tool_use",
                                        "id": item.get("id", ""),
                                        "name": item.get("name", ""),
                                        "input": tool_input,
                                    }
                                )
                elif isinstance(content, str):
                    response["content"] = content
                else:
                    response["content"] = str(content)

                return {
                    "messages": messages,
                    "response": response,
                    "metadata": {
                        "run_id": run["id"],
                        "trace_id": run["trace_id"],
                        "prompt_tokens": int(run["prompt_tokens"])
                        if pd.notna(run["prompt_tokens"])
                        else None,
                        "completion_tokens": int(run["completion_tokens"])
                        if pd.notna(run["completion_tokens"])
                        else None,
                        "total_cost": float(run["total_cost"])
                        if pd.notna(run["total_cost"])
                        else None,
                        "model_name": run["name"],
                        "timestamp": run["start_time"].isoformat()
                        if pd.notna(run["start_time"])
                        else None,
                    },
                }

    except Exception as e:
        print(f"Error processing run {run.get('id', 'unknown')}: {e}", file=sys.stderr)
        return None

    return None


def convert_to_openai_format(conversation: Dict) -> Dict:
    """Convert to OpenAI fine-tuning format."""
    messages = conversation["messages"].copy()

    # Add the assistant response
    messages.append(conversation["response"])

    # Flatten tool use into tool_calls for OpenAI format
    for msg in messages:
        if msg["role"] == "assistant" and isinstance(msg.get("content"), list):
            tool_calls = []
            text_parts = []

            for item in msg["content"]:
                if item["type"] == "text":
                    text_parts.append(item["text"])
                elif item["type"] == "tool_use":
                    tool_calls.append(
                        {
                            "id": item.get("id", f"call_{len(tool_calls)}"),
                            "type": "function",
                            "function": {
                                "name": item["name"],
                                "arguments": json.dumps(item["input"]),
                            },
                        }
                    )

            # Set content to text only
            if text_parts:
                msg["content"] = "\n".join(text_parts)
            else:
                msg["content"] = None

            # Add tool_calls if present
            if tool_calls:
                msg["tool_calls"] = tool_calls

    return {"messages": messages}


def convert_to_anthropic_format(conversation: Dict) -> Dict:
    """Convert to Anthropic Claude fine-tuning format."""
    # Anthropic format: separate system message from conversation
    system_messages = []
    conversation_messages = []

    for msg in conversation["messages"]:
        if msg["role"] == "system":
            if isinstance(msg["content"], str):
                system_messages.append(msg["content"])
            elif isinstance(msg["content"], list):
                for item in msg["content"]:
                    if item.get("type") == "text":
                        system_messages.append(item["text"])
        else:
            conversation_messages.append(msg)

    # Add assistant response
    conversation_messages.append(conversation["response"])

    result = {"messages": conversation_messages}

    if system_messages:
        result["system"] = "\n\n".join(system_messages)

    return result


def convert_to_generic_format(conversation: Dict) -> Dict:
    """Convert to generic chat format with all metadata."""
    messages = conversation["messages"].copy()
    messages.append(conversation["response"])

    return {"messages": messages, "metadata": conversation["metadata"]}


def load_and_convert_traces(
    benchmark_id: str,
    bucket: str = "shortcut-trace-staging",
    region: str = "us-west-1",
    output_format: str = "openai",
    only_successful: bool = True,
    min_tokens: Optional[int] = None,
    max_tokens: Optional[int] = None,
    include_tool_calls: Optional[bool] = None,
) -> List[Dict]:
    """
    Load traces and convert to fine-tuning format.

    Args:
        benchmark_id: Benchmark ID to load
        bucket: S3 bucket name
        region: AWS region
        output_format: Output format ('openai', 'anthropic', 'generic')
        only_successful: Only include successful runs
        min_tokens: Minimum total tokens
        max_tokens: Maximum total tokens
        include_tool_calls: Filter by tool call presence (True/False/None for all)

    Returns:
        List of fine-tuning examples
    """
    import s3fs

    print(f"Loading traces from s3://{bucket}/benchmarks/{benchmark_id}...")

    # Initialize S3 filesystem
    s3 = s3fs.S3FileSystem(anon=False, client_kwargs={"region_name": region})

    # Find all parquet files
    s3_prefix = f"{bucket}/benchmarks/{benchmark_id}"
    parquet_files = s3.glob(f"{s3_prefix}/**/*.parquet")

    if not parquet_files:
        raise FileNotFoundError(f"No parquet files found in s3://{s3_prefix}")

    print(f"Found {len(parquet_files)} parquet files")

    # Read all Parquet files using pyarrow to handle schema differences
    import pyarrow.parquet as pq
    import pyarrow as pa

    tables = []
    for i, f in enumerate(parquet_files):
        if i % 5 == 0:
            print(f"  Reading file {i + 1}/{len(parquet_files)}...")
        try:
            # Read the parquet file
            table = pq.read_table(f"s3://{f}", filesystem=s3)

            # Convert dictionary-encoded columns to plain strings
            # This must happen AFTER reading, column by column
            new_columns = []
            for i, field in enumerate(table.schema):
                column = table.column(i)
                if pa.types.is_dictionary(column.type):
                    # Cast dictionary column to string
                    new_columns.append(column.dictionary_decode().cast(pa.string()))
                else:
                    new_columns.append(column)

            # Rebuild table with normalized columns
            new_schema = pa.schema(
                [
                    pa.field(field.name, col.type, nullable=field.nullable)
                    for field, col in zip(table.schema, new_columns)
                ]
            )
            table = pa.Table.from_arrays(new_columns, schema=new_schema)
            tables.append(table)

        except Exception as e:
            print(f"  Warning: Failed to read {f}: {e}")

    if not tables:
        raise ValueError("No data could be loaded from parquet files")

    # Combine tables
    combined_table = pa.concat_tables(tables)
    df = combined_table.to_pandas()

    print(f"Loaded {len(df)} total runs")

    # Filter for LLM runs only
    llm_runs = df[df["run_type"] == "llm"].copy()
    print(f"Found {len(llm_runs)} LLM runs")

    # Apply filters
    if only_successful:
        llm_runs = llm_runs[llm_runs["status"] == "success"]
        print(f"  After success filter: {len(llm_runs)} runs")

    if min_tokens is not None:
        llm_runs = llm_runs[llm_runs["total_tokens"] >= min_tokens]
        print(f"  After min_tokens filter: {len(llm_runs)} runs")

    if max_tokens is not None:
        llm_runs = llm_runs[llm_runs["total_tokens"] <= max_tokens]
        print(f"  After max_tokens filter: {len(llm_runs)} runs")

    # Parse JSON strings
    print("\nParsing inputs and outputs...")
    llm_runs["parsed_inputs"] = llm_runs["inputs"].apply(
        lambda x: json.loads(x) if isinstance(x, str) else x
    )
    llm_runs["parsed_outputs"] = llm_runs["outputs"].apply(
        lambda x: json.loads(x) if isinstance(x, str) else x
    )

    # Convert to conversations
    print("\nExtracting conversations...")
    conversations = []
    for idx, run in llm_runs.iterrows():
        conv = extract_conversation_from_llm_run(run)
        if conv:
            # Filter by tool calls if requested
            if include_tool_calls is not None:
                response_content = conv["response"].get("content", [])
                has_tools = False
                if isinstance(response_content, list):
                    has_tools = any(
                        item.get("type") == "tool_use" for item in response_content
                    )

                if has_tools != include_tool_calls:
                    continue

            conversations.append(conv)

    print(f"Extracted {len(conversations)} valid conversations")

    # Convert to target format
    print(f"\nConverting to {output_format} format...")
    examples = []
    for conv in conversations:
        if output_format == "openai":
            example = convert_to_openai_format(conv)
        elif output_format == "anthropic":
            example = convert_to_anthropic_format(conv)
        elif output_format == "generic":
            example = convert_to_generic_format(conv)
        else:
            raise ValueError(f"Unknown format: {output_format}")

        examples.append(example)

    return examples


def main():
    parser = argparse.ArgumentParser(
        description="Convert LangSmith traces to LLM fine-tuning format"
    )

    parser.add_argument("--benchmark-id", required=True, help="Benchmark ID to convert")
    parser.add_argument(
        "--output", required=True, help="Output file path (.jsonl or .json)"
    )
    parser.add_argument(
        "--format",
        choices=["openai", "anthropic", "generic"],
        default="anthropic",
        help="Output format (default: anthropic)",
    )
    parser.add_argument(
        "--bucket", default="shortcut-trace-staging", help="S3 bucket name"
    )
    parser.add_argument("--region", default="us-west-1", help="AWS region")
    parser.add_argument(
        "--include-errors",
        action="store_true",
        help="Include failed runs (default: only successful)",
    )
    parser.add_argument(
        "--min-tokens", type=int, help="Minimum total tokens per example"
    )
    parser.add_argument(
        "--max-tokens", type=int, help="Maximum total tokens per example"
    )
    parser.add_argument(
        "--only-tool-calls",
        action="store_true",
        help="Only include examples with tool calls",
    )
    parser.add_argument(
        "--no-tool-calls",
        action="store_true",
        help="Only include examples without tool calls",
    )
    parser.add_argument(
        "--split",
        type=float,
        help="Split ratio for train/val (e.g., 0.9 for 90%% train)",
    )

    args = parser.parse_args()

    # Validate arguments
    if args.only_tool_calls and args.no_tool_calls:
        print("Error: Cannot specify both --only-tool-calls and --no-tool-calls")
        return 1

    # Determine tool call filter
    include_tool_calls = None
    if args.only_tool_calls:
        include_tool_calls = True
    elif args.no_tool_calls:
        include_tool_calls = False

    # Load and convert
    print("=" * 80)
    print("CONVERTING LANGSMITH TRACES TO FINE-TUNING FORMAT")
    print("=" * 80)
    print()

    examples = load_and_convert_traces(
        benchmark_id=args.benchmark_id,
        bucket=args.bucket,
        region=args.region,
        output_format=args.format,
        only_successful=not args.include_errors,
        min_tokens=args.min_tokens,
        max_tokens=args.max_tokens,
        include_tool_calls=include_tool_calls,
    )

    if not examples:
        print("\n❌ No examples found matching criteria")
        return 1

    # Split if requested
    if args.split:
        split_idx = int(len(examples) * args.split)
        train_examples = examples[:split_idx]
        val_examples = examples[split_idx:]

        # Determine output paths
        output_path = Path(args.output)
        train_path = (
            output_path.parent / f"{output_path.stem}_train{output_path.suffix}"
        )
        val_path = output_path.parent / f"{output_path.stem}_val{output_path.suffix}"

        print(f"\nSplitting into {args.split:.0%} train / {1 - args.split:.0%} val")
        print(f"  Train: {len(train_examples)} examples -> {train_path}")
        print(f"  Val: {len(val_examples)} examples -> {val_path}")

        # Write train
        with open(train_path, "w") as f:
            for example in train_examples:
                f.write(json.dumps(example) + "\n")

        # Write val
        with open(val_path, "w") as f:
            for example in val_examples:
                f.write(json.dumps(example) + "\n")

    else:
        # Write all examples
        print(f"\nWriting {len(examples)} examples to {args.output}")
        with open(args.output, "w") as f:
            for example in examples:
                f.write(json.dumps(example) + "\n")

    # Show sample
    print("\n" + "=" * 80)
    print("SAMPLE EXAMPLE")
    print("=" * 80)
    print(json.dumps(examples[0], indent=2)[:2000])
    print("\n...")

    print("\n" + "=" * 80)
    print("✅ CONVERSION COMPLETE")
    print("=" * 80)

    return 0


if __name__ == "__main__":
    sys.exit(main())
