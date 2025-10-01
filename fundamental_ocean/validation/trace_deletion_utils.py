#!/usr/bin/env python3
"""
Utility functions for safely deleting traces and their associated records from the database.

This module provides functions to delete traces along with their related records in the correct order:
1. verification_results (child records)
2. traces (execution records)
3. agent_traces (parent records)
"""

from typing import List, Dict, Tuple, Any


def delete_trace_by_uuid(conn, trace_uuid: str, verbose: bool = True) -> Dict[str, int]:
    """
    Delete a trace by its UUID from the traces table, along with all associated records.

    Args:
        conn: Database connection
        trace_uuid: UUID of the trace to delete
        verbose: If True, print deletion progress

    Returns:
        Dictionary with counts of deleted records by table
    """
    deleted_counts = {"verification_results": 0, "traces": 0, "agent_traces": 0}

    try:
        with conn.cursor() as cur:
            # First, get the agent_trace_id from the trace
            cur.execute(
                "SELECT agent_trace_id FROM traces WHERE id = %s", (trace_uuid,)
            )
            result = cur.fetchone()
            if not result:
                if verbose:
                    print(f"  ⚠️ Trace {trace_uuid} not found")
                return deleted_counts

            agent_trace_id = result[0]

            # 1. Delete verification results (though CASCADE should handle this)
            cur.execute(
                "DELETE FROM verification_results WHERE trace_id = %s", (trace_uuid,)
            )
            deleted_counts["verification_results"] = cur.rowcount

            # 2. Delete the trace
            cur.execute("DELETE FROM traces WHERE id = %s", (trace_uuid,))
            deleted_counts["traces"] = cur.rowcount

            # 3. Delete the agent trace if it exists and no other traces reference it
            if agent_trace_id:
                # Check if other traces reference this agent_trace
                cur.execute(
                    "SELECT COUNT(*) FROM traces WHERE agent_trace_id = %s",
                    (agent_trace_id,),
                )
                ref_count = cur.fetchone()[0]

                if ref_count == 0:
                    cur.execute(
                        "DELETE FROM agent_traces WHERE id = %s", (agent_trace_id,)
                    )
                    deleted_counts["agent_traces"] = cur.rowcount
                elif verbose:
                    print(
                        f"  ℹ️ Agent trace {agent_trace_id} still referenced by {ref_count} other traces"
                    )

            if verbose:
                deleted_items = []
                for table, count in deleted_counts.items():
                    if count > 0:
                        deleted_items.append(f"{count} {table}")
                if deleted_items:
                    print(f"  🗑️ Deleted: {', '.join(deleted_items)}")

            return deleted_counts

    except Exception as e:
        if verbose:
            print(f"  ❌ Error deleting trace {trace_uuid}: {e}")
        raise


def delete_trace_by_external_id(
    conn, trace_id: str, agent_name: str = "longcut", verbose: bool = True
) -> Dict[str, int]:
    """
    Delete a trace by its external trace_id (from agent_traces table).

    Args:
        conn: Database connection
        trace_id: External trace ID (trace_id field in agent_traces)
        agent_name: Name of the agent (default: "longcut")
        verbose: If True, print deletion progress

    Returns:
        Dictionary with counts of deleted records by table
    """
    deleted_counts = {"verification_results": 0, "traces": 0, "agent_traces": 0}

    try:
        with conn.cursor() as cur:
            # Find the agent_trace_id and any associated traces
            cur.execute(
                """
                SELECT at.id as agent_trace_id, t.id as trace_id
                FROM agent_traces at
                LEFT JOIN traces t ON t.agent_trace_id = at.id
                WHERE at.trace_id = %s AND at.agent_name = %s
                """,
                (trace_id, agent_name),
            )

            results = cur.fetchall()
            if not results:
                if verbose:
                    print(f"  ⚠️ Trace {trace_id} not found for agent {agent_name}")
                return deleted_counts

            # Process all traces associated with this agent_trace
            agent_trace_uuid = None
            trace_uuids = []

            for agent_trace_id, trace_uuid in results:
                agent_trace_uuid = agent_trace_id
                if trace_uuid:
                    trace_uuids.append(trace_uuid)

            # Delete all associated traces
            for trace_uuid in trace_uuids:
                # 1. Delete verification results
                cur.execute(
                    "DELETE FROM verification_results WHERE trace_id = %s",
                    (trace_uuid,),
                )
                deleted_counts["verification_results"] += cur.rowcount

                # 2. Delete the trace
                cur.execute("DELETE FROM traces WHERE id = %s", (trace_uuid,))
                deleted_counts["traces"] += cur.rowcount

            # 3. Delete the agent trace
            if agent_trace_uuid:
                cur.execute(
                    "DELETE FROM agent_traces WHERE id = %s", (agent_trace_uuid,)
                )
                deleted_counts["agent_traces"] = cur.rowcount

            if verbose:
                deleted_items = []
                for table, count in deleted_counts.items():
                    if count > 0:
                        deleted_items.append(f"{count} {table}")
                if deleted_items:
                    print(f"  🗑️ Deleted: {', '.join(deleted_items)}")

            return deleted_counts

    except Exception as e:
        if verbose:
            print(f"  ❌ Error deleting trace {trace_id}: {e}")
        raise


def batch_delete_traces(
    conn, trace_uuids: List[str], batch_size: int = 100, verbose: bool = True
) -> Tuple[int, List[str]]:
    """
    Delete multiple traces in batches with proper error handling.

    Args:
        conn: Database connection
        trace_uuids: List of trace UUIDs to delete
        batch_size: Number of traces to delete per transaction
        verbose: If True, print deletion progress

    Returns:
        Tuple of (number of successfully deleted traces, list of failed trace UUIDs)
    """
    if not trace_uuids:
        return 0, []

    total_deleted = 0
    failed_traces = []

    if verbose:
        print(
            f"\n⚠️  WARNING: About to delete {len(trace_uuids)} traces in batches of {batch_size}"
        )
        print("This action cannot be undone!")

    # Process in batches
    for i in range(0, len(trace_uuids), batch_size):
        batch = trace_uuids[i : i + batch_size]
        batch_deleted = 0

        if verbose:
            print(f"\nProcessing batch {i // batch_size + 1} ({len(batch)} traces)...")

        for trace_uuid in batch:
            try:
                counts = delete_trace_by_uuid(conn, trace_uuid, verbose=False)
                if counts["traces"] > 0:
                    batch_deleted += 1
                    total_deleted += 1
                else:
                    failed_traces.append(trace_uuid)
            except Exception as e:
                if verbose:
                    print(f"  ❌ Failed to delete {trace_uuid}: {e}")
                failed_traces.append(trace_uuid)
                conn.rollback()
                continue

        # Commit the batch
        try:
            conn.commit()
            if verbose:
                print(f"  ✅ Batch committed: {batch_deleted} traces deleted")
        except Exception as e:
            if verbose:
                print(f"  ❌ Batch commit failed: {e}")
            conn.rollback()
            failed_traces.extend(batch[batch_deleted:])

    if verbose:
        print(f"\n✅ Total deleted: {total_deleted} traces")
        if failed_traces:
            print(f"❌ Failed to delete: {len(failed_traces)} traces")

    return total_deleted, failed_traces


def find_orphaned_agent_traces(conn) -> List[Dict[str, Any]]:
    """
    Find agent_traces records that are not referenced by any traces.

    Returns:
        List of orphaned agent_trace records with their details
    """
    with conn.cursor() as cur:
        cur.execute("""
            SELECT at.id, at.agent_name, at.trace_id, at.created_at
            FROM agent_traces at
            LEFT JOIN traces t ON t.agent_trace_id = at.id
            WHERE t.id IS NULL
            ORDER BY at.created_at DESC
        """)

        orphaned = []
        for row in cur.fetchall():
            orphaned.append(
                {
                    "id": row[0],
                    "agent_name": row[1],
                    "trace_id": row[2],
                    "created_at": row[3],
                }
            )

        return orphaned


def find_orphaned_verification_results(conn) -> List[Dict[str, Any]]:
    """
    Find verification_results records that reference non-existent traces.

    Returns:
        List of orphaned verification_results records
    """
    with conn.cursor() as cur:
        cur.execute("""
            SELECT vr.verification_id, vr.trace_id, vr.task_id, 
                   vr.benchmark_run_id, vr.type, vr.score
            FROM verification_results vr
            LEFT JOIN traces t ON t.id = vr.trace_id
            WHERE t.id IS NULL
            ORDER BY vr.created_at DESC
        """)

        orphaned = []
        for row in cur.fetchall():
            orphaned.append(
                {
                    "verification_id": row[0],
                    "trace_id": row[1],
                    "task_id": row[2],
                    "benchmark_run_id": row[3],
                    "type": row[4],
                    "score": row[5],
                }
            )

        return orphaned


def delete_orphaned_agent_traces(
    conn, dry_run: bool = True, verbose: bool = True
) -> int:
    """
    Delete all orphaned agent_traces records.

    This will first delete any verification_results that reference these orphaned
    agent_traces (as verifier_trace_id), then delete the agent_traces themselves.

    Args:
        conn: Database connection
        dry_run: If True, only show what would be deleted without actually deleting
        verbose: If True, print progress

    Returns:
        Number of records deleted (or would be deleted if dry_run)
    """
    orphaned = find_orphaned_agent_traces(conn)

    if verbose:
        print(f"\n🔍 Found {len(orphaned)} orphaned agent_traces")
        if len(orphaned) > 0:
            print("\nFirst 5 orphaned records:")
            for i, record in enumerate(orphaned[:5]):
                print(
                    f"  {i + 1}. {record['agent_name']} - {record['trace_id']} (created: {record['created_at']})"
                )

    if dry_run:
        if verbose:
            print("\n🔍 DRY RUN - No records will be deleted")
        return len(orphaned)

    if not orphaned:
        return 0

    deleted_count = 0
    verification_results_deleted = 0

    try:
        with conn.cursor() as cur:
            # First, delete verification_results that reference these orphaned agent_traces
            orphaned_ids = [record["id"] for record in orphaned]

            # Delete in batches to avoid query being too large
            batch_size = 100
            for i in range(0, len(orphaned_ids), batch_size):
                batch = orphaned_ids[i : i + batch_size]
                placeholders = ",".join(["%s"] * len(batch))

                # Delete verification_results that reference these orphaned agent_traces
                cur.execute(
                    "DELETE FROM verification_results WHERE verifier_trace_id = ANY(%s::uuid[])",
                    (batch,),
                )
                verification_results_deleted += cur.rowcount

            if verbose and verification_results_deleted > 0:
                print(
                    f"\n🗑️  Deleted {verification_results_deleted} verification_results that referenced orphaned agent_traces"
                )

            # Now delete the orphaned agent_traces
            for record in orphaned:
                try:
                    cur.execute(
                        "DELETE FROM agent_traces WHERE id = %s", (record["id"],)
                    )
                    if cur.rowcount > 0:
                        deleted_count += 1
                except Exception as e:
                    if verbose:
                        print(f"  ❌ Error deleting agent_trace {record['id']}: {e}")
                    # Don't rollback here, continue with other deletions
                    continue

        conn.commit()
        if verbose:
            print(f"\n✅ Deleted {deleted_count} orphaned agent_traces")

    except Exception as e:
        if verbose:
            print(f"❌ Error during deletion: {e}")
        conn.rollback()

    return deleted_count


def delete_orphaned_verification_results(
    conn, dry_run: bool = True, verbose: bool = True
) -> int:
    """
    Delete all orphaned verification_results records.

    Args:
        conn: Database connection
        dry_run: If True, only show what would be deleted without actually deleting
        verbose: If True, print progress

    Returns:
        Number of records deleted (or would be deleted if dry_run)
    """
    orphaned = find_orphaned_verification_results(conn)

    if verbose:
        print(f"\n🔍 Found {len(orphaned)} orphaned verification_results")
        if len(orphaned) > 0:
            print("\nFirst 5 orphaned records:")
            for i, record in enumerate(orphaned[:5]):
                print(
                    f"  {i + 1}. {record['task_id']} - {record['verification_id']} (score: {record['score']})"
                )

    if dry_run:
        if verbose:
            print("\n🔍 DRY RUN - No records will be deleted")
        return len(orphaned)

    if not orphaned:
        return 0

    deleted_count = 0
    try:
        with conn.cursor() as cur:
            # Delete all orphaned records in one query for efficiency
            trace_ids = [record["trace_id"] for record in orphaned]
            cur.execute(
                "DELETE FROM verification_results WHERE trace_id = ANY(%s)",
                (trace_ids,),
            )
            deleted_count = cur.rowcount

        conn.commit()
        if verbose:
            print(f"\n✅ Deleted {deleted_count} orphaned verification_results")

    except Exception as e:
        if verbose:
            print(f"❌ Error during deletion: {e}")
        conn.rollback()

    return deleted_count
