"""Filesystem utilities for Ocean, supporting ocean:// URIs with fsspec."""

import os
from typing import Any, Dict, Optional, Union, Tuple
from pathlib import Path
import fsspec  # type: ignore
from fsspec.core import url_to_fs  # type: ignore
from datetime import datetime
import gcsfs  # type: ignore

from fundamental_ocean.ocean.core.config import OceanConfig
from fundamental_ocean.migration.utils.gcs_utils import create_gcs_client


class OceanFilesystem:
    """Handles filesystem operations for ocean:// URIs."""

    def __init__(
        self, config: Optional[OceanConfig] = None, profile: Optional[str] = None
    ):
        """Initialize filesystem with Ocean configuration.

        Args:
            config: Ocean configuration (loads default if None)
            profile: Profile name to use
        """
        self.config = config or OceanConfig.load()
        self.profile = profile or self.config.default_profile
        self.profile_config = self.config.get_profile(self.profile)

    def resolve_uri(self, uri: str) -> str:
        """Resolve ocean:// URI to physical storage URI.

        Args:
            uri: Ocean URI or physical URI

        Returns:
            Physical storage URI (gs://, s3://, file://)
        """
        return self.config.resolve_uri(uri, self.profile)

    def get_fs(self, uri: str) -> Tuple[fsspec.AbstractFileSystem, str]:
        """Get filesystem and path for a URI.

        Args:
            uri: Ocean URI or physical URI

        Returns:
            Tuple of (filesystem, path)
        """
        physical_uri = self.resolve_uri(uri)

        # Special handling for GCS to use our authentication
        if physical_uri.startswith("gs://"):
            # Clear any cached filesystems to ensure we use our auth
            if hasattr(fsspec.filesystem, "_cache"):
                fsspec.filesystem._cache.clear()

            # Use our GCS client with proper authentication
            gcs_client = create_gcs_client()

            # Get the client's credentials
            credentials = gcs_client._credentials

            # Create gcsfs filesystem with our credentials
            # Note: gcsfs expects 'token' parameter for credentials
            fs = gcsfs.GCSFileSystem(
                token=credentials, requests_timeout=60, retry={"max_attempts": 3}
            )

            # Extract bucket and path from gs:// URI
            path = physical_uri[5:]  # Remove "gs://"

            return fs, path
        else:
            # Use default fsspec for other filesystems
            return url_to_fs(physical_uri)

    def exists(self, uri: str) -> bool:
        """Check if a file/directory exists.

        Args:
            uri: Ocean URI or physical URI

        Returns:
            True if exists
        """
        fs, path = self.get_fs(uri)
        return fs.exists(path)

    def makedirs(self, uri: str, exist_ok: bool = True):
        """Create directory and all parents.

        Args:
            uri: Ocean URI or physical URI
            exist_ok: If True, don't raise error if directory exists
        """
        fs, path = self.get_fs(uri)
        fs.makedirs(path, exist_ok=exist_ok)

    def open(self, uri: str, mode: str = "r", **kwargs):
        """Open a file for reading or writing.

        Args:
            uri: Ocean URI or physical URI
            mode: File mode ('r', 'w', 'rb', 'wb', etc.)
            **kwargs: Additional arguments for fsspec

        Returns:
            File-like object
        """
        fs, path = self.get_fs(uri)
        return fs.open(path, mode, **kwargs)

    def read_text(self, uri: str, encoding: str = "utf-8") -> str:
        """Read text from a file.

        Args:
            uri: Ocean URI or physical URI
            encoding: Text encoding

        Returns:
            File contents as string
        """
        with self.open(uri, "r", encoding=encoding) as f:
            return f.read()

    def write_text(self, uri: str, content: str, encoding: str = "utf-8"):
        """Write text to a file.

        Args:
            uri: Ocean URI or physical URI
            content: Text content to write
            encoding: Text encoding
        """
        # Ensure parent directory exists
        fs, path = self.get_fs(uri)
        parent = str(Path(path).parent)
        if parent and parent != ".":
            fs.makedirs(parent, exist_ok=True)

        with self.open(uri, "w", encoding=encoding) as f:
            f.write(content)

    def ls(
        self, uri: str, detail: bool = False
    ) -> Union[list, Dict[str, Dict[str, Any]]]:
        """List files in a directory.

        Args:
            uri: Ocean URI or physical URI
            detail: If True, return detailed info

        Returns:
            List of paths or dict of path -> info
        """
        fs, path = self.get_fs(uri)
        return fs.ls(path, detail=detail)

    def copy(self, src_uri: str, dst_uri: str, recursive: bool = False):
        """Copy file or directory.

        Args:
            src_uri: Source Ocean URI or physical URI
            dst_uri: Destination Ocean URI or physical URI
            recursive: If True, copy directories recursively
        """
        src_fs, src_path = self.get_fs(src_uri)
        dst_fs, dst_path = self.get_fs(dst_uri)

        if src_fs == dst_fs:
            # Same filesystem, use native copy
            src_fs.copy(src_path, dst_path, recursive=recursive)
        else:
            # Cross-filesystem copy
            if recursive and src_fs.isdir(src_path):
                # Copy directory recursively
                for root, dirs, files in src_fs.walk(src_path):
                    for file in files:
                        src_file = os.path.join(root, file)
                        rel_path = os.path.relpath(src_file, src_path)
                        dst_file = os.path.join(dst_path, rel_path)

                        # Ensure parent exists
                        dst_parent = str(Path(dst_file).parent)
                        dst_fs.makedirs(dst_parent, exist_ok=True)

                        # Copy file
                        with src_fs.open(src_file, "rb") as f:
                            with dst_fs.open(dst_file, "wb") as g:
                                g.write(f.read())
            else:
                # Copy single file
                with src_fs.open(src_path, "rb") as f:
                    with dst_fs.open(dst_path, "wb") as g:
                        g.write(f.read())

    def construct_uri(
        self,
        template: str,
        dataset: str,
        version: Optional[str] = None,
        split: Optional[str] = None,
        format: Optional[str] = None,
        **kwargs,
    ) -> str:
        """Construct an ocean:// URI using templates.

        Args:
            template: Template name (e.g., 'manifests', 'staging', 'curated')
            dataset: Dataset name
            version: Version string (defaults to timestamp)
            split: Data split (train/test/val)
            format: Data format (parquet/json/etc)
            **kwargs: Additional template variables

        Returns:
            Constructed ocean:// URI
        """
        # Get template from profile
        templates = self.profile_config.templates
        if template not in templates:
            raise ValueError(f"Unknown template: {template}")

        template_str = templates[template]

        # Set defaults
        if version is None:
            version = datetime.now().strftime("%Y%m%d_%H%M%S")

        # Build template variables
        vars = {
            "root": "",  # Root is handled by ocean:// prefix
            "project": dataset,
            "dataset": dataset,
            "version": version,
            "split": split or "",
            "format": format or "",
            "date": datetime.now().strftime("%Y-%m-%d"),
            **kwargs,
        }

        # Format template
        path = template_str.format(**vars)

        # Clean up double slashes and trailing slashes
        path = path.replace("//", "/").rstrip("/")

        return f"ocean:/{path}"
