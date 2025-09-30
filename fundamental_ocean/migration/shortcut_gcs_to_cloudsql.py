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
from google.cloud import storage
from google.oauth2 import service_account
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta, timezone
import argparse
import os
from fundamental_ocean.models.models import (
    VerificationResult,
    AgentTrace,
    BenchmarkExecution,
)
from importlib.resources import files
from fundamental_ocean.cli.config import get_database_url, get_gcs_bucket

CLOUDSQL_CONNECTION_STRING = get_database_url() or ""
GCS_BUCKET = get_gcs_bucket() or "shortcut-bg-task"

print(f"CLOUDSQL_CONNECTION_STRING: {CLOUDSQL_CONNECTION_STRING}")
print(f"GCS_BUCKET: {GCS_BUCKET}")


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
        self.storage_client = self._create_storage_client()

        self.timeframe_days = timeframe_days
        self.cutoff_date = None
        if timeframe_days:
            self.cutoff_date = datetime.now(timezone.utc) - timedelta(
                days=timeframe_days
            )
            print(f"📅 Filtering traces created after: {self.cutoff_date.isoformat()}")

    def _create_storage_client(self) -> storage.Client:
        """Create a storage client with appropriate credentials."""
        # Check for GCS_CREDENTIALS_JSON environment variable
        creds_json = os.getenv("GCS_CREDENTIALS_JSON")

        if creds_json:
            try:
                # Parse the JSON string
                creds_dict = json.loads(creds_json)
                if isinstance(creds_dict, str):
                    creds_dict = json.loads(creds_dict)

                # Create credentials from the service account info
                credentials = service_account.Credentials.from_service_account_info(
                    creds_dict
                )

                # Create storage client with explicit credentials
                print(
                    "🔐 Using GCS credentials from GCS_CREDENTIALS_JSON environment variable"
                )
                return storage.Client(credentials=credentials)
            except json.JSONDecodeError as e:
                print(f"⚠️ Failed to parse GCS_CREDENTIALS_JSON: {e}")
                print("Falling back to default authentication...")
            except Exception as e:
                print(f"⚠️ Failed to create credentials from GCS_CREDENTIALS_JSON: {e}")
                print("Falling back to default authentication...")

        # Fall back to default authentication (GOOGLE_APPLICATION_CREDENTIALS or ADC)
        print(
            "🔐 Using default GCS authentication (GOOGLE_APPLICATION_CREDENTIALS or ADC)"
        )
        return storage.Client()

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

    def read_json_from_gcs(self, blob_path: str) -> Optional[Dict]:
        """Read JSON file directly from GCS."""
        try:
            bucket = self.storage_client.bucket(self.bucket_name)
            blob = bucket.blob(blob_path)

            if not blob.exists():
                return None

            content = blob.download_as_text()
            return json.loads(content)
        except Exception as e:
            print(f"Error reading {blob_path}: {e}")
            return None

    def list_task_folders(self, folder_prefix: str = "task/") -> List[str]:
        """List all task folders in the GCS bucket, optionally filtered by creation time."""
        bucket = self.storage_client.bucket(self.bucket_name)
        blobs = bucket.list_blobs(prefix=folder_prefix)

        # Get unique request folders (not individual task folders)
        request_folders = set()
        request_folder_times = {}  # Track earliest blob time for each request folder
        print(f"🔍 Scanning bucket '{self.bucket_name}' with prefix '{folder_prefix}'")
        if self.cutoff_date:
            print(
                f"📅 Filtering for traces created after: {self.cutoff_date.isoformat()}"
            )

        blob_count = 0
        filtered_count = 0
        for blob in blobs:
            blob_count += 1

            # Check if blob is within timeframe
            if self.cutoff_date and blob.time_created:
                if blob.time_created < self.cutoff_date:
                    filtered_count += 1
                    continue

            if blob_count <= 10:  # Show first 10 blobs for debugging
                print(f"  Found blob: {blob.name} (created: {blob.time_created})")
            elif blob_count == 11:
                print("  ... (showing first 10 of many blobs)")

            # Extract request folder from path like "task/{request-id}/task_{task-uuid}.json"
            path_parts = blob.name.split("/")

            # Look for request folders (second level after "task/")
            if len(path_parts) >= 2 and path_parts[0] == "task":
                request_id = path_parts[1]
                request_folder = f"task/{request_id}"

                # Track the earliest blob time for this request folder
                if (
                    request_folder not in request_folder_times
                    or blob.time_created < request_folder_times[request_folder]
                ):
                    request_folder_times[request_folder] = blob.time_created

                request_folders.add(request_folder)
                if len(request_folders) <= 5:  # Show first few request folders found
                    print(f"  📁 Found request folder: {request_folder}")

        print(f"📊 Total blobs scanned: {blob_count}")
        if self.cutoff_date:
            print(f"🚫 Filtered out {filtered_count} blobs older than cutoff date")
        print(f"📁 Total request folders found: {len(request_folders)}")

        # Sort by creation time if we have timeframe filtering
        if self.cutoff_date and request_folder_times:
            sorted_folders = sorted(
                request_folder_times.items(), key=lambda x: x[1], reverse=True
            )
            return [folder for folder, _ in sorted_folders]
        else:
            return sorted(list(request_folders))

    def get_trace_data_from_gcs(self, request_folder: str) -> Optional[Dict]:
        """Get trace data from GCS for a single request folder."""
        print(f"Processing: {request_folder}")

        try:
            # List all files in the request folder to find task files
            bucket = self.storage_client.bucket(self.bucket_name)
            blobs = bucket.list_blobs(prefix=f"{request_folder}/")

            task_files = {}
            for blob in blobs:
                filename = blob.name.split("/")[-1]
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
                return None

            # Process the first task (could be extended to handle multiple tasks per request)
            task_id, task_paths = next(iter(task_files.items()))
            print(f"  📋 Processing task: {task_id}")

        except Exception as e:
            print(f"❌ Error scanning request folder '{request_folder}': {e}")
            return None

        # Task definition and result files
        task_def_path = task_paths["definition"]
        task_result_path = task_paths["result"]

        task_def = self.read_json_from_gcs(task_def_path)
        task_result = self.read_json_from_gcs(task_result_path)

        if not task_def or not task_result:
            print("  ❌ Missing task definition or result files")
            return None

        # Skip failed tasks
        if not task_result.get("success", True) or task_result.get("error"):
            print("  ⚠️ Skipping failed task")
            return None

        # Read metadata from GCS
        metadata_path = f"{request_folder}/metadata.json"
        metadata = self.read_json_from_gcs(metadata_path) or {}
        print(f"  📋 Found metadata: {metadata}")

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
        summary_data = self.read_json_from_gcs(summary_path) or {}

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

            result_data = self.read_json_from_gcs(result_path)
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
            verifier_trace = AgentTrace()
            verifier_trace.agent_name = "verifier"
            verifier_trace.trace_id = f"{task_def.get('request_id', '')}_{ver_name}"
            verifier_trace.message_history = result_data.get("conversation_parts", [])
            verifier_trace.model = (
                "claude-sonnet-4-20250514"  # Verifiers use this model
            )

            # Generate unique verification ID
            benchmark_id = task_def.get("request_id", "").replace("benchmark_", "")
            task_id = task_def.get("original_task_id", "")
            verification_index = ver_name.split("_")[
                -1
            ]  # Extract "0" from "verification_0"
            unique_verification_id = f"{benchmark_id}_{task_id}_{verification_index}"

            verification_result = VerificationResult()
            verification_result.verification_id = unique_verification_id
            verification_result.trace_id = ""  # Will be set when we know the trace UUID
            verification_result.task_id = task_id
            verification_result.benchmark_run_id = task_def.get("request_id", "")
            verification_result.type = "agent"
            verification_result.score = score
            verification_result.reason = reason
            verification_result.output_files = output_files
            verification_result.verifier_trace = verifier_trace
            verification_result.duration_ms = result_data.get("total_time_ms")
            verification_result.metadata = {}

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
        # Create AgentTrace
        agent_trace = AgentTrace()
        agent_trace.agent_name = "shortcut"
        agent_trace.trace_id = task_def.get("request_id", "")
        agent_trace.message_history = task_result.get("conversation_parts", [])
        agent_trace.tools = task_def.get("tools", {})
        agent_trace.model = task_def.get("model", "")

        # Get output files from GCS
        output_files = []
        if task_result.get("output_file"):
            # Convert local path to GCS path
            output_files = [f"gs://{self.bucket_name}/{task_result['output_file']}"]

        # Create BenchmarkExecution
        trace = BenchmarkExecution()
        trace.benchmark_run_id = task_def.get("request_id", "")
        trace.task_id = task_def.get("original_task_id", "")
        trace.agent_trace = agent_trace
        trace.output_files = output_files
        trace.code_execution_environment = "spreadjs"
        trace.duration_ms = task_result.get("total_time_ms")
        trace.metadata = {
            "share_link": task_result.get("share_link"),
            "video_file": f"gs://{self.bucket_name}/{task_result.get('video_file')}"
            if task_result.get("video_file")
            else None,
            "network_trace": task_result.get("network_trace"),
        }

        # Set execution_context with metadata from metadata.json
        execution_context = {}
        if metadata:
            if metadata.get("target_url"):
                execution_context["shortcut_deployment_url"] = metadata["target_url"]
            if metadata.get("pr_link"):
                execution_context["pr_link"] = metadata["pr_link"]
            if metadata.get("agent_commit_id"):
                execution_context["agent_commit_id"] = metadata["agent_commit_id"]
        trace.execution_context = execution_context if execution_context else None

        # Store just the verification IDs
        trace.verification_ids = (
            [vr.verification_id for vr in verification_results]
            if verification_results
            else None
        )
        trace.source = "benchmark"

        return {
            "agent_trace": agent_trace,
            "trace": trace,
            "verification_results": verification_results,
        }

    def model_to_dict(self, obj) -> Dict[str, Any]:
        """Convert model object to dictionary."""
        result = {}
        for key in dir(obj):
            if not key.startswith("_") and not callable(getattr(obj, key)):
                value = getattr(obj, key)
                if hasattr(value, "__dict__") and not isinstance(
                    value, (str, int, float, bool, list, dict, type(None))
                ):
                    result[key] = self.model_to_dict(value)
                elif (
                    isinstance(value, list) and value and hasattr(value[0], "__dict__")
                ):
                    result[key] = [self.model_to_dict(item) for item in value]
                else:
                    result[key] = value
        return result

    def insert_agent_trace(self, agent_trace: AgentTrace) -> str:
        """Insert agent trace and return UUID."""
        trace_dict = self.model_to_dict(agent_trace)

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
        trace_dict = self.model_to_dict(trace)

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
        verification_dict = self.model_to_dict(verification)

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

    def task_already_exists(self, request_id: str) -> bool:
        """Check if a task with this request ID already exists in the database."""
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT COUNT(*) FROM agent_traces WHERE trace_id = %s", (request_id,)
            )
            count = cur.fetchone()[0]
            return count > 0

    def migrate_task_to_cloudsql(self, request_folder: str):
        """Migrate a single task directly from GCS to CloudSQL."""
        try:
            # Extract request ID from folder path
            request_id = request_folder.split("/")[-1]

            # Check if task already exists
            if self.task_already_exists(request_id):
                print(f"  ⏭️  Task {request_id} already exists, skipping")
                return True  # Consider this a success since it's already migrated

            # Get trace data from GCS
            trace_data = self.get_trace_data_from_gcs(request_folder)
            if not trace_data:
                return False

            # Insert agent trace
            agent_trace_uuid = self.insert_agent_trace(trace_data["agent_trace"])
            print("  ✅ Inserted agent trace")

            # Insert main trace
            trace_uuid = self.insert_trace(trace_data["trace"], agent_trace_uuid)
            print("  ✅ Inserted benchmark trace")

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

            print(
                f"  ✅ Inserted {len(trace_data['verification_results'])} verification results"
            )

            self.conn.commit()
            return True

        except Exception as e:
            self.conn.rollback()
            print(f"  ❌ Error migrating {request_folder}: {e}")
            return False

    def migrate_all_tasks(self, folder_prefix: str = "task/"):
        """Migrate all tasks from GCS to CloudSQL."""
        task_folders = self.list_task_folders(folder_prefix)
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

    except Exception as e:
        print(f"❌ Migration failed: {e}")
    finally:
        migrator.disconnect_db()


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "--test":
        # Test with just one task folder
        from fundamental_ocean.cli.config import get_database_url, get_gcs_bucket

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
