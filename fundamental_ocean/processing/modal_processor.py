"""Modal-based processing for Ocean.

This module handles submitting and managing processing jobs on Modal.
"""

from pathlib import Path
from typing import Dict, Any, Optional, List
from datetime import datetime
import uuid
import json

from fundamental_ocean.processing.manifest import Manifest
from fundamental_ocean.core.config import OceanConfig
from fundamental_ocean.core.uri_resolver import resolve_ocean_uri

import fundamental_ocean.utils.modal_utils as modal_utils  # type: ignore
import modal  # Add this import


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

        # Job tracking file - store in user's home directory
        self.jobs_file = Path.home() / ".ocean" / "processing_jobs.json"
        self.jobs_file.parent.mkdir(exist_ok=True)

    def submit(
        self,
        manifest: Manifest,
        manifest_path: str,
        script: str,
        output_path: Optional[str] = None,
        packages: Optional[List[str]] = None,
        env_vars: Optional[Dict[str, str]] = None,
        include_files: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Submit a processing job using the clean v2 interface.

        This version uses the simplified process(dataset, output_path) interface.
        """
        # Generate run ID
        run_id = (
            f"proc_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}"
        )

        # Determine output path
        if not output_path:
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
                "submitted_at": datetime.now().isoformat(),
                "output_uri": output_uri,  # Physical path (gs://)
                "output_path": output_path,  # Ocean path (ocean://)
                "manifest_uri": manifest_uri,
                "script": str(script),
                "dataset_size": len(manifest),
            }

            # Save job info for tracking
            self._save_job(job_info)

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
        """Submit job to Modal app with clean interface."""
        try:
            print("🔍 Looking up Modal function 'ocean-data-processor::process'...")

            # Get reference to the function
            process_fn = modal.Function.from_name(
                "ocean-data-processor", "process"
            )

            print("✅ Found Modal function")

            # Submit the job
            call = process_fn.spawn(**job_params)

            print("✅ Modal job launched successfully!")
            print(f"   Function call ID: {call.object_id}")

            return {
                "function_id": call.object_id,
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
            if "not found" in str(e).lower():
                print("\n⚠️  Modal app 'ocean-data-processor' not found.")
                print("   Deploy it first: modal deploy modal_app.py")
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

        # Load jobs from tracking file
        jobs = self._load_jobs()

        # Sort by submitted_at descending
        sorted_jobs = sorted(
            jobs.values(), key=lambda x: x.get("submitted_at", ""), reverse=True
        )[:limit]

        return sorted_jobs

    def _save_job(self, job_info: Dict[str, Any]) -> None:
        """Save job information to tracking file."""
        jobs = self._load_jobs()
        jobs[job_info["run_id"]] = job_info

        with open(self.jobs_file, "w") as f:
            json.dump(jobs, f, indent=2)

    def _load_jobs(self) -> Dict[str, Dict[str, Any]]:
        """Load jobs from tracking file."""
        if not self.jobs_file.exists():
            return {}

        try:
            with open(self.jobs_file) as f:
                return json.load(f)
        except:
            return {}

    def get_job_status(self, run_id: str) -> Dict[str, Any]:
        """Get status of a specific job using Modal's API."""
        jobs = self._load_jobs()

        if run_id not in jobs:
            return {"error": f"Job {run_id} not found"}

        job = jobs[run_id]
        function_id = job.get("modal_function_id")

        if not function_id:
            return job

        try:
            # Get the function call object from Modal
            from fundamental_ocean.utils.modal_utils import FunctionCall

            call = FunctionCall.from_id(function_id)

            # Get the current status
            # Note: Modal doesn't provide a direct status method, but we can try to get the result
            # which will tell us if it's done or still running
            try:
                # Try to get result with a very short timeout
                # If it's ready, this returns immediately
                # If not ready, it raises TimeoutError
                result = call.get(timeout=0.1)
                job["status"] = "completed"
                job["result"] = result
            except TimeoutError:
                job["status"] = "running"
            except Exception as e:
                job["status"] = "failed"
                job["error"] = str(e)

            # Update saved job info
            self._save_job(job)

            return job

        except Exception as e:
            return {
                **job,
                "status": "unknown",
                "error": f"Failed to get status from Modal: {e}",
            }

    def get_output(self, run_id: str) -> Dict[str, Any]:
        """Get information about job output location."""
        jobs = self._load_jobs()

        if run_id not in jobs:
            return {"error": f"Job {run_id} not found"}

        job = jobs[run_id]

        return {
            "run_id": run_id,
            "status": job.get("status", "unknown"),
            "output_uri": job.get("output_uri"),  # gs:// path
            "output_path": job.get("output_path"),  # ocean:// path
            "download_command": f"gsutil -m cp -r {job.get('output_uri')} ./",
            "list_command": f"gsutil ls -la {job.get('output_uri')}",
        }
