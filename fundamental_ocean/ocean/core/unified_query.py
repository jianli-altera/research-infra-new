"""Unified query handler for both ocean db and ocean select commands.

This module provides a single interface for querying data that can either
display results (ocean db) or create manifests (ocean select).
"""

import random
import hashlib
from typing import List, Dict, Any, Optional, Literal

from fundamental_ocean.ocean.db.query import QueryCLI
from fundamental_ocean.processing.manifest import Manifest, ManifestEntry


class UnifiedQueryHandler:
    """Handles all queries for both display and manifest creation."""

    def __init__(self, connection_string: str):
        """Initialize with database connection."""
        self.query_cli = QueryCLI(connection_string)
        self._connected = False

    def connect(self):
        """Connect to database."""
        if not self._connected:
            self.query_cli.connect()
            self._connected = True

    def disconnect(self):
        """Disconnect from database."""
        if self._connected:
            self.query_cli.disconnect()
            self._connected = False

    def execute(
        self,
        mode: Literal["display", "manifest"],
        query_type: str,
        # Common query parameters
        filter: Optional[str] = None,
        where: Optional[str] = None,
        having: Optional[str] = None,
        limit: Optional[int] = None,
        exclude_fields: Optional[List[str]] = None,
        # Display-specific
        output_format: str = "table",
        # Manifest-specific
        dataset: Optional[str] = None,
        split: str = "train",
        sample: Optional[int] = None,
        seed: Optional[int] = None,
        out_run_id: Optional[str] = None,
        # Type-specific parameters
        raw_query: Optional[str] = None,
        alias_name: Optional[str] = None,
        alias_params: Optional[Dict[str, Any]] = None,
        **kwargs,
    ):
        """Execute query in either display or manifest mode.

        Args:
            mode: "display" for ocean db, "manifest" for ocean select
            query_type: Type of query (executions, tasks, verifications, raw, alias)
            ... other parameters based on mode and query type

        Returns:
            For display mode: Formatted output string
            For manifest mode: Manifest object
        """
        self.connect()

        # Get results using the unified query method
        results = self.query_cli.query_generic(
            query_type=query_type,
            filter=filter,
            where=where,
            having=having,
            params=(),
            limit=limit if mode == "display" else None,  # Only limit for display
            exclude_fields=exclude_fields,
            output_format="json" if mode == "manifest" else output_format,
            raw_query=raw_query,
            alias_name=alias_name,
            alias_params=alias_params,
        )

        if mode == "display":
            # Format and return for display
            output = self.query_cli.format_output(results, output_format)
            # Print summary
            self.query_cli.print_query_summary(
                query_type,
                results,
                filter_condition=filter or where or raw_query or "",
                limit=limit,
                exclude_fields=exclude_fields,
            )
            return output

        else:  # mode == "manifest"
            # Apply sampling for manifest creation
            if sample and len(results) > sample:
                if seed is not None:
                    random.seed(seed)
                results = random.sample(results, sample)

            # Convert to manifest entries
            entries = self._create_manifest_entries(query_type, results)

            # Build query description
            query_desc = (
                filter or where or raw_query or f"{alias_name} {alias_params or {}}"
            )

            # Create and return manifest
            return Manifest.create(
                entries=entries,
                run_id=out_run_id,
                query=query_desc,
                sample_size=sample,
                seed=seed,
                dataset=dataset,
                split=split,
                metadata={
                    "selector": query_type,
                    "total_results": len(results),
                    "query_params": {
                        "filter": filter,
                        "where": where,
                        "having": having,
                        "exclude_fields": exclude_fields,
                        "raw_query": raw_query,
                        "alias_name": alias_name,
                        "alias_params": alias_params,
                        **kwargs,
                    },
                },
            )

    def _create_manifest_entries(
        self, query_type: str, results: List[Dict[str, Any]]
    ) -> List[ManifestEntry]:
        """Convert query results to manifest entries based on type."""
        entries = []

        for row in results:
            # Determine URI and metadata based on query type
            if query_type == "executions":
                trace_id = row.get("trace_id")
                if not trace_id:
                    continue

                uri = f"db://traces/{trace_id}"
                agent_trace = row.get("agent_trace", {})

                meta = {
                    "trace_id": trace_id,
                    "trace_type": row.get("trace_type"),
                    "source": row.get("source", "unknown"),
                    "task_id": row.get("task_id"),
                    "benchmark_run_id": row.get("benchmark_run_id"),
                    "agent_name": agent_trace.get("agent_name")
                    if agent_trace
                    else None,
                    "model": agent_trace.get("model") if agent_trace else None,
                    "code_execution_environment": row.get("code_execution_environment"),
                    "started_at": row.get("started_at"),
                    "duration_ms": row.get("duration_ms"),
                    "avg_verification_score": row.get("avg_verification_score"),
                }

            elif query_type == "tasks":
                task_id = row.get("task_id")
                if not task_id:
                    continue

                uri = f"db://tasks/{task_id}"
                meta = {
                    "task_id": task_id,
                    "description": row.get("description"),
                    "source": row.get("source"),
                    "tags": row.get("tags"),
                    "split": row.get("split"),
                    "created_at": row.get("created_at"),
                }

            elif query_type == "verifications":
                verification_id = row.get("verification_id")
                if not verification_id:
                    continue

                uri = f"db://verifications/{verification_id}"
                meta = {
                    "verification_id": verification_id,
                    "trace_id": row.get("trace_id"),
                    "task_id": row.get("task_id"),
                    "score": row.get("score"),
                    "type": row.get("type"),
                    "verifier_agent_id": row.get("verifier_agent_id"),
                    "created_at": row.get("created_at"),
                }

            elif query_type in ["raw", "alias"]:
                # Try to detect entity type from ID fields
                if "trace_id" in row:
                    uri = f"db://traces/{row['trace_id']}"
                elif "task_id" in row and "verification_id" not in row:
                    uri = f"db://tasks/{row['task_id']}"
                elif "verification_id" in row:
                    uri = f"db://verifications/{row['verification_id']}"
                else:
                    # Generic fallback
                    for key, value in row.items():
                        if key.endswith("_id") and value:
                            uri = f"db://raw/{value}"
                            break
                    else:
                        continue  # Skip if no ID found

                meta = row  # Include all fields for raw queries

            else:
                raise ValueError(f"Unknown query type: {query_type}")

            # Remove None values from metadata
            meta = {k: v for k, v in meta.items() if v is not None}

            # Create entry
            entry = ManifestEntry(
                uri=uri,
                sha256=hashlib.sha256(str(row).encode()).hexdigest(),
                bytes=0,  # Placeholder
                meta=meta,
            )
            entries.append(entry)

        return entries
