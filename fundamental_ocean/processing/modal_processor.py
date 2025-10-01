"""Modal-based processing for Ocean.

This module handles submitting and managing processing jobs on Modal.
"""

from pathlib import Path
from typing import Dict, Any, Optional, List
from datetime import datetime
import uuid

from fundamental_ocean.processing.manifest import Manifest
from fundamental_ocean.ocean.core.config import OceanConfig
from fundamental_ocean.ocean.core.uri_resolver import resolve_ocean_uri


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

    def submit(
        self,
        manifest: Manifest,
        script: str,
        output_path: Optional[str] = None,
        packages: Optional[List[str]] = None,
        resources: Optional[Dict[str, Any]] = None,
        env_vars: Optional[Dict[str, str]] = None,
        env_from: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Submit a freeform processing job to Modal.

        Args:
            manifest: Manifest of input data
            script: Path to processing script (must define a process() function)
            output_path: Output path (ocean:// URI or cloud storage URI).
                        If not specified, defaults to staging/{dataset}/{split}/processed/{run_id}/
            packages: Additional pip packages to install (e.g., ["torch==2.0.0"])
            resources: Resource requirements (cpu, mem, gpu)
            env_vars: Environment variables (include GCS_CREDENTIALS_JSON for GCS auth)
            env_from: File to load environment variables from

        Returns:
            Job submission details including run_id
        """
        # Generate run ID
        run_id = (
            f"proc_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}"
        )

        # Determine output path
        if not output_path:
            # Default to staging area based on manifest metadata
            dataset = manifest.dataset or "default"
            split = manifest.split or "train"
            output_path = f"ocean://staging/{dataset}/{split}/processed/{run_id}/"
            print(f"ℹ️  No output path specified, using default: {output_path}")

        # Load environment variables from file if specified
        all_env_vars = env_vars or {}
        if env_from:
            env_path = Path(env_from)
            if env_path.exists():
                with open(env_path) as f:
                    for line in f:
                        line = line.strip()
                        if line and not line.startswith("#") and "=" in line:
                            key, value = line.split("=", 1)
                            all_env_vars[key.strip()] = value.strip()

        # Read script content
        script_path = Path(script)
        if not script_path.exists():
            raise FileNotFoundError(f"Script not found: {script}")

        with open(script_path) as f:
            script_content = f.read()

        # Determine manifest URI and resolve ocean:// to physical path
        # Modal needs the actual gs:// or s3:// URI, not ocean:// URI
        if hasattr(manifest, "_source_path") and manifest._source_path:
            manifest_uri_input = manifest._source_path
        else:
            # Construct the expected ocean:// URI
            manifest_uri_input = f"ocean://staging/{manifest.dataset}/{manifest.split}/manifests/{manifest.run_id}.jsonl"

        # Resolve ocean:// URIs to physical cloud storage paths
        if manifest_uri_input.startswith("ocean://"):
            # Get storage config from profile
            if self.profile_config and self.profile_config.store:
                manifest_uri = resolve_ocean_uri(
                    manifest_uri_input,
                    store_scheme=self.profile_config.store.scheme,
                    store_bucket=self.profile_config.store.bucket,
                    store_root=self.profile_config.store.root,
                )
            else:
                # Fallback to config.resolve_uri
                manifest_uri = self.config.resolve_uri(manifest_uri_input, self.profile)
            print(f"📋 Resolved manifest: {manifest_uri_input} → {manifest_uri}")
        else:
            manifest_uri = manifest_uri_input
            print(f"📋 Manifest URI: {manifest_uri}")

        # Prepare storage config for Modal (so it can resolve ocean:// URIs too)
        storage_config = None
        if self.profile_config and self.profile_config.store:
            storage_config = {
                "scheme": self.profile_config.store.scheme,
                "bucket": self.profile_config.store.bucket,
                "root": self.profile_config.store.root,
            }

        # Prepare job parameters
        job_params = {
            "manifest_uri": manifest_uri,  # Physical GCS/S3 URI
            "script_content": script_content,
            "output_uri": output_path,
            "packages": packages or [],
            "resources": resources or {"cpu": 4, "mem": "8g", "gpu": 0},
            "env_vars": all_env_vars,
            "storage_config": storage_config,  # For resolving ocean:// URIs in Modal
        }

        print(f"🚀 Submitting job {run_id} to Modal...")
        print(f"   Script: {script}")
        print(f"   Input: {len(manifest)} entries from manifest {manifest.run_id}")
        print(f"   Output: {output_path}")
        print(f"   Packages: {packages or 'none'}")
        print(f"   Resources: {resources}")

        try:
            # Submit to Modal using the Modal SDK
            result = self._submit_to_modal(run_id, job_params)

            return {
                "run_id": run_id,
                "status": "submitted",
                "modal_function_id": result.get("function_id"),
                "submitted_at": datetime.now().isoformat(),
                "manifest_uri": manifest_uri,
                "output_uri": output_path,
                "job_params": job_params,
            }

        except Exception as e:
            print(f"❌ Failed to submit job: {e}")
            raise

    def _submit_to_modal(
        self, run_id: str, job_params: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Submit job to Modal using the Modal SDK.

        This uses the persistent Modal app (modal_app.py) to execute the processing.

        Args:
            run_id: Processing run ID
            job_params: Job parameters

        Returns:
            Modal submission result
        """
        try:
            # Import Modal SDK
            import modal

            print(
                "🔍 Looking up Modal function 'ocean-data-processor::process_with_script'..."
            )

            # Get reference to the deployed function
            # See: https://modal.com/docs/reference/modal.Function#from_name
            process_fn = modal.Function.from_name(
                "ocean-data-processor", "process_with_script"
            )

            print("✅ Found Modal function")
            print(
                f"🚀 Launching job on Modal with {len(job_params.get('packages', []))} custom packages..."
            )

            # See: https://modal.com/docs/reference/modal.Function#spawn
            call = process_fn.spawn(**job_params)

            print("✅ Modal job launched successfully!")
            print(f"   Function call ID: {call.object_id}")

            return {
                "function_id": call.object_id,
                "status": "submitted",
            }

        except ImportError as e:
            print(f"❌ Modal SDK not available: {e}")
            print("   To submit real jobs, install Modal: pip install modal")
            print(f"   Then deploy the app: modal deploy {self.modal_app_path}")

            # Return mock result for development
            return {
                "function_id": f"mock-{run_id}",
                "status": "mock",
            }

        except Exception as e:
            # Show the ACTUAL error before handling it
            print(f"\n❌ Modal error: {type(e).__name__}: {e}")

            # Catch Modal-specific errors
            error_msg = str(e)
            if (
                "not found" in error_msg.lower()
                or "does not exist" in error_msg.lower()
            ):
                print("\n⚠️  Modal app 'ocean-data-processor' not found.")
                print(f"   Deploy it first: modal deploy {self.modal_app_path}")
                print("\n   To check deployed apps: modal app list")

                return {
                    "function_id": f"mock-{run_id}",
                    "status": "not_deployed",
                }
            else:
                # Re-raise other exceptions with full traceback
                print("\n   This is an unexpected error - see full traceback above")
                raise

    def logs(self, run_id: str, follow: bool = False) -> str:
        """Get logs for a processing run.

        Args:
            run_id: Processing run ID
            follow: If True, stream logs in real-time

        Returns:
            Log output
        """
        try:
            import subprocess

            # Use Modal CLI to get app logs
            # See: https://modal.com/docs/reference/cli/app#modal-app-logs
            print("📋 Fetching logs for ocean-data-processor...")

            cmd = ["modal", "app", "logs", "ocean-data-processor"]
            if follow:
                # Stream logs in real-time (not implemented yet)
                pass

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=30,
            )

            if result.returncode == 0:
                return result.stdout
            else:
                return f"⚠️  Error fetching logs:\n{result.stderr}"

        except FileNotFoundError:
            return (
                "⚠️  Modal CLI not found. Install it with: pip install modal\n"
                "   Or check if the app is deployed: modal app list"
            )
        except subprocess.TimeoutExpired:
            return "⚠️  Timeout while fetching logs"
        except Exception as e:
            return f"⚠️  Unable to fetch logs: {e}"

    def list_runs(self, limit: int = 20) -> List[Dict[str, Any]]:
        """List recent processing runs.

        Args:
            limit: Maximum number of runs to return

        Returns:
            List of run details
        """
        print("📋 Checking Modal apps...")
        print("\nTo see all Modal apps, run:")
        print("  modal app list")
        print("\nTo see logs for ocean-data-processor:")
        print("  modal app logs ocean-data-processor")
        print("\nNote: Run metadata should be stored in a database for production.")
        return []
