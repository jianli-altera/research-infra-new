#!/usr/bin/env python3
"""
Simple migration script: GCS to CloudSQL using functions.
"""

import psycopg2
from config import CLOUDSQL_CONNECTION_STRING, GCS_BUCKET
from gcs_utils import (
    list_task_folders,
    extract_task_from_gcs,
    extract_execution_from_gcs,
)
from db_utils import (
    setup_schema,
    insert_task,
    insert_agent_trace,
    insert_execution,
    insert_verification_result,
)


def migrate_single_task(conn, task_folder: str) -> bool:
    """Migrate a single task from GCS to CloudSQL."""
    print(f"Migrating: {task_folder}")

    try:
        # Extract task definition
        print("  Step 1: Extracting task definition...")
        task = extract_task_from_gcs(GCS_BUCKET, task_folder)
        if not task:
            print("  ❌ Failed to extract task")
            return False
        print(f"  ✅ Task extracted: {task.task_id}")

        # Extract execution data
        print("  Step 2: Extracting execution data...")
        execution_data = extract_execution_from_gcs(GCS_BUCKET, task_folder)
        if not execution_data:
            print("  ❌ Failed to extract execution data")
            return False
        print(f"  ✅ Execution data extracted: {execution_data['execution_type']}")

        # Insert task
        task_id = insert_task(conn, task)
        print(f"  ✅ Task: {task_id}")

        # Insert agent trace
        agent_trace_uuid = insert_agent_trace(conn, execution_data["agent_trace"])
        print("  ✅ Agent trace inserted")

        # Insert execution
        execution_uuid = insert_execution(
            conn,
            execution_data["execution"],
            agent_trace_uuid,
            execution_data["execution_type"],
        )
        print(f"  ✅ {execution_data['execution_type'].title()} execution inserted")

        # Insert verification results (only for benchmark executions)
        if execution_data["verification_results"]:
            for verification in execution_data["verification_results"]:
                # Set the trace_id now that we have the UUID
                verification.trace_id = execution_uuid

                # Insert verifier trace
                verifier_trace_uuid = insert_agent_trace(
                    conn, verification.verifier_trace
                )

                # Insert verification result
                insert_verification_result(
                    conn, verification, execution_uuid, verifier_trace_uuid
                )

            print(
                f"  ✅ {len(execution_data['verification_results'])} verification results inserted"
            )
        else:
            print("  ✅ No verification results (user execution)")

        conn.commit()
        return True

    except Exception as e:
        conn.rollback()
        print(f"  ❌ Error: {e}")
        return False


def migrate_all_tasks(folder_prefix: str = "task/", days_back: int = None) -> None:
    """Migrate all tasks from GCS to CloudSQL."""
    # Connect to database
    conn = psycopg2.connect(CLOUDSQL_CONNECTION_STRING)
    conn.autocommit = False
    print("✅ Connected to CloudSQL")

    try:
        # Setup schema
        setup_schema(conn)

        # Get task folders with date filter
        task_folders = list_task_folders(GCS_BUCKET, folder_prefix, days_back)
        if days_back:
            print(
                f"Found {len(task_folders)} task folders from last {days_back} days to migrate"
            )
        else:
            print(f"Found {len(task_folders)} task folders to migrate")

        successful = 0
        failed = 0

        for task_folder in task_folders:
            if migrate_single_task(conn, task_folder):
                successful += 1
            else:
                failed += 1

        print("\n🎉 Migration complete!")
        print(f"✅ Successful: {successful}")
        print(f"❌ Failed: {failed}")

    except Exception as e:
        print(f"❌ Migration failed: {e}")
    finally:
        conn.close()
        print("Disconnected from CloudSQL")


def test_single_task():
    """Test migration with a single task."""
    conn = psycopg2.connect(CLOUDSQL_CONNECTION_STRING)
    conn.autocommit = False
    print("✅ Connected to CloudSQL")

    try:
        setup_schema(conn)

        test_folder = "task/01514ba7-feaf-46e8-a9a5-1ca54b212c7f"
        migrate_single_task(conn, test_folder)

    finally:
        conn.close()
        print("Disconnected from CloudSQL")


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "--test":
        test_single_task()
    elif len(sys.argv) > 1 and sys.argv[1] == "--recent":
        # Migrate tasks from last 3 weeks (21 days)
        migrate_all_tasks(days_back=21)
    else:
        migrate_all_tasks()
