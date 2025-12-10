"""
Core analysis functions for LangSmith traces.

This module provides reusable functions for analyzing trace data
using DuckDB to query remote Parquet files efficiently.
"""

from typing import Dict, List, Optional, Tuple

import duckdb


def configure_duckdb_gcs(
    con: duckdb.DuckDBPyConnection,
    access_key: str,
    secret_key: str,
) -> None:
    """
    Configure DuckDB connection for GCS access via S3-compatible API.

    Args:
        con: DuckDB connection
        access_key: GCS HMAC access key
        secret_key: GCS HMAC secret key
    """
    con.execute(f"""
        SET s3_endpoint='storage.googleapis.com';
        SET s3_access_key_id='{access_key}';
        SET s3_secret_access_key='{secret_key}';
        SET s3_url_style='path';
        SET s3_use_ssl=true;
    """)


def count_unique_traces(
    bucket_name: str,
    prefix: str,
    access_key: str,
    secret_key: str,
) -> Dict:
    """
    Count unique trace_ids in GCS bucket using DuckDB.

    This is the core analysis function without any UI/printing logic.

    Args:
        bucket_name: GCS bucket name
        prefix: Path prefix (e.g., "production/longcut-web")
        access_key: GCS HMAC access key
        secret_key: GCS HMAC secret key

    Returns:
        Dictionary with statistics:
        {
            'total_rows': int,
            'unique_trace_ids': int,
            'traces_per_row_ratio': float,
            'hours_analyzed': int,
            'breakdown_by_hour': [(time_range, unique_traces, total_rows), ...]
        }
    """
    # Create DuckDB connection
    con = duckdb.connect(":memory:")

    try:
        # Configure for GCS
        configure_duckdb_gcs(con, access_key, secret_key)

        # Construct S3 path for DuckDB
        s3_path = f"s3://{bucket_name}/{prefix}/**/*.parquet"

        # Count total rows
        result = con.execute(f"""
            SELECT COUNT(*) as total_rows
            FROM read_parquet('{s3_path}')
        """).fetchone()
        total_rows = result[0]

        # Count unique trace_ids
        result = con.execute(f"""
            SELECT COUNT(DISTINCT trace_id) as unique_traces
            FROM read_parquet('{s3_path}')
            WHERE trace_id IS NOT NULL
        """).fetchone()
        unique_traces = result[0]

        # Get breakdown by hour (extract from file path)
        breakdown = con.execute(f"""
            WITH parsed_data AS (
                SELECT
                    trace_id,
                    regexp_extract(filename, '([0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}}_[0-9]{{2}}-[0-9]{{2}})', 1) as time_range
                FROM read_parquet('{s3_path}', filename=true)
                WHERE trace_id IS NOT NULL
            )
            SELECT
                time_range,
                COUNT(DISTINCT trace_id) as unique_traces,
                COUNT(*) as total_rows
            FROM parsed_data
            WHERE time_range IS NOT NULL
            GROUP BY time_range
            ORDER BY unique_traces DESC
        """).fetchall()

        traces_per_row_ratio = unique_traces / total_rows if total_rows > 0 else 0.0

        return {
            "total_rows": total_rows,
            "unique_trace_ids": unique_traces,
            "traces_per_row_ratio": traces_per_row_ratio,
            "hours_analyzed": len(breakdown),
            "breakdown_by_hour": breakdown,
        }

    finally:
        con.close()


def query_traces(
    bucket_name: str,
    prefix: str,
    access_key: str,
    secret_key: str,
    sql_query: str,
) -> List[Tuple]:
    """
    Execute a custom SQL query on trace data.

    Args:
        bucket_name: GCS bucket name
        prefix: Path prefix
        access_key: GCS HMAC access key
        secret_key: GCS HMAC secret key
        sql_query: SQL query to execute (use '{s3_path}' placeholder)

    Returns:
        List of result tuples

    Example:
        query = '''
        SELECT run_type, COUNT(*) as count
        FROM read_parquet('{s3_path}')
        GROUP BY run_type
        '''
        results = query_traces(bucket, prefix, key, secret, query)
    """
    con = duckdb.connect(":memory:")

    try:
        configure_duckdb_gcs(con, access_key, secret_key)
        s3_path = f"s3://{bucket_name}/{prefix}/**/*.parquet"

        # Replace placeholder with actual path
        query = sql_query.format(s3_path=s3_path)

        return con.execute(query).fetchall()

    finally:
        con.close()


def get_trace_statistics(
    bucket_name: str,
    prefix: str,
    access_key: str,
    secret_key: str,
) -> Dict:
    """
    Get comprehensive statistics about traces.

    Args:
        bucket_name: GCS bucket name
        prefix: Path prefix
        access_key: GCS HMAC access key
        secret_key: GCS HMAC secret key

    Returns:
        Dictionary with various statistics
    """
    con = duckdb.connect(":memory:")

    try:
        configure_duckdb_gcs(con, access_key, secret_key)
        s3_path = f"s3://{bucket_name}/{prefix}/**/*.parquet"

        # Get comprehensive stats
        stats = con.execute(f"""
            SELECT
                COUNT(*) as total_rows,
                COUNT(DISTINCT trace_id) as unique_traces,
                COUNT(DISTINCT run_type) as run_types,
                MIN(start_time) as earliest_trace,
                MAX(start_time) as latest_trace
            FROM read_parquet('{s3_path}')
            WHERE trace_id IS NOT NULL
        """).fetchone()

        # Get run type distribution
        run_type_dist = con.execute(f"""
            SELECT
                run_type,
                COUNT(*) as count,
                COUNT(DISTINCT trace_id) as unique_traces
            FROM read_parquet('{s3_path}')
            WHERE run_type IS NOT NULL
            GROUP BY run_type
            ORDER BY count DESC
        """).fetchall()

        return {
            "total_rows": stats[0],
            "unique_traces": stats[1],
            "run_types_count": stats[2],
            "earliest_trace": stats[3],
            "latest_trace": stats[4],
            "run_type_distribution": run_type_dist,
        }

    finally:
        con.close()
