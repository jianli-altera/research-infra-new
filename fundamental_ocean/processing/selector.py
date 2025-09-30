"""Data selection and manifest creation.

This module handles querying the database and creating manifests for processing.
"""

import hashlib
import random
import sys
from typing import List, Optional

from fundamental_ocean.processing.manifest import Manifest, ManifestEntry
from fundamental_ocean.ocean.db.query import QueryCLI


class Selector:
    """Handles data selection and manifest creation."""

    def __init__(self, connection_string: str):
        """Initialize selector with database connection.

        Args:
            connection_string: PostgreSQL connection string
        """
        # Use QueryCLI for database operations
        self.query_cli = QueryCLI(connection_string)
        self._connected = False

    def connect(self):
        """Connect to the database."""
        if not self._connected:
            self.query_cli.connect()
            self._connected = True

    def disconnect(self):
        """Disconnect from database."""
        if self._connected:
            self.query_cli.disconnect()
            self._connected = False

    def __enter__(self):
        """Context manager entry."""
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.disconnect()

    def select_executions(
        self,
        filter: Optional[str] = None,
        where: Optional[str] = None,
        having: Optional[str] = None,
        select: Optional[str] = None,
        exclude: Optional[List[str]] = None,
        sample: Optional[int] = None,
        seed: Optional[int] = None,
        dataset: Optional[str] = None,
        split: Optional[str] = None,
        out_run_id: Optional[str] = None,
    ) -> Manifest:
        """Select executions from database and create manifest.

        Args:
            filter: Combined filter condition (parsed into WHERE/HAVING)
            where: Direct WHERE clause
            having: Direct HAVING clause
            select: Additional fields to select
            exclude: Fields to exclude from results
            sample: Number of records to sample
            seed: Random seed for sampling
            dataset: Dataset name for manifest
            split: Split name (train/test/val)
            out_run_id: Run ID for manifest

        Returns:
            Manifest object
        """
        self.connect()

        # Parse filter into WHERE/HAVING if provided
        if filter and not (where or having):
            try:
                result = self.query_cli.parse_filter_condition(filter)
                if isinstance(result, tuple) and len(result) == 2:
                    where, having = result
                else:
                    raise ValueError(
                        f"parse_filter_condition returned unexpected result: {result}"
                    )
            except Exception as e:
                print(f"❌ Error parsing filter condition: {e}", file=sys.stderr)
                print(f"   Filter: {filter}", file=sys.stderr)
                raise

        # Use QueryCLI to get execution data
        # Note: We get JSON format to have full nested data
        results = self.query_cli.query_executions(
            where_clause=where or "",
            having_clause=having or "",
            limit=None,  # We'll do sampling ourselves
            output_format="json",
            exclude_fields=exclude,
        )

        # Apply sampling if requested
        if sample and len(results) > sample:
            if seed is not None:
                random.seed(seed)
            results = random.sample(results, sample)

        # Convert to manifest entries
        entries = []
        for row in results:
            # Create URI for this execution
            # For now, use a simple scheme - in production this would resolve to actual data location
            source = row.get("source", "unknown")
            trace_id = row.get("trace_id")

            if not trace_id:
                continue  # Skip entries without trace_id

            # Get agent trace info from nested structure if available
            agent_trace = row.get("agent_trace", {})
            agent_trace_external_id = (
                agent_trace.get("trace_id") if agent_trace else None
            )

            if source == "langsmith" and agent_trace_external_id:
                uri = f"ocean://raw/langsmith/{agent_trace_external_id}.jsonl"
            elif source == "benchmark":
                uri = f"ocean://raw/benchmark/{row.get('benchmark_run_id', 'unknown')}/{trace_id}.json"
            else:
                uri = f"ocean://raw/{source}/{trace_id}.json"

            # Create metadata
            meta = {
                "trace_id": trace_id,
                "trace_type": row.get("trace_type"),
                "source": source,
                "task_id": row.get("task_id"),
                "benchmark_run_id": row.get("benchmark_run_id"),
                "agent_name": agent_trace.get("agent_name") if agent_trace else None,
                "model": agent_trace.get("model") if agent_trace else None,
                "code_execution_environment": row.get("code_execution_environment"),
                "started_at": row.get("started_at"),
                "duration_ms": row.get("duration_ms"),
                "avg_verification_score": row.get("avg_verification_score"),
            }

            # Remove None values
            meta = {k: v for k, v in meta.items() if v is not None}

            # Add custom selected fields
            if select:
                for field in select.split(","):
                    field = field.strip()
                    if field in row and field not in meta:
                        meta[field] = row[field]

            # Create entry (using placeholder checksum/size for now)
            entry = ManifestEntry(
                uri=uri,
                sha256=hashlib.sha256(trace_id.encode()).hexdigest(),  # Placeholder
                bytes=0,  # Would be actual file size
                meta=meta,
            )

            entries.append(entry)

        # Create manifest
        manifest = Manifest.create(
            entries=entries,
            run_id=out_run_id,
            query=filter or where,
            sample_size=sample,
            seed=seed,
            dataset=dataset,
            split=split,
            metadata={"selector": "executions", "total_results": len(results)},
        )

        return manifest

    def select_tasks(
        self,
        filter: Optional[str] = None,
        where: Optional[str] = None,
        having: Optional[str] = None,
        select: Optional[str] = None,
        sample: Optional[int] = None,
        seed: Optional[int] = None,
        dataset: Optional[str] = None,
        split: Optional[str] = None,
        out_run_id: Optional[str] = None,
    ) -> Manifest:
        """Select tasks from database and create manifest.

        Similar to select_executions but queries the tasks table.
        """
        self.connect()

        # Parse filter
        if filter and not (where or having):
            try:
                result = self.query_cli.parse_filter_condition(filter)
                if isinstance(result, tuple) and len(result) == 2:
                    where, having = result
                else:
                    raise ValueError(
                        f"parse_filter_condition returned unexpected result: {result}"
                    )
            except Exception as e:
                print(f"❌ Error parsing filter condition: {e}", file=sys.stderr)
                print(f"   Filter: {filter}", file=sys.stderr)
                raise

        # Use QueryCLI to get task data
        results = self.query_cli.query_tasks(
            where_clause=where or "",
            limit=None,  # We'll do sampling ourselves
        )

        # Apply sampling
        if sample and len(results) > sample:
            if seed is not None:
                random.seed(seed)
            results = random.sample(results, sample)

        # Convert to manifest entries
        entries = []
        for row in results:
            # Create URI for task data
            task_id = row.get("task_id")
            if not task_id:
                continue

            uri = f"ocean://raw/tasks/{task_id}.json"

            # Create metadata - handle the fact that QueryCLI returns dict objects
            meta = {
                "task_id": task_id,
                "description": row.get("description"),
                "source": row.get("source"),
                "tags": row.get("tags"),
                "split": row.get("split"),
                "created_at": row.get("created_at"),
            }

            # Remove None values
            meta = {k: v for k, v in meta.items() if v is not None}

            # Add custom selected fields
            if select:
                for field in select.split(","):
                    field = field.strip()
                    if field in row and field not in meta:
                        meta[field] = row[field]

            # Create entry
            entry = ManifestEntry(
                uri=uri,
                sha256=hashlib.sha256(task_id.encode()).hexdigest(),
                bytes=0,
                meta=meta,
            )

            entries.append(entry)

        # Create manifest
        manifest = Manifest.create(
            entries=entries,
            run_id=out_run_id,
            query=filter or where,
            sample_size=sample,
            seed=seed,
            dataset=dataset,
            split=split,
            metadata={"selector": "tasks", "total_results": len(results)},
        )

        return manifest
