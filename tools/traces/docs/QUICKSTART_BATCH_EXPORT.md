# Quick Start: LangSmith Batch Export to S3

## Prerequisites

1. **Install dependencies**:
   ```bash
   pip install requests
   ```

2. **Set environment variables**:
   ```bash
   export LANGSMITH_API_KEY='lsv2_pt_...'
   ```

3. **AWS Credentials** (choose one method):

   **Method A: AWS SSO (Recommended)**
   ```bash
   # Login to AWS SSO
   aws sso login

   # Use the wrapper script (handles credentials automatically)
   ./export_benchmark.sh --benchmark-id your_benchmark ...
   ```

   **Method B: Static credentials**
   ```bash
   export AWS_ACCESS_KEY_ID='AKIA...'
   export AWS_SECRET_ACCESS_KEY='...'

   python3 export_benchmark_traces.py --benchmark-id your_benchmark ...
   ```

4. **Verify S3 access**:
   ```bash
   aws s3 ls s3://shortcut-trace-staging --region us-west-1
   ```

## Basic Usage

**Option 1: Using the wrapper script (handles AWS SSO automatically)**
```bash
export LANGSMITH_API_KEY='lsv2_pt_...'

./export_benchmark.sh \
  --benchmark-id benchmark_20251112_071952_6a1abc9b \
  --start-time 2025-11-12T07:00:00Z \
  --end-time 2025-11-12T10:00:00Z
```

**Option 2: Direct Python script (requires manual credential setup)**
```bash
export LANGSMITH_API_KEY='lsv2_pt_...'
eval "$(aws configure export-credentials --format env)"

python3 export_benchmark_traces.py \
  --benchmark-id benchmark_20251112_071952_6a1abc9b \
  --start-time 2025-11-12T07:00:00Z \
  --end-time 2025-11-12T10:00:00Z
```

## What You Need

To run the export, you need:

1. **Benchmark ID**: The ID of your benchmark (e.g., `benchmark_20251112_071952_6a1abc9b`)
   - This is used to filter traces that belong to your benchmark
   - The script filters traces where `metadata.client_id` contains this benchmark ID

2. **Time Range**: ISO 8601 timestamps in UTC
   - Start time: When your benchmark started running
   - End time: When your benchmark finished
   - Format: `YYYY-MM-DDTHH:MM:SSZ` (the `Z` means UTC)
   - Example: `2025-11-12T07:00:00Z`

3. **Project Name** (optional, defaults to `longcut-staging`):
   - The LangSmith project where your traces are stored

4. **S3 Configuration** (optional, has defaults):
   - Bucket: `shortcut-trace-staging` (default)
   - Region: `us-west-1` (default)
   - Prefix: `benchmarks/{benchmark_id}` (default)

## How It Works

1. **Creates or reuses an S3 destination** in LangSmith
   - This is a one-time setup that tells LangSmith where to export data

2. **Launches a bulk export job**
   - Filters traces by your benchmark ID
   - Exports data for the specified time range
   - LangSmith processes the export server-side (no API rate limits!)

3. **Monitors progress** (optional)
   - Polls every 30 seconds for status updates
   - Shows when export is complete
   - Use `--no-wait` to skip waiting

4. **Data lands in S3**
   - Parquet format (columnar, efficient for analytics)
   - Hive-partitioned by date
   - Ready for BigQuery, Snowflake, DuckDB, etc.

## What Gets Exported

The script exports all trace data including:
- Run IDs and trace IDs
- Run names and types
- Start/end timestamps
- Status (success/error)
- Inputs and outputs
- Metadata
- Parent-child relationships

## Output Location

Data is exported to:
```
s3://shortcut-trace-staging/benchmarks/{benchmark_id}/
  export_id={uuid}/
    tenant_id={uuid}/
      session_id={uuid}/
        runs/
          year=2025/
            month=11/
              day=12/
                part-00000.parquet
                part-00001.parquet
```

## Common Scenarios

### Export yesterday's benchmark

```bash
YESTERDAY=$(date -u -d "yesterday" +%Y-%m-%d)
python3 export_benchmark_traces.py \
  --benchmark-id "benchmark_${YESTERDAY//-/}_xxx" \
  --start-time "${YESTERDAY}T00:00:00Z" \
  --end-time "${YESTERDAY}T23:59:59Z"
```

### Launch without waiting

```bash
python3 export_benchmark_traces.py \
  --benchmark-id my_benchmark \
  --start-time 2025-11-12T00:00:00Z \
  --end-time 2025-11-13T00:00:00Z \
  --no-wait
```

The export will continue running on LangSmith's servers. You can check S3 later.

### Custom S3 path

```bash
python3 export_benchmark_traces.py \
  --benchmark-id my_benchmark \
  --start-time 2025-11-12T00:00:00Z \
  --end-time 2025-11-13T00:00:00Z \
  --prefix production/traces/2025-11
```

## Verification

After export completes, verify in S3:

```bash
# List files
aws s3 ls s3://shortcut-trace-staging/benchmarks/benchmark_xxx/ \
  --recursive --region us-west-1

# Download a sample
aws s3 cp \
  s3://shortcut-trace-staging/benchmarks/benchmark_xxx/.../part-00000.parquet \
  /tmp/sample.parquet --region us-west-1

# Inspect with DuckDB
duckdb -c "SELECT COUNT(*) FROM '/tmp/sample.parquet'"
```

## Troubleshooting

### "LANGSMITH_API_KEY not set"
```bash
export LANGSMITH_API_KEY='your-key-here'
```

### "AWS credentials not set"
```bash
export AWS_ACCESS_KEY_ID='your-access-key'
export AWS_SECRET_ACCESS_KEY='your-secret-key'
```

### "403 Forbidden" from S3
- Check your AWS credentials have PutObject permission
- Verify bucket policy allows your IAM user/role

### "Project not found"
- Check project name is exact (case-sensitive)
- Verify you have access to the project in LangSmith

### "401 Unauthorized" from LangSmith
- Verify your API key is correct
- Check you have LangSmith Plus or Enterprise plan (required for bulk export)

## Run the Test Script

```bash
# Verify everything is set up correctly
./test_batch_export.sh
```

This will check:
- Environment variables are set
- AWS S3 access works
- Python dependencies are installed

## Next Steps

After your first successful export:

1. **Query the data** with DuckDB, BigQuery, or Snowflake
2. **Set up scheduled exports** for regular backups
3. **Build dashboards** on top of the exported data
4. **Integrate with your data pipeline** for analysis

## Support

- See `README_BATCH_EXPORT.md` for detailed documentation
- LangSmith docs: https://docs.smith.langchain.com/observability/how_to_guides/data_export
- Bulk export requires LangSmith Plus or Enterprise plan
