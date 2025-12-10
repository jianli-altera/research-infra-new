# Trace Init Data Metadata

This document describes how to generate metadata parquet files that summarize what trace init data exists for each trace.

## Overview

The metadata generator:
1. Scans the `trace_init_data` directory for each date
2. Identifies what files exist for each trace (first_query, checkpoint, attachments)
3. Creates a summary parquet file for each date

## Output Location

Output is written to:
```
gs://shortcut-training-data/langsmith-traces/trace_init_data/metadata/{date}.parquet
```

For example:
```
gs://shortcut-training-data/langsmith-traces/trace_init_data/
├── metadata/
│   ├── 2025-11-24.parquet
│   ├── 2025-11-25.parquet
│   └── ...
├── 2025-11-24/
│   └── {trace_id}/
│       └── ...
└── ...
```

## Output Schema

Each parquet file contains one row per trace:

| Column | Type | Description |
|--------|------|-------------|
| `trace_id` | string | Trace ID |
| `user_id` | string | User ID (extracted from first_query.json) |
| `has_first_query` | boolean | Whether first_query.json exists |
| `has_initial_checkpoint` | boolean | Whether initial.xlsx exists |
| `has_attachments` | boolean | Whether any attachments exist |
| `attachment_count` | int | Number of attachment files |
| `first_query_path` | string | Full GCS path to first_query.json |
| `checkpoint_path` | string | Full GCS path to initial.xlsx |
| `attachment_paths` | string (JSON) | JSON array of attachment file paths |

## Usage

### Prerequisites

1. Modal CLI installed and authenticated
2. Access to the `longdev` Modal environment
3. `data-pipeline-secret-prod-data` secret configured in Modal
4. **Other extraction scripts must be run first** (first_query, checkpoint, attachments)

### Basic Commands

```bash
# Single date
modal run --env longdev data-pipeline/workers/modal/trace_init_metadata_worker.py --date 2025-11-24

# Date range
modal run --env longdev data-pipeline/workers/modal/trace_init_metadata_worker.py --start-date 2025-11-10 --end-date 2025-11-24

# Dry run
modal run --env longdev data-pipeline/workers/modal/trace_init_metadata_worker.py --date 2025-11-24 --dry-run
```

## Parallelization

The generator uses Modal's `.map()` function:

- **Single date**: 1 worker
- **Date range**: 1 worker per day (parallel)

### Worker Resources

- **Timeout**: 30 minutes per date
- **Memory**: 4GB
- **Retries**: 2 automatic retries on failure

## Reading the Metadata

```python
import duckdb

# Read metadata for a single date
df = duckdb.query("""
    SELECT * FROM read_parquet('gs://shortcut-training-data/langsmith-traces/trace_init_data/metadata/2025-11-24.parquet')
""").df()

# Read all metadata
df = duckdb.query("""
    SELECT * FROM read_parquet('gs://shortcut-training-data/langsmith-traces/trace_init_data/metadata/*.parquet')
""").df()

# Find traces with all data available
df = duckdb.query("""
    SELECT * FROM read_parquet('gs://shortcut-training-data/langsmith-traces/trace_init_data/metadata/*.parquet')
    WHERE has_first_query = true
      AND has_initial_checkpoint = true
""").df()

# Count traces with attachments
df = duckdb.query("""
    SELECT
        COUNT(*) as total_traces,
        SUM(CASE WHEN has_first_query THEN 1 ELSE 0 END) as with_query,
        SUM(CASE WHEN has_initial_checkpoint THEN 1 ELSE 0 END) as with_checkpoint,
        SUM(CASE WHEN has_attachments THEN 1 ELSE 0 END) as with_attachments,
        SUM(attachment_count) as total_attachments
    FROM read_parquet('gs://shortcut-training-data/langsmith-traces/trace_init_data/metadata/*.parquet')
""").df()
```

## When to Run

Run this script **after** running all other extraction scripts:

1. `init_file_worker.py` → `checkpoint_downloader.py`
2. `fetch_attachment_worker.py` → `attachment_downloader.py`
3. `first_query_worker.py`
4. **`trace_init_metadata_worker.py`** ← Run last

## Source Code

- Worker: `data-pipeline/workers/modal/trace_init_metadata_worker.py`
