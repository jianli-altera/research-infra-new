"""Processing interface for Ocean SDK (Layer 2)."""

from typing import Dict, Any, List, Optional

from fundamental_ocean.processing.modal_processor import ModalProcessor
from fundamental_ocean.core.config import OceanConfig
from fundamental_ocean.processing.manifest import Manifest
from fundamental_ocean.core.uri_resolver import resolve_ocean_uri
from fundamental_ocean.migration.utils.gcs_utils import create_gcs_client
from fundamental_ocean.migration.local.gcs import download_folder_from_gcs
import typer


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
        self.config = config
        self.profile = profile
        self.profile_config = config.get_profile(profile) if profile else None
        self.processor = ModalProcessor(config, profile)

    def submit(
        self,
        manifest: str,
        script: str,
        *,
        packages: Optional[List[str]] = None,
        env_vars: Optional[Dict[str, str]] = None,
        include_files: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Submit a processing job to Modal.

        Args:
            manifest: Manifest path to manifest file
            script: Path to processing script (must define process() function)
            packages: Additional pip packages to install
            env_vars: Environment variables for the job
            include_files: Additional files to include in the job

        Returns:
            Job info dict with:
                - run_id: Unique job ID
                - status: Job status
                - modal_function_id: Modal function call ID

        Example:
            job = ocean.process.submit(
                manifest=manifest,
                script="my_processor.py",
                packages=["pandas>=2.0.0"],
                env_vars={"API_KEY": "xxx"}
            )
            print(f"Job ID: {job['run_id']}")
        """
        # Handle manifest path vs object
        manifest_obj = Manifest.load(manifest)
        return self.processor.submit(
            manifest=manifest_obj,
            manifest_path=manifest,
            script=script,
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

    def retrieve(
        self,
        run_id: str,
        list_only: bool = False,
        output_dir: Optional[str] = None,
        dataset: Optional[str] = None,
        split: str = "train",
    ) -> Dict[str, Any]:
        """Retrieve the output of a processing job.

        Args:
            run_id: Job run ID
            list_only: If True, only list the files in the output directory
            output_dir: The directory to save the output to
            dataset: The dataset name
            split: The split name
        """
        # Infer GCS URI from run_id and dataset/split
        ocean_uri = f"ocean://staging/{dataset}/{split}/processed/{run_id}/"
        gcs_uri = resolve_ocean_uri(
            ocean_uri,
            store_scheme=self.profile_config.store.scheme,
            store_bucket=self.profile_config.store.bucket,
            store_root=self.profile_config.store.root,
        )

        if list_only:
            # List files in the output directory
            typer.echo(f"\n📋 Files in {gcs_uri}:\n")

            client = create_gcs_client()
            bucket_name = gcs_uri.split("/")[2]
            prefix = "/".join(gcs_uri.split("/")[3:])

            bucket = client.bucket(bucket_name)
            blobs = bucket.list_blobs(prefix=prefix)

            total_size = 0
            file_count = 0
            for blob in blobs:
                if not blob.name.endswith("/"):
                    size_mb = blob.size / (1024 * 1024) if blob.size else 0
                    typer.echo(f"  {blob.name.split('/')[-1]:50s} {size_mb:>10.2f} MB")
                    total_size += blob.size or 0
                    file_count += 1

            typer.echo(
                f"\n  Total: {file_count} files, {total_size / (1024 * 1024):.2f} MB"
            )
        else:
            # Download files
            local_dir = output_dir or f"./{run_id}"
            typer.echo(f"\n📥 Downloading from {gcs_uri}")
            typer.echo(f"   To: {local_dir}")

            download_folder_from_gcs(gcs_uri, local_dir)

            typer.echo(f"\n✓ Downloaded to {local_dir}")
