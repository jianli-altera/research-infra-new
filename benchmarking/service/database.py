"""
Database utilities for storing benchmark scores in PostgreSQL
"""

import json
import logging
import os
from datetime import datetime
from typing import Dict, List, Optional

import psycopg2
from psycopg2.extras import Json, RealDictCursor
from type.event import ScoreDataPoint

logger = logging.getLogger(__name__)


class BenchmarkDatabase:
    """Handles database operations for benchmark scores"""

    def __init__(self):
        """Initialize database connection using hardcoded values and environment password"""
        # Hardcode the known values, only get password from environment
        self.connection_params = {
            "host": "34.169.139.232",  # GCP Cloud SQL IP
            "port": 5432,
            "database": "postgres",  # Default PostgreSQL database
            "user": "postgres",
            "password": os.getenv("POSTGRES_PASSWORD"),
            "sslmode": "prefer",  # Use prefer for direct IP connection
        }

        # Only validate password since other values are hardcoded
        if not self.connection_params.get("password"):
            logger.warning("Missing POSTGRES_PASSWORD environment variable")
            self.enabled = False
        else:
            self.enabled = True

    def _get_connection(self):
        """Get a database connection"""
        print(f"🔵 Getting database connection with params: {self.connection_params}")
        if not self.enabled:
            return None
        try:
            return psycopg2.connect(**self.connection_params)
        except Exception as e:
            logger.error(f"Failed to connect to PostgreSQL: {e}")
            return None

    def create_test_case(self, test_case: Dict) -> bool:
        """Insert a single test case"""
        if not self.enabled:
            return False

        conn = self._get_connection()
        if not conn:
            return False

        insert_sql = """
        INSERT INTO benchmark_test_cases
        (task_id, user_query, initial_file, reference_file, golden_query,
         extracted_ranges, golden_query_hash,
         verifiers_dict, supplementary_files, tags)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """

        try:
            with conn.cursor() as cursor:
                cursor.execute(
                    insert_sql,
                    (
                        test_case["task_id"],
                        test_case["user_query"],
                        test_case["initial_file"],
                        test_case.get("reference_file", ""),
                        test_case.get("golden_query"),
                        Json(test_case.get("extracted_ranges", [])),  # Wrap with Json
                        test_case.get("golden_query_hash"),
                        Json(
                            test_case.get(
                                "verifiers_dict",
                                {"check_content": True, "check_formatting": True},
                            )
                        ),  # Wrap with Json
                        Json(
                            test_case.get("supplementary_files", [])
                        ),  # Wrap with Json
                        Json(test_case.get("tags", [])),  # Wrap with Json
                    ),
                )
                conn.commit()
                return True
        except Exception as e:
            logger.error(f"Failed to create test case: {e}")
            conn.rollback()
            return False
        finally:
            conn.close()

    def get_test_case(self, task_id: str) -> Optional[Dict]:
        """Get a single test case by ID"""
        if not self.enabled:
            return None

        conn = self._get_connection()
        if not conn:
            return None

        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute(
                    """SELECT *,
                       created_at::text as created_at,
                       updated_at::text as updated_at
                       FROM benchmark_test_cases WHERE task_id = %s""",
                    (task_id,),
                )
                result = cursor.fetchone()
                return dict(result) if result else None
        except Exception as e:
            logger.error(f"Failed to get test case: {e}")
            return None
        finally:
            conn.close()

    def get_all_tags(self) -> List[str]:
        """Get all unique tags from all test cases"""
        if not self.enabled:
            return []

        conn = self._get_connection()
        if not conn:
            return []

        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute("""
                    SELECT DISTINCT jsonb_array_elements_text(tags) as tag
                    FROM benchmark_test_cases
                    ORDER BY tag
                """)
                results = cursor.fetchall()
                return [row["tag"] for row in results]
        except Exception as e:
            logger.error(f"Failed to get all tags: {e}")
            return []
        finally:
            conn.close()

    def get_test_cases_paginated(
        self,
        page: int = 1,
        page_size: int = 100,
        tags: Optional[List[str]] = None,
        search: Optional[str] = None,
    ) -> Dict:
        """
        Get test cases with pagination and optional tag filtering and search

        Args:
            page: Page number (1-indexed)
            page_size: Number of items per page
            tags: Optional list of tags to filter by (OR mode - any tag matches)
            search: Optional search string to filter by task_id, user_query, or tags

        Returns:
            Dict with 'tests', 'total_count', and pagination info
        """
        logger.info(
            f"get_test_cases_paginated called with: page={page}, page_size={page_size}, tags={tags}, search={search}"
        )

        if not self.enabled:
            logger.warning("Database not enabled, returning empty results")
            return {"tests": [], "total_count": 0}

        conn = self._get_connection()
        if not conn:
            logger.error("Failed to get database connection")
            return {"tests": [], "total_count": 0}

        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cursor:
                # Build WHERE clause for filtering
                where_clauses = []
                count_params = []
                query_params = []

                if tags and len(tags) > 0:
                    logger.info(f"Building WHERE clause for tags: {tags}")
                    # OR mode: must have ANY tag
                    # Use EXISTS with jsonb_array_elements_text to check if any tag matches
                    where_clauses.append("""EXISTS (
                        SELECT 1 FROM jsonb_array_elements_text(tags) AS tag
                        WHERE tag = ANY(%s)
                    )""")
                    count_params.append(tags)
                    query_params.append(tags)
                    logger.info("Added tags filter")

                if search and search.strip():
                    logger.info(f"Building WHERE clause for search: {search}")
                    search_pattern = f"%{search.lower()}%"
                    # Search in task_id, user_query, and tags (as text)
                    where_clauses.append("""(
                        LOWER(task_id) LIKE %s OR
                        LOWER(user_query) LIKE %s OR
                        EXISTS (
                            SELECT 1 FROM jsonb_array_elements_text(tags) AS tag
                            WHERE LOWER(tag) LIKE %s
                        )
                    )""")
                    count_params.extend(
                        [search_pattern, search_pattern, search_pattern]
                    )
                    query_params.extend(
                        [search_pattern, search_pattern, search_pattern]
                    )
                    logger.info("Added search filter")

                where_clause = ""
                if where_clauses:
                    where_clause = "WHERE " + " AND ".join(where_clauses)
                    logger.info(f"Final WHERE clause: {where_clause}")
                else:
                    logger.info("No filters provided, fetching all tests")

                # Get total count with filters
                count_query = (
                    f"SELECT COUNT(*) as total FROM benchmark_test_cases {where_clause}"
                )
                logger.info(f"Executing count query: {count_query}")
                logger.info(f"Count params: {count_params}")
                cursor.execute(count_query, count_params)
                count_result = cursor.fetchone()
                total_count = count_result["total"] if count_result else 0
                logger.info(f"Total count with filters: {total_count}")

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
                    LIMIT %s OFFSET %s
                """
                query_params.extend([page_size, offset])
                logger.info(f"Executing main query with params: {query_params}")
                cursor.execute(query, query_params)

                results = cursor.fetchall()
                logger.info(f"Retrieved {len(results)} test cases")
                if results and len(results) > 0:
                    logger.info(f"First result tags: {results[0].get('tags', [])}")

                return {
                    "tests": [dict(row) for row in results],
                    "total_count": total_count,
                }
        except Exception as e:
            logger.error(f"Failed to get paginated test cases: {e}")
            logger.exception(e)  # Log full traceback
            return {"tests": [], "total_count": 0}
        finally:
            conn.close()

    def update_test_case(self, task_id: str, updates: Dict) -> bool:
        """Update a single test case with provided fields"""
        if not self.enabled:
            return False

        conn = self._get_connection()
        if not conn:
            return False

        # Build dynamic UPDATE only for provided fields
        update_fields = []
        params = []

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
                update_fields.append(f"{field} = %s")
                # Wrap dict/list fields with Json adapter
                if field in [
                    "verifiers_dict",
                    "supplementary_files",
                    "tags",
                    "extracted_ranges",
                ]:
                    params.append(Json(updates[field]))
                else:
                    params.append(updates[field])

        if not update_fields:
            return True  # Nothing to update

        update_sql = f"""
        UPDATE benchmark_test_cases
        SET {", ".join(update_fields)}
        WHERE task_id = %s
        """
        params.append(task_id)

        try:
            with conn.cursor() as cursor:
                cursor.execute(update_sql, params)
                success = cursor.rowcount > 0
                conn.commit()
                return success
        except Exception as e:
            logger.error(f"Failed to update test case: {e}")
            conn.rollback()
            return False
        finally:
            conn.close()

    def delete_test_case(self, task_id: str) -> bool:
        """Delete a single test case"""
        if not self.enabled:
            return False

        conn = self._get_connection()
        if not conn:
            return False

        try:
            with conn.cursor() as cursor:
                cursor.execute(
                    "DELETE FROM benchmark_test_cases WHERE task_id = %s", (task_id,)
                )
                success = cursor.rowcount > 0
                conn.commit()
                return success
        except Exception as e:
            logger.error(f"Failed to delete test case: {e}")
            conn.rollback()
            return False
        finally:
            conn.close()

    def delete_test_cases_batch(self, task_ids: List[str]) -> Dict:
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

        conn = self._get_connection()
        if not conn:
            return {"success": False, "deleted_count": 0, "deleted_ids": []}

        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cursor:
                # Delete and return the deleted task_ids for verification
                cursor.execute(
                    """
                    DELETE FROM benchmark_test_cases
                    WHERE task_id = ANY(%s)
                    RETURNING task_id
                    """,
                    (task_ids,),
                )
                deleted_rows = cursor.fetchall()
                deleted_ids = [row["task_id"] for row in deleted_rows]
                deleted_count = len(deleted_ids)

                conn.commit()
                logger.info(f"Batch deleted {deleted_count} test cases")
                return {
                    "success": True,
                    "deleted_count": deleted_count,
                    "deleted_ids": deleted_ids,
                }
        except Exception as e:
            logger.error(f"Failed to batch delete test cases: {e}")
            conn.rollback()
            return {"success": False, "deleted_count": 0, "deleted_ids": []}
        finally:
            conn.close()

    def set_test_tags(self, task_id: str, tags: List[str]) -> bool:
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

        conn = self._get_connection()
        if not conn:
            return False

        # Sanitize tags: strip whitespace, lowercase, replace spaces/hyphens with underscores
        sanitized_tags = [
            tag.strip().lower().replace(" ", "_").replace("-", "_")
            for tag in tags
            if tag.strip()
        ]

        try:
            with conn.cursor() as cursor:
                cursor.execute(
                    "UPDATE benchmark_test_cases SET tags = %s WHERE task_id = %s",
                    (Json(sanitized_tags), task_id),
                )
                success = cursor.rowcount > 0
                conn.commit()

                if success:
                    logger.info(f"Set tags for test '{task_id}': {sanitized_tags}")
                else:
                    logger.warning(f"No test found with task_id '{task_id}'")

                return success
        except Exception as e:
            logger.error(f"Failed to set tags for test case: {e}")
            conn.rollback()
            return False
        finally:
            conn.close()

    def get_test_cases_by_ids(self, task_ids: List[str]) -> Dict[str, Dict]:
        """Get multiple test cases by IDs"""
        if not self.enabled or not task_ids:
            return {}

        conn = self._get_connection()
        if not conn:
            return {}

        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute(
                    """
                    SELECT *,
                    created_at::text as created_at,
                    updated_at::text as updated_at
                    FROM benchmark_test_cases
                    WHERE task_id = ANY(%s)
                    """,
                    (task_ids,),
                )
                results = cursor.fetchall()
                return {row["task_id"]: dict(row) for row in results}
        except Exception as e:
            logger.error(f"Failed to get test cases by IDs: {e}")
            return {}
        finally:
            conn.close()

    def get_extracted_ranges(self, task_id: str) -> Optional[Dict]:
        """Get extracted ranges and golden_query_hash for a specific task"""
        if not self.enabled:
            return None

        conn = self._get_connection()
        if not conn:
            return None

        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute(
                    """SELECT extracted_ranges, golden_query_hash
                       FROM benchmark_test_cases WHERE task_id = %s""",
                    (task_id,),
                )
                result = cursor.fetchone()
                if result:
                    return {
                        "extracted_ranges": result.get("extracted_ranges", []),
                        "golden_query_hash": result.get("golden_query_hash"),
                    }
                return None
        except Exception as e:
            logger.error(f"Failed to get extracted ranges: {e}")
            return None
        finally:
            conn.close()

    def save_extracted_ranges(
        self, task_id: str, ranges: List[str], golden_query_hash: str
    ) -> bool:
        """Save extracted ranges for a specific task"""
        return self.update_test_case(
            task_id,
            {
                "extracted_ranges": ranges,
                "golden_query_hash": golden_query_hash,
            },
        )

    def save_score(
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

        conn = self._get_connection()
        if not conn:
            logger.error("Failed to get database connection")
            return False

        insert_sql = """
        INSERT INTO benchmark_verification_scores (
            score, target_url, model, run_id, verification_run_number,
            trial_number, original_task_id, timestamp, tags, execution_time_ms,
            golden_reason, existing_run_id
        ) VALUES (
            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
        )
        """

        try:
            with conn.cursor() as cursor:
                cursor.execute(
                    insert_sql,
                    (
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
                    ),
                )
                conn.commit()
                logger.info(
                    f"Saved benchmark score for task {score_data.original_task_id} (verification run {score_data.verifier_run_number}, trial {score_data.trial_number}): {score_data.score}"
                )
                return True
        except Exception as e:
            logger.error(f"Failed to save score: {e}")
            conn.rollback()
            return False
        finally:
            conn.close()

    def save_programmatic_score(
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

        conn = self._get_connection()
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
            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
        )
        """

        try:
            with conn.cursor() as cursor:
                # Extract ranges from metadata if available
                ranges = score_data.metadata.get("ranges_compared", [])
                golden_query_hash = score_data.metadata.get("golden_query_hash")

                cursor.execute(
                    insert_sql,
                    (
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
                    ),
                )
                conn.commit()
                logger.info(
                    f"Saved programmatic score for task {score_data.original_task_id} "
                    f"(trial {score_data.trial_number}): {score_data.score:.2f}"
                )
                return True
        except Exception as e:
            logger.error(f"Failed to save programmatic score: {e}")
            conn.rollback()
            return False
        finally:
            conn.close()

    def get_programmatic_scores(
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

        conn = self._get_connection()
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

            if task_id:
                query += " AND original_task_id = %s"
                params.append(task_id)

            if run_id:
                query += " AND run_id = %s"
                params.append(run_id)

            query += " ORDER BY timestamp DESC LIMIT %s"
            params.append(limit)

            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cursor:
                cursor.execute(query, params)
                results = cursor.fetchall()

            # Convert to list of dicts and handle JSON fields
            results_list = []
            for row in results:
                result = dict(row)
                # ranges_compared is already a Python object due to JSONB column type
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
            conn.close()

    def get_scores(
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

        conn = self._get_connection()
        if not conn:
            return []

        # Build query dynamically based on filters
        where_clauses = []
        params = []

        if run_id:
            where_clauses.append("run_id = %s")
            params.append(run_id)

        if task_id:
            where_clauses.append("original_task_id = %s")
            params.append(task_id)

        if date_from:
            where_clauses.append("timestamp >= %s")
            params.append(date_from)

        if date_to:
            where_clauses.append("timestamp <= %s")
            params.append(date_to)

        if model:
            where_clauses.append("model = %s")
            params.append(model)

        if tags:
            # Check if any of the tags are in the tags JSON array
            tag_conditions = " OR ".join(["tags ? %s"] * len(tags))
            where_clauses.append(f"({tag_conditions})")
            params.extend(tags)

        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

        query_sql = f"""
        SELECT
            score, target_url, model, run_id, verification_run_number,
            trial_number, original_task_id, timestamp, tags, execution_time_ms,
            golden_reason, created_at
        FROM benchmark_verification_scores
        {where_sql}
        ORDER BY timestamp DESC
        LIMIT %s
        """
        params.append(limit)

        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute(query_sql, params)
                results = cursor.fetchall()

                return results
        except Exception as e:
            logger.error(f"Failed to retrieve scores: {e}")
            return []
        finally:
            conn.close()

    def get_baselines(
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

        conn = self._get_connection()
        if not conn:
            return {}

        try:
            # Build query to get most recent score per task
            where_clauses = []
            params = []

            if task_id:
                where_clauses.append("original_task_id = %s")
                params.append(task_id)

            if tags:
                # Check if any of the tags are in the tags JSON array
                tag_conditions = " OR ".join(["tags ? %s"] * len(tags))
                where_clauses.append(f"({tag_conditions})")
                params.extend(tags)

            if target_url:
                where_clauses.append("target_url = %s")
                params.append(target_url)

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

            with conn.cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute(query_sql, params)
                results = cursor.fetchall()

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
            conn.close()

    # Benchmark Runs Tracking Methods

    def register_external_benchmark(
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
        import uuid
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
        success = self.create_benchmark_run(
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

    def create_benchmark_run(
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

        conn = self._get_connection()
        if not conn:
            return False

        try:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO benchmark_runs (
                        run_id, benchmark_type, total_tasks,
                        expected_verifications_per_task, expected_programmatic_per_task,
                        target_url, api_url, agent_commit_id, metadata
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        run_id,
                        benchmark_type,
                        total_tasks,
                        expected_verifications_per_task,
                        expected_programmatic_per_task,
                        target_url,
                        api_url,
                        agent_commit_id,
                        Json(metadata or {}),
                    ),
                )
                conn.commit()
                logger.info(
                    f"Created benchmark run {run_id} ({benchmark_type}): "
                    f"{total_tasks} tasks, {expected_verifications_per_task} vf/task, "
                    f"{expected_programmatic_per_task} prog/task"
                )
                return True
        except Exception as e:
            logger.error(f"Failed to create benchmark run: {e}")
            conn.rollback()
            return False
        finally:
            conn.close()

    def _increment_and_check_complete(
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

        conn = self._get_connection()
        if not conn:
            return False

        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cursor:
                # Atomic increment and fetch current state
                cursor.execute(
                    f"""
                    UPDATE benchmark_runs
                    SET {field} = {field} + %s
                    WHERE run_id = %s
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
                    (increment, run_id),
                )
                result = cursor.fetchone()

                if not result:
                    logger.warning(f"Benchmark run {run_id} not found")
                    conn.rollback()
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
                    cursor.execute(
                        """
                        UPDATE benchmark_runs
                        SET fully_complete = TRUE, completed_at = CURRENT_TIMESTAMP
                        WHERE run_id = %s
                        """,
                        (run_id,),
                    )
                    newly_complete = True
                    logger.info(f"✅ Benchmark {run_id} is now FULLY COMPLETE!")

                conn.commit()
                return newly_complete

        except Exception as e:
            logger.error(f"Failed to increment {field} for {run_id}: {e}")
            try:
                conn.rollback()
            except:
                pass
            return False
        finally:
            conn.close()

    def increment_stage1_complete(self, run_id: str) -> bool:
        """Atomically increment completed_stage1 counter"""
        return self._increment_and_check_complete(run_id, "completed_stage1")

    def increment_stage1_failed(self, run_id: str) -> bool:
        """Atomically increment failed_stage1 counter"""
        return self._increment_and_check_complete(run_id, "failed_stage1")

    def increment_verification_complete(self, run_id: str) -> bool:
        """Atomically increment completed_verifications counter"""
        return self._increment_and_check_complete(run_id, "completed_verifications")

    def increment_programmatic_complete(self, run_id: str) -> bool:
        """Atomically increment completed_programmatic counter"""
        return self._increment_and_check_complete(run_id, "completed_programmatic")

    def get_benchmark_run_status(self, run_id: str) -> Optional[Dict]:
        """Get current status of a benchmark run"""
        if not self.enabled:
            return None

        conn = self._get_connection()
        if not conn:
            return None

        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute(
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
                    WHERE run_id = %s
                    """,
                    (run_id,),
                )
                result = cursor.fetchone()

                if not result:
                    return None

                # Convert to dict and format timestamps
                status = dict(result)
                if status.get("created_at"):
                    status["created_at"] = status["created_at"].isoformat()
                if status.get("completed_at"):
                    status["completed_at"] = status["completed_at"].isoformat()

                return status

        except Exception as e:
            logger.error(f"Failed to get benchmark run status: {e}")
            return None
        finally:
            conn.close()

    def get_all_benchmark_runs(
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

        conn = self._get_connection()
        if not conn:
            return []

        try:
            # Build query with time filter
            # Note: PostgreSQL INTERVAL syntax requires string concatenation
            where_clauses = []
            params = []

            # Add time filter
            where_clauses.append("created_at >= NOW() - INTERVAL '%s hours'")
            # For INTERVAL, we need to use string formatting, not parameterization
            # So we'll build it differently

            if benchmark_type:
                where_clauses.append("benchmark_type = %s")
                params.append(benchmark_type)

            # Build the query with proper INTERVAL syntax
            time_filter = f"created_at >= NOW() - INTERVAL '{hours} hours'"
            if where_clauses and benchmark_type:
                where_sql = f"{time_filter} AND benchmark_type = %s"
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

            with conn.cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute(query, params)
                results = cursor.fetchall()

                # Convert to list of dicts and format timestamps
                runs = []
                for row in results:
                    run = dict(row)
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
            conn.close()


def safe_track_benchmark(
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
                db.increment_stage1_complete(benchmark_id)
            else:
                db.increment_stage1_failed(benchmark_id)
        elif operation == "verification":
            db.increment_verification_complete(benchmark_id)
        elif operation == "programmatic":
            db.increment_programmatic_complete(benchmark_id)
        else:
            logging.warning(f"Unknown benchmark tracking operation: {operation}")
    except Exception as e:
        logging.warning(
            f"Failed to track benchmark {operation} for {benchmark_id}: {e}"
        )
