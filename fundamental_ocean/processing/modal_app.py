"""
Modal App for Ocean Data Processing (Freeform Mode)

This is a persistent Modal app that executes arbitrary data processing scripts
with full control over I/O. It supports:
- Dynamic package installation
- GCS authentication and storage I/O
- Manifest-based processing
- Custom processing scripts
"""

import time
import modal  # type: ignore
import json
import os
import traceback
from typing import Dict, Any, Optional, List
from fundamental_ocean.processing.utils import load_manifest, execute_freeform_script
from fundamental_ocean.migration.modal_cron_jobs.modal_app import GCS_SECRET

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


@app.function(
    image=base_image,
    volumes={"/cache": cache_volume},
    timeout=3600 * 4,  # 4 hour timeout
    secrets=[GCS_SECRET],
)
def process_with_script(
    manifest_uri: str,
    script_content: str,
    output_uri: str,
    packages: Optional[List[str]] = None,
    resources: Optional[Dict[str, Any]] = None,
    env_vars: Optional[Dict[str, str]] = None,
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

    Returns:
        Processing results including stats and output location
    """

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


# ============================================================================
# Local Entry Point (for Modal CLI deployment)
# ============================================================================


@app.local_entrypoint()
def main(
    manifest_uri: str = "/tmp/ocean_manifests/test.jsonl",
    script_path: str = "./process_script.py",
    output_uri: str = "gs://test-bucket/output/",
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
    print(f"   Packages: {package_list}")

    result = process_with_script.remote(
        manifest_uri=manifest_uri,
        script_content=script_content,
        output_uri=output_uri,
        packages=package_list,
    )

    print("\n✅ Processing complete!")
    print(json.dumps(result, indent=2))
