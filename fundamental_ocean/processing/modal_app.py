"""
Modal App for Ocean Data Processing (Freeform Mode)

This is a persistent Modal app that executes arbitrary data processing scripts
with full control over I/O. It supports:
- Dynamic package installation
- GCS authentication and storage I/O
- Manifest-based processing
- Custom processing scripts
"""

import modal
import json
import os
import importlib.util
from typing import Dict, Any, Optional, List
import traceback
from fundamental_ocean.migration.utils.gcs_utils import create_gcs_client
from fundamental_ocean.ocean.core.uri_resolver import resolve_ocean_uri
# Note: This import will be available in the Modal image after pip install
# from fundamental_ocean.migration.utils.gcs_utils import create_gcs_client

# Create the Modal app
app = modal.App("ocean-data-processor")

# Base image with common dependencies
# Note: We need to install fundamental_ocean package to get access to gcs_utils
# Create base image with all common dependencies
base_image = (
    modal.Image.debian_slim(python_version="3.11")
    # Install all required dependencies
    .pip_install_from_pyproject("pyproject.toml")
    # Install additional dependencies for cron jobs
    .pip_install(
        "google-cloud-storage>=2.10.0",  # For GCS operations
    )
    # Add the fundamental_ocean package
    .add_local_python_source("fundamental_ocean")
    .add_local_file(
        local_path="fundamental_ocean/models/schema.sql",
        remote_path="/root/fundamental_ocean/models/schema.sql",
    )
)
# Volume for caching shards and intermediate data
cache_volume = modal.Volume.from_name("ocean-cache", create_if_missing=True)


def build_custom_image(packages: List[str]) -> modal.Image:
    """
    Build a custom Modal image with additional packages.

    Args:
        packages: List of pip packages to install (e.g., ["torch==2.0.0", "transformers"])

    Returns:
        Modal Image with packages installed
    """
    if not packages:
        return base_image

    return base_image.pip_install(*packages)


@app.function(
    image=base_image,
    volumes={"/cache": cache_volume},
    timeout=3600 * 4,  # 4 hour timeout
)
def process_with_script(
    manifest_uri: str,
    script_content: str,
    output_uri: str,
    packages: Optional[List[str]] = None,
    resources: Optional[Dict[str, Any]] = None,
    env_vars: Optional[Dict[str, str]] = None,
    storage_config: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """
    Execute a processing script with the given manifest.

    Args:
        manifest_uri: Cloud storage URI to manifest (gs://, s3://)
        script_content: Python script content to execute
        output_uri: Cloud storage URI for output
        packages: Additional pip packages to install at runtime
        resources: Resource configuration (cpu, memory, gpu)
        env_vars: Environment variables (must include GCS_CREDENTIALS_JSON for GCS access)
        storage_config: Storage configuration dict for resolving ocean:// URIs

    Returns:
        Processing results including stats and output location
    """
    import time

    start_time = time.time()

    try:
        # Set environment variables (including GCS credentials)
        if env_vars:
            for key, value in env_vars.items():
                os.environ[key] = value

        # Set Ocean-specific environment variables
        os.environ["OCEAN_MANIFEST_URI"] = manifest_uri
        os.environ["OCEAN_OUTPUT_URI"] = output_uri
        os.environ["OCEAN_CACHE_DIR"] = "/cache"

        # Store storage config for URI resolution
        if storage_config:
            os.environ["OCEAN_STORAGE_CONFIG"] = json.dumps(storage_config)

        # Load manifest
        print(f"📋 Loading manifest from {manifest_uri}")
        manifest = load_manifest(manifest_uri)
        print(f"✓ Loaded {manifest['entry_count']} entries")

        # Store manifest for script access
        os.environ["OCEAN_MANIFEST_JSON"] = json.dumps(manifest)

        # Execute freeform script
        result = execute_freeform_script(
            script_content=script_content,
            manifest=manifest,
            output_uri=output_uri,
            storage_config=storage_config,
        )

        # Commit volume changes
        cache_volume.commit()

        duration_s = time.time() - start_time

        return {
            "status": "success",
            "duration_s": duration_s,
            "input_entries": manifest["entry_count"],
            "output_uri": output_uri,
            "result": result,
        }

    except Exception as e:
        duration_s = time.time() - start_time
        error_trace = traceback.format_exc()
        print(f"❌ Processing failed: {e}")
        print(error_trace)

        return {
            "status": "failed",
            "duration_s": duration_s,
            "error": str(e),
            "traceback": error_trace,
        }


def load_manifest(uri: str) -> Dict[str, Any]:
    """
    Load manifest from cloud storage.

    Manifest format (JSONL):
    Line 1: Metadata (run_id, created_at, entry_count, etc.)
    Lines 2+: Individual entries (uri, sha256, bytes, meta)

    Args:
        uri: Physical manifest location (gs://, s3://)
             Note: ocean:// URIs should be resolved before calling this

    Returns:
        Manifest dictionary with metadata and entries
    """
    import fsspec

    print(f"📥 Reading manifest from: {uri}")

    # Use fsspec to read manifest from cloud storage
    # GCS authentication comes from GCS_CREDENTIALS_JSON in env_vars
    with fsspec.open(uri, "r") as f:
        lines = f.read().strip().split("\n")

    if not lines:
        raise ValueError("Empty manifest file")

    # Parse metadata from first line
    metadata = json.loads(lines[0])

    # Parse entries from remaining lines
    entries = []
    for line in lines[1:]:
        if line.strip():
            entries.append(json.loads(line))

    # Combine metadata and entries
    manifest = {
        **metadata,
        "entries": entries,
    }

    return manifest


def execute_freeform_script(
    script_content: str,
    manifest: Dict[str, Any],
    output_uri: str,
    storage_config: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """
    Execute user script in freeform mode.

    In freeform mode, the script has full control over I/O.
    Ocean provides helper functions and environment variables.

    The script should define a `process()` function that returns results.

    Args:
        script_content: Python script code
        manifest: Loaded manifest
        output_uri: Output location

    Returns:
        Results from script execution
    """
    print("🔧 Running in FREEFORM mode")

    # Create a module from the script
    spec = importlib.util.spec_from_loader("user_script", loader=None)
    user_module = importlib.util.module_from_spec(spec)

    # Add Ocean helper functions to the module namespace
    user_module.ocean_helpers = create_ocean_helpers(
        manifest, output_uri, storage_config
    )
    user_module.manifest = manifest
    user_module.output_uri = output_uri

    # Add GCS client helper
    user_module.create_gcs_client = create_gcs_client

    # Add URI resolution helper
    user_module.resolve_ocean_uri = lambda uri: resolve_ocean_uri(uri, storage_config)

    # Execute the script in the module's namespace
    exec(script_content, user_module.__dict__)

    # Call the main processing function
    if not hasattr(user_module, "process"):
        raise ValueError(
            "Freeform script must define a 'process()' function that returns results"
        )

    result = user_module.process()

    return result or {"status": "completed"}


def create_ocean_helpers(
    manifest: Dict[str, Any], output_uri: str, storage_config: Optional[Dict] = None
) -> Dict[str, Any]:
    """
    Create helper functions available to user scripts.

    Returns:
        Dictionary of helper functions
    """
    import fsspec
    import pandas as pd
    import pyarrow.parquet as pq

    def read_entry(entry: Dict[str, Any]) -> Any:
        """Read data from a manifest entry."""
        uri = entry["uri"]
        with fsspec.open(uri, "rb") as f:
            # Auto-detect format from extension
            if uri.endswith(".json"):
                return json.load(f)
            elif uri.endswith(".jsonl"):
                import jsonlines

                return list(jsonlines.Reader(f))
            elif uri.endswith(".parquet"):
                return pq.read_table(f).to_pandas()
            elif uri.endswith(".csv"):
                return pd.read_csv(f)
            else:
                return f.read()

    def write_parquet(df: pd.DataFrame, partition: Optional[str] = None):
        """Write DataFrame as Parquet to output location."""
        if partition:
            output_path = f"{output_uri.rstrip('/')}/part-{partition}.parquet"
        else:
            output_path = f"{output_uri.rstrip('/')}/data.parquet"

        write_parquet_output(df, output_path)

    def write_jsonl(records: List[Dict], partition: Optional[str] = None):
        """Write records as JSONL to output location."""
        import jsonlines

        if partition:
            output_path = f"{output_uri.rstrip('/')}/part-{partition}.jsonl"
        else:
            output_path = f"{output_uri.rstrip('/')}/data.jsonl"

        with fsspec.open(output_path, "w") as f:
            writer = jsonlines.Writer(f)
            writer.write_all(records)

    def read_from_gcs(bucket_name: str, blob_path: str) -> bytes:
        """Read file from GCS."""
        client = create_gcs_client()
        bucket = client.bucket(bucket_name)
        blob = bucket.blob(blob_path)
        return blob.download_as_bytes()

    def write_to_gcs(data: bytes, bucket_name: str, blob_path: str):
        """Write data to GCS."""
        client = create_gcs_client()
        bucket = client.bucket(bucket_name)
        blob = bucket.blob(blob_path)
        blob.upload_from_string(data)

    return {
        "read_entry": read_entry,
        "write_parquet": write_parquet,
        "write_jsonl": write_jsonl,
        "read_from_gcs": read_from_gcs,
        "write_to_gcs": write_to_gcs,
        "manifest": manifest,
    }


def write_parquet_output(df, output_uri: str):
    """Write DataFrame to Parquet in cloud storage."""
    import pyarrow as pa
    import pyarrow.parquet as pq
    import fsspec

    # Convert to Arrow table
    table = pa.Table.from_pandas(df)

    # Write to cloud storage
    with fsspec.open(output_uri, "wb") as f:
        pq.write_table(table, f, compression="snappy")

    print(f"✓ Wrote {len(df)} rows to {output_uri}")


# ============================================================================
# Local Entry Point (for Modal CLI deployment)
# ============================================================================


@app.local_entrypoint()
def main(
    manifest_uri: str = "/tmp/ocean_manifests/test.jsonl",
    script_path: str = "./process_script.py",
    output_uri: str = "gs://your-bucket/output/",
    packages: str = "",
):
    """
    Local entry point for testing Modal deployment.

    Usage:
        modal run modal_app.py --manifest-uri /path/to/manifest.jsonl --script-path ./script.py
    """
    # Read script content
    with open(script_path) as f:
        script_content = f.read()

    # Parse packages
    package_list = [p.strip() for p in packages.split(",")] if packages else []

    # Submit processing job
    print("🚀 Submitting job...")
    print(f"   Manifest: {manifest_uri}")
    print(f"   Script: {script_path}")
    print(f"   Output: {output_uri}")
    print(f"   Packages: {package_list}")

    result = process_with_script.remote(
        manifest_uri=manifest_uri,
        script_content=script_content,
        output_uri=output_uri,
        packages=package_list,
        storage_config=None,  # Not needed for local testing
    )

    print("\n✅ Processing complete!")
    print(json.dumps(result, indent=2))
