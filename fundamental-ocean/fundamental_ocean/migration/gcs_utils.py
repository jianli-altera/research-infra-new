#!/usr/bin/env python3
"""
GCS utility functions for reading benchmark data.
"""

import json
import os
import sys
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv  # type: ignore
from google.cloud import storage  # type: ignore
from google.cloud.exceptions import NotFound  # type: ignore
from google.oauth2 import service_account  # type: ignore

load_dotenv()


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


@lru_cache(maxsize=1)
def create_gcs_client() -> storage.Client:
    """Create a GCS storage client with appropriate credentials.

    This function checks for GCS_CREDENTIALS_JSON environment variable first,
    which should contain a JSON string with service account credentials.
    If not found, falls back to default authentication methods:
    - GOOGLE_APPLICATION_CREDENTIALS environment variable
    - Application Default Credentials (ADC)

    Note: This function is cached using lru_cache to avoid creating multiple
    client instances. The same client instance will be reused across all calls.
    To clear the cache (e.g., after changing environment variables), use
    create_gcs_client.cache_clear()

    Returns:
        storage.Client: Configured GCS storage client
    """
    # Check for GCS_CREDENTIALS_JSON environment variable
    creds_json = os.getenv("GCS_CREDENTIALS_JSON", "")
    if not creds_json:
        creds_json = os.getenv("GCP_CREDENTIALS_JSON", "")
    if not creds_json:
        raise Exception("no google credentials json found")

    if creds_json:
        try:
            # Parse the JSON string
            creds_dict = json.loads(creds_json)
            if isinstance(creds_dict, str):
                creds_dict = json.loads(creds_dict)

            # Create credentials from the service account info
            credentials = service_account.Credentials.from_service_account_info(
                creds_dict
            )

            return storage.Client(credentials=credentials)
        except json.JSONDecodeError as e:
            print(f"⚠️ Failed to parse GCS_CREDENTIALS_JSON: {e}")
            print("Falling back to default authentication...")
        except Exception as e:
            print(f"⚠️ Failed to create credentials from GCS_CREDENTIALS_JSON: {e}")
            print("Falling back to default authentication...")

    # Fall back to default authentication (GOOGLE_APPLICATION_CREDENTIALS or ADC)
    # Note: Removed print statement that was corrupting JSON output to stdout
    # If debugging is needed, use: print("...", file=sys.stderr)
    return storage.Client()
