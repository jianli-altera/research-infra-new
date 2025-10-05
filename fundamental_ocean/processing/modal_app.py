"""
Modal App for Ocean Data Processing

This provides a clean process(dataset, output_path) interface for data processing.
"""

import json
import os
import time
import traceback
from typing import Dict, Any, List, Optional
import importlib.util
from pathlib import Path
from fundamental_ocean.core.ocean import Ocean
from fundamental_ocean.migration.utils.gcs_utils import create_gcs_client
from fundamental_ocean.utils.modal_utils import base_image, GCS_SECRET
import modal  # type: ignore

# Base image with dependencies
updated_image = base_image.add_local_file(
    local_path="fundamental_ocean/processing/scripts/orchestrator_processor/graph.py",
    remote_path="/app/graph.py",
).add_local_file(
    local_path="fundamental_ocean/processing/scripts/orchestrator_processor/auto_generated_script.py",
    remote_path="/app/auto_generated_script.py",
)

# Create the Modal app
app = modal.App("ocean-data-processor")

# Volume for output data
output_volume = modal.Volume.from_name("ocean-output", create_if_missing=True)


@app.function(
    image=updated_image,
    volumes={"/output": output_volume},
    timeout=3600 * 4,  # 4 hour timeout
    secrets=[GCS_SECRET],
)
def process(
    manifest_uri: str,
    script_content: str,
    output_path: str,
    env_vars: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """
    Execute processing with clean interface: process(dataset, output_path).

    Args:
        manifest_uri: URI to manifest file (gs:// or local)
        script_content: Python script defining process(dataset, output_path)
        output_path: Where outputs should be written (gs:// or local)
        env_vars: Environment variables to set

    Returns:
        Processing results
    """
    print(
        f"🔑 Environment variables set: GCS_CREDENTIALS_JSON={'set' if 'GCS_CREDENTIALS_JSON' in os.environ else 'not set'}"
    )

    start_time = time.time()

    try:
        # Set environment variables
        if env_vars:
            for key, value in env_vars.items():
                os.environ[key] = value

        # Load manifest with entries
        print(f"📋 Loading manifest from {manifest_uri}")
        manifest_data = load_manifest(manifest_uri)

        # Fetch the full dataset by retrieving each entry
        print(
            f"🔍 Fetching dataset ({manifest_data['metadata']['entry_count']} entries)"
        )
        dataset = fetch_dataset_from_manifest(manifest_data)
        print(f"✅ Loaded {len(dataset)} records")

        # Prepare output directory
        if output_path.startswith("gs://"):
            # For GCS, use a local temp directory first
            local_output = Path("/output/temp_" + str(int(time.time())))
            local_output.mkdir(parents=True, exist_ok=True)
        else:
            local_output = Path(output_path)
            local_output.mkdir(parents=True, exist_ok=True)

        # Execute user script
        print("🚀 Executing processing script")
        spec = importlib.util.spec_from_loader("user_script", loader=None)
        if not spec:
            raise ValueError("Failed to load user script")
        user_module = importlib.util.module_from_spec(spec)

        # Execute the script
        exec(script_content, user_module.__dict__)

        # Check for process function
        if not hasattr(user_module, "process"):
            raise ValueError(
                "Script must define a process(dataset, output_path) function"
            )

        # Call the process function with clean interface
        result = user_module.process(dataset, str(local_output))

        # If output was GCS, upload the results
        if output_path.startswith("gs://"):
            print(f"📤 Uploading results to {output_path}")
            upload_directory_to_gcs(local_output, output_path)
            # Clean up local temp directory
            import shutil

            shutil.rmtree(local_output)

        # Commit volume changes
        output_volume.commit()

        duration = time.time() - start_time

        return {
            "status": "success",
            "duration_seconds": duration,
            "dataset_size": len(dataset),
            "output_path": output_path,
            "result": result,
        }

    except Exception as e:
        duration = time.time() - start_time
        error_trace = traceback.format_exc()
        print(f"❌ Processing failed: {e}")
        print(error_trace)

        return {
            "status": "failed",
            "duration_seconds": duration,
            "error": str(e),
            "traceback": error_trace,
        }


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

        # Batch fetch using raw SQL with IN clause
        if query_type == "executions":
            # Query by agent_traces.trace_id (TEXT), not traces.id (UUID)
            ids_str = ",".join(f"'{id}'" for id in ids)
            query = f"""
            SELECT 
                t.id as trace_id,
                t.trace_type,
                t.task_id,
                t.benchmark_run_id,
                t.agent_trace_id,
                t.code_execution_environment,
                t.started_at,
                t.ended_at,
                t.duration_ms,
                t.source,
                t.verification_ids,
                jsonb_build_object(
                    'id', at.id,
                    'agent_name', at.agent_name,
                    'trace_id', at.trace_id,
                    'message_history', at.message_history,
                    'tools', at.tools,
                    'model', at.model,
                    'langgraph_trace', at.langgraph_trace,
                    'created_at', at.created_at
                ) as agent_trace,
                ROUND(AVG(vr.score)::numeric, 2) as avg_verification_score,
                COUNT(vr.verification_id) as verification_count
            FROM traces t
            LEFT JOIN agent_traces at ON t.agent_trace_id = at.id
            LEFT JOIN verification_results vr ON t.id = vr.trace_id
            WHERE at.trace_id IN ({ids_str})
            GROUP BY t.id, t.trace_type, t.task_id, t.benchmark_run_id, t.agent_trace_id,
                     t.code_execution_environment, t.started_at, t.ended_at, t.duration_ms,
                     t.source, t.verification_ids, at.id, at.agent_name, at.trace_id,
                     at.message_history, at.tools, at.model, at.langgraph_trace, at.created_at
            """
            results = ocean.db.execute(query)

        elif query_type == "tasks":
            ids_str = ",".join(f"'{id}'" for id in ids)
            query = f"SELECT * FROM benchmark_test_cases WHERE task_id IN ({ids_str})"
            results = ocean.db.execute(query)

        elif query_type == "verifications":
            ids_str = ",".join(f"'{id}'" for id in ids)
            query = f"""
            SELECT 
                vr.verification_id,
                vr.trace_id,
                vr.task_id,
                vr.benchmark_run_id,
                vr.type as verification_type,
                vr.score,
                vr.reason
            FROM verification_results vr
            WHERE vr.verification_id IN ({ids_str})
            """
            results = ocean.db.execute(query)

        else:
            raise ValueError(f"Unknown query type: {query_type}")

    print(f"✅ Fetched {len(results)} records")
    return results


def upload_directory_to_gcs(local_dir: Path, gcs_uri: str):
    """Upload a directory to GCS."""

    client = create_gcs_client()

    # Parse GCS URI
    parts = gcs_uri.replace("gs://", "").split("/", 1)
    bucket_name = parts[0]
    prefix = parts[1] if len(parts) > 1 else ""

    bucket = client.bucket(bucket_name)

    # Upload all files
    for file_path in local_dir.rglob("*"):
        if file_path.is_file():
            relative_path = file_path.relative_to(local_dir)
            blob_name = f"{prefix}/{relative_path}".replace("//", "/")

            blob = bucket.blob(blob_name)
            blob.upload_from_filename(str(file_path))
            print(f"  ✅ Uploaded {relative_path} -> gs://{bucket_name}/{blob_name}")
