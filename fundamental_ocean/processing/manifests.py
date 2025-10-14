"""Manifest creation interface for Ocean SDK."""

import random
from typing import Optional

from fundamental_ocean.processing.manifest import Manifest
from fundamental_ocean.db.executions import ExecutionQueries
from fundamental_ocean.db.tasks import TaskQueries
from fundamental_ocean.db.verifications import VerificationQueries
from fundamental_ocean.cli.manifest_utils import (
    create_entries_from_executions,
    create_entries_from_tasks,
    create_entries_from_verifications,
    create_entries_from_raw,
)


class ManifestInterface:
    """Interface for creating manifests from query results."""

    def __init__(
        self,
        executions: ExecutionQueries,
        tasks: TaskQueries,
        verifications: VerificationQueries,
        db,
    ):
        """Initialize manifest interface.

        Args:
            executions: ExecutionQueries instance
            tasks: TaskQueries instance
            verifications: VerificationQueries instance
            db: Database instance for raw queries
        """
        self.executions = executions
        self.tasks = tasks
        self.verifications = verifications
        self.db = db

    def from_executions(
        self,
        dataset: str,
        *,
        benchmark_run_id: Optional[str] = None,
        task_id: Optional[str] = None,
        agent_name: Optional[str] = None,
        code_execution_environment: Optional[str] = None,
        min_score: Optional[float] = None,
        filter: Optional[str] = None,
        limit: Optional[int] = None,
        split: str = "train",
        sample: Optional[int] = None,
        seed: Optional[int] = None,
        run_id: Optional[str] = None,
    ) -> str:
        """Create manifest from execution query.

        Args:
            dataset: Dataset name
            All other args: Same as ocean.executions.query()
            split: Data split (default: "train")
            sample: Sample N items randomly
            seed: Random seed for sampling
            run_id: Custom run ID (auto-generated if not provided)

        Returns:
            Manifest URI (ocean://...)

        Example:
            manifest_uri = ocean.manifests.from_executions(
                dataset="my-data",
                benchmark_run_id="abc123",
                min_score=8.0,
                sample=100
            )
        """
        # Query data
        # WARNING: This calls executions.query() which has performance issues with 20k+ rows
        # The query method does GROUP BY on 20+ columns and ORDER BY avg_verification_score
        # which causes timeouts on large datasets.
        # TODO: Consider using a different approach like:
        #   1. Create a new list_executions() method without GROUP BY
        #   2. Use raw SQL for simple listings
        #   3. Implement pagination for large result sets
        results = self.executions.query(
            benchmark_run_id=benchmark_run_id,
            task_id=task_id,
            agent_name=agent_name,
            code_execution_environment=code_execution_environment,
            min_score=min_score,
            filter=filter,
            limit=limit,
        )

        if not results:
            raise ValueError("No results found matching criteria")

        # Apply sampling
        if sample and len(results) > sample:
            if seed is not None:
                random.seed(seed)
            results = random.sample(results, sample)

        # Convert to entries
        entries = create_entries_from_executions(results)

        # Build query description
        query_parts = []
        if benchmark_run_id:
            query_parts.append(f"benchmark_run_id={benchmark_run_id}")
        if min_score:
            query_parts.append(f"min_score={min_score}")
        if filter:
            query_parts.append(f"filter={filter}")
        query_desc = " AND ".join(query_parts) if query_parts else "all executions"

        # Create manifest
        manifest = Manifest.create(
            entries=entries,
            run_id=run_id,
            query=query_desc,
            sample_size=sample,
            seed=seed,
            dataset=dataset,
            split=split,
            metadata={
                "selector": "executions",
                "total_results": len(results),
                "query_params": {
                    "benchmark_run_id": benchmark_run_id,
                    "task_id": task_id,
                    "agent_name": agent_name,
                    "code_execution_environment": code_execution_environment,
                    "min_score": min_score,
                    "filter": filter,
                    "limit": limit,
                },
            },
        )

        # Save to default location
        manifest_path = (
            f"ocean://staging/{dataset}/{split}/manifests/{manifest.run_id}.jsonl"
        )
        manifest.save(manifest_path)

        return manifest_path

    def from_tasks(
        self,
        dataset: str,
        *,
        task_id: Optional[str] = None,
        source: Optional[str] = None,
        split: str = "train",
        filter: Optional[str] = None,
        limit: Optional[int] = None,
        sample: Optional[int] = None,
        seed: Optional[int] = None,
        run_id: Optional[str] = None,
    ) -> str:
        """Create manifest from task query.

        Returns:
            Manifest URI
        """
        results = self.tasks.query(
            task_id=task_id,
            source=source,
            split=split,
            filter=filter,
            limit=limit,
        )

        if not results:
            raise ValueError("No results found matching criteria")

        if sample and len(results) > sample:
            if seed is not None:
                random.seed(seed)
            results = random.sample(results, sample)

        entries = create_entries_from_tasks(results)

        query_parts = []
        if task_id:
            query_parts.append(f"task_id={task_id}")
        if source:
            query_parts.append(f"source={source}")
        if filter:
            query_parts.append(f"filter={filter}")
        query_desc = " AND ".join(query_parts) if query_parts else "all tasks"

        manifest = Manifest.create(
            entries=entries,
            run_id=run_id,
            query=query_desc,
            sample_size=sample,
            seed=seed,
            dataset=dataset,
            split=split,
            metadata={
                "selector": "tasks",
                "total_results": len(results),
                "query_params": {
                    "task_id": task_id,
                    "source": source,
                    "split": split,
                    "filter": filter,
                    "limit": limit,
                },
            },
        )

        manifest_path = (
            f"ocean://staging/{dataset}/{split}/manifests/{manifest.run_id}.jsonl"
        )
        manifest.save(manifest_path)

        return manifest_path

    def from_verifications(
        self,
        dataset: str,
        *,
        trace_id: Optional[str] = None,
        task_id: Optional[str] = None,
        benchmark_run_id: Optional[str] = None,
        min_score: Optional[float] = None,
        filter: Optional[str] = None,
        limit: Optional[int] = None,
        split: str = "train",
        sample: Optional[int] = None,
        seed: Optional[int] = None,
        run_id: Optional[str] = None,
    ) -> str:
        """Create manifest from verification query.

        Returns:
            Manifest URI
        """
        results = self.verifications.query(
            trace_id=trace_id,
            task_id=task_id,
            benchmark_run_id=benchmark_run_id,
            min_score=min_score,
            filter=filter,
            limit=limit,
        )

        if not results:
            raise ValueError("No results found matching criteria")

        if sample and len(results) > sample:
            if seed is not None:
                random.seed(seed)
            results = random.sample(results, sample)

        entries = create_entries_from_verifications(results)

        query_parts = []
        if benchmark_run_id:
            query_parts.append(f"benchmark_run_id={benchmark_run_id}")
        if min_score:
            query_parts.append(f"min_score={min_score}")
        if filter:
            query_parts.append(f"filter={filter}")
        query_desc = " AND ".join(query_parts) if query_parts else "all verifications"

        manifest = Manifest.create(
            entries=entries,
            run_id=run_id,
            query=query_desc,
            sample_size=sample,
            seed=seed,
            dataset=dataset,
            split=split,
            metadata={
                "selector": "verifications",
                "total_results": len(results),
                "query_params": {
                    "trace_id": trace_id,
                    "task_id": task_id,
                    "benchmark_run_id": benchmark_run_id,
                    "min_score": min_score,
                    "filter": filter,
                    "limit": limit,
                },
            },
        )

        manifest_path = (
            f"ocean://staging/{dataset}/{split}/manifests/{manifest.run_id}.jsonl"
        )
        manifest.save(manifest_path)

        return manifest_path

    def from_raw(
        self,
        query: str,
        dataset: str,
        *,
        split: str = "train",
        sample: Optional[int] = None,
        seed: Optional[int] = None,
        run_id: Optional[str] = None,
    ) -> str:
        """Create manifest from raw SQL query.

        Returns:
            Manifest URI
        """
        results = self.db.execute(query)

        if not results:
            raise ValueError("No results found")

        if sample and len(results) > sample:
            if seed is not None:
                random.seed(seed)
            results = random.sample(results, sample)

        entries = create_entries_from_raw(results)

        manifest = Manifest.create(
            entries=entries,
            run_id=run_id,
            query=query,
            sample_size=sample,
            seed=seed,
            dataset=dataset,
            split=split,
            metadata={
                "selector": "raw",
                "total_results": len(results),
                "query_params": {
                    "raw_query": query,
                },
            },
        )

        manifest_path = (
            f"ocean://staging/{dataset}/{split}/manifests/{manifest.run_id}.jsonl"
        )
        manifest.save(manifest_path)

        return manifest_path

