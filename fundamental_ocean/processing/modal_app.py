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

        # Load manifest to get query parameters
        print(f"📋 Loading manifest from {manifest_uri}")
        manifest_data = load_manifest(manifest_uri)

        # Fetch the full dataset using the same query that created the manifest
        print(f"🔍 Fetching dataset ({manifest_data['entry_count']} entries)")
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
    """Load manifest from file or GCS."""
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

    # Parse manifest (first line is metadata)
    lines = content.strip().split("\n")
    metadata = json.loads(lines[0])

    return metadata


def fetch_dataset_from_manifest(
    manifest_metadata: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """
    Fetch the full dataset by re-running the query that created the manifest.
    Uses the new Ocean SDK v2.0 interface.
    """
    # Get database connection from environment
    dsn = os.environ.get("DATABASE_DSN")
    if not dsn:
        raise ValueError("DATABASE_DSN environment variable required")

    # Extract query parameters from manifest metadata
    query_params = manifest_metadata.get("metadata", {}).get("query_params", {})
    query_type = manifest_metadata.get("metadata", {}).get("selector", "executions")

    # Use Ocean SDK to fetch data
    with Ocean() as ocean:
        if query_type == "executions":
            results = ocean.executions.query(
                benchmark_run_id=query_params.get("benchmark_run_id"),
                task_id=query_params.get("task_id"),
                agent_name=query_params.get("agent_name"),
                environment=query_params.get("environment"),
                min_score=query_params.get("min_score"),
                filter=query_params.get("filter"),
                limit=query_params.get("limit"),
            )
        elif query_type == "tasks":
            results = ocean.tasks.query(
                task_id=query_params.get("task_id"),
                source=query_params.get("source"),
                split=query_params.get("split"),
                filter=query_params.get("filter"),
                limit=query_params.get("limit"),
            )
        elif query_type == "verifications":
            results = ocean.verifications.query(
                trace_id=query_params.get("trace_id"),
                task_id=query_params.get("task_id"),
                benchmark_run_id=query_params.get("benchmark_run_id"),
                min_score=query_params.get("min_score"),
                filter=query_params.get("filter"),
                limit=query_params.get("limit"),
            )
        elif query_type == "raw" and query_params.get("raw_query"):
            results = ocean.db.execute(query_params["raw_query"])
        else:
            raise ValueError(f"Unknown query type: {query_type}")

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
