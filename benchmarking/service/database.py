"""
Database utilities for storing benchmark scores in PostgreSQL
"""

import json
import logging
import os
import uuid
from datetime import datetime
from typing import Dict, List, Optional

import asyncpg

from benchmarking.type.event import ScoreDataPoint

logger = logging.getLogger(__name__)


class BenchmarkDatabase:
    """Handles database operations for benchmark scores with async connection pooling"""

    _pool = None  # Class-level connection pool shared across instances

    def __init__(self):
        """Initialize database connection parameters"""
        # Hardcode the known values, only get password from environment
        self.connection_params = {
            "host": "34.169.139.232",  # GCP Cloud SQL IP
            "port": 5432,
            "database": "postgres",  # Default PostgreSQL database
            "user": "postgres",
            "password": os.getenv("POSTGRES_PASSWORD"),
            "ssl": "prefer",  # Use prefer for direct IP connection
        }

        # Only validate password since other values are hardcoded
        if not self.connection_params.get("password"):
            logger.warning("Missing POSTGRES_PASSWORD environment variable")
            self.enabled = False
        else:
            self.enabled = True

    @classmethod
    async def initialize_pool(cls):
        """
        Initialize the connection pool at container startup.
        Should be called from Modal's @modal.enter() lifecycle hook.
        """
        if cls._pool is not None:
            logger.info("Database pool already initialized")
            return

        try:
            logger.info(
                "Creating async database connection pool at container startup..."
            )
            cls._pool = await asyncpg.create_pool(
                host="34.169.139.232",
                port=5432,
                database="postgres",
                user="postgres",
                password=os.getenv("POSTGRES_PASSWORD"),
                ssl="prefer",
                min_size=2,  # Minimum connections to keep open
                max_size=20,  # Maximum connections in pool
                command_timeout=60,  # Command timeout in seconds
            )
            logger.info("✅ Async database connection pool created successfully")
        except Exception as e:
            logger.error(f"Failed to create connection pool: {e}")
            raise

    @classmethod
    async def close_pool(cls):
        """
        Close the connection pool at container shutdown.
        Should be called from Modal's @modal.exit() lifecycle hook.
        """
        if cls._pool is not None:
            logger.info("Closing database connection pool...")
            await cls._pool.close()
            cls._pool = None
            logger.info("✅ Database connection pool closed")

    async def _ensure_pool(self):
        """Ensure the connection pool is initialized"""
        if not self.enabled:
            return False

        if BenchmarkDatabase._pool is None:
            logger.error(
                "⚠️ POOL NOT INITIALIZED! This should never happen with Modal @enter() hook. "
                "Creating pool as fallback but this indicates a configuration issue."
            )
            await BenchmarkDatabase.initialize_pool()
        return True

    async def _get_connection(self):
        """Get a database connection from the pool"""
        if not await self._ensure_pool():
            return None
        try:
            # Get connection from pool
            conn = await BenchmarkDatabase._pool.acquire()
            return conn
        except Exception as e:
            logger.error(f"Failed to get connection from pool: {e}")
            return None

    async def _return_connection(self, conn):
        """Return a connection back to the pool"""
        if conn and BenchmarkDatabase._pool:
            try:
                await BenchmarkDatabase._pool.release(conn)
            except Exception as e:
                logger.error(f"Failed to return connection to pool: {e}")

    @staticmethod
    def _parse_jsonb_fields(row: dict, jsonb_fields: List[str]) -> dict:
        """
        Parse JSONB fields that asyncpg returns as JSON strings.

        Args:
            row: Database row as dict
            jsonb_fields: List of field names that should be parsed as JSON

        Returns:
            Row dict with JSONB fields parsed to Python objects
        """
        result = dict(row)
        for field in jsonb_fields:
            if field in result and isinstance(result[field], str):
                try:
                    result[field] = json.loads(result[field])
                except (json.JSONDecodeError, TypeError):
                    # Default to empty list for array fields, empty dict for object fields
                    if field in [
                        "tags",
                        "extracted_ranges",
                        "supplementary_files",
                        "ranges_compared",
                    ]:
                        result[field] = []
                    else:
                        result[field] = {}
        return result

    @classmethod
    def get_pool_stats(cls):
        """Get statistics about the connection pool"""
        if cls._pool:
            return {
                "pool_initialized": True,
                "minconn": 2,
                "maxconn": 20,
            }
        return {"pool_initialized": False}

    async def create_test_case(self, test_case: Dict) -> bool:
        """Insert a single test case"""
        if not self.enabled:
            return False

        conn = await self._get_connection()
        if not conn:
            return False

        insert_sql = """
        INSERT INTO benchmark_test_cases
        (task_id, user_query, initial_file, reference_file, golden_query,
         extracted_ranges, golden_query_hash,
         verifiers_dict, supplementary_files, tags)
        VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)
        """

        try:
            await conn.execute(
                insert_sql,
                test_case["task_id"],
                test_case["user_query"],
                test_case["initial_file"],
                test_case.get("reference_file", ""),
                test_case.get("golden_query"),
                json.dumps(test_case.get("extracted_ranges", [])),
                test_case.get("golden_query_hash"),
                json.dumps(
                    test_case.get(
                        "verifiers_dict",
                        {"check_content": True, "check_formatting": True},
                    )
                ),
                json.dumps(test_case.get("supplementary_files", [])),
                json.dumps(test_case.get("tags", [])),
            )
            return True
        except Exception as e:
            logger.error(f"Failed to create test case: {e}")
            return False
        finally:
            await self._return_connection(conn)

    async def get_test_case(self, task_id: str) -> Optional[Dict]:
        """Get a single test case by ID"""
        if not self.enabled:
            return None

        conn = await self._get_connection()
        if not conn:
            return None

        try:
            result = await conn.fetchrow(
                """SELECT *,
                   created_at::text as created_at,
                   updated_at::text as updated_at
                   FROM benchmark_test_cases WHERE task_id = $1""",
                task_id,
            )
            if not result:
                return None
            return self._parse_jsonb_fields(
                result,
                ["tags", "extracted_ranges", "verifiers_dict", "supplementary_files"],
            )
        except Exception as e:
            logger.error(f"Failed to get test case: {e}")
            return None
        finally:
            await self._return_connection(conn)

    async def get_all_tags(self) -> List[str]:
        """Get all unique tags from all test cases"""
        if not self.enabled:
            return []

        conn = await self._get_connection()
        if not conn:
            return []

        try:
            results = await conn.fetch("""
                SELECT DISTINCT jsonb_array_elements_text(tags) as tag
                FROM benchmark_test_cases
                ORDER BY tag
            """)
            return [row["tag"] for row in results]
        except Exception as e:
            logger.error(f"Failed to get all tags: {e}")
            return []
        finally:
            await self._return_connection(conn)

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
        logger.info(
            f"get_test_cases_paginated called with: page={page}, page_size={page_size}, tags={tags}, search={search}"
        )

        if not self.enabled:
            logger.warning("Database not enabled, returning empty results")
            return []

        conn = await self._get_connection()
        if not conn:
            logger.error("Failed to get database connection")
            return []

        try:
            # Build WHERE clause for filtering
            where_clauses = []
            query_params = []
            param_count = 1

            if tags and len(tags) > 0:
                logger.info(f"Building WHERE clause for tags: {tags}")
                # OR mode: must have ANY tag
                # Use EXISTS with jsonb_array_elements_text to check if any tag matches
                where_clauses.append(f"""EXISTS (
                    SELECT 1 FROM jsonb_array_elements_text(tags) AS tag
                    WHERE tag = ANY(${param_count})
                )""")
                query_params.append(tags)
                param_count += 1
                logger.info("Added tags filter")

            if search and search.strip():
                logger.info(f"Building WHERE clause for search: {search}")
                search_pattern = f"%{search.lower()}%"
                # Search in task_id, user_query, and tags (as text)
                where_clauses.append(f"""(
                    LOWER(task_id) LIKE ${param_count} OR
                    LOWER(user_query) LIKE ${param_count + 1} OR
                    EXISTS (
                        SELECT 1 FROM jsonb_array_elements_text(tags) AS tag
                        WHERE LOWER(tag) LIKE ${param_count + 2}
                    )
                )""")
                query_params.extend([search_pattern, search_pattern, search_pattern])
                param_count += 3
                logger.info("Added search filter")

            where_clause = ""
            if where_clauses:
                where_clause = "WHERE " + " AND ".join(where_clauses)
                logger.info(f"Final WHERE clause: {where_clause}")
            else:
                logger.info("No filters provided, fetching all tests")

            # Get paginated results with filters
            offset = (page - 1) * page_size
            query = f"""
                SELECT task_id, user_query, initial_file, reference_file, 
                       golden_query, extracted_ranges, golden_query_hash,
                       verifiers_dict, supplementary_files, tags, golden_diff,
                       created_at::text as created_at,
                       updated_at::text as updated_at
                FROM benchmark_test_cases
                {where_clause}
                ORDER BY benchmark_test_cases.created_at DESC
                LIMIT ${param_count} OFFSET ${param_count + 1}
            """
            query_params.extend([page_size, offset])
            logger.info(f"Executing main query with params: {query_params}")

            results = await conn.fetch(query, *query_params)
            logger.info(f"Retrieved {len(results)} test cases")

            # Parse JSONB fields for all results
            test_cases = [
                self._parse_jsonb_fields(
                    row,
                    [
                        "tags",
                        "extracted_ranges",
                        "verifiers_dict",
                        "supplementary_files",
                    ],
                )
                for row in results
            ]

            if test_cases:
                logger.info(f"First result tags: {test_cases[0].get('tags', [])}")

            return test_cases
        except Exception as e:
            logger.error(f"Failed to get paginated test cases: {e}")
            logger.exception(e)  # Log full traceback
            return []
        finally:
            await self._return_connection(conn)

    async def update_test_case(self, task_id: str, updates: Dict) -> bool:
        """Update a single test case with provided fields"""
        if not self.enabled:
            return False

        conn = await self._get_connection()
        if not conn:
            return False

        # Build dynamic UPDATE only for provided fields
        update_fields = []
        params = []
        param_count = 1

        for field in [
            "user_query",
            "initial_file",
            "reference_file",
            "golden_query",
            "extracted_ranges",
            "golden_query_hash",
            "verifiers_dict",
            "supplementary_files",
            "tags",
            "golden_diff",
        ]:
            if field in updates:
                update_fields.append(f"{field} = ${param_count}")
                # Convert dict/list fields to JSON
                if field in [
                    "verifiers_dict",
                    "supplementary_files",
                    "tags",
                    "extracted_ranges",
                ]:
                    params.append(json.dumps(updates[field]))
                else:
                    params.append(updates[field])
                param_count += 1

        if not update_fields:
            return True  # Nothing to update

        update_sql = f"""
        UPDATE benchmark_test_cases
        SET {", ".join(update_fields)}
        WHERE task_id = ${param_count}
        """
        params.append(task_id)

        try:
            result = await conn.execute(update_sql, *params)
            # Extract number from result like "UPDATE 1"
            success = result.split()[-1] != "0"
            return success
        except Exception as e:
            logger.error(f"Failed to update test case: {e}")
            return False
        finally:
            await self._return_connection(conn)

    async def delete_test_case(self, task_id: str) -> bool:
        """Delete a single test case"""
        if not self.enabled:
            return False

        conn = await self._get_connection()
        if not conn:
            return False

        try:
            result = await conn.execute(
                "DELETE FROM benchmark_test_cases WHERE task_id = $1", task_id
            )
            # Extract number from result like "DELETE 1"
            success = result.split()[-1] != "0"
            return success
        except Exception as e:
            logger.error(f"Failed to delete test case: {e}")
            return False
        finally:
            await self._return_connection(conn)

    async def delete_test_cases_batch(self, task_ids: List[str]) -> Dict:
        """
        Delete multiple test cases in a single transaction.

        Args:
            task_ids: List of task IDs to delete

        Returns:
            Dict with 'success' (bool), 'deleted_count' (int), and 'deleted_ids' (list)
        """
        if not self.enabled:
            return {"success": False, "deleted_count": 0, "deleted_ids": []}

        if not task_ids:
            return {"success": True, "deleted_count": 0, "deleted_ids": []}

        conn = await self._get_connection()
        if not conn:
            return {"success": False, "deleted_count": 0, "deleted_ids": []}

        try:
            # Delete and return the deleted task_ids for verification
            deleted_rows = await conn.fetch(
                """
                DELETE FROM benchmark_test_cases
                WHERE task_id = ANY($1)
                RETURNING task_id
                """,
                task_ids,
            )
            deleted_ids = [row["task_id"] for row in deleted_rows]
            deleted_count = len(deleted_ids)

            logger.info(f"Batch deleted {deleted_count} test cases")
            return {
                "success": True,
                "deleted_count": deleted_count,
                "deleted_ids": deleted_ids,
            }
        except Exception as e:
            logger.error(f"Failed to batch delete test cases: {e}")
            return {"success": False, "deleted_count": 0, "deleted_ids": []}
        finally:
            await self._return_connection(conn)

    async def set_test_tags(self, task_id: str, tags: List[str]) -> bool:
        """
        Set (replace) all tags for a test case.

        Args:
            task_id: The test case ID
            tags: Complete list of tags to set (empty list clears all tags)

        Returns:
            True if successfully updated, False otherwise
        """
        if not self.enabled:
            return False

        conn = await self._get_connection()
        if not conn:
            return False

        # Sanitize tags: strip whitespace, lowercase, replace spaces/hyphens with underscores
        sanitized_tags = [
            tag.strip().lower().replace(" ", "_").replace("-", "_")
            for tag in tags
            if tag.strip()
        ]

        try:
            result = await conn.execute(
                "UPDATE benchmark_test_cases SET tags = $1 WHERE task_id = $2",
                json.dumps(sanitized_tags),
                task_id,
            )
            success = result.split()[-1] != "0"

            if success:
                logger.info(f"Set tags for test '{task_id}': {sanitized_tags}")
            else:
                logger.warning(f"No test found with task_id '{task_id}'")

            return success
        except Exception as e:
            logger.error(f"Failed to set tags for test case: {e}")
            return False
        finally:
            await self._return_connection(conn)

    async def get_test_cases_by_ids(self, task_ids: List[str]) -> Dict[str, Dict]:
        """Get multiple test cases by IDs"""
        if not self.enabled or not task_ids:
            return {}

        conn = await self._get_connection()
        if not conn:
            return {}

        try:
            results = await conn.fetch(
                """
                SELECT *,
                created_at::text as created_at,
                updated_at::text as updated_at
                FROM benchmark_test_cases
                WHERE task_id = ANY($1)
                """,
                task_ids,
            )
            return {
                row["task_id"]: self._parse_jsonb_fields(
                    row,
                    [
                        "tags",
                        "extracted_ranges",
                        "verifiers_dict",
                        "supplementary_files",
                    ],
                )
                for row in results
            }
        except Exception as e:
            logger.error(f"Failed to get test cases by IDs: {e}")
            return {}
        finally:
            await self._return_connection(conn)

    async def get_extracted_ranges(self, task_id: str) -> Optional[Dict]:
        """Get extracted ranges and golden_query_hash for a specific task"""
        if not self.enabled:
            return None

        conn = await self._get_connection()
        if not conn:
            return None

        try:
            result = await conn.fetchrow(
                """SELECT extracted_ranges, golden_query_hash
                   FROM benchmark_test_cases WHERE task_id = $1""",
                task_id,
            )
            if result:
                parsed = self._parse_jsonb_fields(result, ["extracted_ranges"])
                return {
                    "extracted_ranges": parsed.get("extracted_ranges", []),
                    "golden_query_hash": parsed.get("golden_query_hash"),
                }
            return None
        except Exception as e:
            logger.error(f"Failed to get extracted ranges: {e}")
            return None
        finally:
            await self._return_connection(conn)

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

    async def save_score(
        self,
        score_data: ScoreDataPoint,
    ) -> bool:
        """
        Save a benchmark score to the database

        Args:
            score_data: ScoreDataPoint object containing all score data

        Returns:
            True if successfully saved, False otherwise
        """
        if not self.enabled:
            logger.warning("Database not enabled, skipping score save")
            return False

        conn = await self._get_connection()
        if not conn:
            logger.error("Failed to get database connection")
            return False

        insert_sql = """
        INSERT INTO benchmark_verification_scores (
            score, target_url, model, run_id, verification_run_number,
            trial_number, original_task_id, timestamp, tags, execution_time_ms,
            golden_reason, existing_run_id
        ) VALUES (
            $1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12
        )
        """

        try:
            await conn.execute(
                insert_sql,
                score_data.score,
                score_data.target_url,
                score_data.model,
                score_data.request_id,  # Using request_id as run_id
                score_data.verifier_run_number,  # Field is named verifier_run_number in ScoreDataPoint
                score_data.trial_number,
                score_data.original_task_id,
                score_data.timestamp,
                json.dumps(score_data.tags) if score_data.tags else None,
                score_data.execution_time_ms,
                score_data.golden_reason,
                getattr(
                    score_data, "existing_run_id", None
                ),  # New field, may not exist on old ScoreDataPoints
            )
            logger.info(
                f"Saved benchmark score for task {score_data.original_task_id} (verification run {score_data.verifier_run_number}, trial {score_data.trial_number}): {score_data.score}"
            )
            return True
        except Exception as e:
            logger.error(f"Failed to save score: {e}")
            return False
        finally:
            await self._return_connection(conn)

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
        if not self.enabled:
            logger.warning("Database not enabled, skipping programmatic score save")
            return False

        conn = await self._get_connection()
        if not conn:
            logger.error("Failed to get database connection")
            return False

        insert_sql = """
        INSERT INTO benchmark_programmatic_scores (
            score, original_task_id, run_id, trial_number,
            ranges_compared, golden_query_hash, num_ranges,
            model, timestamp, execution_time_ms,
            golden_file, output_file, metadata, verification_type, target_url, tags, annotated_output_file
        ) VALUES (
            $1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16, $17
        )
        """

        try:
            # Extract ranges from metadata if available
            ranges = score_data.metadata.get("ranges_compared", [])
            golden_query_hash = score_data.metadata.get("golden_query_hash")

            await conn.execute(
                insert_sql,
                score_data.score,
                score_data.original_task_id,
                score_data.request_id,  # Using request_id as run_id
                score_data.trial_number,
                json.dumps(ranges) if ranges else None,
                golden_query_hash,
                len(ranges) if ranges else 0,
                score_data.model,
                score_data.timestamp,
                score_data.execution_time_ms,
                score_data.golden_file,
                score_data.metadata.get("output_file"),
                json.dumps(score_data.metadata) if score_data.metadata else {},
                verification_type if verification_type else "from_range",
                score_data.target_url,
                json.dumps(score_data.tags) if score_data.tags else None,
                score_data.annotated_output_file,
            )
            logger.info(
                f"Saved programmatic score for task {score_data.original_task_id} "
                f"(trial {score_data.trial_number}): {score_data.score:.2f}"
            )
            return True
        except Exception as e:
            logger.error(f"Failed to save programmatic score: {e}")
            return False
        finally:
            await self._return_connection(conn)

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
        if not self.enabled:
            return []

        conn = await self._get_connection()
        if not conn:
            return []

        try:
            query = """
            SELECT
                run_id,
                original_task_id,
                original_task_id as task_id,
                trial_number,
                score,
                timestamp,
                execution_time_ms,
                verification_type,
                ranges_compared,
                metadata,
                annotated_output_file
            FROM benchmark_programmatic_scores
            WHERE 1=1
            """
            params = []
            param_count = 1

            if task_id:
                query += f" AND original_task_id = ${param_count}"
                params.append(task_id)
                param_count += 1

            if run_id:
                query += f" AND run_id = ${param_count}"
                params.append(run_id)
                param_count += 1

            query += f" ORDER BY timestamp DESC LIMIT ${param_count}"
            params.append(limit)

            results = await conn.fetch(query, *params)

            # Parse JSONB fields and format timestamps
            results_list = []
            for row in results:
                result = self._parse_jsonb_fields(
                    row, ["ranges_compared", "metadata", "tags"]
                )
                # Ensure ranges_compared is not None
                if result.get("ranges_compared") is None:
                    result["ranges_compared"] = []
                # Convert datetime to ISO format string for JSON serialization
                if result.get("timestamp"):
                    result["timestamp"] = result["timestamp"].isoformat()
                results_list.append(result)

            return results_list
        except Exception as e:
            logger.error(f"Failed to fetch programmatic scores: {e}")
            return []
        finally:
            await self._return_connection(conn)

    async def get_scores(
        self,
        task_id: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        model: Optional[str] = None,
        tags: Optional[List[str]] = None,
        run_id: Optional[str] = None,
        limit: int = 1000,
    ) -> List[Dict]:
        """
        Retrieve benchmark scores from the database

        Args:
            task_id: Filter by specific task
            date_from: Start date filter
            date_to: End date filter
            model: Filter by model
            tags: Filter by tags (OR operation)
            run_id: Filter by specific run ID
            limit: Maximum number of results

        Returns:
            List of score records
        """
        if not self.enabled:
            return []

        conn = await self._get_connection()
        if not conn:
            return []

        # Build query dynamically based on filters
        where_clauses = []
        params = []
        param_count = 1

        if run_id:
            where_clauses.append(f"run_id = ${param_count}")
            params.append(run_id)
            param_count += 1

        if task_id:
            where_clauses.append(f"original_task_id = ${param_count}")
            params.append(task_id)
            param_count += 1

        if date_from:
            where_clauses.append(f"timestamp >= ${param_count}")
            params.append(date_from)
            param_count += 1

        if date_to:
            where_clauses.append(f"timestamp <= ${param_count}")
            params.append(date_to)
            param_count += 1

        if model:
            where_clauses.append(f"model = ${param_count}")
            params.append(model)
            param_count += 1

        if tags:
            # Check if any of the tags are in the tags JSON array using jsonb_exists_any
            where_clauses.append(f"tags ?| ${param_count}")
            params.append(tags)
            param_count += 1

        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

        query_sql = f"""
        SELECT
            score, target_url, model, run_id, verification_run_number,
            trial_number, original_task_id, timestamp, tags, execution_time_ms,
            golden_reason, created_at
        FROM benchmark_verification_scores
        {where_sql}
        ORDER BY timestamp DESC
        LIMIT ${param_count}
        """
        params.append(limit)

        try:
            results = await conn.fetch(query_sql, *params)
            return [self._parse_jsonb_fields(row, ["tags"]) for row in results]
        except Exception as e:
            logger.error(f"Failed to retrieve scores: {e}")
            return []
        finally:
            await self._return_connection(conn)

    async def get_baselines(
        self,
        task_id: Optional[str] = None,
        tags: Optional[List[str]] = None,
        target_url: Optional[str] = None,
    ) -> Dict[str, float]:
        """
        Get baseline scores for tasks.

        Returns the most recent score for each task from benchmark_programmatic_scores.

        Args:
            task_id: Filter by specific task ID
            tags: Filter by tags (OR operation)
            target_url: Filter by specific target URL

        Returns:
            Dictionary with task_id as key and score as value
        """
        if not self.enabled:
            return {}

        conn = await self._get_connection()
        if not conn:
            return {}

        try:
            # Build query to get most recent score per task
            where_clauses = []
            params = []
            param_count = 1

            if task_id:
                where_clauses.append(f"original_task_id = ${param_count}")
                params.append(task_id)
                param_count += 1

            if tags:
                # Check if any of the tags are in the tags JSON array using jsonb_exists_any
                where_clauses.append(f"tags ?| ${param_count}")
                params.append(tags)
                param_count += 1

            if target_url:
                where_clauses.append(f"target_url = ${param_count}")
                params.append(target_url)
                param_count += 1

            where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

            # Use DISTINCT ON to get one row per task (the most recent)
            query_sql = f"""
            SELECT DISTINCT ON (original_task_id)
                original_task_id,
                score,
                timestamp
            FROM benchmark_programmatic_scores
            {where_sql}
            ORDER BY original_task_id, timestamp DESC
            """

            logger.info(
                f"Fetching baselines: task_id={task_id}, tags={tags}, target_url={target_url}"
            )

            results = await conn.fetch(query_sql, *params)

            # Build dictionary with task_id -> score
            baselines = {
                row["original_task_id"]: float(row["score"]) for row in results
            }

            logger.info(f"Found {len(baselines)} baseline scores")
            return baselines

        except Exception as e:
            logger.error(f"Failed to fetch baselines: {e}")
            return {}
        finally:
            await self._return_connection(conn)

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
        if not self.enabled:
            logger.warning("Database not enabled, skipping benchmark run creation")
            return False

        conn = await self._get_connection()
        if not conn:
            return False

        try:
            await conn.execute(
                """
                INSERT INTO benchmark_runs (
                    run_id, benchmark_type, total_tasks,
                    expected_verifications_per_task, expected_programmatic_per_task,
                    target_url, api_url, agent_commit_id, metadata
                ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
                """,
                run_id,
                benchmark_type,
                total_tasks,
                expected_verifications_per_task,
                expected_programmatic_per_task,
                target_url,
                api_url,
                agent_commit_id,
                json.dumps(metadata or {}),
            )
            logger.info(
                f"Created benchmark run {run_id} ({benchmark_type}): "
                f"{total_tasks} tasks, {expected_verifications_per_task} vf/task, "
                f"{expected_programmatic_per_task} prog/task"
            )
            return True
        except Exception as e:
            logger.error(f"Failed to create benchmark run: {e}")
            return False
        finally:
            await self._return_connection(conn)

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
        if not self.enabled:
            return False

        conn = await self._get_connection()
        if not conn:
            return False

        try:
            # Atomic increment and fetch current state
            result = await conn.fetchrow(
                f"""
                UPDATE benchmark_runs
                SET {field} = {field} + $1
                WHERE run_id = $2
                RETURNING
                    benchmark_type,
                    total_tasks,
                    completed_stage1,
                    failed_stage1,
                    expected_verifications_per_task,
                    expected_programmatic_per_task,
                    completed_verifications,
                    completed_programmatic,
                    fully_complete
                """,
                increment,
                run_id,
            )

            if not result:
                logger.warning(f"Benchmark run {run_id} not found")
                return False

            # Check completion criteria
            benchmark_type = result["benchmark_type"]
            total_tasks = result["total_tasks"]
            completed_stage1 = result["completed_stage1"]
            failed_stage1 = result["failed_stage1"]
            expected_vf_per_task = result["expected_verifications_per_task"]
            expected_prog_per_task = result["expected_programmatic_per_task"]
            completed_vf = result["completed_verifications"]
            completed_prog = result["completed_programmatic"]
            was_complete = result["fully_complete"]

            # Calculate if all work is done
            # For external benchmarks: verifications are counted directly against total_tasks
            # For normal benchmarks: stage1 must complete first, then verifications per task
            if benchmark_type == "external":
                # External benchmarks: only verifications/programmatic checks, no stage1
                expected_vf_total = total_tasks * expected_vf_per_task
                expected_prog_total = total_tasks * expected_prog_per_task
                all_vf_done = completed_vf >= expected_vf_total
                all_prog_done = completed_prog >= expected_prog_total
                is_now_complete = all_vf_done and all_prog_done
            else:
                # Normal benchmarks: stage1 first, then verifications per completed task
                all_stage1_done = (completed_stage1 + failed_stage1) >= total_tasks
                expected_vf_total = completed_stage1 * expected_vf_per_task
                expected_prog_total = completed_stage1 * expected_prog_per_task
                all_vf_done = completed_vf >= expected_vf_total
                all_prog_done = completed_prog >= expected_prog_total
                is_now_complete = all_stage1_done and all_vf_done and all_prog_done

            # Mark complete if newly complete
            newly_complete = False
            if is_now_complete and not was_complete:
                await conn.execute(
                    """
                    UPDATE benchmark_runs
                    SET fully_complete = TRUE, completed_at = CURRENT_TIMESTAMP
                    WHERE run_id = $1
                    """,
                    run_id,
                )
                newly_complete = True
                logger.info(f"✅ Benchmark {run_id} is now FULLY COMPLETE!")

            return newly_complete

        except Exception as e:
            logger.error(f"Failed to increment {field} for {run_id}: {e}")
            return False
        finally:
            await self._return_connection(conn)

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
        if not self.enabled:
            return None

        conn = await self._get_connection()
        if not conn:
            return None

        try:
            result = await conn.fetchrow(
                """
                SELECT
                    run_id,
                    benchmark_type,
                    target_url,
                    api_url,
                    agent_commit_id,
                    created_at,
                    total_tasks,
                    expected_verifications_per_task,
                    expected_programmatic_per_task,
                    completed_stage1,
                    failed_stage1,
                    completed_verifications,
                    completed_programmatic,
                    fully_complete,
                    completed_at,
                    metadata
                FROM benchmark_runs
                WHERE run_id = $1
                """,
                run_id,
            )

            if not result:
                return None

            # Parse JSONB fields and format timestamps
            status = self._parse_jsonb_fields(result, ["metadata"])
            if status.get("created_at"):
                status["created_at"] = status["created_at"].isoformat()
            if status.get("completed_at"):
                status["completed_at"] = status["completed_at"].isoformat()

            return status

        except Exception as e:
            logger.error(f"Failed to get benchmark run status: {e}")
            return None
        finally:
            await self._return_connection(conn)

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
        if not self.enabled:
            return []

        conn = await self._get_connection()
        if not conn:
            return []

        try:
            # Build query with time filter
            params = []
            param_count = 1

            # Build the query with proper INTERVAL syntax
            time_filter = f"created_at >= NOW() - INTERVAL '{hours} hours'"
            if benchmark_type:
                where_sql = f"{time_filter} AND benchmark_type = ${param_count}"
                params.append(benchmark_type)
            else:
                where_sql = time_filter

            query = f"""
            SELECT
                run_id,
                benchmark_type,
                target_url,
                api_url,
                agent_commit_id,
                created_at,
                total_tasks,
                expected_verifications_per_task,
                expected_programmatic_per_task,
                completed_stage1,
                failed_stage1,
                completed_verifications,
                completed_programmatic,
                fully_complete,
                completed_at,
                metadata
            FROM benchmark_runs
            WHERE {where_sql}
            ORDER BY created_at DESC
            """

            results = await conn.fetch(query, *params)

            # Parse JSONB fields and format timestamps
            runs = []
            for row in results:
                run = self._parse_jsonb_fields(row, ["metadata"])
                if run.get("created_at"):
                    run["created_at"] = run["created_at"].isoformat()
                if run.get("completed_at"):
                    run["completed_at"] = run["completed_at"].isoformat()
                runs.append(run)

            logger.info(
                f"Retrieved {len(runs)} benchmark runs from database (last {hours} hours)"
            )
            return runs

        except Exception as e:
            logger.error(f"Failed to get all benchmark runs: {e}")
            return []
        finally:
            await self._return_connection(conn)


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
