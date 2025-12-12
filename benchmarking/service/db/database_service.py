"""
Database service implementation for centralized database operations.
This service maintains a single connection pool shared across all callers.
Modal function registration is in app.py.
"""

import asyncio
import json
import logging
from datetime import datetime
from enum import Enum
from typing import Dict, List

import asyncpg

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(name)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

# Retry configuration
MAX_RETRIES = 3
RETRY_DELAY_SECONDS = 1.0


class AllowedIncrementField(str, Enum):
    """Allowed fields for increment operations to prevent SQL injection"""

    COMPLETED_STAGE1 = "completed_stage1"
    FAILED_STAGE1 = "failed_stage1"
    COMPLETED_VERIFICATIONS = "completed_verifications"
    COMPLETED_PROGRAMMATIC = "completed_programmatic"


# Global connection pool
_pool = None


class DatabaseServiceImpl:
    """Implementation of centralized database service with connection pooling"""

    def _is_retryable_error(self, error: Exception) -> bool:
        """Check if an error is retryable (connection-related).

        Args:
            error: The exception that occurred

        Returns:
            True if the error is likely due to a connection issue and retry may help.
        """
        # Connection interface errors
        if isinstance(error, asyncpg.InterfaceError):
            return True

        # Connection doesn't exist errors
        if isinstance(error, asyncpg.ConnectionDoesNotExistError):
            return True

        # OS-level network errors
        if isinstance(error, OSError):
            return True

        # Check error message for connection-related phrases
        # Use specific phrases to avoid false positives (e.g., "connection_log table")
        error_msg = str(error).lower()
        retryable_phrases = [
            "connection is closed",
            "connection was closed",
            "connection already closed",
            "connection refused",
            "connection timed out",
            "connection reset",
            "connection lost",
            "network is unreachable",
            "network unreachable",
            "server closed the connection",
            "terminating connection",
            "ssl connection has been closed",
            "could not connect",
            "failed to connect",
        ]
        if any(phrase in error_msg for phrase in retryable_phrases):
            return True

        return False

    async def _create_pool(self):
        """Create a new connection pool. Internal method."""
        from fundamental_ocean.config import get_database_url, get_schema

        schema = get_schema()
        database_url = get_database_url()

        logger.info(f"Creating async database connection pool (schema: {schema})...")
        pool = await asyncpg.create_pool(
            database_url,
            ssl="prefer",
            min_size=2,
            max_size=20,
            command_timeout=60,
            server_settings={"search_path": f"{schema},public"},
            # Close connections idle for >5 minutes to prevent stale connections
            # after periods of inactivity (PostgreSQL/firewalls may drop idle connections)
            max_inactive_connection_lifetime=300.0,
        )
        logger.info(
            f"✅ Async database connection pool created successfully (schema: {schema})"
        )
        return pool

    async def initialize_pool(self):
        """Initialize the connection pool at container startup"""
        global _pool
        if _pool is not None:
            logger.info("Database pool already initialized")
            return

        try:
            _pool = await self._create_pool()
        except Exception as e:
            logger.error(f"Failed to create connection pool: {e}")
            raise

    async def _reset_pool(self):
        """Reset the connection pool by closing and recreating it."""
        global _pool
        logger.warning("Resetting database connection pool...")

        # Close existing pool if it exists
        if _pool is not None:
            try:
                await _pool.close()
            except Exception as e:
                logger.warning(f"Error closing pool during reset: {e}")
            _pool = None

        # Create new pool
        try:
            _pool = await self._create_pool()
            logger.info("✅ Database connection pool reset successfully")
        except Exception as e:
            logger.error(f"Failed to recreate connection pool: {e}")
            raise

    async def close_pool(self):
        """Close the connection pool at container shutdown"""
        global _pool
        if _pool is not None:
            logger.info("Closing database connection pool...")
            await _pool.close()
            _pool = None
            logger.info("✅ Database connection pool closed")

    @staticmethod
    def _parse_jsonb_fields(row: dict, jsonb_fields: List[str]) -> dict:
        """Parse JSONB fields that asyncpg returns as JSON strings and convert UUID objects to strings."""
        result = dict(row)

        # Convert UUID objects to strings for JSON serialization
        # asyncpg returns UUIDs as uuid.UUID objects which are not JSON serializable
        if "uuid" in result and result["uuid"] is not None:
            result["uuid"] = str(result["uuid"])

        # Parse JSONB fields
        for field in jsonb_fields:
            if field in result and isinstance(result[field], str):
                try:
                    result[field] = json.loads(result[field])
                except (json.JSONDecodeError, TypeError):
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

    async def execute_operation(self, operation: str, params: Dict) -> Dict:
        """
        Execute a database operation with automatic retry on connection failures.

        Args:
            operation: Name of the operation to execute
            params: Parameters for the operation

        Returns:
            Result dictionary with success status and data/error
        """
        global _pool
        last_error = None

        for attempt in range(MAX_RETRIES):
            # Try to initialize pool if it's None
            if _pool is None:
                logger.warning(
                    f"Pool is None (attempt {attempt + 1}/{MAX_RETRIES}), "
                    "attempting to initialize..."
                )
                try:
                    await self.initialize_pool()
                except Exception as e:
                    last_error = e
                    logger.error(f"Failed to initialize pool: {e}")
                    if attempt < MAX_RETRIES - 1:
                        await asyncio.sleep(RETRY_DELAY_SECONDS * (attempt + 1))
                        continue
                    return {
                        "success": False,
                        "error": f"Failed to initialize database pool after {MAX_RETRIES} attempts: {e}",
                    }

            if _pool is None:
                return {"success": False, "error": "Database pool not initialized"}

            conn = None
            try:
                conn = await _pool.acquire()
                result = await self._execute_operation_impl(conn, operation, params)
                return {"success": True, "data": result}

            except Exception as e:
                last_error = e
                logger.error(
                    f"Database operation '{operation}' failed "
                    f"(attempt {attempt + 1}/{MAX_RETRIES}): {e}"
                )

                # Check if this is a retryable error
                if self._is_retryable_error(e) and attempt < MAX_RETRIES - 1:
                    logger.warning(
                        "Retryable error detected, resetting pool and retrying..."
                    )
                    # Clear conn reference before resetting pool to avoid
                    # trying to release a stale connection to the new pool
                    conn = None
                    try:
                        await self._reset_pool()
                    except Exception as reset_error:
                        logger.error(f"Failed to reset pool: {reset_error}")
                        # Continue anyway, next iteration will try to reinitialize

                    await asyncio.sleep(RETRY_DELAY_SECONDS * (attempt + 1))
                    continue

                # Non-retryable error or final attempt
                return {"success": False, "error": str(e)}

            finally:
                # Release connection back to pool if we acquired one
                # Note: conn is set to None before pool reset to avoid releasing
                # a stale connection from the old pool to the new pool
                if conn is not None and _pool is not None:
                    try:
                        await _pool.release(conn)
                    except Exception as release_error:
                        # Pool might have been reset, connection is stale
                        logger.warning(f"Error releasing connection: {release_error}")

        # Should not reach here, but just in case
        return {
            "success": False,
            "error": f"Operation failed after {MAX_RETRIES} attempts: {last_error}",
        }

    async def _execute_operation_impl(self, conn, operation: str, params: Dict):
        """Internal implementation of database operations - dispatches to specific methods"""
        logger.info(f"Executing operation: {operation} with params: {params}")

        # Map operations to their handler methods
        operation_handlers = {
            # Test Cases Operations
            "create_test_case": self._create_test_case,
            "get_test_case": self._get_test_case,
            "get_all_tags": self._get_all_tags,
            "get_test_cases_paginated": self._get_test_cases_paginated,
            "update_test_case": self._update_test_case,
            "delete_test_case": self._delete_test_case,
            "delete_test_cases_batch": self._delete_test_cases_batch,
            "set_test_tags": self._set_test_tags,
            "get_test_cases_by_ids": self._get_test_cases_by_ids,
            "get_extracted_ranges": self._get_extracted_ranges,
            # Score Operations
            "save_programmatic_score": self._save_programmatic_score,
            "get_programmatic_scores": self._get_programmatic_scores,
            # Benchmark Run Tracking Operations
            "create_benchmark_run": self._create_benchmark_run,
            "increment_and_check_complete": self._increment_and_check_complete,
            "get_benchmark_run_status": self._get_benchmark_run_status,
            "get_all_benchmark_runs": self._get_all_benchmark_runs,
            # Metadata Operations
            "add_cancelled_function_ids": self._add_cancelled_function_ids,
            "update_benchmark_metadata": self._update_benchmark_metadata,
            # Grading Operations
            "get_grading_bulk": self._get_grading_bulk,
            "get_grading_single": self._get_grading_single,
            "save_grading": self._save_grading,
            "execute_raw_query": self._execute_raw_query,
        }

        handler = operation_handlers.get(operation)
        if handler is None:
            raise ValueError(f"Unknown operation: {operation}")

        return await handler(conn, params)

    # Test Cases Operations

    async def _create_test_case(self, conn, params: Dict):
        test_case = params["test_case"]
        insert_sql = """
        INSERT INTO benchmark_test_cases
        (task_id, user_query, initial_file, reference_file, golden_query,
         extracted_ranges, golden_query_hash,
         verifiers_dict, supplementary_files, tags, metadata)
        VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)
        """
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
            json.dumps(test_case.get("metadata", {})),
        )
        return True

    async def _get_test_case(self, conn, params: Dict):
        result = await conn.fetchrow(
            """SELECT task_id, user_query, initial_file, reference_file,
               golden_query, extracted_ranges, golden_query_hash,
               verifiers_dict, supplementary_files, tags, golden_diff, metadata,
               verification_script_path, uuid,
               created_at::text as created_at,
               updated_at::text as updated_at
               FROM benchmark_test_cases WHERE task_id = $1""",
            params["task_id"],
        )
        if not result:
            return None
        return self._parse_jsonb_fields(
            result,
            [
                "tags",
                "extracted_ranges",
                "verifiers_dict",
                "supplementary_files",
                "metadata",
            ],
        )

    async def _get_all_tags(self, conn, params: Dict):
        results = await conn.fetch("""
            SELECT DISTINCT jsonb_array_elements_text(tags) as tag
            FROM benchmark_test_cases
            ORDER BY tag
        """)
        return [row["tag"] for row in results]

    async def _get_test_cases_paginated(self, conn, params: Dict):
        page = params["page"]
        page_size = params["page_size"]
        tags = params.get("tags")
        search = params.get("search")

        where_clauses = []
        query_params = []
        param_count = 1

        if tags and len(tags) > 0:
            where_clauses.append(f"""EXISTS (
                SELECT 1 FROM jsonb_array_elements_text(tags) AS tag
                WHERE tag = ANY(${param_count})
            )""")
            query_params.append(tags)
            param_count += 1

        if search and search.strip():
            search_pattern = f"%{search.lower()}%"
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

        where_clause = ""
        if where_clauses:
            where_clause = "WHERE " + " AND ".join(where_clauses)

        offset = (page - 1) * page_size
        query = f"""
            SELECT task_id, user_query, initial_file, reference_file,
                   golden_query, extracted_ranges, golden_query_hash,
                   verifiers_dict, supplementary_files, tags, golden_diff,
                   metadata, uuid,
                   created_at::text as created_at,
                   updated_at::text as updated_at
            FROM benchmark_test_cases
            {where_clause}
            ORDER BY benchmark_test_cases.created_at DESC
            LIMIT ${param_count} OFFSET ${param_count + 1}
        """
        query_params.extend([page_size, offset])

        results = await conn.fetch(query, *query_params)
        return [
            self._parse_jsonb_fields(
                row,
                [
                    "tags",
                    "extracted_ranges",
                    "verifiers_dict",
                    "supplementary_files",
                    "metadata",
                ],
            )
            for row in results
        ]

    async def _update_test_case(self, conn, params: Dict):
        task_id = params["task_id"]
        updates = params["updates"]

        update_fields = []
        query_params = []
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
            "metadata",
        ]:
            if field in updates:
                update_fields.append(f"{field} = ${param_count}")
                if field in [
                    "verifiers_dict",
                    "supplementary_files",
                    "tags",
                    "extracted_ranges",
                    "metadata",
                ]:
                    query_params.append(json.dumps(updates[field]))
                else:
                    query_params.append(updates[field])
                param_count += 1

        if not update_fields:
            return True

        update_sql = f"""
        UPDATE benchmark_test_cases
        SET {", ".join(update_fields)}
        WHERE task_id = ${param_count}
        """
        query_params.append(task_id)

        result = await conn.execute(update_sql, *query_params)
        return result.split()[-1] != "0"

    async def _delete_test_case(self, conn, params: Dict):
        result = await conn.execute(
            "DELETE FROM benchmark_test_cases WHERE task_id = $1",
            params["task_id"],
        )
        return result.split()[-1] != "0"

    async def _delete_test_cases_batch(self, conn, params: Dict):
        task_ids = params["task_ids"]
        if not task_ids:
            return {"success": True, "deleted_count": 0, "deleted_ids": []}

        deleted_rows = await conn.fetch(
            """
            DELETE FROM benchmark_test_cases
            WHERE task_id = ANY($1)
            RETURNING task_id
            """,
            task_ids,
        )
        deleted_ids = [row["task_id"] for row in deleted_rows]
        return {
            "success": True,
            "deleted_count": len(deleted_ids),
            "deleted_ids": deleted_ids,
        }

    async def _set_test_tags(self, conn, params: Dict):
        task_id = params["task_id"]
        tags = params["tags"]
        sanitized_tags = [
            tag.strip().lower().replace(" ", "_").replace("-", "_")
            for tag in tags
            if tag.strip()
        ]

        result = await conn.execute(
            "UPDATE benchmark_test_cases SET tags = $1 WHERE task_id = $2",
            json.dumps(sanitized_tags),
            task_id,
        )
        return result.split()[-1] != "0"

    async def _get_test_cases_by_ids(self, conn, params: Dict):
        task_ids = params["task_ids"]
        if not task_ids:
            return {}

        results = await conn.fetch(
            """
            SELECT task_id, user_query, initial_file, reference_file,
            golden_query, extracted_ranges, golden_query_hash,
            verifiers_dict, supplementary_files, tags, golden_diff, metadata,
            verification_script_path, uuid,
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
                    "metadata",
                ],
            )
            for row in results
        }

    async def _get_extracted_ranges(self, conn, params: Dict):
        result = await conn.fetchrow(
            """SELECT extracted_ranges, golden_query_hash
               FROM benchmark_test_cases WHERE task_id = $1""",
            params["task_id"],
        )
        if result:
            parsed = self._parse_jsonb_fields(result, ["extracted_ranges"])
            return {
                "extracted_ranges": parsed.get("extracted_ranges", []),
                "golden_query_hash": parsed.get("golden_query_hash"),
            }
        return None

    # Score Operations

    async def _save_programmatic_score(self, conn, params: Dict):
        score_data_dict = params["score_data"]
        verification_type = params["verification_type"]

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

        ranges = score_data_dict.get("metadata", {}).get("ranges_compared", [])
        golden_query_hash = score_data_dict.get("metadata", {}).get("golden_query_hash")

        # Convert timestamp string to datetime object if it's a string
        timestamp = score_data_dict["timestamp"]
        if isinstance(timestamp, str):
            timestamp = datetime.fromisoformat(timestamp)

        await conn.execute(
            insert_sql,
            score_data_dict["score"],
            score_data_dict["original_task_id"],
            score_data_dict["request_id"],
            score_data_dict["trial_number"],
            json.dumps(ranges) if ranges else None,
            golden_query_hash,
            len(ranges) if ranges else 0,
            score_data_dict["model"],
            timestamp,
            score_data_dict.get("execution_time_ms"),
            score_data_dict.get("golden_file"),
            score_data_dict.get("metadata", {}).get("output_file"),
            json.dumps(score_data_dict.get("metadata", {})),
            verification_type if verification_type else "from_range",
            score_data_dict["target_url"],
            json.dumps(score_data_dict.get("tags"))
            if score_data_dict.get("tags")
            else None,
            score_data_dict.get("annotated_output_file"),
        )

        # Update benchmark_runs metadata with raw programmatic score
        run_id = score_data_dict["request_id"]
        score_entry = {
            "task_id": score_data_dict["original_task_id"],
            "score": score_data_dict["score"],
            "timestamp": timestamp.isoformat(),
            "trial_number": score_data_dict["trial_number"],
        }

        # Use JSONB operations to atomically append to programmatic_scores array
        await conn.execute(
            """
            UPDATE benchmark_runs
            SET metadata = COALESCE(metadata, '{}'::jsonb) ||
                jsonb_build_object(
                    'programmatic_scores',
                    COALESCE(metadata->'programmatic_scores', '[]'::jsonb) || $1::jsonb
                )
            WHERE run_id = $2
        """,
            json.dumps(score_entry),
            run_id,
        )

        return True

    async def _get_programmatic_scores(self, conn, params: Dict):
        task_id = params.get("task_id")
        run_id = params.get("run_id")
        limit = params.get("limit", 1000)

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
        query_params = []
        param_count = 1

        if task_id:
            query += f" AND original_task_id = ${param_count}"
            query_params.append(task_id)
            param_count += 1

        if run_id:
            query += f" AND run_id = ${param_count}"
            query_params.append(run_id)
            param_count += 1

        query += f" ORDER BY timestamp DESC LIMIT ${param_count}"
        query_params.append(limit)

        results = await conn.fetch(query, *query_params)

        results_list = []
        for row in results:
            result = self._parse_jsonb_fields(
                row, ["ranges_compared", "metadata", "tags"]
            )
            if result.get("ranges_compared") is None:
                result["ranges_compared"] = []
            if result.get("timestamp"):
                result["timestamp"] = result["timestamp"].isoformat()
            results_list.append(result)

        return results_list

    # Benchmark Run Tracking Operations

    async def _create_benchmark_run(self, conn, params: Dict):
        await conn.execute(
            """
            INSERT INTO benchmark_runs (
                run_id, benchmark_type, total_tasks,
                expected_verifications_per_task, expected_programmatic_per_task,
                target_url, api_url, agent_commit_id, metadata
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
            """,
            params["run_id"],
            params["benchmark_type"],
            params["total_tasks"],
            params["expected_verifications_per_task"],
            params["expected_programmatic_per_task"],
            params.get("target_url"),
            params.get("api_url"),
            params.get("agent_commit_id"),
            json.dumps(params.get("metadata", {})),
        )
        return True

    async def _increment_and_check_complete(self, conn, params: Dict):
        field = params["field"]
        increment = params.get("increment", 1)
        run_id = params["run_id"]

        # Validate field name against allowlist to prevent SQL injection
        # Field names cannot be parameterized in PostgreSQL, so we use validation
        allowed_fields = {e.value for e in AllowedIncrementField}
        if field not in allowed_fields:
            raise ValueError(
                f"Invalid field name: {field}. Must be one of: {allowed_fields}"
            )

        # Use validated field name in query (safe because it's from allowlist)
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
            return {"newly_complete": False}

        benchmark_type = result["benchmark_type"]
        total_tasks = result["total_tasks"]
        completed_stage1 = result["completed_stage1"]
        failed_stage1 = result["failed_stage1"]
        expected_vf_per_task = result["expected_verifications_per_task"]
        expected_prog_per_task = result["expected_programmatic_per_task"]
        completed_vf = result["completed_verifications"]
        completed_prog = result["completed_programmatic"]
        was_complete = result["fully_complete"]

        if benchmark_type == "external":
            expected_vf_total = total_tasks * expected_vf_per_task
            expected_prog_total = total_tasks * expected_prog_per_task
            all_vf_done = completed_vf >= expected_vf_total
            all_prog_done = completed_prog >= expected_prog_total
            is_now_complete = all_vf_done and all_prog_done
        else:
            all_stage1_done = (completed_stage1 + failed_stage1) >= total_tasks
            expected_vf_total = completed_stage1 * expected_vf_per_task
            expected_prog_total = completed_stage1 * expected_prog_per_task
            all_vf_done = completed_vf >= expected_vf_total
            all_prog_done = completed_prog >= expected_prog_total
            is_now_complete = all_stage1_done and all_vf_done and all_prog_done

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

        return {"newly_complete": newly_complete}

    async def _get_benchmark_run_status(self, conn, params: Dict):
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
            params["run_id"],
        )

        if not result:
            return None

        status = self._parse_jsonb_fields(result, ["metadata"])
        if status.get("created_at"):
            status["created_at"] = status["created_at"].isoformat()
        if status.get("completed_at"):
            status["completed_at"] = status["completed_at"].isoformat()

        return status

    async def _get_all_benchmark_runs(self, conn, params: Dict):
        hours = params.get("hours", 48)
        benchmark_type = params.get("benchmark_type")

        # Validate hours as numeric and within reasonable bounds
        hours = int(hours)
        hours = max(1, min(hours, 8760))  # Cap between 1 hour and 1 year

        query_params = []
        param_count = 1

        # Use parameterized INTERVAL with make_interval function
        time_filter = f"created_at >= NOW() - make_interval(hours => ${param_count})"
        query_params.append(hours)
        param_count += 1

        if benchmark_type:
            where_sql = f"{time_filter} AND benchmark_type = ${param_count}"
            query_params.append(benchmark_type)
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

        results = await conn.fetch(query, *query_params)

        runs = []
        for row in results:
            run = self._parse_jsonb_fields(row, ["metadata"])
            if run.get("created_at"):
                run["created_at"] = run["created_at"].isoformat()
            if run.get("completed_at"):
                run["completed_at"] = run["completed_at"].isoformat()
            runs.append(run)

        return runs

    # Metadata Operations

    async def _add_cancelled_function_ids(self, conn, params: Dict):
        """Add function IDs to cancelled_function_ids array in metadata"""
        run_id = params["run_id"]
        function_ids = params["function_ids"]

        # Use JSONB operations to append to array
        await conn.execute(
            """
            UPDATE benchmark_runs
            SET metadata = COALESCE(metadata, '{}'::jsonb) ||
                jsonb_build_object(
                    'cancelled_function_ids',
                    COALESCE(metadata->'cancelled_function_ids', '[]'::jsonb) || $1::jsonb
                )
            WHERE run_id = $2
        """,
            json.dumps(function_ids),
            run_id,
        )
        return True

    async def _update_benchmark_metadata(self, conn, params: Dict):
        """Update the entire metadata field for a benchmark run"""
        run_id = params["run_id"]
        metadata = params["metadata"]

        # Replace the entire metadata field
        await conn.execute(
            """
            UPDATE benchmark_runs
            SET metadata = $1::jsonb
            WHERE run_id = $2
        """,
            json.dumps(metadata),
            run_id,
        )
        return True

    # Grading Operations

    async def _get_grading_bulk(self, conn, params: Dict):
        """Get grading counts grouped by task/run for a benchmark"""
        benchmark_id = params["benchmark_id"]

        query = """
            SELECT
                task_id,
                run_number,
                COUNT(*) as grading_count,
                array_agg(DISTINCT tester_name) as testers
            FROM benchmark_grading
            WHERE benchmark_id = $1
            GROUP BY task_id, run_number
        """
        rows = await conn.fetch(query, benchmark_id)

        # Convert to map for easy lookup
        grading_map = {}
        for row in rows:
            key = f"{row['task_id']}_{row['run_number']}"
            count = int(row["grading_count"])
            grading_map[key] = {"count": count, "testers": row["testers"]}

        return {"benchmark_id": benchmark_id, "gradings": grading_map}

    async def _get_grading_single(self, conn, params: Dict):
        """Get specific grading data for a task/run/tester"""
        benchmark_id = params["benchmark_id"]
        task_id = params["task_id"]
        run_number = params["run_number"]
        tester_name = params["tester_name"]

        query = """
            SELECT * FROM benchmark_grading
            WHERE benchmark_id = $1 AND task_id = $2 AND run_number = $3 AND tester_name = $4
        """
        row = await conn.fetchrow(query, benchmark_id, task_id, run_number, tester_name)

        return {"exists": row is not None, "grading": dict(row) if row else None}

    async def _save_grading(self, conn, params: Dict):
        """Save or update grading data using UPSERT"""
        query = """
            INSERT INTO benchmark_grading (
                environment, tester_name, benchmark_id, task_id, run_number, tags,
                tabs_graded, accuracy_completeness_score, accuracy_cell_contents_score,
                accuracy_cell_placement_score, accuracy_comments, format_column_widths_score,
                format_alignment_score, format_decimal_places_score, format_colors_score,
                format_negative_numbers_score, format_thousands_separator_score, format_comments
            ) VALUES (
                $1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16, $17, $18
            )
            ON CONFLICT (benchmark_id, task_id, run_number, tester_name)
            DO UPDATE SET
                environment = EXCLUDED.environment,
                tags = EXCLUDED.tags,
                tabs_graded = EXCLUDED.tabs_graded,
                accuracy_completeness_score = EXCLUDED.accuracy_completeness_score,
                accuracy_cell_contents_score = EXCLUDED.accuracy_cell_contents_score,
                accuracy_cell_placement_score = EXCLUDED.accuracy_cell_placement_score,
                accuracy_comments = EXCLUDED.accuracy_comments,
                format_column_widths_score = EXCLUDED.format_column_widths_score,
                format_alignment_score = EXCLUDED.format_alignment_score,
                format_decimal_places_score = EXCLUDED.format_decimal_places_score,
                format_colors_score = EXCLUDED.format_colors_score,
                format_negative_numbers_score = EXCLUDED.format_negative_numbers_score,
                format_thousands_separator_score = EXCLUDED.format_thousands_separator_score,
                format_comments = EXCLUDED.format_comments,
                updated_at = CURRENT_TIMESTAMP
            RETURNING item_id, (xmax = 0) AS inserted
        """

        row = await conn.fetchrow(
            query,
            params["environment"],
            params["tester_name"],
            params["benchmark_id"],
            params["task_id"],
            params["run_number"],
            json.dumps(params["tags"]),
            params["tabs_graded"],
            params["accuracy_completeness_score"],
            params["accuracy_cell_contents_score"],
            params["accuracy_cell_placement_score"],
            params["accuracy_comments"],
            params["format_column_widths_score"],
            params["format_alignment_score"],
            params["format_decimal_places_score"],
            params["format_colors_score"],
            params["format_negative_numbers_score"],
            params["format_thousands_separator_score"],
            params["format_comments"],
        )

        return {
            "success": True,
            "item_id": row["item_id"],
            "wasUpdate": not row["inserted"],
        }

    async def _execute_raw_query(self, conn, params: Dict):
        """Execute raw SQL query (read-only, for Google Sheets)"""
        query = params["query"]
        rows = await conn.fetch(query)

        # Convert asyncpg.Record objects to dicts
        result_rows = [dict(row) for row in rows]

        return {"rows": result_rows}
