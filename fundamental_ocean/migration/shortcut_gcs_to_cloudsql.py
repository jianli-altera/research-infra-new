#!/usr/bin/env python3
"""
Stream benchmark traces directly from GCS to CloudSQL without local downloads.
Reads from shortcut_bg_task bucket and uploads to shortcut-infra CloudSQL.

Usage:
    # Migrate all traces
    uv run python fundamental_ocean/migration/shortcut_gcs_to_cloudsql.py

    # Migrate traces from the last 3 days
    uv run python fundamental_ocean/migration/shortcut_gcs_to_cloudsql.py --days 3

    # Migrate traces created after a specific date
    uv run python fundamental_ocean/migration/shortcut_gcs_to_cloudsql.py --since 2025-09-26

    # Test mode with one folder
    uv run python fundamental_ocean/migration/shortcut_gcs_to_cloudsql.py --test
"""

import json
import psycopg2
from typing import Dict, List, Optional
from datetime import datetime, timedelta, timezone
import argparse
import hashlib
from fundamental_ocean.models.models import (
    VerificationResult,
    AgentTrace,
    BenchmarkExecution,
)
from importlib.resources import files
from fundamental_ocean.config import get_database_url, get_gcs_bucket
from fundamental_ocean.migration.utils.db_utils import model_to_dict
from fundamental_ocean.migration.utils.gcs_utils import (
    read_json_from_gcs,
    create_gcs_client,
    list_request_folders,
)

CLOUDSQL_CONNECTION_STRING = get_database_url() or ""
GCS_BUCKET = get_gcs_bucket() or "shortcut-bg-task"

print(f"CLOUDSQL_CONNECTION_STRING: {CLOUDSQL_CONNECTION_STRING}")
print(f"GCS_BUCKET: {GCS_BUCKET}")


def generate_trace_hash(task_def: Dict, task_result: Dict) -> str:
    """Generate a short hash to ensure unique trace IDs for multiple runs."""
    # Create a unique string from task definition and result
    unique_content = json.dumps(
        {
            "task_id": task_def.get("task_id", ""),
            "original_task_id": task_def.get("original_task_id", ""),
            "trial_number": task_def.get("trial_number", ""),
            "timestamp": task_result.get("timestamp", ""),
            "total_time_ms": task_result.get("total_time_ms", ""),
        },
        sort_keys=True,
    )

    # Generate a short hash (first 8 characters)
    return hashlib.md5(unique_content.encode()).hexdigest()[:8]


class GCSToCloudSQLMigrator:
    def __init__(
        self,
        cloudsql_connection_string: str,
        gcs_bucket_name: str,
        timeframe_days: Optional[int] = None,
    ):
        """Initialize with CloudSQL connection and GCS bucket.

        Args:
            cloudsql_connection_string: CloudSQL connection string
            gcs_bucket_name: GCS bucket name
            timeframe_days: Only process traces created within this many days (None = all traces)
        """
        self.cloudsql_connection = cloudsql_connection_string
        self.bucket_name = gcs_bucket_name
        self.conn = None

        # Initialize storage client with credentials if available
        self.storage_client = create_gcs_client()

        self.timeframe_days = timeframe_days
        self.cutoff_date = None
        if timeframe_days:
            self.cutoff_date = datetime.now(timezone.utc) - timedelta(
                days=timeframe_days
            )
            print(f"📅 Filtering traces created after: {self.cutoff_date.isoformat()}")

    def connect_db(self):
        """Connect to CloudSQL."""
        try:
            self.conn = psycopg2.connect(self.cloudsql_connection)
            self.conn.autocommit = False
            print("✅ Connected to CloudSQL")
        except Exception as e:
            print(f"❌ Failed to connect to CloudSQL: {e}")
            raise

    def disconnect_db(self):
        """Disconnect from CloudSQL."""
        if self.conn:
            self.conn.close()
            print("Disconnected from CloudSQL")

    def get_all_trace_data_from_gcs(self, request_folder: str) -> List[Dict]:
        """Get trace data from GCS for all tasks in a request folder."""
        all_traces = []

        try:
            # List all files in the request folder to find task files
            bucket = self.storage_client.bucket(self.bucket_name)
            blobs = bucket.list_blobs(prefix=f"{request_folder}/")

            task_files = {}
            all_files = []
            for blob in blobs:
                filename = blob.name.split("/")[-1]
                all_files.append(filename)
                if (
                    filename.startswith("task_")
                    and filename.endswith(".json")
                    and not filename.endswith("_result.json")
                ):
                    # This is a task definition file like "task_{uuid}.json"
                    task_id = filename.replace("task_", "").replace(".json", "")
                    task_files[task_id] = {
                        "definition": blob.name,
                        "result": blob.name.replace(".json", "_result.json"),
                    }

            if not task_files:
                print(f"❌ No task files found in {request_folder}")
                print(
                    f"   Files found: {all_files[:10]}..."
                )  # Show first 10 files for debugging
                return []

            print(f"  📋 Found {len(task_files)} tasks to process")

            # Read metadata once for all tasks
            metadata_path = f"{request_folder}/metadata.json"
            metadata = (
                read_json_from_gcs(self.bucket_name, metadata_path, self.storage_client)
                or {}
            )

            # Process each task
            for task_id, task_paths in task_files.items():
                trace_data = self.get_single_task_trace_data(
                    request_folder, task_id, task_paths, metadata
                )
                if trace_data:
                    all_traces.append(trace_data)

        except Exception as e:
            print(f"❌ Error scanning request folder '{request_folder}': {e}")

        return all_traces

    def get_single_task_trace_data(
        self, request_folder: str, task_id: str, task_paths: Dict, metadata: Dict
    ) -> Optional[Dict]:
        """Get trace data for a single task."""
        print(f"    Processing task: {task_id}")

        # Task definition and result files
        task_def_path = task_paths["definition"]
        task_result_path = task_paths["result"]

        task_def = read_json_from_gcs(
            self.bucket_name, task_def_path, self.storage_client
        )
        task_result = read_json_from_gcs(
            self.bucket_name, task_result_path, self.storage_client
        )

        if not task_def or not task_result:
            print(f"      ❌ Missing task definition or result files for {task_id}")
            return None

        # Check if the dictionaries have required fields
        if not task_def.get("request_id"):
            print(
                f"      ❌ Task definition missing request_id. Keys found: {list(task_def.keys())}"
            )
            return None

        # Check for task_id - it could be either 'original_task_id' or 'task_id'
        if not (task_def.get("original_task_id") or task_def.get("task_id")):
            print(
                f"      ❌ Task definition missing task_id or original_task_id. Keys found: {list(task_def.keys())}"
            )
            return None

        if "conversation_parts" not in task_result:
            print(
                f"      ❌ Task result missing conversation_parts. Keys found: {list(task_result.keys())}"
            )
            return None

        # Skip failed tasks
        if not task_result.get("success", True) or task_result.get("error"):
            print(f"      ⚠️ Skipping failed task {task_id}")
            return None

        # Read verification results from GCS
        verification_results = self.extract_verifications_from_gcs(
            request_folder, task_def, task_id
        )

        # Create trace data structure
        trace_data = self.create_trace_from_gcs_data(
            task_def, task_result, verification_results, metadata
        )

        return trace_data

    def extract_verifications_from_gcs(
        self, request_folder: str, task_def: Dict, task_id: str
    ) -> List[Dict]:
        """Extract verification results directly from GCS."""
        verification_results = []

        # Look for verification folders under the task folder
        # Structure: task/{request-id}/task_{task-id}/verifications/verification_X/
        task_folder_path = f"{request_folder}/task_{task_id}"

        # Read verification summary
        summary_path = f"{task_folder_path}/verifications/summary.json"
        summary_data = (
            read_json_from_gcs(self.bucket_name, summary_path, self.storage_client)
            or {}
        )

        # List verification directories
        bucket = self.storage_client.bucket(self.bucket_name)
        verification_blobs = bucket.list_blobs(
            prefix=f"{task_folder_path}/verifications/verification_"
        )

        verification_dirs = set()
        for blob in verification_blobs:
            path_parts = blob.name.split("/")
            if "verification_" in blob.name:
                for i, part in enumerate(path_parts):
                    if part.startswith("verification_"):
                        ver_path = "/".join(path_parts[: i + 1])
                        verification_dirs.add(ver_path)
                        break

        for i, ver_dir in enumerate(sorted(verification_dirs)):
            try:
                ver_parts = ver_dir.split("/")
                if len(ver_parts) == 0:
                    print(f"❌ Invalid verification directory path: {ver_dir}")
                    continue
                ver_name = ver_parts[-1]  # e.g., "verification_0"
                result_path = f"{ver_dir}/result.json"
            except Exception as e:
                print(f"❌ Error parsing verification directory '{ver_dir}': {e}")
                continue

            result_data = read_json_from_gcs(
                self.bucket_name, result_path, self.storage_client
            )
            if not result_data:
                continue

            # Skip failed verifications
            if not result_data.get("success", True) or result_data.get("error"):
                continue

            # Get verification output files
            output_files = []
            output_blobs = bucket.list_blobs(prefix=f"{ver_dir}/outputs/")
            for blob in output_blobs:
                if not blob.name.endswith("/"):
                    output_files.append(f"gs://{self.bucket_name}/{blob.name}")

            # Extract score and reason from summary
            score = None
            reason = None
            if "results" in summary_data and i < len(summary_data["results"]):
                result_entry = summary_data["results"][i]
                score = result_entry.get("score")
                reason = result_entry.get("reason")
            elif "scores" in summary_data and i < len(summary_data["scores"]):
                score = summary_data["scores"][i]

            # Create verifier AgentTrace
            # Include task_id and hash to make trace_id unique across different tasks and runs
            task_id_for_trace = task_def.get("original_task_id", "") or task_id
            # Use the verification result data to generate a unique hash
            ver_hash = hashlib.md5(
                json.dumps(
                    {
                        "task_id": task_id_for_trace,
                        "ver_name": ver_name,
                        "score": score,
                        "total_time_ms": result_data.get("total_time_ms", ""),
                    },
                    sort_keys=True,
                ).encode()
            ).hexdigest()[:8]

            verifier_trace = AgentTrace(
                agent_name="verifier",
                trace_id=f"{task_def.get('request_id', '')}_{task_id_for_trace}_{ver_name}_{ver_hash}",
                message_history=result_data.get("conversation_parts", []),
                model="claude-sonnet-4-20250514",
            )

            # Generate unique verification ID
            benchmark_id = task_def.get("request_id", "").replace("benchmark_", "")
            task_id = task_def.get("original_task_id", "")
            verification_index = ver_name.split("_")[
                -1
            ]  # Extract "0" from "verification_0"
            unique_verification_id = f"{benchmark_id}_{task_id}_{verification_index}"

            verification_result = VerificationResult(
                verification_id=unique_verification_id,
                trace_id="",  # Will be set when we know the trace UUID
                task_id=task_id,
                benchmark_run_id=task_def.get("request_id", ""),
                type="agent",
                score=score,
                reason=reason,
                output_files=output_files,
                verifier_trace=verifier_trace,
                duration_ms=result_data.get("total_time_ms"),
                metadata={},
            )

            verification_results.append(verification_result)

        print(f"  Found {len(verification_results)} verification results")
        return verification_results

    def create_trace_from_gcs_data(
        self,
        task_def: Dict,
        task_result: Dict,
        verification_results: List,
        metadata: Optional[Dict] = None,
    ) -> Dict:
        """Create trace data structure from GCS data."""
        # Validate required fields
        if not task_def:
            raise ValueError("task_def cannot be empty")
        if not task_result:
            raise ValueError("task_result cannot be empty")

        # Create AgentTrace with proper defaults
        # The trace_id needs to be unique per task, not per benchmark run
        task_id = (
            task_def.get("original_task_id", "") or task_def.get("task_id", "") or ""
        )
        request_id = task_def.get("request_id", "") or ""

        # Add a hash to ensure uniqueness for multiple runs of the same task
        trace_hash = generate_trace_hash(task_def, task_result)
        unique_trace_id = (
            f"{request_id}_{task_id}_{trace_hash}"
            if task_id
            else f"{request_id}_{trace_hash}"
        )
        commit_id = metadata.get("agent_commit_id")

        agent_trace = AgentTrace(
            agent_name="shortcut",
            trace_id=unique_trace_id,
            message_history=task_result.get("conversation_parts", []) or [],
            tools=task_def.get("tools", {}) or {},
            model=task_def.get("model", "claude-sonnet-4-20250514")
            or "claude-sonnet-4-20250514",
        )

        # Get output files from GCS
        output_files = []
        if task_result.get("output_file"):
            # Convert local path to GCS path
            output_files = [f"gs://{self.bucket_name}/{task_result['output_file']}"]

        # Create BenchmarkExecution
        trace = BenchmarkExecution(
            benchmark_run_id=task_def.get("request_id", "") or "",
            task_id=task_def.get("original_task_id", "")
            or task_def.get("task_id", "")
            or "",
            agent_trace=agent_trace,
            output_files=output_files,
            code_execution_environment="spreadjs",
            duration_ms=task_result.get("total_time_ms"),
            metadata={
                "share_link": task_result.get("share_link"),
                "video_file": f"gs://{self.bucket_name}/{task_result.get('video_file')}"
                if task_result.get("video_file")
                else None,
                "network_trace": task_result.get("network_trace"),
            },
            execution_context={
                "shortcut_deployment_url": metadata.get("target_url"),
                "pr_link": metadata.get("pr_link"),
                "agent_commit_id": commit_id,
            },
            verification_ids=[vr.verification_id for vr in verification_results],
            source="benchmark",
        )

        return {
            "agent_trace": agent_trace,
            "trace": trace,
            "verification_results": verification_results,
        }

    def insert_agent_trace(self, agent_trace: AgentTrace) -> str:
        """Insert agent trace and return UUID."""
        trace_dict = model_to_dict(agent_trace)

        with self.conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO agent_traces (agent_name, trace_id, message_history, tools, model)
                VALUES (%(agent_name)s, %(trace_id)s, %(message_history)s, %(tools)s, %(model)s)
                RETURNING id
            """,
                {
                    "agent_name": trace_dict["agent_name"],
                    "trace_id": trace_dict["trace_id"],
                    "message_history": json.dumps(trace_dict["message_history"]),
                    "tools": json.dumps(trace_dict.get("tools"))
                    if trace_dict.get("tools")
                    else None,
                    "model": trace_dict["model"],
                },
            )
            return cur.fetchone()[0]

    def insert_trace(self, trace: BenchmarkExecution, agent_trace_uuid: str) -> str:
        """Insert trace and return UUID."""
        trace_dict = model_to_dict(trace)

        with self.conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO traces (
                    trace_type, agent_trace_id, output_files, code_execution_environment,
                    started_at, ended_at, duration_ms, metadata, execution_context,
                    source, benchmark_run_id, task_id, verification_ids
                )
                VALUES (
                    'benchmark', %(agent_trace_id)s, %(output_files)s,
                    %(code_execution_environment)s, %(started_at)s, %(ended_at)s,
                    %(duration_ms)s, %(metadata)s, %(execution_context)s,
                    %(source)s, %(benchmark_run_id)s, %(task_id)s, %(verification_ids)s
                )
                RETURNING id
            """,
                {
                    "agent_trace_id": agent_trace_uuid,
                    "output_files": trace_dict.get("output_files", []),
                    "code_execution_environment": trace_dict.get(
                        "code_execution_environment"
                    ),
                    "started_at": trace_dict.get("started_at"),
                    "ended_at": trace_dict.get("ended_at"),
                    "duration_ms": trace_dict.get("duration_ms"),
                    "metadata": json.dumps(trace_dict.get("metadata"))
                    if trace_dict.get("metadata")
                    else None,
                    "execution_context": json.dumps(trace_dict.get("execution_context"))
                    if trace_dict.get("execution_context")
                    else None,
                    "source": trace_dict["source"],
                    "benchmark_run_id": trace_dict.get("benchmark_run_id"),
                    "task_id": trace_dict.get("task_id"),
                    "verification_ids": trace_dict.get("verification_ids", []),
                },
            )
            return cur.fetchone()[0]

    def insert_verification_result(
        self,
        verification: VerificationResult,
        trace_uuid: str,
        verifier_trace_uuid: str,
    ):
        """Insert verification result."""
        verification_dict = model_to_dict(verification)

        with self.conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO verification_results (
                    verification_id, trace_id, task_id, benchmark_run_id, type, score, reason,
                    output_files, verifier_trace_id, started_at, ended_at, duration_ms, metadata
                )
                VALUES (
                    %(verification_id)s, %(trace_id)s, %(task_id)s, %(benchmark_run_id)s, %(type)s,
                    %(score)s, %(reason)s, %(output_files)s, %(verifier_trace_id)s, %(started_at)s,
                    %(ended_at)s, %(duration_ms)s, %(metadata)s
                )
            """,
                {
                    "verification_id": verification_dict["verification_id"],
                    "trace_id": trace_uuid,
                    "task_id": verification_dict["task_id"],
                    "benchmark_run_id": verification_dict["benchmark_run_id"],
                    "type": verification_dict.get("type"),
                    "score": verification_dict.get("score"),
                    "reason": verification_dict.get("reason"),
                    "output_files": verification_dict.get("output_files", []),
                    "verifier_trace_id": verifier_trace_uuid,
                    "started_at": verification_dict.get("started_at"),
                    "ended_at": verification_dict.get("ended_at"),
                    "duration_ms": verification_dict.get("duration_ms"),
                    "metadata": json.dumps(verification_dict.get("metadata"))
                    if verification_dict.get("metadata")
                    else None,
                },
            )

    def task_already_exists(self, benchmark_run_id: str, task_id: str) -> bool:
        """Check if a specific task within a benchmark run already exists in the database."""
        with self.conn.cursor() as cur:
            cur.execute(
                """
                SELECT COUNT(*) FROM traces
                WHERE benchmark_run_id = %s AND task_id = %s
                """,
                (benchmark_run_id, task_id),
            )
            count = cur.fetchone()[0]
            return count > 0

    def migrate_task_to_cloudsql(self, request_folder: str):
        """Migrate all tasks from a request folder to CloudSQL."""
        print(f"Processing request folder: {request_folder}")

        try:
            # Get all trace data from GCS
            all_traces = self.get_all_trace_data_from_gcs(request_folder)
            if not all_traces:
                print(f"  ⚠️  No valid tasks found in {request_folder}")
                return True  # Not an error, just no tasks to process

            successful_tasks = 0
            skipped_tasks = 0
            failed_tasks = 0

            # Process each task
            for trace_data in all_traces:
                try:
                    # Extract benchmark run ID and task ID
                    benchmark_run_id = trace_data["trace"].benchmark_run_id
                    task_id = trace_data["trace"].task_id

                    # Check if this specific task already exists
                    if self.task_already_exists(benchmark_run_id, task_id):
                        print(
                            f"    ⏭️  Task {task_id} in benchmark {benchmark_run_id} already exists, skipping"
                        )
                        skipped_tasks += 1
                        continue

                    # Insert agent trace
                    agent_trace_uuid = self.insert_agent_trace(
                        trace_data["agent_trace"]
                    )

                    # Insert main trace
                    trace_uuid = self.insert_trace(
                        trace_data["trace"], agent_trace_uuid
                    )

                    # Insert verification results
                    for verification in trace_data["verification_results"]:
                        # Set the trace_id now that we have the UUID
                        verification.trace_id = trace_uuid

                        # Insert verifier trace
                        verifier_trace_uuid = self.insert_agent_trace(
                            verification.verifier_trace
                        )

                        # Insert verification result
                        self.insert_verification_result(
                            verification, trace_uuid, verifier_trace_uuid
                        )

                    self.conn.commit()
                    successful_tasks += 1
                    print(
                        f"    ✅ Migrated task {task_id} with {len(trace_data['verification_results'])} verifications"
                    )

                except Exception as e:
                    self.conn.rollback()
                    failed_tasks += 1
                    print(f"    ❌ Error migrating task: {e}")

            # Summary for this request folder
            total_tasks = len(all_traces)
            print(
                f"  📊 Request folder summary: {successful_tasks}/{total_tasks} successful, {skipped_tasks} skipped, {failed_tasks} failed"
            )

            # Consider it successful if at least one task was migrated or all were skipped
            return failed_tasks == 0 or successful_tasks > 0

        except Exception as e:
            self.conn.rollback()
            print(f"  ❌ Error processing request folder {request_folder}: {e}")
            return False

    def migrate_all_tasks(self, folder_prefix: str = "task/"):
        """Migrate all tasks from GCS to CloudSQL."""
        task_folders = list_request_folders(
            self.bucket_name,
            folder_prefix,
            cutoff_date=self.cutoff_date,
            storage_client=self.storage_client,
        )
        print(f"Found {len(task_folders)} task folders to migrate")

        successful = 0
        failed = 0

        for request_folder in task_folders:
            if self.migrate_task_to_cloudsql(request_folder):
                successful += 1
            else:
                failed += 1

        print("\n🎉 Migration complete!")
        print(f"✅ Successful: {successful}")
        print(f"❌ Failed: {failed}")

    def setup_schema(self):
        # Modern approach (Python 3.9+)
        schema_sql = (
            files("fundamental_ocean.models").joinpath("schema.sql").read_text()
        )

        with self.conn.cursor() as cur:
            cur.execute(schema_sql)
            self.conn.commit()
            print("✅ Database schema setup complete")


def main():
    """Main function for CloudSQL migration."""

    # Set up argument parser
    parser = argparse.ArgumentParser(
        description="Stream benchmark traces from GCS to CloudSQL",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--days",
        type=int,
        help="Only process traces created within this many days (e.g., 3 for last 3 days)",
        default=None,
    )
    parser.add_argument(
        "--since",
        type=str,
        help="Only process traces created after this date (ISO format: YYYY-MM-DD)",
        default=None,
    )

    args = parser.parse_args()

    # Calculate timeframe
    timeframe_days = args.days
    if args.since and not args.days:
        # Convert since date to days
        since_date = datetime.fromisoformat(args.since).replace(tzinfo=timezone.utc)
        timeframe_days = (datetime.now(timezone.utc) - since_date).days
        print(f"📅 Converting --since {args.since} to {timeframe_days} days")

    migrator = GCSToCloudSQLMigrator(
        CLOUDSQL_CONNECTION_STRING, GCS_BUCKET, timeframe_days
    )

    try:
        migrator.connect_db()

        # Setup schema
        print("Setting up database schema...")
        migrator.setup_schema()

        # Migrate all tasks
        print("\nStarting migration from GCS...")
        migrator.migrate_all_tasks()

    except Exception:
        import traceback

        print(f"❌ Migration failed: {traceback.format_exc()}")
    finally:
        migrator.disconnect_db()


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "--test":
        # Test with just one task folder
        from fundamental_ocean.config import get_database_url, get_gcs_bucket

        CLOUDSQL_CONNECTION_STRING = get_database_url()
        GCS_BUCKET = get_gcs_bucket()

        # Check if a timeframe was provided for test mode
        timeframe_days = None
        if len(sys.argv) > 2:
            try:
                timeframe_days = int(sys.argv[2])
                print(f"Test mode with timeframe: {timeframe_days} days")
            except ValueError:
                print("Invalid timeframe value, proceeding without timeframe filter")

        migrator = GCSToCloudSQLMigrator(
            CLOUDSQL_CONNECTION_STRING or "",
            GCS_BUCKET or "shortcut-bg-task",
            timeframe_days,
        )
        try:
            migrator.connect_db()
            migrator.setup_schema()

            # Test with a specific task folder
            test_folder = "task/benchmark_20250905_173344_986a1a5c/task_Task_35_run_1"
            migrator.migrate_task_to_cloudsql(test_folder)

        finally:
            migrator.disconnect_db()
    else:
        main()
