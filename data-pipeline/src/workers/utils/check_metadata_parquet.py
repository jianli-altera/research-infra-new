"""
Utility script to inspect trace metadata parquet files.

Usage:
    modal run --env longdev data-pipeline/src/workers/utils/check_metadata_parquet.py --date 2025-12-04
"""

from __future__ import annotations

import os

import modal

app = modal.App("check-metadata-parquet")

image = modal.Image.debian_slim(python_version="3.12").pip_install(
    "duckdb>=1.0.0",
    "pandas>=2.0.0",
)

DATA_PIPELINE_SECRET = modal.Secret.from_name(
    "data-pipeline-secret-prod-data",
    required_keys=[
        "GCS_ACCESS_KEY_ID",
        "GCS_SECRET_ACCESS_KEY",
    ],
)

TRACE_BUCKET = "shortcut-training-data"
TRACE_METADATA_PATH = "langsmith-traces/trace_init_data/trace_metadata"


@app.function(
    image=image,
    secrets=[DATA_PIPELINE_SECRET],
    timeout=300,
)
def check_metadata(date_str: str):
    """Check trace metadata parquet for a given date."""
    import duckdb

    access_key = os.environ.get("GCS_ACCESS_KEY_ID")
    secret_key = os.environ.get("GCS_SECRET_ACCESS_KEY")

    con = duckdb.connect(":memory:")
    con.execute(f"""
        SET s3_endpoint='storage.googleapis.com';
        SET s3_access_key_id='{access_key}';
        SET s3_secret_access_key='{secret_key}';
        SET s3_url_style='path';
        SET s3_use_ssl=true;
    """)

    metadata_path = f"s3://{TRACE_BUCKET}/{TRACE_METADATA_PATH}/{date_str}.parquet"

    try:
        # Get total count
        count_result = con.execute(f"""
            SELECT COUNT(*) as total FROM read_parquet('{metadata_path}')
        """).fetchone()
        total_count = count_result[0]

        # Get schema
        schema_result = con.execute(f"""
            DESCRIBE SELECT * FROM read_parquet('{metadata_path}')
        """).fetchall()

        # Get sample rows
        sample_result = con.execute(f"""
            SELECT * FROM read_parquet('{metadata_path}') LIMIT 5
        """).fetchall()

        # Get column names
        columns = con.execute(f"""
            SELECT column_name FROM (DESCRIBE SELECT * FROM read_parquet('{metadata_path}'))
        """).fetchall()
        column_names = [c[0] for c in columns]

        # Get plan distribution
        plan_dist = con.execute(f"""
            SELECT user_plan, COUNT(*) as count
            FROM read_parquet('{metadata_path}')
            GROUP BY user_plan
            ORDER BY count DESC
        """).fetchall()

        # Get has_first_query stats
        fq_stats = con.execute(f"""
            SELECT
                SUM(CASE WHEN has_first_query THEN 1 ELSE 0 END) as with_first_query,
                SUM(CASE WHEN has_checkpoint THEN 1 ELSE 0 END) as with_checkpoint,
                SUM(CASE WHEN has_attachments THEN 1 ELSE 0 END) as with_attachments
            FROM read_parquet('{metadata_path}')
        """).fetchone()

        con.close()

        return {
            "date": date_str,
            "total_traces": total_count,
            "columns": column_names,
            "schema": schema_result,
            "sample_rows": sample_result,
            "plan_distribution": plan_dist,
            "with_first_query": fq_stats[0],
            "with_checkpoint": fq_stats[1],
            "with_attachments": fq_stats[2],
        }

    except Exception as e:
        con.close()
        return {
            "date": date_str,
            "error": str(e),
        }


@app.local_entrypoint()
def main(date: str):
    """
    Check trace metadata parquet for a given date.

    Usage:
        modal run --env longdev data-pipeline/src/workers/utils/check_metadata_parquet.py --date 2025-12-04
    """
    print(f"Checking metadata parquet for {date}...")
    result = check_metadata.remote(date)

    if "error" in result:
        print(f"\nError: {result['error']}")
        return

    print()
    print("=" * 70)
    print(f"METADATA PARQUET FOR {result['date']}")
    print("=" * 70)
    print(f"Total traces: {result['total_traces']}")
    print()
    print("Columns:")
    for col in result.get("columns", []):
        print(f"  - {col}")
    print()
    print("Data stats:")
    print(f"  - with first_query: {result.get('with_first_query', 0)}")
    print(f"  - with checkpoint: {result.get('with_checkpoint', 0)}")
    print(f"  - with attachments: {result.get('with_attachments', 0)}")
    print()
    print("Plan distribution:")
    for plan, count in result.get("plan_distribution", []):
        print(f"  - {plan or 'unknown'}: {count}")
    print()
    print("Sample rows (first 5):")
    columns = result.get("columns", [])
    for i, row in enumerate(result.get("sample_rows", [])[:5]):
        print(f"\n  Row {i + 1}:")
        for col, val in zip(columns, row):
            val_str = str(val)[:60] + "..." if len(str(val)) > 60 else str(val)
            print(f"    {col}: {val_str}")
