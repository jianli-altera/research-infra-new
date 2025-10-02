"""
URI resolution utilities for Ocean.

This module provides standalone functions for resolving ocean:// URIs to physical
storage URIs (gs://, s3://, etc.). These utilities can be used anywhere, including
in Modal functions where the full OceanConfig may not be available.
"""

from typing import Optional, Dict


def resolve_ocean_uri(
    ocean_uri: str,
    store_scheme: str = "gcs",
    store_bucket: Optional[str] = None,
    store_root: str = "/",
) -> str:
    """
    Resolve an ocean:// URI to a physical storage URI.

    Args:
        ocean_uri: Logical URI like ocean://staging/dataset/train/manifests/run.jsonl
        store_scheme: Storage backend (gcs, s3, or file)
        store_bucket: Bucket name for cloud storage
        store_root: Root path in the storage backend

    Returns:
        Physical URI like gs://bucket/staging/dataset/train/manifests/run.jsonl

    Examples:
        >>> resolve_ocean_uri("ocean://staging/data/train/manifest.jsonl", "gcs", "my-bucket")
        'gs://my-bucket/staging/data/train/manifest.jsonl'

        >>> resolve_ocean_uri("gs://bucket/path/file.json", "gcs", "my-bucket")
        'gs://bucket/path/file.json'  # Already physical, returns as-is
    """
    # If not an ocean:// URI, return as-is
    if not ocean_uri.startswith("ocean://"):
        return ocean_uri

    # Strip ocean:// prefix
    path = ocean_uri[8:]  # Remove "ocean://"

    # Ensure path starts with /
    if not path.startswith("/"):
        path = "/" + path

    # Combine with root
    if store_root != "/":
        full_path = store_root.rstrip("/") + path
    else:
        full_path = path

    # Build physical URI based on scheme
    if store_scheme == "gcs":
        if not store_bucket:
            raise ValueError("store_bucket required for GCS storage")
        return f"gs://{store_bucket}{full_path}"
    elif store_scheme == "s3":
        if not store_bucket:
            raise ValueError("store_bucket required for S3 storage")
        return f"s3://{store_bucket}{full_path}"
    elif store_scheme == "file":
        return f"file://{full_path}"
    else:
        raise ValueError(f"Unknown storage scheme: {store_scheme}")


def resolve_ocean_uri_from_config(ocean_uri: str, config_dict: Dict) -> str:
    """
    Resolve ocean:// URI using a config dictionary.

    This is useful in Modal where you can't import the full OceanConfig class
    but can pass configuration as a dict.

    Args:
        ocean_uri: Logical URI
        config_dict: Dict with keys: scheme, bucket, root

    Returns:
        Physical URI

    Example:
        config = {
            "scheme": "gcs",
            "bucket": "my-bucket",
            "root": "/"
        }
        resolve_ocean_uri_from_config("ocean://staging/data.jsonl", config)
    """
    return resolve_ocean_uri(
        ocean_uri,
        store_scheme=config_dict.get("scheme", "gcs"),
        store_bucket=config_dict.get("bucket"),
        store_root=config_dict.get("root", "/"),
    )


def parse_ocean_uri(ocean_uri: str) -> Dict[str, str]:
    """
    Parse an ocean:// URI into its components.

    Args:
        ocean_uri: URI like ocean://staging/dataset/train/manifests/run.jsonl

    Returns:
        Dict with parsed components

    Example:
        >>> parse_ocean_uri("ocean://staging/mydata/train/manifests/run.jsonl")
        {
            'area': 'staging',
            'dataset': 'mydata',
            'split': 'train',
            'type': 'manifests',
            'filename': 'run.jsonl',
            'path': 'staging/mydata/train/manifests/run.jsonl'
        }
    """
    if not ocean_uri.startswith("ocean://"):
        raise ValueError(f"Not an ocean:// URI: {ocean_uri}")

    # Strip ocean:// prefix
    path = ocean_uri[8:].lstrip("/")
    parts = path.split("/")

    result = {"path": path}

    # Try to parse common patterns
    if len(parts) >= 1:
        result["area"] = parts[0]  # staging, curated, raw
    if len(parts) >= 2:
        result["dataset"] = parts[1]
    if len(parts) >= 3:
        result["split"] = parts[2]
    if len(parts) >= 4:
        result["type"] = parts[3]  # manifests, processed, etc.
    if len(parts) >= 5:
        result["filename"] = parts[-1]

    return result
