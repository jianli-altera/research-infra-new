"""Benchmark run database queries."""

import json
from datetime import datetime
from typing import List, Optional

from fundamental_ocean.db.database import Database
from fundamental_ocean.models import (
    BenchmarkRun,
    BenchmarkRunResponse,
    BenchmarkRunStatusType,
)


class BenchmarkRunQueries:
    """Database queries for benchmark runs."""

    def __init__(self, database: Database):
        self.db = database

    def get_by_id(self, benchmark_run_id: str) -> Optional[BenchmarkRun]:
        """Get a benchmark run by ID."""
        query = """
        SELECT 
            run_id,
            task_runs,
            agent_server_url,
            description,
            agent_commit_id,
            api_url,
            created_at,
            updated_at,
            metadata,
            status,
            status_by_execution_id
        FROM ocean_benchmark_runs 
        WHERE run_id = %s
        """

        result = self.db.execute(query, (benchmark_run_id,))
        if not result:
            return None

        row = result[0]
        return BenchmarkRun(
            benchmark_run_id=row["run_id"],
            task_runs=row["task_runs"]
            if isinstance(row["task_runs"], dict)
            else json.loads(row["task_runs"])
            if row["task_runs"]
            else {},
            agent_server_url=row.get("agent_server_url"),
            description=row.get("description"),
            agent_commit_id=row["agent_commit_id"],
            api_url=row["api_url"],
            created_at=row["created_at"].isoformat() if row["created_at"] else None,
            updated_at=row["updated_at"].isoformat() if row["updated_at"] else None,
            metadata=row["metadata"]
            if isinstance(row["metadata"], dict)
            else json.loads(row["metadata"])
            if row["metadata"]
            else {},
            status=BenchmarkRunStatusType(row["status"]) if row["status"] else None,
            status_by_execution_id=row["status_by_execution_id"]
            if isinstance(row["status_by_execution_id"], dict)
            else json.loads(row["status_by_execution_id"])
            if row["status_by_execution_id"]
            else None,
        )

    def get_status(self, benchmark_run_id: str) -> Optional[BenchmarkRun]:
        """Get detailed status information for a benchmark run."""
        query = """
        SELECT 
            run_id,
            task_runs,
            agent_server_url,
            description,
            agent_commit_id,
            api_url,
            created_at,
            updated_at,
            metadata,
            status,
            status_by_execution_id
        FROM ocean_benchmark_runs 
        WHERE run_id = %s
        """

        result = self.db.execute(query, (benchmark_run_id,))
        if not result:
            return None

        row = result[0]

        return BenchmarkRun(
            benchmark_run_id=row["run_id"],
            task_runs=row["task_runs"]
            if isinstance(row["task_runs"], dict)
            else json.loads(row["task_runs"])
            if row["task_runs"]
            else {},
            agent_server_url=row.get("agent_server_url"),
            description=row.get("description"),
            agent_commit_id=row["agent_commit_id"],
            api_url=row["api_url"],
            created_at=row["created_at"].isoformat() if row["created_at"] else None,
            updated_at=row["updated_at"].isoformat() if row["updated_at"] else None,
            metadata=row["metadata"]
            if isinstance(row["metadata"], dict)
            else json.loads(row["metadata"])
            if row["metadata"]
            else {},
            status=BenchmarkRunStatusType(row["status"]) if row["status"] else None,
            status_by_execution_id=row["status_by_execution_id"]
            if isinstance(row["status_by_execution_id"], dict)
            else json.loads(row["status_by_execution_id"])
            if row["status_by_execution_id"]
            else None,
        )

    def list(
        self,
        status: Optional[str] = None,
        limit: int = 20,
        offset: int = 0,
    ) -> List[BenchmarkRunResponse]:
        """List benchmark runs with optional filtering."""
        where_conditions = []
        params = []

        if status:
            where_conditions.append("status = %s")
            params.append(status)

        where_clause = ""
        if where_conditions:
            where_clause = "WHERE " + " AND ".join(where_conditions)

        query = f"""
        SELECT 
            run_id,
            task_runs,
            agent_server_url,
            description,
            agent_commit_id,
            api_url,
            created_at,
            updated_at,
            metadata,
            status,
            status_by_execution_id
        FROM ocean_benchmark_runs 
        {where_clause}
        ORDER BY created_at DESC
        LIMIT %s OFFSET %s
        """

        params.extend([limit, offset])
        result = self.db.execute(query, params)

        runs = []
        for row in result:
            # Get status from the status column
            status_enum = (
                BenchmarkRunStatusType(row["status"])
                if row["status"]
                else BenchmarkRunStatusType.PENDING
            )

            # Parse task_runs to calculate metrics
            task_runs = (
                row["task_runs"]
                if isinstance(row["task_runs"], dict)
                else json.loads(row["task_runs"])
                if row["task_runs"]
                else {}
            )

            # Calculate completion percentage and summary from task_runs
            total_tasks = len(task_runs)
            completed_tasks = 0
            failed_tasks = 0

            for task_id, task_data in task_runs.items():
                if isinstance(task_data, dict):
                    task_status = task_data.get("status")
                    if task_status == "completed":
                        completed_tasks += 1
                    elif task_status == "failed":
                        failed_tasks += 1

            completion_pct = None
            if total_tasks > 0:
                completion_pct = (completed_tasks / total_tasks) * 100

            runs.append(
                BenchmarkRunResponse(
                    benchmark_run_id=row["run_id"],
                    task_runs=task_runs,
                    agent_server_url=row.get("agent_server_url"),
                    description=row.get("description"),
                    agent_commit_id=row["agent_commit_id"],
                    api_url=row["api_url"],
                    created_at=row["created_at"].isoformat()
                    if row["created_at"]
                    else None,
                    updated_at=row["updated_at"].isoformat()
                    if row["updated_at"]
                    else None,
                    metadata=row["metadata"]
                    if isinstance(row["metadata"], dict)
                    else json.loads(row["metadata"])
                    if row["metadata"]
                    else {},
                    status=status_enum,
                    completion_percentage=completion_pct,
                    execution_summary={
                        "total_tasks": total_tasks,
                        "completed_tasks": completed_tasks,
                        "failed_tasks": failed_tasks,
                    },
                )
            )

        return runs

    def create(self, benchmark_run: BenchmarkRun) -> Optional[BenchmarkRun]:
        """Create a new benchmark run record and return the created object."""
        query = """
        INSERT INTO ocean_benchmark_runs (
            run_id,
            task_runs,
            agent_server_url,
            description,
            agent_commit_id,
            api_url,
            created_at,
            updated_at,
            metadata,
            status,
            status_by_execution_id
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (run_id) DO NOTHING
        RETURNING *
        """

        # Default status to PENDING if not provided
        status = (
            benchmark_run.status
            if benchmark_run.status
            else BenchmarkRunStatusType.PENDING
        )

        params = (
            benchmark_run.benchmark_run_id,
            json.dumps(benchmark_run.model_dump()["task_runs"]),
            benchmark_run.agent_server_url,
            benchmark_run.description,
            benchmark_run.agent_commit_id,
            benchmark_run.api_url,
            datetime.now(),  # created_at - set automatically
            datetime.now(),  # updated_at - set automatically
            json.dumps(benchmark_run.metadata) if benchmark_run.metadata else None,
            status.value if isinstance(status, BenchmarkRunStatusType) else status,
            json.dumps(benchmark_run.status_by_execution_id)
            if benchmark_run.status_by_execution_id
            else None,
        )

        try:
            result = self.db.execute(query, params)
            if not result:
                return None

            row = result[0]
            return BenchmarkRun(
                benchmark_run_id=row["run_id"],
                task_runs=row["task_runs"]
                if isinstance(row["task_runs"], dict)
                else json.loads(row["task_runs"])
                if row["task_runs"]
                else {},
                agent_server_url=row.get("agent_server_url"),
                description=row.get("description"),
                agent_commit_id=row["agent_commit_id"],
                api_url=row["api_url"],
                created_at=row["created_at"].isoformat() if row["created_at"] else None,
                updated_at=row["updated_at"].isoformat() if row["updated_at"] else None,
                metadata=row["metadata"]
                if isinstance(row["metadata"], dict)
                else json.loads(row["metadata"])
                if row["metadata"]
                else {},
                status=row["status"],
                status_by_execution_id=row["status_by_execution_id"]
                if isinstance(row["status_by_execution_id"], dict)
                else json.loads(row["status_by_execution_id"])
                if row["status_by_execution_id"]
                else None,
            )
        except Exception as e:
            print(f"Error creating benchmark run: {e}")
            print(f"Benchmark run ID: {benchmark_run.benchmark_run_id}")
            print(
                f"Task runs count: {len(benchmark_run.task_runs) if benchmark_run.task_runs else 0}"
            )
            import traceback

            traceback.print_exc()
            return None

    def update_status(
        self,
        benchmark_run_id: str,
        overall_status: Optional[str] = None,
        execution_statuses: Optional[dict[str, str]] = None,
    ) -> bool:
        """Update benchmark run status(es).

        Args:
            benchmark_run_id: The benchmark run ID to update
            overall_status: Overall benchmark run status (optional)
            execution_statuses: Dict of execution_id -> status (optional)

        Returns:
            True if update successful, False otherwise
        """
        updates = []
        params = []

        if overall_status is not None:
            updates.append("status = %s")
            params.append(overall_status)

        if execution_statuses is not None:
            updates.append("status_by_execution_id = %s")
            params.append(json.dumps(execution_statuses))

        if not updates:
            return True

        updates.append("updated_at = %s")
        params.append(datetime.now())
        params.append(benchmark_run_id)

        query = f"""
        UPDATE ocean_benchmark_runs 
        SET {", ".join(updates)}
        WHERE run_id = %s
        """

        try:
            self.db.execute(query, params)
            return True
        except Exception as e:
            print(f"Error updating benchmark run status: {e}")
            return False

    def delete(self, benchmark_run_id: str) -> bool:
        """Delete a benchmark run."""
        query = "DELETE FROM ocean_benchmark_runs WHERE run_id = %s"

        try:
            self.db.execute(query, (benchmark_run_id,))
            return True
        except Exception as e:
            print(f"Error deleting benchmark run: {e}")
            return False

    def get_recent_runs(self, limit: int = 10) -> List[BenchmarkRunResponse]:
        """Get recent benchmark runs."""
        return self.list(limit=limit)

    def get_running_runs(self) -> List[BenchmarkRunResponse]:
        """Get all currently running benchmark runs."""
        return self.list(status="running", limit=100)

    def get_completed_runs(self, limit: int = 20) -> List[BenchmarkRunResponse]:
        """Get completed benchmark runs."""
        return self.list(status="completed", limit=limit)
