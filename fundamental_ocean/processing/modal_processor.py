"""Modal-based processing for Ocean.

This module handles submitting and managing processing jobs on Modal.
"""

import json
import subprocess
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import modal

from fundamental_ocean.core.config import OceanConfig
from fundamental_ocean.core.uri_resolver import resolve_ocean_uri
from fundamental_ocean.processing.manifest import Manifest
from fundamental_ocean.utils.modal_utils import GCS_SECRET, base_image

# Create updated image with necessary files
updated_image = base_image.add_local_file(
    local_path="fundamental_ocean/processing/scripts/orchestrator_processor/graph.py",
    remote_path="/app/graph.py",
).add_local_file(
    local_path="fundamental_ocean/processing/scripts/orchestrator_processor/auto_generated_script.py",
    remote_path="/app/auto_generated_script.py",
)

# Create ephemeral app with job ID as name
job_app = modal.App("ocean-processing")

# Create volume for output
output_volume = modal.Volume.from_name("ocean-output", create_if_missing=True)


# Register the function with the ephemeral app
@job_app.function(
    image=updated_image,
    volumes={"/output": output_volume},
    timeout=3600 * 4,  # 4 hour timeout
    secrets=[GCS_SECRET],
)
def process(
    run_id: str,
    manifest_uri: str,
    script_content: str,
    output_path: str,
    env_vars: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Execute processing with clean interface."""
    import builtins
    import importlib.util
    import os
    import time
    import traceback
    from pathlib import Path

    # Import helper functions inside the Modal function
    # so they're available in the remote execution context
    from fundamental_ocean.processing.utils import (
        fetch_dataset_from_manifest,
        load_manifest,
        upload_directory_to_gcs,
    )

    # Check GCS credentials (evaluate before f-string to avoid serialization issues)
    gcs_status = "set" if "GCS_CREDENTIALS_JSON" in os.environ else "not set"
    print(f"[{run_id}] 🔑 Environment variables set: GCS_CREDENTIALS_JSON={gcs_status}")

    start_time = time.time()

    try:
        # Set environment variables
        if env_vars:
            for key, value in env_vars.items():
                os.environ[key] = value

        # Load manifest with entries
        print(f"[{run_id}] 📋 Loading manifest from {manifest_uri}")
        manifest_data = load_manifest(manifest_uri)

        # Fetch the full dataset
        print(
            f"[{run_id}] 🔍 Fetching dataset ({manifest_data['metadata']['entry_count']} entries)"
        )
        dataset = fetch_dataset_from_manifest(manifest_data)
        print(f"[{run_id}] ✅ Loaded {len(dataset)} records")

        # Prepare output directory
        if output_path.startswith("gs://"):
            local_output = Path("/output/temp_" + str(int(time.time())))
            local_output.mkdir(parents=True, exist_ok=True)
        else:
            local_output = Path(output_path)
            local_output.mkdir(parents=True, exist_ok=True)

        # Execute user script
        print(f"[{run_id}] 🚀 Executing processing script")
        spec = importlib.util.spec_from_loader("user_script", loader=None)
        if not spec:
            raise ValueError("Failed to load user script")
        user_module = importlib.util.module_from_spec(spec)

        # Create a custom print function that prefixes with run_id
        original_print = builtins.print

        def prefixed_print(*args, **kwargs):
            """Print function that adds run_id prefix to all output."""
            # Convert all args to strings and add prefix to first line
            if args:
                first_arg = f"[{run_id}] {args[0]}"
                original_print(first_arg, *args[1:], **kwargs)
            else:
                original_print(f"[{run_id}]", **kwargs)

        # Inject the prefixed print into the user script's namespace
        user_module.__dict__["print"] = prefixed_print
        user_module.__dict__["__builtins__"] = {
            **builtins.__dict__,
            "print": prefixed_print,
        }

        # Execute the script - use builtins.exec to avoid namespace issues
        builtins.exec(script_content, user_module.__dict__)

        # Check for process function
        if not hasattr(user_module, "process"):
            raise ValueError(
                "Script must define a process(dataset, output_path) function"
            )

        # Call the process function
        print(f"[{run_id}] 📝 Output directory: {local_output}")
        result = user_module.process(dataset, str(local_output))

        # Check if any files were created
        files_created = list(local_output.rglob("*"))
        file_count = sum(1 for f in files_created if f.is_file())
        print(
            f"[{run_id}] 📊 Processing complete. {file_count} files created in output directory"
        )

        # If output was GCS, upload the results
        if output_path.startswith("gs://"):
            if file_count == 0:
                print(
                    f"[{run_id}] ⚠️  Warning: No files were created by the processing script"
                )
            else:
                print(f"[{run_id}] 📤 Uploading {file_count} files to {output_path}")
                upload_directory_to_gcs(local_output, output_path)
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
        print(f"[{run_id}] ❌ Processing failed: {e}")
        print(f"[{run_id}] {error_trace}")

        return {
            "status": "failed",
            "duration_seconds": duration,
            "error": str(e),
            "traceback": error_trace,
        }


class ModalProcessor:
    """Handles processing jobs on Modal."""

    def __init__(self, config: OceanConfig, profile: Optional[str] = None):
        """Initialize processor with configuration.

        Args:
            config: Ocean configuration
            profile: Profile name to use
        """
        self.config = config
        self.profile = profile
        self.profile_config = config.get_profile(profile) if profile else None
        self.modal_app_path = Path(__file__).parent / "modal_app.py"

        # App prefix for identifying our processing jobs
        self.app_prefix = "ocean_data_proc_"

    def submit(
        self,
        manifest: Manifest,
        manifest_path: str,
        script: str,
        packages: Optional[List[str]] = None,
        env_vars: Optional[Dict[str, str]] = None,
        include_files: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Submit a processing job using the clean v2 interface.

        This version uses the simplified process(dataset, output_path) interface.
        """
        # Generate run ID
        run_id = f"{self.app_prefix}{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}"

        dataset = manifest.dataset or "default"
        split = manifest.split or "train"
        output_path = f"ocean://staging/{dataset}/{split}/processed/{run_id}/"
        print(f"ℹ️  No output path specified, using default: {output_path}")

        # Read script content
        script_path = Path(script)
        if not script_path.exists():
            raise FileNotFoundError(f"Script not found: {script}")

        with open(script_path) as f:
            script_content = f.read()

        # Resolve paths
        if manifest_path.startswith("ocean://"):
            manifest_uri = self._resolve_uri(manifest_path)
        else:
            manifest_uri = manifest_path

        if output_path.startswith("ocean://"):
            output_uri = self._resolve_uri(output_path)
        else:
            output_uri = output_path

        # Add database DSN to environment
        all_env_vars = env_vars or {}
        if self.profile_config and self.profile_config.registry:
            all_env_vars["DATABASE_DSN"] = self.profile_config.registry.dsn

        # Prepare job parameters for v2
        job_params = {
            "manifest_uri": manifest_uri,
            "script_content": script_content,
            "output_path": output_uri,
            "env_vars": all_env_vars,
        }

        print(f"🚀 Submitting job {run_id}")
        print(f"   Script: {script}")
        print(f"   Dataset: {len(manifest)} entries")
        print(f"   Output: {output_path}")

        try:
            # Submit to Modal app
            result = self._submit_to_modal(run_id, job_params)

            job_info = {
                "run_id": run_id,
                "status": "submitted",
                "modal_function_id": result.get("function_id"),
                "modal_app_id": result.get("app_id", run_id),
                "submitted_at": datetime.now().isoformat(),
                "output_uri": output_uri,  # Physical path (gs://)
                "output_path": output_path,  # Ocean path (ocean://)
                "manifest_uri": manifest_uri,
                "script": str(script),
                "dataset_size": len(manifest),
            }

            return job_info

        except Exception as e:
            print(f"❌ Failed to submit job: {e}")
            raise

    def _resolve_uri(self, ocean_uri: str) -> str:
        """Resolve ocean:// URI to physical cloud storage URI."""
        if self.profile_config and self.profile_config.store:
            return resolve_ocean_uri(
                ocean_uri,
                store_scheme=self.profile_config.store.scheme,
                store_bucket=self.profile_config.store.bucket,
                store_root=self.profile_config.store.root,
            )
        else:
            return self.config.resolve_uri(ocean_uri, self.profile)

    def _submit_to_modal(
        self, run_id: str, job_params: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Submit job to Modal app with clean interface - creates ephemeral app per job."""
        try:
            print(f"🚀 Creating ephemeral Modal app for job: {run_id}")
            # Use detach=True so the app continues running after context exits
            with modal.enable_output():
                with job_app.run(detach=True):
                    job_app_id = job_app.app_id
                    # Pass run_id as first parameter for log prefixing
                    call = process.spawn(run_id, **job_params)

            print("✅ Modal job launched successfully!")
            print(f"   Modal app ID: {job_app_id}")
            print(f"   Function call ID: {call.object_id}")
            print("   The job will continue running in the background.")

            return {
                "function_id": call.object_id,
                "app_id": job_app_id,
                "status": "submitted",
            }

        except ImportError as e:
            print(f"❌ Modal SDK not available: {e}")
            return {
                "function_id": f"mock-{run_id}",
                "status": "mock",
            }

        except Exception as e:
            print(f"❌ Modal submission failed: {e}")
            raise

    def list_runs(self, limit: int = 20) -> List[Dict[str, Any]]:
        """List recent processing runs by querying Modal for apps with our prefix.

        Args:
            limit: Maximum number of runs to return

        Returns:
            List of run details
        """
        print(f"📋 Listing Modal apps with prefix '{self.app_prefix}'...")

        try:
            # Use Modal CLI to list apps in JSON format
            result = subprocess.run(
                ["modal", "app", "list", "--json"],
                capture_output=True,
                text=True,
                timeout=10,
            )

            if result.returncode != 0:
                print(f"⚠️  Error retrieving app list: {result.stderr}")
                return []

            # Parse JSON output
            apps = json.loads(result.stdout)

            # Filter apps with our prefix
            filtered_apps = [
                app for app in apps if app.get("name", "").startswith(self.app_prefix)
            ]

            # Sort by created_at if available, otherwise by name
            filtered_apps.sort(
                key=lambda x: x.get("created_at", x.get("name", "")), reverse=True
            )

            # Limit results
            limited_apps = filtered_apps[:limit]

            print(f"✅ Found {len(filtered_apps)} apps (showing {len(limited_apps)})")
            print("\nTo see logs for a specific job:")
            print("  modal app logs <modal_app_id>")

            return limited_apps

        except json.JSONDecodeError as e:
            print(f"⚠️  Error parsing JSON output: {e}")
            return []
        except FileNotFoundError:
            print("⚠️  Modal CLI not found. Install it with: pip install modal")
            return []
        except subprocess.TimeoutExpired:
            print("⚠️  Timeout while fetching apps")
            return []
        except Exception as e:
            print(f"⚠️  Error listing apps: {e}")
            return []
