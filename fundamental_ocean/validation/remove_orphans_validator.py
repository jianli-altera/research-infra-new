#!/usr/bin/env python3
"""
Script to find and clean up orphaned records in the database.

This script identifies and optionally deletes:
1. Orphaned agent_traces (not referenced by any traces)
2. Orphaned verification_results (referencing non-existent traces)

Usage:
    # Dry run - show what would be deleted
    uv run python fundamental_ocean/validation/remove_orphans_validator.py

    # Actually delete orphaned records
    uv run python fundamental_ocean/validation/remove_orphans_validator.py --delete

    # Delete only agent traces
    uv run python fundamental_ocean/validation/remove_orphans_validator.py --delete --agent-traces-only

    # Delete only verification results
    uv run python fundamental_ocean/validation/remove_orphans_validator.py --delete --verification-only
"""

import argparse
import psycopg2
from typing import Dict
from fundamental_ocean.config import get_database_url
from fundamental_ocean.validation.utils.trace_deletion import (
    find_orphaned_agent_traces,
    find_orphaned_verification_results,
    delete_orphaned_agent_traces,
    delete_orphaned_verification_results,
)


def main():
    parser = argparse.ArgumentParser(
        description="Find and clean up orphaned records in the database"
    )
    parser.add_argument(
        "--delete",
        action="store_true",
        help="Actually delete orphaned records (default is dry run)",
    )
    parser.add_argument(
        "--agent-traces-only",
        action="store_true",
        help="Only process orphaned agent traces",
    )
    parser.add_argument(
        "--verification-only",
        action="store_true",
        help="Only process orphaned verification results",
    )

    args = parser.parse_args()

    # If neither flag is set, process both
    process_agent_traces = not args.verification_only
    process_verification = not args.agent_traces_only

    # Connect to database
    conn = psycopg2.connect(get_database_url())

    try:
        print("=" * 60)
        print("🔍 DATABASE ORPHANED RECORDS CLEANUP")
        print("=" * 60)

        total_orphaned = 0
        total_deleted = 0

        # Process orphaned agent traces
        if process_agent_traces:
            print("\n📊 ORPHANED AGENT TRACES")
            print("-" * 40)

            orphaned_agent_traces = find_orphaned_agent_traces(conn)
            total_orphaned += len(orphaned_agent_traces)

            print(f"Found {len(orphaned_agent_traces)} orphaned agent_traces")

            if len(orphaned_agent_traces) > 0:
                # Show summary by agent name
                agent_counts = {}
                for record in orphaned_agent_traces:
                    agent_name = record["agent_name"]
                    agent_counts[agent_name] = agent_counts.get(agent_name, 0) + 1

                print("\nBreakdown by agent:")
                for agent_name, count in sorted(agent_counts.items()):
                    print(f"  - {agent_name}: {count}")

                # Show sample records
                print("\nSample orphaned records (first 5):")
                for i, record in enumerate(orphaned_agent_traces[:5]):
                    print(f"  {i + 1}. {record['agent_name']} - {record['trace_id']}")
                    print(f"     Created: {record['created_at']}")

                if args.delete:
                    deleted = delete_orphaned_agent_traces(
                        conn, dry_run=False, verbose=True
                    )
                    total_deleted += deleted
                else:
                    print("\n🔍 DRY RUN - No agent traces will be deleted")
                    print("Use --delete flag to actually delete these records")

        # Process orphaned verification results
        if process_verification:
            print("\n📊 ORPHANED VERIFICATION RESULTS")
            print("-" * 40)

            orphaned_verifications = find_orphaned_verification_results(conn)
            total_orphaned += len(orphaned_verifications)

            print(f"Found {len(orphaned_verifications)} orphaned verification_results")

            if len(orphaned_verifications) > 0:
                # Show summary by type
                type_counts = {}
                for record in orphaned_verifications:
                    vtype = record["type"] or "unknown"
                    type_counts[vtype] = type_counts.get(vtype, 0) + 1

                print("\nBreakdown by type:")
                for vtype, count in sorted(type_counts.items()):
                    print(f"  - {vtype}: {count}")

                # Show sample records
                print("\nSample orphaned records (first 5):")
                for i, record in enumerate(orphaned_verifications[:5]):
                    print(
                        f"  {i + 1}. {record['task_id']} - {record['verification_id']}"
                    )
                    print(f"     Type: {record['type']}, Score: {record['score']}")
                    print(f"     Trace ID: {record['trace_id']}")

                if args.delete:
                    deleted = delete_orphaned_verification_results(
                        conn, dry_run=False, verbose=True
                    )
                    total_deleted += deleted
                else:
                    print("\n🔍 DRY RUN - No verification results will be deleted")
                    print("Use --delete flag to actually delete these records")

        # Final summary
        print("\n" + "=" * 60)
        print("📊 SUMMARY")
        print("=" * 60)
        print(f"Total orphaned records found: {total_orphaned}")

        if args.delete:
            print(f"Total records deleted: {total_deleted}")

            # Verify cleanup was successful
            if process_agent_traces:
                remaining_agent_traces = len(find_orphaned_agent_traces(conn))
                if remaining_agent_traces > 0:
                    print(
                        f"⚠️  Warning: {remaining_agent_traces} orphaned agent_traces still remain"
                    )
                else:
                    print("✅ All orphaned agent_traces cleaned up")

            if process_verification:
                remaining_verifications = len(find_orphaned_verification_results(conn))
                if remaining_verifications > 0:
                    print(
                        f"⚠️  Warning: {remaining_verifications} orphaned verification_results still remain"
                    )
                else:
                    print("✅ All orphaned verification_results cleaned up")
        else:
            print(
                "\n💡 Tip: Use --delete flag to actually delete these orphaned records"
            )

    finally:
        conn.close()


def run_orphan_cleanup_cron(delete_orphans: bool = False) -> Dict[str, int]:
    """
    Modal cron job entry point for orphaned records cleanup.

    Args:
        delete_orphans: Whether to delete orphaned records (default: False for safety)

    Returns:
        Dictionary with counts of orphaned/deleted records
    """
    from datetime import datetime

    start_time = datetime.now()
    print(f"🚀 Starting orphaned records cleanup at {start_time}")

    # Connect to database
    conn = psycopg2.connect(get_database_url())

    try:
        result = {
            "orphaned_agent_traces": 0,
            "orphaned_verification_results": 0,
            "deleted_agent_traces": 0,
            "deleted_verification_results": 0,
        }

        # Find orphaned agent traces
        orphaned_agent_traces = find_orphaned_agent_traces(conn)
        result["orphaned_agent_traces"] = len(orphaned_agent_traces)
        print(f"🔍 Found {len(orphaned_agent_traces)} orphaned agent_traces")

        # Find orphaned verification results
        orphaned_verifications = find_orphaned_verification_results(conn)
        result["orphaned_verification_results"] = len(orphaned_verifications)
        print(f"🔍 Found {len(orphaned_verifications)} orphaned verification_results")

        # Delete if requested
        if delete_orphans:
            if orphaned_agent_traces:
                deleted = delete_orphaned_agent_traces(
                    conn, dry_run=False, verbose=True
                )
                result["deleted_agent_traces"] = deleted

            if orphaned_verifications:
                deleted = delete_orphaned_verification_results(
                    conn, dry_run=False, verbose=True
                )
                result["deleted_verification_results"] = deleted
        else:
            print(
                "\n🔍 DRY RUN - No records deleted (set delete_orphans=True to delete)"
            )

        end_time = datetime.now()
        duration = end_time - start_time
        print(f"\n⏱️ Orphan cleanup completed in {duration.total_seconds():.2f} seconds")

        return result

    except Exception as e:
        print(f"\n❌ Orphan cleanup failed: {type(e).__name__}: {e}")
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
