"""Artifact management for downloading notebooks and files from Modal volumes and GCS.

This module provides functions for downloading notebooks and other artifacts
from remote Modal volumes and Google Cloud Storage to local directories.
"""

import os
import time
from pathlib import Path

from google.cloud import storage

from rl_env.envs.orchestrator_env.modal_volume import sandbox_volume
from tools.orchestrator_replay.constants import (
    GCP_PROJECT_ID,
    GCS_BUCKET,
    GCS_RESULT_PREFIX,
    GCS_TASK_PREFIX,
)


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
    runs_dir = root_path / task_id / run_id / "runs"
    runs_dir.mkdir(exist_ok=True, parents=True)

    print("📥 Downloading run files from GCS...")
    print(f"   Task ID: {task_id}")
    print(f"   Run ID:  {run_id}")
    print(f"   Output:  {runs_dir}")

    # List all files in the task directory and download Excel files with specific patterns
    print("   Listing files in GCS directory...")
    blobs = bucket.list_blobs(prefix=f"{GCS_TASK_PREFIX}/{task_id}/")
    
    downloaded_files = []
    for blob in blobs:
        filename = blob.name.split('/')[-1]  # Get just the filename
        
        # Check if it's an Excel file
        if filename.lower().endswith('.xlsx'):
            # Check for "init" pattern (case-insensitive)
            if 'init' in filename.lower():
                print(f"   Downloading {filename} as initial.xlsx...")
                blob.download_to_filename(runs_dir / "initial.xlsx")
                print("   ✅ initial.xlsx")
                downloaded_files.append("initial.xlsx")
            
            # Check for "gold" pattern (case-insensitive)
            elif 'gold' in filename.lower():
                print(f"   Downloading {filename} as golden.xlsx...")
                blob.download_to_filename(runs_dir / "golden.xlsx")
                print("   ✅ Golden.xlsx")
                downloaded_files.append("Golden.xlsx")
    
    if not downloaded_files:
        print("   ⚠️  No Excel files with 'init' or 'gold' patterns found")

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

    blob.download_to_filename(runs_dir / "output.xlsx")
    print("   ✅ output.xlsx")

    print(f"\n✅ Successfully downloaded run files to: {runs_dir}")
    return str(runs_dir)
