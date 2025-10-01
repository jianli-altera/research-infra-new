import pandas as pd
import pyarrow.parquet as pq  # type: ignore
import pyarrow as pa  # type: ignore
import fsspec  # type: ignore
import io
import jsonlines  # type: ignore
import json
import os
import importlib.util
from typing import Dict, Any, Optional, List
from fundamental_ocean.migration.utils.gcs_utils import create_gcs_client
from fundamental_ocean.ocean.core.uri_resolver import resolve_ocean_uri


def fetch_trace_from_db(trace_id: str) -> Dict[str, Any]:
    """
    Fetch full trace data from PostgreSQL.

    Args:
        trace_id: UUID of the trace

    Returns:
        Complete trace data including agent_trace, verifications, etc.
    """
    import psycopg2
    import psycopg2.extras

    # Get DB connection string from environment
    db_connection_string = os.getenv("DB_CONNECTION_STRING")
    if not db_connection_string:
        raise ValueError("DB_CONNECTION_STRING not found in environment variables")

    # Connect and fetch
    conn = psycopg2.connect(db_connection_string)
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            # Fetch trace with full agent_trace and verifications
            query = """
                SELECT 
                    t.*,
                    jsonb_build_object(
                        'id', at.id,
                        'agent_name', at.agent_name,
                        'trace_id', at.trace_id,
                        'message_history', at.message_history,
                        'tools', at.tools,
                        'model', at.model,
                        'langgraph_trace', at.langgraph_trace
                    ) as agent_trace
                FROM traces t
                LEFT JOIN agent_traces at ON t.agent_trace_id = at.id
                WHERE t.id = %s
            """
            cur.execute(query, (trace_id,))
            result = cur.fetchone()

            if not result:
                raise ValueError(f"Trace {trace_id} not found in database")

            return dict(result)
    finally:
        conn.close()


def load_manifest(uri: str) -> Dict[str, Any]:
    """
    Load manifest from cloud storage.

    Manifest format (JSONL):
    Line 1: Metadata (run_id, created_at, entry_count, etc.)
    Lines 2+: Individual entries (uri, sha256, bytes, meta)

    Args:
        uri: Physical manifest location (gs://, s3://)
             Note: ocean:// URIs should be resolved before calling this

    Returns:
        Manifest dictionary with metadata and entries
    """

    print(f"📥 Reading manifest from: {uri}")

    # Read from cloud storage with proper authentication
    if uri.startswith("gs://"):
        # Use GCS client with proper authentication
        gcs_client = create_gcs_client()

        # Extract bucket and path from gs://bucket/path/to/file
        path_parts = uri.replace("gs://", "").split("/", 1)
        bucket_name = path_parts[0]
        blob_path = path_parts[1] if len(path_parts) > 1 else ""

        # Read from GCS
        bucket = gcs_client.bucket(bucket_name)
        blob = bucket.blob(blob_path)
        content = blob.download_as_text()
        lines = content.strip().split("\n")
    else:
        # For s3:// or local paths, use fsspec
        with fsspec.open(uri, "r") as f:
            lines = f.read().strip().split("\n")

    if not lines:
        raise ValueError("Empty manifest file")

    # Parse metadata from first line
    metadata = json.loads(lines[0])

    # Parse entries from remaining lines
    entries = []
    for line in lines[1:]:
        if line.strip():
            entries.append(json.loads(line))

    # Combine metadata and entries
    manifest = {
        **metadata,
        "entries": entries,
    }

    return manifest


def execute_freeform_script(
    script_content: str,
    manifest: Dict[str, Any],
    output_uri: str,
) -> Dict[str, Any]:
    """
    Execute user script in freeform mode.

    In freeform mode, the script has full control over I/O.
    Ocean provides helper functions and environment variables.

    The script should define a `process()` function that returns results.

    Args:
        script_content: Python script code
        manifest: Loaded manifest
        output_uri: Output location

    Returns:
        Results from script execution
    """
    print("🔧 Running in FREEFORM mode")

    # Create a module from the script
    spec = importlib.util.spec_from_loader("user_script", loader=None)
    user_module = importlib.util.module_from_spec(spec)

    # Add Ocean helper functions to the module namespace
    user_module.ocean_helpers = create_ocean_helpers(manifest, output_uri)
    user_module.manifest = manifest
    user_module.output_uri = output_uri

    # Add GCS client helper
    user_module.create_gcs_client = create_gcs_client

    # Add URI resolution helper
    user_module.resolve_ocean_uri = lambda uri: resolve_ocean_uri(uri)

    # Execute the script in the module's namespace
    exec(script_content, user_module.__dict__)

    # Call the main processing function
    if not hasattr(user_module, "process"):
        raise ValueError(
            "Freeform script must define a 'process()' function that returns results"
        )

    result = user_module.process()

    return result or {"status": "completed"}


def create_ocean_helpers(
    manifest: Dict[str, Any],
    output_uri: str,
) -> Dict[str, Any]:
    """
    Create helper functions available to user scripts.

    Returns:
        Dictionary of helper functions
    """

    def read_entry(entry: Dict[str, Any]) -> Any:
        """Read data from a manifest entry."""
        uri = entry["uri"]

        # If this is a database reference, fetch from PostgreSQL
        if uri.startswith("db://"):
            # Parse db://traces/{trace_id}
            trace_id = uri.replace("db://traces/", "")
            return fetch_trace_from_db(trace_id)

        # For GCS files, use proper authentication
        elif uri.startswith("gs://"):
            gcs_client = create_gcs_client()
            path_parts = uri.replace("gs://", "").split("/", 1)
            bucket_name = path_parts[0]
            blob_path = path_parts[1] if len(path_parts) > 1 else ""

            bucket = gcs_client.bucket(bucket_name)
            blob = bucket.blob(blob_path)

            # Read based on file type
            if uri.endswith(".json"):
                return json.loads(blob.download_as_text())
            elif uri.endswith(".jsonl"):
                content = blob.download_as_text()
                return [
                    json.loads(line)
                    for line in content.strip().split("\n")
                    if line.strip()
                ]
            elif uri.endswith(".parquet"):
                data = blob.download_as_bytes()
                return pq.read_table(io.BytesIO(data)).to_pandas()
            elif uri.endswith(".csv"):
                data = blob.download_as_text()
                return pd.read_csv(io.StringIO(data))
            else:
                return blob.download_as_bytes()
        else:
            # Use fsspec for other schemes (s3, local, etc.)

            with fsspec.open(uri, "rb") as f:
                # Auto-detect format from extension
                if uri.endswith(".json"):
                    return json.load(f)
                elif uri.endswith(".jsonl"):
                    return list(jsonlines.Reader(f))
                elif uri.endswith(".parquet"):
                    return pq.read_table(f).to_pandas()
                elif uri.endswith(".csv"):
                    return pd.read_csv(f)
                else:
                    return f.read()

    def write_parquet(df, partition: Optional[str] = None):
        """Write DataFrame as Parquet to GCS."""
        if partition:
            path = f"{output_uri.rstrip('/')}/part-{partition}.parquet"
        else:
            path = f"{output_uri.rstrip('/')}/data.parquet"
        write_to_gcs_parquet(df, path)

    def write_jsonl(records: List[Dict], partition: Optional[str] = None):
        """Write records as JSONL to GCS."""
        if partition:
            path = f"{output_uri.rstrip('/')}/part-{partition}.jsonl"
        else:
            path = f"{output_uri.rstrip('/')}/data.jsonl"
        write_to_gcs_jsonl(records, path)

    def write_to_gcs(data: bytes, bucket_name: str, blob_path: str):
        """Write raw bytes to GCS."""
        client = create_gcs_client()
        bucket = client.bucket(bucket_name)
        blob = bucket.blob(blob_path)
        blob.upload_from_string(data)

    return {
        "read_entry": read_entry,
        "write_parquet": write_parquet,
        "write_jsonl": write_jsonl,
        "write_to_gcs": write_to_gcs,
        "manifest": manifest,
    }


def write_to_gcs_parquet(df, gcs_uri: str):
    """Write DataFrame as Parquet to GCS."""
    import pyarrow.parquet as pq

    gcs_client = create_gcs_client()
    path_parts = gcs_uri.replace("gs://", "").split("/", 1)
    bucket_name = path_parts[0]
    blob_path = path_parts[1]

    # Convert to Parquet bytes
    table = pa.Table.from_pandas(df)
    import io

    buffer = io.BytesIO()
    pq.write_table(table, buffer, compression="snappy")

    # Upload to GCS
    bucket = gcs_client.bucket(bucket_name)
    blob = bucket.blob(blob_path)
    blob.upload_from_string(buffer.getvalue(), content_type="application/octet-stream")

    print(f"✓ Wrote {len(df)} rows to {gcs_uri}")


def write_to_gcs_jsonl(records: List[Dict], gcs_uri: str):
    """Write records as JSONL to GCS."""
    gcs_client = create_gcs_client()
    path_parts = gcs_uri.replace("gs://", "").split("/", 1)
    bucket_name = path_parts[0]
    blob_path = path_parts[1]

    # Convert to JSONL string
    lines = [json.dumps(record) for record in records]
    content = "\n".join(lines)

    # Upload to GCS
    bucket = gcs_client.bucket(bucket_name)
    blob = bucket.blob(blob_path)
    blob.upload_from_string(content, content_type="application/x-ndjson")

    print(f"✓ Wrote {len(records)} records to {gcs_uri}")
