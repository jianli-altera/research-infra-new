"""Processing interface for Ocean SDK (Layer 2)."""

from typing import Dict, Any, List, Optional

from fundamental_ocean.processing.manifest import Manifest
from fundamental_ocean.processing.modal_processor import ModalProcessor
from fundamental_ocean.core.config import OceanConfig


class ProcessInterface:
    """Interface for submitting and managing processing jobs.

    This is part of the Ocean SDK - provides methods for processing data
    using Modal.
    """

    def __init__(self, config: OceanConfig, profile: Optional[str] = None):
        """Initialize processing interface.

        Args:
            config: Ocean configuration
            profile: Profile name
        """
        self.processor = ModalProcessor(config, profile)

    def submit(
        self,
        manifest: Manifest,
        script: str,
        *,
        output_path: Optional[str] = None,
        packages: Optional[List[str]] = None,
        env_vars: Optional[Dict[str, str]] = None,
        include_files: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Submit a processing job to Modal.

        Args:
            manifest: Manifest object or path to manifest file
            script: Path to processing script (must define process() function)
            output_path: Output location (ocean:// or gs:// URI, auto-generated if not provided)
            packages: Additional pip packages to install
            env_vars: Environment variables for the job
            include_files: Additional files to include in the job

        Returns:
            Job info dict with:
                - run_id: Unique job ID
                - status: Job status
                - output_path: Where results will be saved
                - modal_function_id: Modal function call ID

        Example:
            job = ocean.process.submit(
                manifest=manifest,
                script="my_processor.py",
                output_path="ocean://staging/my-dataset/train/processed/",
                packages=["pandas>=2.0.0"],
                env_vars={"API_KEY": "xxx"}
            )
            print(f"Job ID: {job['run_id']}")
        """
        # Handle manifest path vs object
        if isinstance(manifest, str):
            manifest_path = manifest
            manifest_obj = Manifest.load(manifest)
        else:
            manifest_obj = manifest
            # Save manifest if not already saved
            manifest_path = manifest_obj.uri or manifest_obj.save()

        return self.processor.submit(
            manifest=manifest_obj,
            manifest_path=manifest_path,
            script=script,
            output_path=output_path,
            packages=packages,
            env_vars=env_vars,
            include_files=include_files,
        )

    def status(self, run_id: str) -> Dict[str, Any]:
        """Get status of a processing job.

        Args:
            run_id: Job run ID

        Returns:
            Job status dict with:
                - run_id: Job ID
                - status: "submitted", "running", "completed", "failed"
                - output_path: Output location
                - Other job metadata

        Example:
            status = ocean.process.status("proc_20251003_123456_abc123")
            print(f"Status: {status['status']}")
        """
        return self.processor.get_job_status(run_id)

    def logs(self, run_id: Optional[str] = None, follow: bool = False) -> str:
        """Get logs for a processing job.

        Args:
            run_id: Job run ID (if None, shows all app logs)
            follow: If True, stream logs in real-time

        Returns:
            Log output as string

        Example:
            logs = ocean.process.logs("proc_20251003_123456_abc123")
            print(logs)
        """
        return self.processor.logs(run_id, follow=follow)

    def list(self, limit: int = 20) -> List[Dict[str, Any]]:
        """List recent processing jobs.

        Args:
            limit: Maximum number of jobs to return

        Returns:
            List of job info dicts

        Example:
            jobs = ocean.process.list(limit=10)
            for job in jobs:
                print(f"{job['run_id']}: {job['status']}")
        """
        return self.processor.list_runs(limit=limit)

    def output(self, run_id: str) -> Dict[str, Any]:
        """Get output location and download info for a job.

        Args:
            run_id: Job run ID

        Returns:
            Output info dict with URIs and download commands

        Example:
            output = ocean.process.output("proc_20251003_123456_abc123")
            print(f"Output: {output['output_path']}")
            print(f"Download: {output['download_command']}")
        """
        return self.processor.get_output(run_id)
