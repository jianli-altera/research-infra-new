# Init File (Checkpoint) Extraction

This document describes how to extract conversation init file data from traces using Modal parallel processing.

## Overview

The init file extractor:
1. Reads root trace rows from parquet files in GCS
2. Extracts `user_id` and `first_message_id` from each trace
3. Checks Supabase for matching checkpoint files (`checkpoint_{first_message_id}.xlsx`)
4. Writes results to GCS as parquet files

## Output Location

Output is written to:
```
gs://shortcut-training-data/langsmith-traces/trace_conversion/{project}/{date}/{hour}.parquet
```

For example:
```
gs://shortcut-training-data/langsmith-traces/trace_conversion/
├── longcut/
│   └── 2025-11-24/
│       ├── 00-01.parquet
│       ├── 01-02.parquet
│       └── ...
└── longcut-web/
    └── 2025-11-24/
        └── ...
```

## Output Schema

Each parquet file contains:

| Column | Type | Description |
|--------|------|-------------|
| `id` | string | Run ID |
| `trace_id` | string | Trace ID |
| `user_id` | string | User ID from trace metadata |
| `first_message_id` | string | First message ID from inputs |
| `start_time` | string | Trace start timestamp |
| `name` | string | Run name |
| `has_checkpoint` | boolean | Whether checkpoint file exists |
| `checkpoint_path` | string | Path to checkpoint in Supabase (e.g., `{user_id}/checkpoint_{first_message_id}.xlsx`) |
| `checkpoint_created_at` | string | Checkpoint creation timestamp |

## Usage

### Prerequisites

1. Modal CLI installed and authenticated
2. Access to the `longdev` Modal environment
3. `data-pipeline-secret-prod-data` secret configured in Modal with:
   - `GCS_ACCESS_KEY_ID`
   - `GCS_SECRET_ACCESS_KEY`
   - `SUPABASE_PROJECT_URL`
   - `SUPABASE_SERVICE_ROLE_KEY`

### Basic Commands

```bash
# Single date, all 24 hours (24 parallel workers)
modal run --env longdev data-pipeline/workers/modal/init_file_worker.py --date 2025-11-24

# Single date, specific hour range
modal run --env longdev data-pipeline/workers/modal/init_file_worker.py --date 2025-11-24 --start-hour 9 --end-hour 17

# Single hour only
modal run --env longdev data-pipeline/workers/modal/init_file_worker.py --date 2025-11-24 --start-hour 14 --end-hour 14

# Date range (parallel workers for all hours across all days)
modal run --env longdev data-pipeline/workers/modal/init_file_worker.py --start-date 2025-11-10 --end-date 2025-11-24

# Different project (default is longcut-web)
modal run --env longdev data-pipeline/workers/modal/init_file_worker.py --date 2025-11-24 --project longcut

# Dry run - see what would be processed without running
modal run --env longdev data-pipeline/workers/modal/init_file_worker.py --date 2025-11-24 --dry-run

# Skip checkpoint lookup (just extract trace data)
modal run --env longdev data-pipeline/workers/modal/init_file_worker.py --date 2025-11-24 --skip-checkpoint-lookup
```

### Running Both Projects

```bash
# Run longcut-web then longcut
modal run --env longdev data-pipeline/workers/modal/init_file_worker.py --start-date 2025-11-10 --end-date 2025-11-24 --project longcut-web && \
modal run --env longdev data-pipeline/workers/modal/init_file_worker.py --start-date 2025-11-10 --end-date 2025-11-24 --project longcut
```

## Parallelization

The extractor uses Modal's `.map()` function to process all hour partitions in parallel:

- **Single date**: 24 parallel workers (one per hour)
- **Date range**: `days × 24` parallel workers
- **Example**: 15 days = 360 parallel workers

Each worker:
1. Reads traces from one hour partition
2. Looks up checkpoints in Supabase
3. Writes results to its own parquet file in GCS

## Configuration

### Available Projects

| Project | Source Path |
|---------|-------------|
| `longcut` | `gs://shortcut-training-data/langsmith-traces/production/longcut/` |
| `longcut-web` | `gs://shortcut-training-data/langsmith-traces/production/longcut-web/` |

### Worker Resources

- **Timeout**: 30 minutes per hour partition
- **Memory**: 4GB (for DuckDB operations)
- **Retries**: 2 automatic retries on failure

## Reading Output

You can read the output parquet files with DuckDB:

```python
import duckdb

# Read a single file
df = duckdb.query("""
    SELECT * FROM read_parquet('gs://shortcut-training-data/langsmith-traces/trace_conversion/longcut-web/2025-11-24/14-15.parquet')
""").df()

# Read all files for a date
df = duckdb.query("""
    SELECT * FROM read_parquet('gs://shortcut-training-data/langsmith-traces/trace_conversion/longcut-web/2025-11-24/*.parquet')
""").df()

# Read all files for a project
df = duckdb.query("""
    SELECT * FROM read_parquet('gs://shortcut-training-data/langsmith-traces/trace_conversion/longcut-web/**/*.parquet')
""").df()

# Filter to only traces with checkpoints
df = duckdb.query("""
    SELECT * FROM read_parquet('gs://shortcut-training-data/langsmith-traces/trace_conversion/longcut-web/**/*.parquet')
    WHERE has_checkpoint = true
""").df()
```

## Source Code

- Worker: `data-pipeline/workers/modal/init_file_worker.py`
