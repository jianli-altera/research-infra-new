"""Artifact management for downloading notebooks and files from Modal volumes and GCS.

This module provides functions for downloading notebooks and other artifacts
from remote Modal volumes and Google Cloud Storage to local directories.
"""

import os
import time
from pathlib import Path

from google.cloud import storage

from rl_env.envs.orchestrator_env.modal_volume import sandbox_volume

# GCS Configuration
GCS_BUCKET = "shortcut_bg_task"
GCP_PROJECT_ID = "Shortcut-Infra"

# GCS path prefixes
GCS_TASK_PREFIX = "benchmarks/ten_tests"
GCS_RESULT_PREFIX = "rlenv/test"


def download_notebook(
    task_id: str, run_id: str, local_dir: str | Path = "./downloads"
) -> str:
    """Download notebook files from Modal volume to local directory.

    Args:
        task_id: Task ID to download
        run_id: Run ID to download
        local_dir: Local directory to download to (default: ./downloads)

    Returns:
        Path to the downloaded notebook directory

    Raises:
        Exception: If download fails
    """
    notebook_dir = f"{task_id}/{run_id}/notebooks"

    # Create local directory if it doesn't exist
    local_path = os.path.join(str(local_dir), task_id, run_id, "notebooks")
    os.makedirs(local_path, exist_ok=True)

    # List files in the directory and download each one
    try:
        files = sandbox_volume.listdir(notebook_dir)
        for file_entry in files:
            # Get the actual file path from FileEntry
            file_path = file_entry.path

            # Extract filename from path
            filename = os.path.basename(file_path)

            # Read file content using read_file
            file_data = b""
            for chunk in sandbox_volume.read_file(file_path):
                file_data += chunk

            # Write to local file
            local_file_path = os.path.join(local_path, filename)
            with open(local_file_path, "wb") as f:
                f.write(file_data)

            print(f"✅ Downloaded: {filename}")

        return local_path
    except Exception as e:
        print(f"❌ Error downloading files: {e}")
        raise


def download_run_files(run_id: str, task_id: str, root: Path | str = "./downloads"):
    """Download run files from GCS to local directory.

    This downloads the input files (Initial.xlsx, golden_Final.xlsx) and output
    file (output.xlsx) from Google Cloud Storage for verification purposes.

    Args:
        run_id: Run ID to download
        task_id: Task ID to download
        root: Root directory for downloads (default: ./downloads)

    Returns:
        Path to the downloaded run directory

    Raises:
        Exception: If download fails or output file is not available after waiting
    """
    storage_client = storage.Client(project=GCP_PROJECT_ID)
    bucket = storage_client.bucket(GCS_BUCKET)

    # Create run directory structure
    root_path = Path(root)
    runs_dir = root_path / "runs"
    runs_dir.mkdir(exist_ok=True, parents=True)

    run_dir = runs_dir / run_id
    run_dir.mkdir(exist_ok=True)

    print("📥 Downloading run files from GCS...")
    print(f"   Task ID: {task_id}")
    print(f"   Run ID:  {run_id}")
    print(f"   Output:  {run_dir}")

    # Download input files
    print("   Downloading Initial.xlsx...")
    blob = bucket.blob(f"{GCS_TASK_PREFIX}/{task_id}/Initial.xlsx")
    blob.download_to_filename(run_dir / "Initial.xlsx")
    print("   ✅ Initial.xlsx")

    print("   Downloading golden_Final.xlsx...")
    blob = bucket.blob(f"{GCS_TASK_PREFIX}/{task_id}/golden_Final.xlsx")
    blob.download_to_filename(run_dir / "golden_Final.xlsx")
    print("   ✅ golden_Final.xlsx")

    # Download output file (wait for it to be available)
    print("   Waiting for output.xlsx...")
    blob = bucket.blob(f"{GCS_RESULT_PREFIX}/{task_id}/{run_id}/output.xlsx")

    # Wait up to 5 minutes for output file to be available
    for i in range(300):
        if blob.exists():
            break
        time.sleep(1)
    else:
        raise TimeoutError(
            f"Output file not available after 5 minutes: {GCS_RESULT_PREFIX}/{task_id}/{run_id}/output.xlsx"
        )

    blob.download_to_filename(run_dir / "output.xlsx")
    print("   ✅ output.xlsx")

    print(f"\n✅ Successfully downloaded run files to: {run_dir}")
    return str(run_dir)
