#!/usr/bin/env python3
"""
Ocean-compatible Graph I/O Processing Script

This script adapts process_graph_io_data_v2.py to work with Ocean's Modal processor.
It processes graph_io JSON files from GCS, generates notebooks and conversations,
and saves results back to GCS.

Usage with Ocean CLI:
    ocean process submit \
      --manifest /path/to/manifest.jsonl \
      --script examples/ocean_process_graph_io.py \
      --out gs://your-bucket/output/ \
      --env-from .env \
      --resources "cpu=8,mem=16g,gpu=0"

Requirements:
    - GCS_CREDENTIALS_JSON in .env file
    - final_sft_data_generator.py accessible
    - graph.py file location configured
"""

import json
import os
import tempfile
from typing import Dict, List


def process():
    """
    Main processing function called by Ocean.

    Returns:
        Dict with processing results
    """
    # Get manifest entries (data will be fetched from PostgreSQL automatically)
    entries = manifest["entries"]
    output_uri = os.environ["OCEAN_OUTPUT_URI"]

    print("🚀 Starting graph I/O processing")
    print(f"📊 Processing {len(entries)} trace files from PostgreSQL")
    print(f"📤 Output: {output_uri}")

    # TODO: Configure graph.py location
    # Option 1: Bundle it with the script
    # Option 2: Download from GCS
    # Option 3: Pass as a parameter
    GRAPH_FILE_PATH = "/path/to/graph.py"  # Update this

    # Extract output bucket/prefix from resolved URI
    OUTPUT_GCS_BUCKET = output_uri.replace("gs://", "").split("/")[0]
    OUTPUT_GCS_PREFIX = "/".join(output_uri.replace("gs://", "").split("/")[1:])

    # Track results
    successful = 0
    failed = 0
    errors = []

    # Process each trace
    for i, entry in enumerate(entries):
        trace_id = entry["meta"].get("trace_id", f"trace_{i}")
        print(f"\n[{i + 1}/{len(entries)}] Processing trace: {trace_id}")

        try:
            # Read trace data - ocean_helpers automatically fetches from PostgreSQL!
            trace_data = ocean_helpers["read_entry"](entry)

            # Extract langgraph_trace from PostgreSQL data
            agent_trace = trace_data.get("agent_trace", {})
            langgraph_trace = agent_trace.get("langgraph_trace", {})

            # Convert format for final_sft_data_generator
            converted_trace = convert_langgraph_trace_format(langgraph_trace)

            # Generate notebook and conversation
            notebook_data, conversation_data = generate_outputs(
                converted_trace, GRAPH_FILE_PATH
            )

            # Save to GCS using ocean helpers
            save_results_to_gcs(
                OUTPUT_GCS_BUCKET,
                OUTPUT_GCS_PREFIX,
                trace_id,
                notebook_data,
                conversation_data,
            )

            successful += 1
            print(f"✅ Successfully processed {trace_id}")

        except Exception as e:
            failed += 1
            error_msg = f"Error processing {trace_id}: {str(e)}"
            print(f"❌ {error_msg}")
            errors.append({"trace_id": trace_id, "error": str(e)})
            continue

    # Summary
    print("\n📊 Processing Summary:")
    print(f"✅ Successful: {successful}")
    print(f"❌ Failed: {failed}")
    print(f"📁 Output: {output_uri}")

    return {
        "status": "completed",
        "successful": successful,
        "failed": failed,
        "total": len(entries),
        "errors": errors[:10],  # First 10 errors
        "output_uri": output_uri,
    }


def convert_langgraph_trace_format(langgraph_trace: Dict) -> List[Dict]:
    """
    Convert langgraph_trace from PostgreSQL to expected format for final_sft_data_generator.

    LangGraph trace has "runs" array with "node_name" field.
    Expected format needs "name" field.
    """
    converted_trace = []
    runs = langgraph_trace.get("runs", [])

    for i, run in enumerate(runs):
        converted_entry = run.copy()

        # Convert node_name to name
        if "node_name" in converted_entry:
            converted_entry["name"] = converted_entry.pop("node_name")

        # Ensure name field exists
        if "name" not in converted_entry:
            converted_entry["name"] = "unknown"

        # Add step number
        if "step" not in converted_entry:
            converted_entry["step"] = i + 1

        converted_trace.append(converted_entry)

    return converted_trace


def generate_outputs(converted_trace: List[Dict], graph_file: str) -> tuple:
    """
    Generate notebook and conversation from trace.

    This wraps the existing final_sft_data_generator logic.
    """
    # Import the generator (assumes it's available in the environment)
    try:
        from final_sft_data_generator import generate_notebook_and_conversation
    except ImportError:
        print("⚠️  final_sft_data_generator not found, using mock generation")
        # Mock implementation for testing
        return (
            {"cells": [], "metadata": {}, "nbformat": 4, "nbformat_minor": 5},
            {"conversation": [], "metadata": {}},
        )

    # Create temp file for the trace
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".json", delete=False
    ) as temp_file:
        json.dump(converted_trace, temp_file, indent=2)
        temp_trace_file = temp_file.name

    try:
        # Generate outputs
        notebook_data, conversation_data = generate_notebook_and_conversation(
            temp_trace_file, graph_file
        )
        return notebook_data, conversation_data
    finally:
        # Clean up temp file
        if os.path.exists(temp_trace_file):
            os.unlink(temp_trace_file)


def save_results_to_gcs(
    bucket_name: str,
    prefix: str,
    trace_id: str,
    notebook_data: Dict,
    conversation_data: Dict,
):
    """Save generated notebook and conversation to GCS using ocean helpers."""
    # Notebook
    notebook_path = f"{prefix}/notebook/notebook_{trace_id}.ipynb"
    ocean_helpers["write_to_gcs"](
        json.dumps(notebook_data, indent=2).encode(), bucket_name, notebook_path
    )

    # Conversation
    conversation_path = f"{prefix}/conversation/conversation_{trace_id}.json"
    ocean_helpers["write_to_gcs"](
        json.dumps(conversation_data, indent=2).encode(), bucket_name, conversation_path
    )

    print(f"  📝 Saved notebook: gs://{bucket_name}/{notebook_path}")
    print(f"  💬 Saved conversation: gs://{bucket_name}/{conversation_path}")


# ============================================================================
# The script execution will call process() automatically when run via Ocean
# ============================================================================
