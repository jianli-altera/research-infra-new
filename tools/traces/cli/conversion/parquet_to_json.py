#!/usr/bin/env python3
"""
Convert conversation parquet files to JSON format for inspection and verification.

This script reads conversation parquet files from the conversation-traces-prod GCS bucket
and converts them to human-readable JSON format. It's useful for:
- Verifying extraction output
- Creating example files for testing
- Debugging conversation structure

The script runs on Modal to access GCS credentials and handles the conversion process:
1. Reads parquet file from GCS using DuckDB
2. Groups flat rows by conversation_id
3. Reconstructs conversation objects with proper JSON parsing
4. Outputs to a local JSON file

Usage:
    # Extract a specific conversation by ID
    python parquet_to_json.py \\
        --parquet-path gs://conversation-traces-prod/production/longcut-web/conversations/2025-11-23/00-01.parquet \\
        --conversation-id 019aafb4-36c4-7110-93f5-2be2e06529cd_0 \\
        --output example.json

    # Extract first long conversation with tool calls (default behavior)
    python parquet_to_json.py \\
        --parquet-path gs://conversation-traces-prod/production/longcut-web/conversations/2025-11-23/00-01.parquet \\
        --output example.json

    # Extract any conversation (shortest first)
    python parquet_to_json.py \\
        --parquet-path gs://conversation-traces-prod/production/longcut-web/conversations/2025-11-23/00-01.parquet \\
        --output example.json \\
        --min-messages 1

Environment:
    Requires Modal credentials configured with 'googlecloud-secret' containing:
    - GOOGLE_ACCESS_KEY_ID
    - GOOGLE_ACCESS_KEY_SECRET
"""

import argparse
import json
import sys
from pathlib import Path

import modal


def create_extraction_function():
    """Create the Modal function for extracting conversations from parquet."""
    app = modal.App("parquet-to-json")

    @app.function(
        image=modal.Image.debian_slim(python_version="3.13").pip_install(
            "duckdb", "pandas", "pyarrow"
        ),
        secrets=[
            modal.Secret.from_name(
                "googlecloud-secret",
                required_keys=["GOOGLE_ACCESS_KEY_ID", "GOOGLE_ACCESS_KEY_SECRET"],
            )
        ],
        timeout=300,
    )
    def extract_conversation(
        parquet_path: str,
        conversation_id: str = None,
        min_messages: int = 50,
        require_tool_calls: bool = True,
    ):
        """
        Extract a conversation from a parquet file.

        Args:
            parquet_path: GCS path to parquet file (e.g., gs://bucket/path/file.parquet)
            conversation_id: Specific conversation ID to extract (optional)
            min_messages: Minimum number of messages for auto-selection
            require_tool_calls: Whether to require tool_calls in auto-selection

        Returns:
            Dictionary with conversation data
        """
        import json
        import os

        import duckdb

        access_key = os.environ.get("GOOGLE_ACCESS_KEY_ID")
        secret_key = os.environ.get("GOOGLE_ACCESS_KEY_SECRET")

        # Convert gs:// to s3:// for DuckDB
        s3_path = parquet_path.replace("gs://", "s3://")

        # Connect and configure DuckDB for GCS
        con = duckdb.connect(":memory:")
        con.execute(
            f"""
            SET s3_endpoint='storage.googleapis.com';
            SET s3_access_key_id='{access_key}';
            SET s3_secret_access_key='{secret_key}';
            SET s3_url_style='path';
            SET s3_use_ssl=true;
        """
        )

        # Read the parquet file
        df = con.execute(
            f"""
            SELECT * FROM read_parquet('{s3_path}')
        """
        ).fetchdf()
        con.close()

        print(f"Loaded {len(df)} rows from parquet file")

        # Select conversation
        if conversation_id:
            # Use specified conversation
            if conversation_id not in df["conversation_id"].values:
                raise ValueError(
                    f"Conversation ID {conversation_id} not found in parquet file"
                )
            selected_conv_id = conversation_id
            print(f"Using specified conversation: {selected_conv_id}")
        else:
            # Auto-select based on criteria
            conversation_sizes = df.groupby("conversation_id").size()

            # Filter by minimum size
            large_convs = conversation_sizes[conversation_sizes >= min_messages]

            if require_tool_calls and len(large_convs) > 0:
                # Find conversations with tool calls
                selected_conv_id = None
                for conv_id in large_convs.index:
                    conv_df = df[df["conversation_id"] == conv_id]
                    if conv_df["tool_calls"].notna().any():
                        selected_conv_id = conv_id
                        print(
                            f"Auto-selected conversation with {len(conv_df)} messages and tool calls: {selected_conv_id}"
                        )
                        break

                if not selected_conv_id and len(large_convs) > 0:
                    # Fallback to largest without tool calls
                    selected_conv_id = large_convs.idxmax()
                    print(
                        f"Auto-selected largest conversation without tool calls: {selected_conv_id}"
                    )
            elif len(large_convs) > 0:
                # Just take the largest
                selected_conv_id = large_convs.idxmax()
                print(f"Auto-selected largest conversation: {selected_conv_id}")
            else:
                # Take any conversation
                selected_conv_id = conversation_sizes.idxmax()
                print(
                    f"Auto-selected any conversation (none met criteria): {selected_conv_id}"
                )

        # Extract the conversation
        conv_df = df[df["conversation_id"] == selected_conv_id].sort_values(
            "turn_index"
        )

        # Build conversation object from flat rows
        turns = []
        for _, row in conv_df.iterrows():
            turn = {
                "type": row["type"],
                "content": json.loads(row["content"]) if row["content"] else None,
            }

            # Add tool_calls if present
            if row["tool_calls"] and row["tool_calls"] != "null":
                turn["tool_calls"] = json.loads(row["tool_calls"])

            # Add tool_call_id if present
            if row["tool_call_id"]:
                turn["tool_call_id"] = row["tool_call_id"]

            turns.append(turn)

        conversation = {
            "conversation_id": selected_conv_id,
            "trace_id": conv_df.iloc[0]["trace_id"],
            "num_turns": int(conv_df.iloc[0]["num_turns"]),
            "num_messages": len(turns),
            "turns": turns,
            "metadata": json.loads(conv_df.iloc[0]["metadata"])
            if conv_df.iloc[0]["metadata"]
            else {},
        }

        # Print statistics
        num_with_tool_calls = sum(1 for t in turns if "tool_calls" in t)
        num_with_tool_call_id = sum(1 for t in turns if "tool_call_id" in t)
        print(f"Extracted conversation with {len(turns)} messages")
        print(f"  - Messages with tool_calls: {num_with_tool_calls}")
        print(f"  - Messages with tool_call_id: {num_with_tool_call_id}")

        return conversation

    return app, extract_conversation


def main():
    parser = argparse.ArgumentParser(
        description="Convert conversation parquet to JSON",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Extract specific conversation
  %(prog)s \\
    --parquet-path gs://conversation-traces-prod/production/longcut-web/conversations/2025-11-23/00-01.parquet \\
    --conversation-id 019aafb4-36c4-7110-93f5-2be2e06529cd_0 \\
    --output example.json

  # Auto-select long conversation with tool calls
  %(prog)s \\
    --parquet-path gs://conversation-traces-prod/production/longcut-web/conversations/2025-11-23/00-01.parquet \\
    --output example.json

  # Auto-select any conversation (no minimum)
  %(prog)s \\
    --parquet-path gs://conversation-traces-prod/production/longcut-web/conversations/2025-11-23/00-01.parquet \\
    --output example.json \\
    --min-messages 1 \\
    --no-require-tool-calls
        """,
    )

    parser.add_argument(
        "--parquet-path",
        required=True,
        help="GCS path to parquet file (gs://bucket/path/file.parquet)",
    )
    parser.add_argument(
        "--conversation-id",
        help="Specific conversation ID to extract (optional, auto-selects if not provided)",
    )
    parser.add_argument(
        "--output",
        required=True,
        help="Output JSON file path",
    )
    parser.add_argument(
        "--min-messages",
        type=int,
        default=50,
        help="Minimum number of messages for auto-selection (default: 50)",
    )
    parser.add_argument(
        "--no-require-tool-calls",
        action="store_true",
        help="Don't require tool_calls in auto-selection",
    )

    args = parser.parse_args()

    # Create Modal function
    app, extract_conversation = create_extraction_function()

    # Run extraction
    print(f"Extracting conversation from {args.parquet_path}...")
    with app.run():
        conversation = extract_conversation.remote(
            parquet_path=args.parquet_path,
            conversation_id=args.conversation_id,
            min_messages=args.min_messages,
            require_tool_calls=not args.no_require_tool_calls,
        )

    # Write to file
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "w") as f:
        json.dump(conversation, f, indent=2)

    print(f"\n✓ Saved conversation to {output_path}")
    print(f"  Conversation ID: {conversation['conversation_id']}")
    print(f"  Number of turns: {conversation['num_turns']}")
    print(f"  Number of messages: {conversation['num_messages']}")


if __name__ == "__main__":
    main()
