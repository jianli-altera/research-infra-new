"""Utility for downloading task files from GCS."""

import os
from pathlib import Path
from typing import Optional

from google.cloud import storage

from fundamental_ocean.config import get_gcs_bucket


def parse_gcs_uri(uri: str) -> tuple[str, str]:
    """Parse gs://bucket/path into (bucket, path)."""
    if not uri.startswith("gs://"):
        raise ValueError(f"Not a GCS URI: {uri}")

    parts = uri[5:].split("/", 1)
    bucket = parts[0]
    path = parts[1] if len(parts) > 1 else ""
    return bucket, path


def download_file(
    file_path: str,
    output_dir: Path,
    bucket_name: Optional[str] = None,
    verbose: bool = True,
) -> bool:
    """
    Download a file from GCS bucket path or full GCS URI to output directory.

    Args:
        file_path: File path (can be GCS URI, bucket path, or local path)
        output_dir: Directory to save the file
        bucket_name: GCS bucket name (optional, will use default if not provided)
        verbose: Whether to print download progress

    Returns:
        True if download succeeded, False otherwise
    """
    # Get filename from path
    filename = Path(file_path).name
    local_path = output_dir / filename

    try:
        # Check if it's a full GCS URI or a bucket path
        if file_path.startswith("gs://"):
            # Full GCS URI
            if verbose:
                print(f"  Downloading {file_path}")
            bucket, blob_path = parse_gcs_uri(file_path)
            client = storage.Client()
            bucket_obj = client.bucket(bucket)
            blob = bucket_obj.blob(blob_path)
            blob.download_to_filename(str(local_path))
            if verbose:
                print(f"  ✓ Downloaded {filename}")
            return True

        elif file_path.startswith("/"):
            # Path within GCS bucket (like /ten_tests/... or /data/benchmarks/...)
            # Use provided bucket_name or get default
            if not bucket_name:
                bucket_name = os.getenv("GCS_BUCKET", get_gcs_bucket())

            # Strip leading slash
            blob_path = file_path.lstrip("/")

            # Handle various path prefixes
            if blob_path.startswith("data/"):
                blob_path = blob_path[5:]  # Remove "data/" prefix

            # If path starts with ten_tests/, prepend benchmarks/
            if blob_path.startswith("ten_tests/"):
                blob_path = "benchmarks/" + blob_path

            if verbose:
                print(f"  Downloading gs://{bucket_name}/{blob_path}")
            client = storage.Client()
            bucket_obj = client.bucket(bucket_name)
            blob = bucket_obj.blob(blob_path)
            blob.download_to_filename(str(local_path))
            if verbose:
                print(f"  ✓ Downloaded {filename}")
            return True

        else:
            # Not a GCS path
            if verbose:
                print(f"  ✗ Skipping non-GCS path: {file_path}")
            return False

    except Exception as e:
        if verbose:
            print(f"  ✗ Failed to download {filename}: {e}")
        return False


def download_task_files(
    task_id: str,
    initial_files: Optional[list[str]],
    reference_files: Optional[list[str]],
    output_dir: Path,
    bucket_name: Optional[str] = None,
    verbose: bool = True,
) -> dict[str, list[str]]:
    """
    Download initial and reference files for a task.

    Args:
        task_id: Task ID for organizing files
        initial_files: List of paths to initial files
        reference_files: List of paths to reference/golden files
        output_dir: Base output directory
        bucket_name: GCS bucket name (optional)
        verbose: Whether to print download progress

    Returns:
        Dictionary with 'initial' and 'golden' keys containing lists of downloaded file paths
    """
    task_dir = output_dir / task_id
    task_dir.mkdir(parents=True, exist_ok=True)

    downloaded_files = {"initial": [], "golden": []}

    # Download initial files
    if initial_files:
        if verbose:
            plural = "s" if len(initial_files) > 1 else ""
            print(
                f"\nDownloading {len(initial_files)} initial file{plural} for {task_id}:"
            )
        initial_dir = task_dir / "initial"
        initial_dir.mkdir(exist_ok=True)
        for initial_file in initial_files:
            if download_file(initial_file, initial_dir, bucket_name, verbose):
                downloaded_files["initial"].append(
                    str(initial_dir / Path(initial_file).name)
                )

    # Download reference files (golden)
    if reference_files:
        if verbose:
            plural = "s" if len(reference_files) > 1 else ""
            print(
                f"\nDownloading {len(reference_files)} reference file{plural} for {task_id}:"
            )
        golden_dir = task_dir / "golden"
        golden_dir.mkdir(exist_ok=True)
        for reference_file in reference_files:
            if download_file(reference_file, golden_dir, bucket_name, verbose):
                downloaded_files["golden"].append(
                    str(golden_dir / Path(reference_file).name)
                )

    return downloaded_files
