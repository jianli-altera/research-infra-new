#!/usr/bin/env python3
"""
GCS Folder Download Script
Downloads all files from a specific folder/prefix in Google Cloud Storage
"""

import sys
from pathlib import Path
from google.cloud.exceptions import NotFound  # type: ignore
from fundamental_ocean.migration.utils.gcs_utils import create_gcs_client


def download_folder_from_gcs(gcs_uri, local_destination):
    """
    Download all files from a GCS bucket folder to a local directory.

    Args:
        gcs_uri (str): GCS URI (e.g., 'gs://bucket/folder/subfolder/')
        local_destination (str): Local directory to save files
    """
    try:
        # Parse GCS URI
        if not gcs_uri.startswith("gs://"):
            raise ValueError(f"Invalid GCS URI: {gcs_uri}. Must start with 'gs://'")

        # Remove gs:// prefix and split into bucket and prefix
        uri_parts = gcs_uri[5:].rstrip("/").split("/", 1)
        bucket_name = uri_parts[0]
        folder_prefix = uri_parts[1] + "/" if len(uri_parts) > 1 else ""

        # Initialize the GCS client
        client = create_gcs_client()
        bucket = client.bucket(bucket_name)

        # Ensure local destination directory exists
        Path(local_destination).mkdir(parents=True, exist_ok=True)

        # List all blobs with the specified prefix
        blobs = bucket.list_blobs(prefix=folder_prefix)

        downloaded_count = 0
        total_size = 0

        print(f"Starting download from gs://{bucket_name}/{folder_prefix}")
        print(f"Local destination: {local_destination}")
        print("-" * 60)

        for blob in blobs:
            # Skip if it's just a folder marker (ends with /)
            if blob.name.endswith("/"):
                continue

            # Create the local file path, preserving folder structure
            relative_path = blob.name
            if folder_prefix and blob.name.startswith(folder_prefix):
                relative_path = blob.name[len(folder_prefix) :].lstrip("/")

            local_file_path = Path(local_destination) / relative_path

            # Create parent directories if they don't exist
            local_file_path.parent.mkdir(parents=True, exist_ok=True)

            try:
                print(f"Downloading: {blob.name} -> {local_file_path}")
                blob.download_to_filename(str(local_file_path))

                downloaded_count += 1
                total_size += blob.size or 0

                print(f"  ✓ Downloaded ({blob.size or 0:,} bytes)")

            except Exception as e:
                print(f"  ✗ Error downloading {blob.name}: {e}")
                continue

        print("-" * 60)
        print("Download complete!")
        print(f"Files downloaded: {downloaded_count}")
        print(f"Total size: {total_size:,} bytes ({total_size / 1024 / 1024:.2f} MB)")

        if downloaded_count == 0:
            print(
                f"⚠️  No files found with prefix '{folder_prefix}' in bucket '{bucket_name}'"
            )
            print("Please check:")
            print("  - Bucket name is correct")
            print("  - Folder path exists")
            print("  - You have proper permissions")

    except NotFound:
        print(f"❌ Error: Bucket '{bucket_name}' not found.")
        print("Please check the bucket name and your permissions.")
        sys.exit(1)

    except Exception as e:
        print(f"❌ Error: {e}")
        sys.exit(1)


def main():
    # Configuration - Update these values as needed
    GCS_URI = "gs://shortcut_bg_task/task/benchmark_20250905_173344_986a1a5c"
    LOCAL_DESTINATION = "./downloaded_data"  # Local folder to save files

    print("GCS Folder Download Script")
    print("=" * 40)
    print(f"GCS URI: {GCS_URI}")
    print(f"Destination: {LOCAL_DESTINATION}")
    print()

    download_folder_from_gcs(GCS_URI, LOCAL_DESTINATION)


if __name__ == "__main__":
    main()
