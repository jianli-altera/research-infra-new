"""
Database utilities for storing benchmark scores in PostgreSQL
Client interface to centralized Modal database service.
"""

import asyncio
import inspect
import logging
import os
import uuid
from datetime import datetime
from typing import Dict, List, Optional

import modal

from benchmarking.service.constants import get_shortcut_runner_app_name
from benchmarking.service.type.event import ScoreDataPoint

logger = logging.getLogger(__name__)


class BenchmarkDatabase:
    """Client for database operations via centralized Modal service"""

    def __init__(self):
        """Initialize database client"""
        # Check if password is available (for validation)
        self.enabled = bool(os.getenv("POSTGRES_PASSWORD"))
        if not self.enabled:
            logger.warning("Missing POSTGRES_PASSWORD environment variable")

    @staticmethod
    def _build_params(**kwargs) -> Dict:
        """
        Build params dict from keyword arguments, handling special conversions.

        Automatically converts datetime objects to ISO format strings.
        Filters out None values and 'self' to keep params dict clean.
        """
        params = {}
        for key, value in kwargs.items():
            # Skip 'self' (when using locals()) and None values
            if key == "self" or value is None:
                continue
            # Convert datetime objects to ISO format strings
            if isinstance(value, datetime):
                params[key] = value.isoformat()
            else:
                params[key] = value
        return params

    async def _execute_operation(
        self, operation: str = None, params: Dict = None
    ) -> Dict:
        """
        Execute a database operation via the Modal service.

        If operation is None, automatically derives it from the calling function name.
        If params is None, uses empty dict.

        Returns:
            Result dictionary with 'success' and 'data' or 'error' keys
        """
        if not self.enabled:
            return {"success": False, "error": "Database not enabled"}

        # Auto-detect operation name from calling function if not provided
        if operation is None:
            frame = inspect.currentframe().f_back
            operation = frame.f_code.co_name

        # Default to empty dict if no params
        if params is None:
            params = {}

        try:
            # Reference the deployed Modal class using Cls.from_name
            # This properly hydrates the class with Modal metadata
            DatabaseService = modal.Cls.from_name(
                get_shortcut_runner_app_name(), "DatabaseService"
            )

            # Create an instance and call the method remotely with timeout
            service = DatabaseService()
            # Add timeout of 60 seconds for database operations
            result = await asyncio.wait_for(
                service.execute_operation.remote.aio(operation, params), timeout=60.0
            )
            return result
        except asyncio.TimeoutError:
            error_msg = f"Database operation '{operation}' timed out after 60 seconds"
            logger.error(error_msg)
            return {"success": False, "error": error_msg}
        except Exception as e:
            logger.error(f"Failed to execute database operation '{operation}': {e}")
            return {"success": False, "error": str(e)}

    async def create_test_case(self, test_case: Dict) -> bool:
        """Insert a single test case"""
        result = await self._execute_operation(params=self._build_params(**locals()))
        if result["success"]:
            return result["data"]
        logger.error(f"Failed to create test case: {result.get('error')}")
        return False

    async def get_test_case(self, task_id: str) -> Optional[Dict]:
        """Get a single test case by ID"""
        result = await self._execute_operation(params=self._build_params(**locals()))
        if result["success"]:
            return result["data"]
        if "error" in result:
            logger.error(f"Failed to get test case: {result['error']}")
        return None

    async def get_all_tags(self) -> List[str]:
        """Get all unique tags from all test cases"""
        result = await self._execute_operation(params=self._build_params(**locals()))
        if result["success"]:
            return result["data"]
        logger.error(f"Failed to get all tags: {result.get('error')}")
        return []

    async def get_test_cases_paginated(
        self,
        page: int = 1,
        page_size: int = 100,
        tags: Optional[List[str]] = None,
        search: Optional[str] = None,
    ) -> List[Dict]:
        """
        Get test cases with pagination and optional tag filtering and search

        Args:
            page: Page number (1-indexed)
            page_size: Number of items per page
            tags: Optional list of tags to filter by (OR mode - any tag matches)
            search: Optional search string to filter by task_id, user_query, or tags

        Returns:
            List of test cases
        """
        result = await self._execute_operation(params=self._build_params(**locals()))
        if result["success"]:
            return result["data"]
        logger.error(f"Failed to get paginated test cases: {result.get('error')}")
        return []

    async def update_test_case(self, task_id: str, updates: Dict) -> bool:
        """Update a single test case with provided fields"""
        result = await self._execute_operation(params=self._build_params(**locals()))
        if result["success"]:
            return result["data"]
        logger.error(f"Failed to update test case: {result.get('error')}")
        return False

    async def delete_test_case(self, task_id: str) -> bool:
        """Delete a single test case"""
        result = await self._execute_operation(params=self._build_params(**locals()))
        if result["success"]:
            return result["data"]
        logger.error(f"Failed to delete test case: {result.get('error')}")
        return False

    async def delete_test_cases_batch(self, task_ids: List[str]) -> Dict:
        """
        Delete multiple test cases in a single transaction.

        Args:
            task_ids: List of task IDs to delete

        Returns:
            Dict with 'success' (bool), 'deleted_count' (int), and 'deleted_ids' (list)
        """
        if not task_ids:
            return {"success": True, "deleted_count": 0, "deleted_ids": []}

        result = await self._execute_operation(params=self._build_params(**locals()))
        if result["success"]:
            return result["data"]
        return {"success": False, "deleted_count": 0, "deleted_ids": []}

    async def set_test_tags(self, task_id: str, tags: List[str]) -> bool:
        """
        Set (replace) all tags for a test case.

        Args:
            task_id: The test case ID
            tags: Complete list of tags to set (empty list clears all tags)

        Returns:
            True if successfully updated, False otherwise
        """
        result = await self._execute_operation(params=self._build_params(**locals()))
        if result["success"]:
            return result["data"]
        logger.error(f"Failed to set tags: {result.get('error')}")
        return False

    async def get_test_cases_by_ids(self, task_ids: List[str]) -> Dict[str, Dict]:
        """Get multiple test cases by IDs"""
        if not task_ids:
            return {}

        result = await self._execute_operation(params=self._build_params(**locals()))
        if result["success"]:
            return result["data"]
        logger.error(f"Failed to get test cases by IDs: {result.get('error')}")
        return {}

    async def get_extracted_ranges(self, task_id: str) -> Optional[Dict]:
        """Get extracted ranges and golden_query_hash for a specific task"""
        result = await self._execute_operation(params=self._build_params(**locals()))
        if result["success"]:
            return result["data"]
        return None

    async def save_extracted_ranges(
        self, task_id: str, ranges: List[str], golden_query_hash: str
    ) -> bool:
        """Save extracted ranges for a specific task"""
        return await self.update_test_case(
            task_id,
            {
                "extracted_ranges": ranges,
                "golden_query_hash": golden_query_hash,
            },
        )

    async def save_programmatic_score(
        self,
        score_data: ScoreDataPoint,
        verification_type: str,
    ) -> bool:
        """
        Save a programmatic validation score to the database

        Args:
            score_data: ScoreDataPoint object containing all score data

        Returns:
            True if successfully saved, False otherwise
        """
        # Convert ScoreDataPoint to dict for serialization
        score_data_dict = {
            "score": score_data.score,
            "original_task_id": score_data.original_task_id,
            "request_id": score_data.request_id,
            "trial_number": score_data.trial_number,
            "model": score_data.model,
            "timestamp": score_data.timestamp.isoformat()
            if hasattr(score_data.timestamp, "isoformat")
            else score_data.timestamp,
            "execution_time_ms": score_data.execution_time_ms,
            "golden_file": score_data.golden_file,
            "target_url": score_data.target_url,
            "tags": score_data.tags,
            "annotated_output_file": score_data.annotated_output_file,
            "metadata": score_data.metadata,
        }

        result = await self._execute_operation(
            "save_programmatic_score",
            {
                "score_data": score_data_dict,
                "verification_type": verification_type,
            },
        )
        if result["success"]:
            logger.info(
                f"Saved programmatic score for task {score_data.original_task_id} "
                f"(trial {score_data.trial_number}): {score_data.score:.2f}"
            )
            return result["data"]
        logger.error(f"Failed to save programmatic score: {result.get('error')}")
        return False

    async def get_programmatic_scores(
        self,
        task_id: Optional[str] = None,
        run_id: Optional[str] = None,
        limit: int = 1000,
    ) -> List[Dict]:
        """
        Retrieve programmatic verification scores from the database

        Args:
            task_id: Filter by specific task
            run_id: Filter by specific run ID
            limit: Maximum number of results

        Returns:
            List of programmatic score records
        """
        result = await self._execute_operation(params=self._build_params(**locals()))
        if result["success"]:
            return result["data"]
        logger.error(f"Failed to get programmatic scores: {result.get('error')}")
        return []

    # Benchmark Runs Tracking Methods

    async def register_external_benchmark(
        self,
        benchmark_name: str,
        total_tasks: int,
        expected_verifications_per_task: int = 0,
        target_url: Optional[str] = None,
        agent_commit_id: Optional[str] = None,
        metadata: Optional[Dict] = None,
    ) -> Optional[str]:
        """
        Register an external benchmark and return its ID.

        Args:
            benchmark_name: Descriptive name for the benchmark
            total_tasks: Number of tasks expected
            expected_verifications_per_task: Expected verifications per task (default 0)
            target_url: Optional target URL
            agent_commit_id: Optional git commit ID
            metadata: Optional additional metadata

        Returns:
            Generated benchmark ID or None on failure
        """
        from datetime import datetime

        # Generate unique ID
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        unique_id = uuid.uuid4().hex[:8]
        run_id = f"external_{timestamp}_{unique_id}"

        # Add benchmark_name to metadata
        if metadata is None:
            metadata = {}
        metadata["benchmark_name"] = benchmark_name

        # Create benchmark run record
        success = await self.create_benchmark_run(
            run_id=run_id,
            benchmark_type="external",
            total_tasks=total_tasks,
            expected_verifications_per_task=expected_verifications_per_task,
            expected_programmatic_per_task=1,  # External benchmarks use programmatic scores
            target_url=target_url,
            agent_commit_id=agent_commit_id,
            metadata=metadata,
        )

        return run_id if success else None

    async def create_benchmark_run(
        self,
        run_id: str,
        benchmark_type: str,
        total_tasks: int,
        expected_verifications_per_task: int,
        expected_programmatic_per_task: int,
        target_url: Optional[str] = None,
        api_url: Optional[str] = None,
        agent_commit_id: Optional[str] = None,
        metadata: Optional[Dict] = None,
    ) -> bool:
        """
        Create a new benchmark run record for tracking completion.

        Args:
            run_id: Unique identifier (request_id for shortcut, benchmark_id for longcut)
            benchmark_type: 'shortcut' or 'longcut'
            total_tasks: Number of individual task executions spawned
            expected_verifications_per_task: Number of verification runs per successful task
            expected_programmatic_per_task: Number of programmatic runs per successful task (0 or 1)
            metadata: Additional metadata as dict

        Returns:
            True if successfully created
        """
        result = await self._execute_operation(params=self._build_params(**locals()))
        if result["success"]:
            logger.info(
                f"Created benchmark run {run_id} ({benchmark_type}): "
                f"{total_tasks} tasks, {expected_verifications_per_task} vf/task, "
                f"{expected_programmatic_per_task} prog/task"
            )
            return result["data"]
        logger.error(f"Failed to create benchmark run: {result.get('error')}")
        return False

    async def _increment_and_check_complete(
        self, run_id: str, field: str, increment: int = 1
    ) -> bool:
        """
        Thread-safe atomic increment of a counter field and check for completion.

        Uses PostgreSQL's atomic UPDATE...RETURNING for thread safety.

        Args:
            run_id: Benchmark run ID
            field: Field name to increment (completed_stage1, failed_stage1, etc.)
            increment: Amount to increment by (default 1)

        Returns:
            True if benchmark was newly marked complete, False otherwise
        """
        result = await self._execute_operation(
            operation="increment_and_check_complete",
            params=self._build_params(**locals()),
        )
        if result["success"]:
            newly_complete = result["data"]["newly_complete"]
            if newly_complete:
                logger.info(f"✅ Benchmark {run_id} is now FULLY COMPLETE!")
            return newly_complete
        return False

    async def increment_stage1_complete(self, run_id: str) -> bool:
        """Atomically increment completed_stage1 counter"""
        return await self._increment_and_check_complete(run_id, "completed_stage1")

    async def increment_stage1_failed(self, run_id: str) -> bool:
        """Atomically increment failed_stage1 counter"""
        return await self._increment_and_check_complete(run_id, "failed_stage1")

    async def increment_verification_complete(self, run_id: str) -> bool:
        """Atomically increment completed_verifications counter"""
        return await self._increment_and_check_complete(
            run_id, "completed_verifications"
        )

    async def increment_programmatic_complete(self, run_id: str) -> bool:
        """Atomically increment completed_programmatic counter"""
        return await self._increment_and_check_complete(
            run_id, "completed_programmatic"
        )

    async def get_benchmark_run_status(self, run_id: str) -> Optional[Dict]:
        """Get current status of a benchmark run"""
        result = await self._execute_operation(params=self._build_params(**locals()))
        if result["success"]:
            return result["data"]
        return None

    async def get_all_benchmark_runs(
        self, hours: int = 48, benchmark_type: Optional[str] = None
    ) -> List[Dict]:
        """
        Get all benchmark runs from the database within the specified time window.

        Args:
            hours: Number of hours back to query (default 48)
            benchmark_type: Filter by 'shortcut' or 'longcut', or None for both

        Returns:
            List of benchmark run records with all fields
        """
        result = await self._execute_operation(params=self._build_params(**locals()))
        if result["success"]:
            return result["data"]
        logger.error(f"Failed to get all benchmark runs: {result.get('error')}")
        return []

    async def add_cancelled_function_ids(
        self, run_id: str, function_ids: List[str]
    ) -> bool:
        """
        Add function IDs to the cancelled list in metadata.

        Args:
            run_id: Benchmark run ID
            function_ids: List of function IDs to mark as cancelled

        Returns:
            True if successfully updated
        """
        result = await self._execute_operation(params=self._build_params(**locals()))
        if result["success"]:
            logger.info(
                f"Added {len(function_ids)} cancelled function IDs for benchmark run {run_id}"
            )
            return result["data"]
        logger.error(f"Failed to add cancelled function IDs: {result.get('error')}")
        return False

    async def update_benchmark_metadata(self, run_id: str, metadata: Dict) -> bool:
        """
        Update the metadata field for a benchmark run.

        Args:
            run_id: Benchmark run ID
            metadata: New metadata dictionary to set

        Returns:
            True if successfully updated
        """
        result = await self._execute_operation(params=self._build_params(**locals()))
        if result["success"]:
            logger.info(f"Updated metadata for benchmark run {run_id}")
            return result["data"]
        logger.error(f"Failed to update benchmark metadata: {result.get('error')}")
        return False

    # Grading Operations

    async def get_grading_bulk(self, benchmark_id: str) -> Dict:
        """Get grading counts grouped by task/run for a benchmark"""
        result = await self._execute_operation(params=self._build_params(**locals()))
        if result["success"]:
            return result["data"]
        logger.error(f"Failed to get bulk grading: {result.get('error')}")
        return {"benchmark_id": benchmark_id, "gradings": {}}

    async def get_grading_single(
        self, benchmark_id: str, task_id: str, run_number: int, tester_name: str
    ) -> Dict:
        """Get specific grading data for a task/run/tester"""
        result = await self._execute_operation(params=self._build_params(**locals()))
        if result["success"]:
            return result["data"]
        logger.error(f"Failed to get grading: {result.get('error')}")
        return {"exists": False, "grading": None}

    async def save_grading(self, grading_data: Dict) -> Dict:
        """
        Save or update grading data using UPSERT.

        Args:
            grading_data: Dictionary containing all grading fields

        Returns:
            Dictionary with success flag, item_id, and wasUpdate flag
        """
        params = self._build_params(**grading_data)
        result = await self._execute_operation(params=params)
        if result["success"]:
            return result["data"]
        logger.error(f"Failed to save grading: {result.get('error')}")
        return {"success": False, "error": result.get("error")}

    async def execute_raw_query(self, query: str) -> Dict:
        """Execute raw SQL query (read-only, for Google Sheets integration)"""
        result = await self._execute_operation(params={"query": query})
        if result["success"]:
            return result["data"]
        logger.error(f"Failed to execute query: {result.get('error')}")
        return {"error": result.get("error"), "rows": []}


async def safe_track_benchmark(
    db: BenchmarkDatabase,
    operation: str,
    benchmark_id: str,
    success: bool | None = None,
):
    """
    Safely track benchmark progress without failing the main operation.

    Args:
        db: BenchmarkDatabase instance
        operation: Type of operation ('stage1', 'verification', 'programmatic')
        benchmark_id: The benchmark/request ID to track
        success: For stage1, whether the operation succeeded (True) or failed (False)
                 For verification/programmatic, always None (only tracking completion)
    """
    try:
        if operation == "stage1":
            if success:
                await db.increment_stage1_complete(benchmark_id)
            else:
                await db.increment_stage1_failed(benchmark_id)
        elif operation == "verification":
            await db.increment_verification_complete(benchmark_id)
        elif operation == "programmatic":
            await db.increment_programmatic_complete(benchmark_id)
        else:
            logging.warning(f"Unknown benchmark tracking operation: {operation}")
    except Exception as e:
        logging.warning(
            f"Failed to track benchmark {operation} for {benchmark_id}: {e}"
        )
