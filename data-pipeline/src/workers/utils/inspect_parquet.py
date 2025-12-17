"""
Utility for inspecting raw LangSmith parquet files.

This is a debugging tool to examine the structure and content of trace parquet files.

Usage:
    # Inspect a specific hour partition
    modal run --env longdev -m src.workers.utils.inspect_parquet --hour-path 2025-11-24_14-15

    # Inspect specific columns
    modal run --env longdev -m src.workers.utils.inspect_parquet --hour-path 2025-11-24_14-15 --columns trace_id,run_type,inputs

    # Limit rows
    modal run --env longdev -m src.workers.utils.inspect_parquet --hour-path 2025-11-24_14-15 --limit 5

    # Filter by trace_id
    modal run --env longdev -m src.workers.utils.inspect_parquet --hour-path 2025-11-24_14-15 --trace-id abc123
"""

from __future__ import annotations

import json
import os
from typing import List, Optional

import modal

app = modal.App("inspect-parquet")

inspect_image = modal.Image.debian_slim(python_version="3.12").pip_install(
    "duckdb>=1.0.0",
    "pandas>=2.0.0",
)

TRACE_BUCKET = "shortcut-training-data"
PROJECTS = {
    "longcut": "langsmith-traces/production/longcut",
    "longcut-web": "langsmith-traces/production/longcut-web",
}

GCS_SECRET = modal.Secret.from_name(
    "gcs-training-data-secret",
    required_keys=[
        "GOOGLE_ACCESS_KEY_ID",
        "GOOGLE_ACCESS_KEY_SECRET",
    ],
)


@app.function(
    image=inspect_image,
    secrets=[GCS_SECRET],
    timeout=300,
    memory=4096,
)
def inspect_hour_partition(
    project_name: str,
    hour_path: str,
    columns: Optional[List[str]] = None,
    limit: int = 10,
    trace_id: Optional[str] = None,
    show_schema: bool = True,
):
    """Inspect a single hour partition of trace data."""
    import duckdb

    access_key = os.environ.get("GOOGLE_ACCESS_KEY_ID")
    secret_key = os.environ.get("GOOGLE_ACCESS_KEY_SECRET")

    base_path = PROJECTS[project_name]
    s3_path = f"s3://{TRACE_BUCKET}/{base_path}/{hour_path}/**/*.parquet"

    con = duckdb.connect(":memory:")
    con.execute(f"""
        SET s3_endpoint='storage.googleapis.com';
        SET s3_access_key_id='{access_key}';
        SET s3_secret_access_key='{secret_key}';
        SET s3_url_style='path';
        SET s3_use_ssl=true;
        SET s3_region='auto';
    """)

    print(f"Inspecting: {s3_path}")
    print()

    # Get schema
    if show_schema:
        try:
            schema_query = f"DESCRIBE SELECT * FROM read_parquet('{s3_path}', union_by_name=true) LIMIT 1"
            schema = con.execute(schema_query).fetchdf()
            print("=" * 60)
            print("SCHEMA")
            print("=" * 60)
            for _, row in schema.iterrows():
                print(f"  {row['column_name']}: {row['column_type']}")
            print()
        except Exception as e:
            print(f"Error getting schema: {e}")

    # Build query
    col_str = ", ".join(columns) if columns else "*"
    where_clause = f"WHERE trace_id = '{trace_id}'" if trace_id else ""

    query = f"""
        SELECT {col_str}
        FROM read_parquet('{s3_path}', union_by_name=true)
        {where_clause}
        LIMIT {limit}
    """

    try:
        df = con.execute(query).fetchdf()
        print("=" * 60)
        print(f"DATA (limit {limit})")
        print("=" * 60)

        for idx, row in df.iterrows():
            print(f"\n--- Row {idx} ---")
            for col in df.columns:
                val = row[col]
                # Truncate long values
                if isinstance(val, str) and len(val) > 500:
                    val = val[:500] + "..."
                print(f"  {col}: {val}")

        # Count stats
        count_query = f"""
            SELECT
                COUNT(*) as total_runs,
                COUNT(DISTINCT trace_id) as unique_traces,
                COUNT(DISTINCT run_type) as unique_run_types
            FROM read_parquet('{s3_path}', union_by_name=true)
            {where_clause}
        """
        stats = con.execute(count_query).fetchone()
        print()
        print("=" * 60)
        print("STATS")
        print("=" * 60)
        print(f"  Total runs: {stats[0]}")
        print(f"  Unique traces: {stats[1]}")
        print(f"  Unique run types: {stats[2]}")

        # Run type breakdown
        run_type_query = f"""
            SELECT run_type, COUNT(*) as count
            FROM read_parquet('{s3_path}', union_by_name=true)
            {where_clause}
            GROUP BY run_type
            ORDER BY count DESC
        """
        run_types = con.execute(run_type_query).fetchall()
        print()
        print("Run type breakdown:")
        for rt, count in run_types:
            print(f"    {rt}: {count}")

    except Exception as e:
        print(f"Error: {e}")
        import traceback

        traceback.print_exc()

    con.close()


@app.local_entrypoint()
def main(
    project: str = "longcut-web",
    hour_path: str = None,
    columns: str = None,
    limit: int = 10,
    trace_id: str = None,
    no_schema: bool = False,
):
    """
    Inspect raw LangSmith parquet files.

    Args:
        project: Project name (longcut or longcut-web)
        hour_path: Hour partition path (e.g., 2025-11-24_14-15)
        columns: Comma-separated list of columns to show
        limit: Max rows to display
        trace_id: Filter by specific trace_id
        no_schema: Don't show schema
    """
    if not hour_path:
        print("Error: --hour-path is required")
        print("Example: --hour-path 2025-11-24_14-15")
        return

    col_list = columns.split(",") if columns else None

    inspect_hour_partition.remote(
        project_name=project,
        hour_path=hour_path,
        columns=col_list,
        limit=limit,
        trace_id=trace_id,
        show_schema=not no_schema,
    )
