"""Manifest creation and management for Ocean.

Manifests are JSON Lines files that list the inputs for processing.
Each line contains metadata about a single input including URI, checksum, size, etc.
"""

import json
from pathlib import Path
from typing import Dict, Any, List, Optional, Union
from dataclasses import dataclass, asdict
from datetime import datetime
from decimal import Decimal
from fundamental_ocean.core.filesystem import OceanFilesystem


class DecimalEncoder(json.JSONEncoder):
    """JSON encoder that handles Decimal and datetime values."""

    def default(self, obj):
        if isinstance(obj, Decimal):
            return float(obj)
        if isinstance(obj, datetime):
            return obj.isoformat()
        return super().default(obj)


@dataclass
class ManifestEntry:
    """Single entry in a manifest file."""

    uri: str  # ocean:// or physical URI to input data
    sha256: str  # SHA256 checksum of the data
    bytes: int  # Size in bytes
    meta: Dict[str, Any]  # Additional metadata (task_id, trace_id, etc.)

    def to_json(self) -> str:
        """Convert to JSON string for manifest file."""
        return json.dumps(asdict(self), cls=DecimalEncoder)

    @classmethod
    def from_json(cls, json_str: str) -> "ManifestEntry":
        """Create from JSON string."""
        data = json.loads(json_str)
        return cls(**data)


@dataclass
class Manifest:
    """Collection of manifest entries with metadata."""

    run_id: str
    created_at: datetime
    entries: List[ManifestEntry]
    query: Optional[str] = None  # Query that generated this manifest
    sample_size: Optional[int] = None
    seed: Optional[int] = None
    dataset: Optional[str] = None
    split: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None
    uri: Optional[str] = None  # Where this manifest is saved

    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}

    @classmethod
    def create(
        cls, entries: List[ManifestEntry], run_id: Optional[str] = None, **kwargs
    ) -> "Manifest":
        """Create a new manifest."""
        if run_id is None:
            # Generate run ID from timestamp
            run_id = datetime.now().strftime("%Y-%m-%dT%H-%M-%SZ")

        return cls(run_id=run_id, created_at=datetime.now(), entries=entries, **kwargs)

    def save(self, path: Union[str, Path]) -> str:
        """Save manifest to JSON Lines file.

        The file format is:
        - First line: Manifest metadata
        - Subsequent lines: One entry per line

        Args:
            path: Local file path or ocean:// URI

        Returns:
            The path where the manifest was saved
        """
        # Store the URI
        self.uri = str(path)
        # Build manifest content
        lines = []

        # Write metadata as first line
        metadata = {
            "run_id": self.run_id,
            "created_at": self.created_at.isoformat(),
            "query": self.query,
            "sample_size": self.sample_size,
            "seed": self.seed,
            "dataset": self.dataset,
            "split": self.split,
            "metadata": self.metadata,
            "entry_count": len(self.entries),
        }
        lines.append(json.dumps(metadata, cls=DecimalEncoder))

        # Add entries
        for entry in self.entries:
            lines.append(entry.to_json())

        content = "\n".join(lines)

        # Save using appropriate method
        path_str = str(path)
        if path_str.startswith("ocean://"):
            # Use OceanFilesystem for ocean:// URIs
            fs = OceanFilesystem()
            fs.write_text(path_str, content)
        else:
            # Use regular file operations for local paths
            path = Path(path)
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "w") as f:
                f.write(content)

        return self.uri

    @classmethod
    def load(cls, path: Union[str, Path]) -> "Manifest":
        """Load manifest from JSON Lines file.

        Args:
            path: Local file path or ocean:// URI

        Returns:
            Loaded Manifest object
        """
        # Read content using appropriate method
        path_str = str(path)
        if path_str.startswith("ocean://"):
            # Use OceanFilesystem for ocean:// URIs
            fs = OceanFilesystem()
            content = fs.read_text(path_str)
            lines = content.strip().split("\n")
        else:
            # Use regular file operations for local paths
            path = Path(path)
            with open(path, "r") as f:
                lines = f.readlines()

        if not lines:
            raise ValueError("Empty manifest file")

        # Parse metadata from first line
        metadata = json.loads(lines[0])

        # Parse entries from remaining lines
        entries = []
        for line in lines[1:]:
            if line.strip():  # Skip empty lines
                entries.append(ManifestEntry.from_json(line))

        return cls(
            run_id=metadata["run_id"],
            created_at=datetime.fromisoformat(metadata["created_at"]),
            entries=entries,
            query=metadata.get("query"),
            sample_size=metadata.get("sample_size"),
            seed=metadata.get("seed"),
            dataset=metadata.get("dataset"),
            split=metadata.get("split"),
            metadata=metadata.get("metadata", {}),
            uri=str(path),  # Store the path it was loaded from
        )

    def filter_entries(self, predicate) -> "Manifest":
        """Create new manifest with filtered entries."""
        filtered_entries = [e for e in self.entries if predicate(e)]

        return Manifest(
            run_id=self.run_id + "-filtered",
            created_at=datetime.now(),
            entries=filtered_entries,
            query=self.query,
            sample_size=len(filtered_entries),
            seed=self.seed,
            dataset=self.dataset,
            split=self.split,
            metadata={**(self.metadata or {}), "parent_run_id": self.run_id},
        )

    def __len__(self) -> int:
        """Number of entries in manifest."""
        return len(self.entries)

    def __iter__(self):
        """Iterate over entries."""
        return iter(self.entries)

    def stats(self) -> Dict[str, Any]:
        """Calculate statistics about the manifest."""
        total_bytes = sum(e.bytes for e in self.entries)

        # Group by metadata fields
        task_ids = set()
        sources = set()

        for entry in self.entries:
            if "task_id" in entry.meta:
                task_ids.add(entry.meta["task_id"])
            if "source" in entry.meta:
                sources.add(entry.meta["source"])

        return {
            "entry_count": len(self.entries),
            "total_bytes": total_bytes,
            "total_mb": total_bytes / (1024 * 1024),
            "unique_tasks": len(task_ids),
            "sources": list(sources),
            "created_at": self.created_at.isoformat(),
            "run_id": self.run_id,
        }
