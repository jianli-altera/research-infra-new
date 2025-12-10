# How to Export LangSmith Traces to Google Cloud Storage (GCS)

This guide explains how to export LangSmith traces to Google Cloud Storage using the batch export script.

## Table of Contents
- [Prerequisites](#prerequisites)
- [Setup GCS Credentials](#setup-gcs-credentials)
- [Basic Usage](#basic-usage)
- [Advanced Options](#advanced-options)
- [Troubleshooting](#troubleshooting)

## Prerequisites

1. **LangSmith API Key**: Required for accessing trace data
2. **GCS Bucket**: A Google Cloud Storage bucket to export data to
3. **GCS HMAC Credentials**: S3-compatible credentials for GCS access

## Setup GCS Credentials

### 1. Create HMAC Keys

To export to GCS, you need to generate HMAC (S3-compatible) credentials:

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Navigate to **Cloud Storage** → **Settings** → **Interoperability**
3. Click **Create a key for a service account** or **Create a key for another account**
4. Select or create a service account with appropriate permissions
5. Click **Create Key**
6. Save the **Access ID** (starts with `GOOG1E...`) and **Secret**

### 2. Set Required Permissions

The service account needs the following permissions on the target bucket:
- `storage.objects.create`
- `storage.objects.delete`
- `storage.buckets.get`

Or simply assign the **Storage Object Admin** role on the bucket.

### 3. Set Environment Variables (Optional)

You can set credentials as environment variables instead of passing them as CLI arguments:

```bash
export LANGSMITH_API_KEY="lsv2_pt_..."
export GCS_ACCESS_KEY_ID="GOOG1E..."
export GCS_SECRET_ACCESS_KEY="your-secret-key"
```

## Basic Usage

### Export a Benchmark to GCS

```bash
python3 export_benchmark_traces.py \
  --benchmark-id benchmark_20251122_012719_d6da23df \
  --start-time "2025-11-22T00:00:00" \
  --end-time "2025-11-23T23:59:59" \
  --bucket langsmith-traces-prod \
  --endpoint-url https://storage.googleapis.com \
  --access-key GOOG1EPDEQSU4TLC64CP5AA3ZW3DWII3ACDFETUQAI25XJPQHM3CXL7CW4EKV \
  --secret-key "GvWfgRtvK7aFoWwFNgfbHV8+1+J614kQ2WCwR8j/"
```

### Required Parameters for GCS

- `--benchmark-id`: Benchmark ID to export traces for
- `--start-time`: Start time in ISO 8601 format (e.g., `2025-11-22T00:00:00`)
- `--end-time`: End time in ISO 8601 format
- `--bucket`: GCS bucket name (e.g., `langsmith-traces-prod`)
- `--endpoint-url`: Must be `https://storage.googleapis.com` for GCS
- `--access-key`: GCS HMAC Access ID
- `--secret-key`: GCS HMAC Secret

**Note**: Do NOT specify `--region` for GCS exports. Region is only used for AWS S3.

## Advanced Options

### Custom Prefix

Specify a custom path within the bucket:

```bash
python3 export_benchmark_traces.py \
  --benchmark-id my_benchmark \
  --start-time "2025-11-22T00:00:00" \
  --end-time "2025-11-23T23:59:59" \
  --bucket langsmith-traces-prod \
  --endpoint-url https://storage.googleapis.com \
  --prefix custom/path/traces \
  --access-key GOOG1E... \
  --secret-key "your-secret"
```

Default prefix: `benchmarks/{benchmark_id}`

### Non-blocking Export

Launch the export without waiting for completion:

```bash
python3 export_benchmark_traces.py \
  --benchmark-id my_benchmark \
  --start-time "2025-11-22T00:00:00" \
  --end-time "2025-11-23T23:59:59" \
  --bucket langsmith-traces-prod \
  --endpoint-url https://storage.googleapis.com \
  --access-key GOOG1E... \
  --secret-key "your-secret" \
  --no-wait
```

### Using Environment Variables

Set credentials as environment variables to avoid passing them on the command line:

```bash
export LANGSMITH_API_KEY="lsv2_pt_..."
export GCS_ACCESS_KEY_ID="GOOG1E..."
export GCS_SECRET_ACCESS_KEY="your-secret-key"

python3 export_benchmark_traces.py \
  --benchmark-id my_benchmark \
  --start-time "2025-11-22T00:00:00" \
  --end-time "2025-11-23T23:59:59" \
  --bucket langsmith-traces-prod \
  --endpoint-url https://storage.googleapis.com
```

### Export with Time Range Shortcuts

**Last 7 days:**
```bash
python3 -c "from datetime import datetime, timedelta, timezone; now = datetime.now(timezone.utc); start = now - timedelta(days=7); print(f'--start-time {start.strftime(\"%Y-%m-%dT%H:%M:%S\")} --end-time {now.strftime(\"%Y-%m-%dT%H:%M:%S\")}')"
```

Use the output in your export command.

## Output Format

Exported data is stored in **Hive partitioned Parquet format**:

```
gs://langsmith-traces-prod/benchmarks/benchmark_20251122_012719_d6da23df/
└── export_id=526bc51a-2137-4bc2-a6b6-0558acc600fb/
    └── tenant_id=b114452d-f178-44fa-ac48-623fa6cccfac/
        └── session_id=ed05b3db-b08c-4311-808e-2a9e1fa90f38/
            └── runs/
                └── year=2025/
                    └── month=11/
                        └── day=22/
                            ├── file1.parquet
                            ├── file2.parquet
                            └── ...
```

Each Parquet file contains columns like:
- `id`: Run ID
- `name`: Run name (e.g., model name, function name)
- `run_type`: Type of run (`chain`, `llm`, `tool`)
- `start_time`, `end_time`: Timestamps
- `status`: Run status (`success`, `error`)
- `inputs`, `outputs`: JSON-encoded input/output data
- `prompt_tokens`, `completion_tokens`: Token usage
- `total_cost`: Cost in USD
- `trace_id`: Trace identifier
- `parent_run_id`: Parent run ID for hierarchical structure

## Troubleshooting

### Error: "Credentials must be provided"

**Solution**: Ensure you're providing either:
- CLI arguments: `--access-key` and `--secret-key`
- Environment variables: `GCS_ACCESS_KEY_ID` and `GCS_SECRET_ACCESS_KEY`

### Error: "No runs found matching criteria"

**Possible causes**:
1. The benchmark hasn't generated any traces
2. Time range doesn't include the benchmark run time
3. Benchmark ID is incorrect

**Solution**:
- Verify the benchmark ID
- Expand the time range (e.g., use last 7 days)
- Check if the benchmark actually ran successfully

### Error: Permission Denied

**Solution**: Ensure the service account associated with the HMAC keys has:
- `storage.objects.create` permission on the bucket
- `storage.objects.delete` permission (for cleanup)
- Or the **Storage Object Admin** role

### Export Taking Too Long

**Performance tips**:
- Exports typically take 1-6 minutes depending on data size
- The script shows progress updates every 30 seconds
- Use `--no-wait` to launch export without waiting for completion
- Large benchmarks (>2GB) may take 5-10 minutes

### Verify Export Success

Check the export in GCS using:

```bash
# Using gsutil
gsutil ls -lh gs://langsmith-traces-prod/benchmarks/YOUR_BENCHMARK_ID/

# Using Python
python3 -c "
from google.cloud import storage
client = storage.Client(project='shortcut-466606')
bucket = client.bucket('langsmith-traces-prod')
blobs = list(bucket.list_blobs(prefix='benchmarks/YOUR_BENCHMARK_ID/', max_results=10))
print(f'Found {len(blobs)} files')
for blob in blobs:
    print(f'  {blob.name} ({blob.size / (1024*1024):.2f} MB)')
"
```

## Comparing S3 vs GCS Exports

| Feature | AWS S3 | Google Cloud Storage |
|---------|--------|---------------------|
| Endpoint | (default) | `https://storage.googleapis.com` |
| Region | Required (`--region us-west-1`) | Omit (not used) |
| Credentials | AWS Access Key + Secret | GCS HMAC Access ID + Secret |
| URL Format | `s3://bucket/path` | `gs://bucket/path` |
| Output Format | Parquet (Hive partitioned) | Parquet (Hive partitioned) |

## Example: Complete Export Workflow

```bash
# 1. Set credentials
export LANGSMITH_API_KEY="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"
export GCS_ACCESS_KEY_ID="GOOG1EPDEQSU4TLC64CP5AA3ZW3DWII3ACDFETUQAI25XJPQHM3CXL7CW4EKV"
export GCS_SECRET_ACCESS_KEY="GvWfgRtvK7aFoWwFNgfbHV8+1+J614kQ2WCwR8j/"

# 2. Export benchmark (last 7 days)
python3 export_benchmark_traces.py \
  --benchmark-id benchmark_20251122_012719_d6da23df \
  --start-time "2025-11-16T00:00:00" \
  --end-time "2025-11-23T23:59:59" \
  --bucket langsmith-traces-prod \
  --endpoint-url https://storage.googleapis.com

# 3. Verify export
echo "Export completed! Check GCS at:"
echo "https://console.cloud.google.com/storage/browser/langsmith-traces-prod/benchmarks/benchmark_20251122_012719_d6da23df"
```

## Next Steps

After exporting to GCS, you can:

1. **Analyze with BigQuery**: Load Parquet files into BigQuery for SQL analysis
2. **Use DuckDB**: Query GCS Parquet files directly without downloading
3. **Convert to Fine-tuning Data**: Use `batch_convert_from_s3.sh` (works with GCS too)
4. **Visualize**: Use the visualization tools in `data-pipeline/lib/visualization/`

See also:
- [README_BATCH_EXPORT.md](README_BATCH_EXPORT.md) - General batch export documentation
- [PARQUET_STRUCTURE.md](PARQUET_STRUCTURE.md) - Understanding the Parquet file structure
- [README_READ_TRACES.md](README_READ_TRACES.md) - Reading and analyzing exported traces
