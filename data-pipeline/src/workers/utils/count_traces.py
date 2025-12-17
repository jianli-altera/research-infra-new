"""
Utility script to count traces for a given date.

Usage:
    modal run --env longdev data-pipeline/src/workers/utils/count_traces.py --date 2025-12-04
"""

from __future__ import annotations

import os

import modal

app = modal.App("count-traces")

image = modal.Image.debian_slim(python_version="3.12").pip_install("duckdb>=1.0.0")

DATA_PIPELINE_SECRET = modal.Secret.from_name(
    "data-pipeline-secret-prod-data",
    required_keys=[
        "GCS_ACCESS_KEY_ID",
        "GCS_SECRET_ACCESS_KEY",
    ],
)

TRACE_BUCKET = "shortcut-training-data"
TRACE_INIT_BASE_PATH = "langsmith-traces/trace_init_data"


@app.function(
    image=image,
    secrets=[DATA_PIPELINE_SECRET],
    timeout=300,
)
def count_traces_for_date(date_str: str):
    """Count traces under trace_init_data for a given date."""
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

    date_path = f"s3://{TRACE_BUCKET}/{TRACE_INIT_BASE_PATH}/{date_str}"

    try:
        # Get all files
        files_result = con.execute(f"""
            SELECT file FROM glob('{date_path}/**/*')
        """).fetchall()

        # Extract unique trace_ids from file paths
        trace_ids = set()
        file_counts = {
            "first_query.json": 0,
            "initial.xlsx": 0,
            "metadata.json": 0,
            "attachments": 0,
            "other": 0,
        }

        for (file_path,) in files_result:
            parts = file_path.split("/")
            try:
                date_idx = parts.index(date_str)
                trace_id = parts[date_idx + 1]
                trace_ids.add(trace_id)

                remaining = "/".join(parts[date_idx + 2 :])
                if remaining == "first_query.json":
                    file_counts["first_query.json"] += 1
                elif remaining == "initial.xlsx":
                    file_counts["initial.xlsx"] += 1
                elif remaining == "metadata.json":
                    file_counts["metadata.json"] += 1
                elif remaining.startswith("attachments/"):
                    file_counts["attachments"] += 1
                else:
                    file_counts["other"] += 1
            except (ValueError, IndexError):
                continue

        con.close()

        return {
            "date": date_str,
            "total_traces": len(trace_ids),
            "total_files": len(files_result),
            "file_counts": file_counts,
        }

    except Exception as e:
        con.close()
        if "No files found" in str(e) or "does not exist" in str(e).lower():
            return {
                "date": date_str,
                "total_traces": 0,
                "total_files": 0,
                "file_counts": {},
            }
        raise


@app.local_entrypoint()
def main(date: str):
    """
    Count traces for a given date.

    Usage:
        modal run --env longdev data-pipeline/src/workers/utils/count_traces.py --date 2025-12-04
    """
    print(f"Counting traces for {date}...")
    result = count_traces_for_date.remote(date)

    print()
    print("=" * 60)
    print(f"TRACE COUNT FOR {result['date']}")
    print("=" * 60)
    print(f"Total traces (unique trace_ids): {result['total_traces']}")
    print(f"Total files: {result['total_files']}")
    print()
    print("File breakdown:")
    for file_type, count in result.get("file_counts", {}).items():
        print(f"  - {file_type}: {count}")
