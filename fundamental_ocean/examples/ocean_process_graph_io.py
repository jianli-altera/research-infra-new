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
    # Get GCS client with proper authentication
    gcs_client = create_gcs_client()

    # Get manifest entries
    entries = manifest["entries"]
    output_uri = os.environ["OCEAN_OUTPUT_URI"]

    print("🚀 Starting graph I/O processing")
    print(f"📊 Processing {len(entries)} trace files")
    print(f"📤 Output: {output_uri}")

    # Configuration - adjust these for your setup
    GRAPH_FILE_GCS_BUCKET = "your-bucket"
    GRAPH_FILE_GCS_PATH = "path/to/graph.py"
    OUTPUT_GCS_BUCKET = output_uri.replace("gs://", "").split("/")[0]
    OUTPUT_GCS_PREFIX = "/".join(output_uri.replace("gs://", "").split("/")[1:])

    # Download graph.py if needed
    graph_file_path = download_graph_file(
        gcs_client, GRAPH_FILE_GCS_BUCKET, GRAPH_FILE_GCS_PATH
    )

    # Track results
    successful = 0
    failed = 0
    errors = []

    # Process each trace file
    for i, entry in enumerate(entries):
        trace_id = entry["meta"].get("trace_id", f"trace_{i}")
        print(f"\n[{i + 1}/{len(entries)}] Processing trace: {trace_id}")

        try:
            # Read trace data from GCS
            trace_data = read_trace_from_entry(entry)

            # Convert format
            converted_trace = convert_new_format_to_expected_format(trace_data)

            # Generate notebook and conversation
            notebook_data, conversation_data = generate_outputs(
                converted_trace, graph_file_path
            )

            # Save to GCS
            save_results_to_gcs(
                gcs_client,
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


def download_graph_file(gcs_client, bucket_name: str, blob_path: str) -> str:
    """Download graph.py from GCS to local temp file."""
    bucket = gcs_client.bucket(bucket_name)
    blob = bucket.blob(blob_path)

    # Download to temp file
    temp_path = "/tmp/graph.py"
    blob.download_to_filename(temp_path)

    print(f"📥 Downloaded graph.py from gs://{bucket_name}/{blob_path}")
    return temp_path


def read_trace_from_entry(entry: Dict) -> Dict:
    """Read trace data from manifest entry."""
    uri = entry["uri"]

    # Use ocean helper if it's a recognized format
    if uri.endswith((".json", ".jsonl")):
        return ocean_helpers["read_entry"](entry)

    # Otherwise, read from GCS directly
    if uri.startswith("gs://"):
        bucket_name = uri.replace("gs://", "").split("/")[0]
        blob_path = "/".join(uri.replace("gs://", "").split("/")[1:])

        data = ocean_helpers["read_from_gcs"](bucket_name, blob_path)
        return json.loads(data)

    raise ValueError(f"Unsupported URI format: {uri}")


def convert_new_format_to_expected_format(trace_data: Dict) -> List[Dict]:
    """
    Convert new graph_io format to expected format for final_sft_data_generator.

    New format has "runs" array with "node_name" field.
    Expected format needs "name" field.
    """
    converted_trace = []
    runs = trace_data.get("runs", [])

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
    gcs_client,
    bucket_name: str,
    prefix: str,
    trace_id: str,
    notebook_data: Dict,
    conversation_data: Dict,
):
    """Save generated notebook and conversation to GCS."""
    bucket = gcs_client.bucket(bucket_name)

    # Notebook path
    notebook_path = f"{prefix}/notebook/notebook_{trace_id}.ipynb"
    notebook_blob = bucket.blob(notebook_path)
    notebook_blob.upload_from_string(
        json.dumps(notebook_data, indent=2), content_type="application/json"
    )

    # Conversation path
    conversation_path = f"{prefix}/conversation/conversation_{trace_id}.json"
    conversation_blob = bucket.blob(conversation_path)
    conversation_blob.upload_from_string(
        json.dumps(conversation_data, indent=2), content_type="application/json"
    )

    print(f"  📝 Saved notebook: gs://{bucket_name}/{notebook_path}")
    print(f"  💬 Saved conversation: gs://{bucket_name}/{conversation_path}")


# ============================================================================
# The script execution will call process() automatically when run via Ocean
# ============================================================================
