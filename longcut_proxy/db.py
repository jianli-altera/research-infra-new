"""
Database utilities for storing benchmark scores in PostgreSQL
"""

import json
import logging
import os
from pydantic import BaseModel
from datetime import datetime
from typing import Dict, List, Optional, Any

import psycopg2
from psycopg2.extras import Json, RealDictCursor

logger = logging.getLogger(__name__)


class TaskDefinition(BaseModel):
    """Structure for individual task context"""

    request_id: str  # benchmark request id
    original_task_id: str  # original task id
    task_description: str

    task_id: str  # task id for this specific run
    trial_number: int  # trial number of this specific run
    num_verification_runs: int  # number of verification trials for this run

    spreadsheet_template_file: str
    reference_data_files: List[str]
    model: str
    tags: List[str] = []
    agent_commit_id: Optional[str] = None  # Git commit ID to checkout before running
    agent_mode: Optional[str] = None  # Agent mode for benchmark testing

    # Benchmark specific fields
    golden_file: Optional[str] = None
    golden_query: Optional[str] = None
    golden_diff: Optional[str] = None

    verification_script_path: Optional[str] = None
    programmatic_only: bool = (
        False  # If True, run only programmatic verification (skip agentic)
    )


class ScoreDataPoint(TaskDefinition):
    """Benchmark score data point that extends TaskDefinition"""

    score: float  # The benchmark score (0-10)
    timestamp: Any  # Can be datetime or string
    metadata: dict = {}  # Additional metadata

    annotated_output_file: Optional[str] = None
    verifier_run_number: int  # Which run of the verifier for this task run
    execution_time_ms: Optional[int] = None
    target_url: Optional[str] = None
    golden_reason: Optional[str] = None


class BenchmarkDatabase:
    """Handles database operations for benchmark scores"""

    def __init__(self):
        """Initialize database connection using centralized configuration"""
        # Use centralized database configuration from fundamental_ocean.config
        from fundamental_ocean.config import CLOUDSQL_CONFIG

        self.connection_params = {
            "host": CLOUDSQL_CONFIG["host"],
            "port": CLOUDSQL_CONFIG["port"],
            "database": CLOUDSQL_CONFIG["database"],
            "user": CLOUDSQL_CONFIG["user"],
            "password": CLOUDSQL_CONFIG["password"],
            "sslmode": "prefer",
        }

        # Validate connection parameters
        if not self.connection_params.get("password"):
            logger.warning("Missing database password in configuration")
            self.enabled = False
        else:
            self.enabled = True
            # self._ensure_table_exists()
            # self._ensure_test_cases_table_exists()
            # self._ensure_programmatic_scores_table_exists()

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

    def _ensure_table_exists(self):
        """Create the benchmark_scores table if it doesn't exist"""
        create_table_sql = """
        CREATE TABLE IF NOT EXISTS benchmark_verification_scores (
            id SERIAL PRIMARY KEY,
            score FLOAT NOT NULL,
            target_url TEXT,
            model VARCHAR(100),
            run_id VARCHAR(255),
            verification_run_number INTEGER NOT NULL,
            trial_number INTEGER NOT NULL,
            original_task_id VARCHAR(255),
            timestamp TIMESTAMP WITH TIME ZONE NOT NULL,
            tags JSONB,
            execution_time_ms INTEGER,
            golden_reason TEXT,
            existing_run_id VARCHAR(255),
            created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
        );
        """

        create_indexes_sql = """
        -- Create indexes for common queries
        CREATE INDEX IF NOT EXISTS idx_original_task_id ON benchmark_verification_scores(original_task_id);
        CREATE INDEX IF NOT EXISTS idx_timestamp ON benchmark_verification_scores(timestamp);
        CREATE INDEX IF NOT EXISTS idx_model ON benchmark_verification_scores(model);
        CREATE INDEX IF NOT EXISTS idx_run_id ON benchmark_verification_scores(run_id);
        CREATE INDEX IF NOT EXISTS idx_verification_run_number ON benchmark_verification_scores(verification_run_number);
        CREATE INDEX IF NOT EXISTS idx_trial_number ON benchmark_verification_scores(trial_number);
        CREATE INDEX IF NOT EXISTS idx_score ON benchmark_verification_scores(score);
        CREATE INDEX IF NOT EXISTS idx_tags ON benchmark_verification_scores USING GIN(tags);
        CREATE INDEX IF NOT EXISTS idx_existing_run_id ON benchmark_verification_scores(existing_run_id);
        """

        conn = self._get_connection()
        if not conn:
            print("🔵 Failed to get database connection")
            return
        print("🔵 Got database connection")

        try:
            with conn.cursor() as cursor:
                # Step 1: Create table (if it doesn't exist)
                try:
                    cursor.execute(create_table_sql)
                    conn.commit()
                    logger.info("Table created or already exists")
                except Exception as e:
                    logger.warning(
                        f"Table creation warning (likely already exists): {e}"
                    )
                    conn.rollback()

                # Step 2: Create indexes - separate transaction
                try:
                    cursor.execute(create_indexes_sql)
                    conn.commit()
                    logger.info("Indexes created or already exist")
                except Exception as e:
                    logger.warning(f"Index creation warning: {e}")
                    conn.rollback()

        except Exception as e:
            logger.error(f"Failed to create table: {e}")
            try:
                conn.rollback()
            except (psycopg2.InterfaceError, psycopg2.OperationalError):
                pass  # Connection already closed, transaction was rolled back by server
        finally:
            conn.close()

    def _ensure_test_cases_table_exists(self):
        """Create the benchmark_test_cases table to replace JSONL file"""
        create_table_sql = """
        CREATE TABLE IF NOT EXISTS benchmark_test_cases (
            task_id VARCHAR(255) PRIMARY KEY,
            user_query TEXT NOT NULL,
            initial_file TEXT NOT NULL,
            reference_file TEXT DEFAULT '',
            golden_query TEXT,
            golden_diff TEXT,
            extracted_ranges JSONB DEFAULT '[]'::jsonb,
            golden_query_hash VARCHAR(64),
            verifiers_dict JSONB DEFAULT '{"check_content": true, "check_formatting": true}'::jsonb,
            supplementary_files JSONB DEFAULT '[]'::jsonb,
            tags JSONB DEFAULT '[]'::jsonb,
            verification_script_path VARCHAR(255)
        );
        """

        conn = self._get_connection()
        if not conn:
            logger.error("Failed to get database connection")
            return

        # Also add migration for existing tables
        alter_table_sql = """
        ALTER TABLE benchmark_test_cases
        ADD COLUMN IF NOT EXISTS golden_diff TEXT;

        ALTER TABLE benchmark_test_cases
        ADD COLUMN IF NOT EXISTS extracted_ranges JSONB DEFAULT '[]'::jsonb;

        ALTER TABLE benchmark_test_cases
        ADD COLUMN IF NOT EXISTS golden_query_hash VARCHAR(64);

        ALTER TABLE benchmark_test_cases
        ADD COLUMN IF NOT EXISTS verification_script_path VARCHAR(255);
        """

        try:
            with conn.cursor() as cursor:
                cursor.execute(create_table_sql)
                # Add column if table already exists
                cursor.execute(alter_table_sql)
                conn.commit()
                logger.info("Test cases table created/verified with golden_diff column")
        except Exception as e:
            logger.error(f"Failed to create test cases table: {e}")
            try:
                conn.rollback()
            except (psycopg2.InterfaceError, psycopg2.OperationalError):
                pass  # Connection already closed, transaction was rolled back by server
        finally:
            conn.close()

    def _ensure_programmatic_scores_table_exists(self):
        """Create the benchmark_programmatic_scores table for programmatic validation results"""
        create_table_sql = """
        CREATE TABLE IF NOT EXISTS benchmark_programmatic_scores (
            id SERIAL PRIMARY KEY,
            score FLOAT NOT NULL,
            target_url TEXT,
            model VARCHAR(100),
            run_id VARCHAR(255),
            trial_number INTEGER NOT NULL,
            original_task_id VARCHAR(255) NOT NULL,
            timestamp TIMESTAMP WITH TIME ZONE NOT NULL,
            tags JSONB,
            ranges_compared JSONB DEFAULT '[]'::jsonb,
            golden_query_hash VARCHAR(64),
            num_ranges INTEGER,
            execution_time_ms INTEGER,
            golden_file TEXT,
            output_file TEXT,
            metadata JSONB DEFAULT '{}'::jsonb,
            verification_type VARCHAR(100),
            created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
            annotated_output_file TEXT
        );
        """

        create_indexes_sql = """
        -- Create indexes for common queries
        CREATE INDEX IF NOT EXISTS idx_prog_original_task_id ON benchmark_programmatic_scores(original_task_id);
        CREATE INDEX IF NOT EXISTS idx_prog_timestamp ON benchmark_programmatic_scores(timestamp);
        CREATE INDEX IF NOT EXISTS idx_prog_run_id ON benchmark_programmatic_scores(run_id);
        CREATE INDEX IF NOT EXISTS idx_prog_score ON benchmark_programmatic_scores(score);
        CREATE INDEX IF NOT EXISTS idx_prog_golden_query_hash ON benchmark_programmatic_scores(golden_query_hash);
        """

        alter_table_sql = """
        ALTER TABLE benchmark_programmatic_scores
        ADD COLUMN IF NOT EXISTS verification_type VARCHAR(100);

        ALTER TABLE benchmark_programmatic_scores
        ADD COLUMN IF NOT EXISTS target_url TEXT;

        ALTER TABLE benchmark_programmatic_scores
        ADD COLUMN IF NOT EXISTS model VARCHAR(100);

        ALTER TABLE benchmark_programmatic_scores
        ADD COLUMN IF NOT EXISTS tags JSONB;

        ALTER TABLE benchmark_programmatic_scores
        ADD COLUMN IF NOT EXISTS annotated_output_file TEXT;
        """

        conn = self._get_connection()
        if not conn:
            logger.error(
                "Failed to get database connection for programmatic scores table"
            )
            return

        try:
            with conn.cursor() as cursor:
                # Create table
                try:
                    cursor.execute(create_table_sql)
                    cursor.execute(alter_table_sql)
                    conn.commit()
                    logger.info("Programmatic scores table created or already exists")
                except Exception as e:
                    logger.warning(
                        f"Programmatic scores table creation warning (likely already exists): {e}"
                    )
                    conn.rollback()

                # Create indexes
                try:
                    cursor.execute(create_indexes_sql)
                    conn.commit()
                    logger.info("Programmatic scores indexes created or already exist")
                except Exception as e:
                    logger.warning(f"Programmatic scores index creation warning: {e}")
                    conn.rollback()

        except Exception as e:
            logger.error(f"Failed to create programmatic scores table: {e}")
            try:
                conn.rollback()
            except (psycopg2.InterfaceError, psycopg2.OperationalError):
                pass
        finally:
            conn.close()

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

    def get_all_test_cases(self) -> List[Dict]:
        """Get all test cases"""
        if not self.enabled:
            return []

        conn = self._get_connection()
        if not conn:
            return []

        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute("""
                    SELECT *,
                    created_at::text as created_at,
                    updated_at::text as updated_at
                    FROM benchmark_test_cases
                """)
                results = cursor.fetchall()
                return [dict(row) for row in results]
        except Exception as e:
            logger.error(f"Failed to get all test cases: {e}")
            return []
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

    def get_test_cases_by_tags(
        self, tags: List[str], require_all: bool = False
    ) -> List[Dict]:
        """
        Get test cases that have specific tags

        Args:
            tags: List of tags to match
            require_all: If True, get only cases that have ALL tags.
                        If False, get cases that have ANY of the tags.

        Returns:
            List of test cases matching the tag criteria
        """
        if not self.enabled or not tags:
            return []

        conn = self._get_connection()
        if not conn:
            return []

        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cursor:
                if require_all:
                    # Get cases that have ALL specified tags
                    cursor.execute(
                        """
                        SELECT *,
                        created_at::text as created_at,
                        updated_at::text as updated_at
                        FROM benchmark_test_cases
                        WHERE tags @> %s
                        """,
                        (Json(tags),),
                    )
                else:
                    # Get cases that have ANY of the specified tags
                    cursor.execute(
                        """
                        SELECT *,
                        created_at::text as created_at,
                        updated_at::text as updated_at
                        FROM benchmark_test_cases
                        WHERE tags ?| %s
                        """,
                        (tags,),
                    )

                results = cursor.fetchall()
                return [dict(row) for row in results]
        except Exception as e:
            logger.error(f"Failed to get test cases by tags: {e}")
            return []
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

        # Build WHERE clause safely - use string concatenation instead of f-string
        where_sql = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""

        # Use string concatenation instead of f-string for SQL construction
        query_sql = (
            """
        SELECT
            score, target_url, model, run_id, verification_run_number,
            trial_number, original_task_id, timestamp, tags, execution_time_ms,
            golden_reason, created_at
        FROM benchmark_verification_scores
        """
            + where_sql
            + """
        ORDER BY timestamp DESC
        LIMIT %s
        """
        )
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

            # Build WHERE clause safely - use string concatenation instead of f-string
            where_sql = (
                ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""
            )

            # Use DISTINCT ON to get one row per task (the most recent)
            # Use string concatenation instead of f-string for SQL construction
            query_sql = (
                """
            SELECT DISTINCT ON (original_task_id)
                original_task_id,
                score,
                timestamp
            FROM benchmark_programmatic_scores
            """
                + where_sql
                + """
            ORDER BY original_task_id, timestamp DESC
            """
            )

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
