"""
Utility script to find traces that exist in trace_init_data but are missing from metadata parquet.

Usage:
    modal run --env longdev data-pipeline/src/workers/utils/find_missing_traces.py --date 2025-12-04
"""

from __future__ import annotations

import os

import modal

app = modal.App("find-missing-traces")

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
TRACE_INIT_BASE_PATH = "langsmith-traces/trace_init_data"
TRACE_METADATA_PATH = "langsmith-traces/trace_init_data/trace_metadata"


@app.function(
    image=image,
    secrets=[DATA_PIPELINE_SECRET],
    timeout=600,
    memory=8192,
)
def find_missing_traces(date_str: str):
    """Find traces missing from metadata parquet."""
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

    # 1. Get all trace_ids from actual files in trace_init_data
    date_path = f"s3://{TRACE_BUCKET}/{TRACE_INIT_BASE_PATH}/{date_str}"

    print(f"[1/3] Getting trace_ids from files in {date_path}...")
    files_result = con.execute(f"""
        SELECT file FROM glob('{date_path}/**/*')
    """).fetchall()

    file_trace_ids = set()
    for (file_path,) in files_result:
        parts = file_path.split("/")
        try:
            date_idx = parts.index(date_str)
            trace_id = parts[date_idx + 1]
            # Skip metadata directory
            if trace_id != "metadata" and trace_id != "trace_metadata":
                file_trace_ids.add(trace_id)
        except (ValueError, IndexError):
            continue

    print(f"    Found {len(file_trace_ids)} unique trace_ids in files")

    # 2. Get all trace_ids from metadata parquet
    metadata_path = f"s3://{TRACE_BUCKET}/{TRACE_METADATA_PATH}/{date_str}.parquet"

    print(f"[2/3] Getting trace_ids from metadata parquet...")
    try:
        parquet_result = con.execute(f"""
            SELECT trace_id FROM read_parquet('{metadata_path}')
        """).fetchall()
        parquet_trace_ids = set(row[0] for row in parquet_result)
        print(f"    Found {len(parquet_trace_ids)} trace_ids in parquet")
    except Exception as e:
        print(f"    Error reading parquet: {e}")
        parquet_trace_ids = set()

    # 3. Find differences
    print(f"[3/3] Computing differences...")

    missing_from_parquet = file_trace_ids - parquet_trace_ids
    extra_in_parquet = parquet_trace_ids - file_trace_ids

    print(f"    Missing from parquet: {len(missing_from_parquet)}")
    print(f"    Extra in parquet (no files): {len(extra_in_parquet)}")

    # 4. Analyze what files the missing traces have
    missing_trace_files = {}
    for (file_path,) in files_result:
        parts = file_path.split("/")
        try:
            date_idx = parts.index(date_str)
            trace_id = parts[date_idx + 1]
            if trace_id in missing_from_parquet:
                remaining = "/".join(parts[date_idx + 2 :])
                if trace_id not in missing_trace_files:
                    missing_trace_files[trace_id] = []
                missing_trace_files[trace_id].append(remaining)
        except (ValueError, IndexError):
            continue

    # Categorize missing traces by what files they have
    missing_categories = {
        "only_first_query": [],
        "only_checkpoint": [],
        "only_attachments": [],
        "first_query_and_checkpoint": [],
        "first_query_and_attachments": [],
        "checkpoint_and_attachments": [],
        "all_three": [],
        "other": [],
    }

    for trace_id, files in missing_trace_files.items():
        has_fq = any("first_query" in f for f in files)
        has_cp = any("initial.xlsx" in f or "checkpoint_" in f for f in files)
        has_att = any("attachments/" in f for f in files)

        if has_fq and has_cp and has_att:
            missing_categories["all_three"].append(trace_id)
        elif has_fq and has_cp:
            missing_categories["first_query_and_checkpoint"].append(trace_id)
        elif has_fq and has_att:
            missing_categories["first_query_and_attachments"].append(trace_id)
        elif has_cp and has_att:
            missing_categories["checkpoint_and_attachments"].append(trace_id)
        elif has_fq:
            missing_categories["only_first_query"].append(trace_id)
        elif has_cp:
            missing_categories["only_checkpoint"].append(trace_id)
        elif has_att:
            missing_categories["only_attachments"].append(trace_id)
        else:
            missing_categories["other"].append(trace_id)

    con.close()

    return {
        "date": date_str,
        "file_trace_count": len(file_trace_ids),
        "parquet_trace_count": len(parquet_trace_ids),
        "missing_from_parquet": len(missing_from_parquet),
        "extra_in_parquet": len(extra_in_parquet),
        "missing_categories": {k: len(v) for k, v in missing_categories.items()},
        "sample_missing": list(missing_from_parquet)[:20],
        "sample_missing_files": {
            k: v for k, v in list(missing_trace_files.items())[:10]
        },
        "sample_extra": list(extra_in_parquet)[:20],
    }


@app.local_entrypoint()
def main(date: str):
    """
    Find missing traces for a given date.

    Usage:
        modal run --env longdev data-pipeline/src/workers/utils/find_missing_traces.py --date 2025-12-04
    """
    print(f"Finding missing traces for {date}...")
    print()
    result = find_missing_traces.remote(date)

    print()
    print("=" * 70)
    print(f"MISSING TRACES ANALYSIS FOR {result['date']}")
    print("=" * 70)
    print(f"Traces in files (trace_init_data): {result['file_trace_count']}")
    print(f"Traces in metadata parquet:        {result['parquet_trace_count']}")
    print(
        f"Difference:                        {result['file_trace_count'] - result['parquet_trace_count']}"
    )
    print()
    print(
        f"Missing from parquet (have files but not in parquet): {result['missing_from_parquet']}"
    )
    print(
        f"Extra in parquet (in parquet but no files):           {result['extra_in_parquet']}"
    )
    print()
    print("Missing traces breakdown by file types:")
    for category, count in result.get("missing_categories", {}).items():
        if count > 0:
            print(f"  - {category}: {count}")
    print()
    print("Sample missing trace_ids (first 20):")
    for tid in result.get("sample_missing", []):
        print(f"  - {tid}")
    print()
    print("Sample missing traces with their files (first 10):")
    for tid, files in result.get("sample_missing_files", {}).items():
        print(f"  {tid}:")
        for f in files[:5]:
            print(f"    - {f}")
        if len(files) > 5:
            print(f"    ... and {len(files) - 5} more files")

    if result.get("sample_extra"):
        print()
        print("Sample extra trace_ids in parquet but no files (first 20):")
        for tid in result.get("sample_extra", []):
            print(f"  - {tid}")
