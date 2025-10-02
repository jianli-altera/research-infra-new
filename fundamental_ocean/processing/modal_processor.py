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

import modal  # type: ignore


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

            return {
                "run_id": run_id,
                "status": "submitted",
                "modal_function_id": result.get("function_id"),
                "submitted_at": datetime.now().isoformat(),
                "output_uri": output_path,
            }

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
            process_fn = modal.Function.from_name("ocean-data-processor", "process")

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
        print("\nNote: Run metadata should be stored in a database for production.")
        return []
