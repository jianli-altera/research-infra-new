"""
Helper Functions for Ocean Data Processing on Modal

This module provides utility functions used by ephemeral Modal apps.
The actual apps are created dynamically in modal_processor.py.

Note: This file previously contained a deployed app, but we've moved to
ephemeral apps (one per job) for better isolation and tracking.
"""

import json
import os
from pathlib import Path
from typing import Any, Dict, List

from fundamental_ocean.core.ocean import Ocean
from fundamental_ocean.migration.utils.gcs_utils import create_gcs_client


def load_manifest(uri: str) -> Dict[str, Any]:
    """Load manifest from file or GCS.

    Returns:
        Dictionary with 'metadata' and 'entries' keys
    """
    if uri.startswith("gs://"):
        client = create_gcs_client()

        # Parse GCS path
        parts = uri.replace("gs://", "").split("/", 1)
        bucket_name = parts[0]
        blob_name = parts[1] if len(parts) > 1 else ""

        bucket = client.bucket(bucket_name)
        blob = bucket.blob(blob_name)
        content = blob.download_as_text()
    else:
        with open(uri) as f:
            content = f.read()

    # Parse manifest
    lines = content.strip().split("\n")
    metadata = json.loads(lines[0])

    # Parse entries (remaining lines)
    entries = []
    for line in lines[1:]:
        if line.strip():
            entries.append(json.loads(line))

    return {
        "metadata": metadata,
        "entries": entries,
    }


def fetch_dataset_from_manifest(
    manifest_data: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """
    Fetch the full dataset by retrieving each entry by ID from the manifest.
    This ensures reproducibility - we get the exact same data that was selected.

    Args:
        manifest_data: Dictionary with 'metadata' and 'entries' keys
    """
    # Get database connection from environment
    dsn = os.environ.get("DATABASE_DSN")
    if not dsn:
        raise ValueError("DATABASE_DSN environment variable required")

    metadata = manifest_data["metadata"]
    entries = manifest_data["entries"]
    query_type = metadata.get("metadata", {}).get("selector", "executions")

    print(f"Fetching {len(entries)} entries from database...")

    with Ocean() as ocean:
        # Extract IDs from entries
        if query_type == "executions":
            # Use agent_trace_id (TEXT from agent_traces.trace_id)
            ids = [entry["meta"].get("agent_trace_id") for entry in entries]
        elif query_type == "tasks":
            ids = [entry["meta"].get("task_id") for entry in entries]
        elif query_type == "verifications":
            ids = [entry["meta"].get("verification_id") for entry in entries]
        else:
            ids = []

        ids = [id for id in ids if id]  # Remove None values

        if not ids:
            return []

        # Batch fetch using parameterized SQL with ANY operator
        if query_type == "executions":
            # Query by agent_traces.trace_id (TEXT), not traces.id (UUID)
            query = """
            SELECT
                t.id as trace_id,
                t.trace_type,
                t.task_id,
                t.benchmark_run_id,
                t.agent_trace_ids,
                t.code_execution_environment,
                t.started_at,
                t.ended_at,
                t.duration_ms,
                t.source,
                t.verification_ids,
                COALESCE(
                    (
                        SELECT jsonb_agg(
                            jsonb_build_object(
                                'id', at_inner.id,
                                'agent_name', at_inner.agent_name,
                                'trace_id', at_inner.trace_id,
                                'message_history', at_inner.message_history,
                                'tools', at_inner.tools,
                                'model', at_inner.model,
                                'langgraph_trace', at_inner.langgraph_trace,
                                'created_at', at_inner.created_at
                            )
                        )
                        FROM agent_traces at_inner
                        WHERE at_inner.id = ANY(t.agent_trace_ids)
                    ),
                    '[]'::jsonb
                ) as agent_traces,
                ROUND(AVG(vr.score)::numeric, 2) as avg_verification_score,
                COUNT(vr.verification_id) as verification_count
            FROM executions t
            LEFT JOIN verification_results vr ON t.id = vr.trace_id
            WHERE EXISTS (
                SELECT 1 FROM agent_traces at_check 
                WHERE at_check.id = ANY(t.agent_trace_ids) 
                AND at_check.trace_id = ANY(%s)
            )
            GROUP BY t.id, t.trace_type, t.task_id, t.benchmark_run_id, t.agent_trace_ids,
                     t.code_execution_environment, t.started_at, t.ended_at, t.duration_ms,
                     t.source, t.verification_ids
            """
            results = ocean.db.execute(query, (ids,))

        elif query_type == "tasks":
            query = "SELECT * FROM benchmark_test_cases WHERE task_id = ANY(%s)"
            results = ocean.db.execute(query, (ids,))

        elif query_type == "verifications":
            query = """
            SELECT
                vr.verification_id,
                vr.trace_id,
                vr.task_id,
                vr.benchmark_run_id,
                vr.type as verification_type,
                vr.score,
                vr.reason
            FROM verification_results vr
            WHERE vr.verification_id = ANY(%s)
            """
            results = ocean.db.execute(query, (ids,))

        else:
            raise ValueError(f"Unknown query type: {query_type}")

    print(f"✅ Fetched {len(results)} records")
    return results


def upload_directory_to_gcs(local_dir: Path, gcs_uri: str):
    """Upload a directory to GCS."""

    # Ensure local_dir is a Path object
    if not isinstance(local_dir, Path):
        local_dir = Path(local_dir)

    client = create_gcs_client()

    # Parse GCS URI
    parts = gcs_uri.replace("gs://", "").split("/", 1)
    bucket_name = parts[0]
    prefix = parts[1] if len(parts) > 1 else ""

    bucket = client.bucket(bucket_name)

    # Upload all files
    file_count = 0
    for file_path in local_dir.rglob("*"):
        # Skip directories - only upload files
        if not file_path.is_file():
            continue

        try:
            relative_path = file_path.relative_to(local_dir)
            blob_name = f"{prefix}/{relative_path}".replace("//", "/")

            blob = bucket.blob(blob_name)
            blob.upload_from_filename(str(file_path))
            file_count += 1
            print(f"  ✅ Uploaded {relative_path} -> gs://{bucket_name}/{blob_name}")
        except Exception as e:
            print(f"  ⚠️ Failed to upload {file_path}: {e}")
            raise

    if file_count == 0:
        print(f"  ⚠️  Warning: No files found in {local_dir} to upload")
    else:
        print(f"  ✅ Successfully uploaded {file_count} files")
