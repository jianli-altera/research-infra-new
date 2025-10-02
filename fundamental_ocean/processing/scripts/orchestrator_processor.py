#!/usr/bin/env python3
"""
Clean Graph I/O Processor

Processes LangGraph traces to generate notebooks and conversations using
the sophisticated logic from process_graph_io_data_v2.py.

Note: This processor expects LangGraph traces with the specific format required
by final_sft_data_generator.py, which includes:
- runs[].inputs.messages with additional_kwargs containing query, file_uploads, workbook_summary
- runs[].outputs with tool calls and results
- Proper step numbering

Usage:
    ocean process submit \
        --manifest graph-traces.jsonl \
        --script clean_graph_io_processor.py \
        --out gs://my-bucket/graph-outputs/ \
        --packages nbformat \
        --env GRAPH_FILE_PATH=/path/to/graph.py
"""

import json
from pathlib import Path
from typing import List, Dict, Any

# Import the processing logic from process_graph_io_data_v2
from fundamental_ocean.processing.scripts.orchestrator_processor.process_graph_io_data_v2 import (
    process_single_trace_id,
)


def process(dataset: List[Dict[str, Any]], output_path: str) -> Dict[str, Any]:
    """
    Process LangGraph traces to notebooks and conversations using the sophisticated
    logic from process_graph_io_data_v2.py and final_sft_data_generator.py.

    Args:
        dataset: List of trace records with LangGraph data
        output_path: Directory for outputs

    Returns:
        Processing metadata
    """
    print(f"🎯 Processing {len(dataset)} LangGraph traces")
    graph_file_path = "/app/graph.py"
    auto_generated_file_path = "/app/auto_generated_script.py"

    # Get graph file path from environment or use a default
    print(f"📋 Using graph file: {graph_file_path}")

    # Prepare output directories
    output_dir = Path(output_path)
    notebooks_dir = output_dir / "notebook"  # Match process_graph_io_data_v2 structure
    conversations_dir = output_dir / "conversation"

    notebooks_dir.mkdir(parents=True, exist_ok=True)
    conversations_dir.mkdir(parents=True, exist_ok=True)

    # Track results
    successful = 0
    failed = 0
    errors = []

    for entry in dataset:
        trace_id = entry["trace_id"]

        try:
            # Extract LangGraph trace
            agent_trace = entry.get("agent_trace", {})
            langgraph_trace = agent_trace.get("langgraph_trace", {})

            if not langgraph_trace:
                raise ValueError("No langgraph_trace found")

            # Add trace_id to the langgraph_trace data for compatibility
            langgraph_trace["trace_id"] = trace_id

            # Use the same processing logic as process_graph_io_data_v2
            # Pack arguments as a tuple to match the expected signature
            args = (
                trace_id,
                langgraph_trace,
                graph_file_path,
                auto_generated_file_path,
                str(output_dir),
            )
            trace_id_result, success, error_msg = process_single_trace_id(args)

            if success:
                successful += 1
                print(f"✅ Processed trace_id: {trace_id}")
            else:
                failed += 1
                errors.append({"trace_id": trace_id, "error": error_msg})
                print(f"❌ Failed {trace_id}: {error_msg}")

        except Exception as e:
            failed += 1
            errors.append({"trace_id": trace_id, "error": str(e)})
            print(f"❌ Failed {trace_id}: {e}")

    # Write summary
    summary_file = output_dir / "processing_summary.json"
    with open(summary_file, "w") as f:
        json.dump(
            {
                "total_processed": len(dataset),
                "successful": successful,
                "failed": failed,
                "errors": errors[:10],  # First 10 errors
            },
            f,
            indent=2,
        )

    print(f"✅ Successfully processed {successful}/{len(dataset)} traces")

    if successful > 0:
        print("\n🔧 Generated files contain:")
        print("• Jupyter notebooks with executable code cells")
        print("• Conversation JSON files with role-based structure")
        print(
            "• Dynamic extraction of user queries, file uploads, and workbook summaries"
        )
        print("• Real function names from graph.py")
        print("• Official LangGraph channel usage")

    return {
        "status": "success",
        "total": len(dataset),
        "successful": successful,
        "failed": failed,
        "output_directories": ["notebook", "conversation"],
    }
