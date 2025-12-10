# Checkpoint Download

This document describes how to download checkpoint files from Supabase to GCS using Modal parallel processing.

## Overview

The checkpoint downloader:
1. Reads the trace conversion parquet files (output from init file extraction)
2. Filters for traces with `has_checkpoint = true`
3. Downloads checkpoint files from Supabase storage
4. Uploads to GCS organized by date and trace_id

## Output Location

Output is written to:
```
gs://shortcut-training-data/langsmith-traces/trace_init_data/{date}/{trace_id}/
```

For example:
```
gs://shortcut-training-data/langsmith-traces/trace_init_data/
├── 2025-11-24/
│   ├── 019ab514-0345-73ef-aaa7-baa7f0a86a71/
│   │   ├── checkpoint_5198e06f-f89a-4f62-8d2a-c723070d1cde.xlsx
│   │   └── initial.xlsx
│   ├── 019ab515-9306-740d-bd79-fd021716af5e/
│   │   ├── checkpoint_34df7e25-181e-4f96-8af2-2060f23c884d.xlsx
│   │   └── initial.xlsx
│   └── ...
└── 2025-11-25/
    └── ...
```

## Output Files

Each trace folder contains:

| File | Description |
|------|-------------|
| `checkpoint_{first_message_id}.xlsx` | The original checkpoint file from Supabase |
| `initial.xlsx` | A copy of the checkpoint file (for convenience) |

## Usage

### Prerequisites

1. Modal CLI installed and authenticated
2. Access to the `longdev` Modal environment
3. `data-pipeline-secret-prod-data` secret configured in Modal
4. **Init file extraction must be run first** (see [INIT_FILE_EXTRACTION.md](INIT_FILE_EXTRACTION.md))

### Basic Commands

```bash
# Single date, all 24 hours (24 parallel workers)
modal run --env longdev data-pipeline/workers/modal/checkpoint_downloader.py --date 2025-11-24

# Single date, specific hour range
modal run --env longdev data-pipeline/workers/modal/checkpoint_downloader.py --date 2025-11-24 --start-hour 9 --end-hour 17

# Single hour only
modal run --env longdev data-pipeline/workers/modal/checkpoint_downloader.py --date 2025-11-24 --start-hour 14 --end-hour 14

# Date range (parallel workers for all hours across all days)
modal run --env longdev data-pipeline/workers/modal/checkpoint_downloader.py --start-date 2025-11-10 --end-date 2025-11-24

# Different project (default is longcut-web)
modal run --env longdev data-pipeline/workers/modal/checkpoint_downloader.py --date 2025-11-24 --project longcut

# Dry run - see what would be processed without running
modal run --env longdev data-pipeline/workers/modal/checkpoint_downloader.py --date 2025-11-24 --dry-run
```

### Running Both Projects

```bash
# Run longcut-web then longcut
modal run --env longdev data-pipeline/workers/modal/checkpoint_downloader.py --start-date 2025-11-10 --end-date 2025-11-24 --project longcut-web && \
modal run --env longdev data-pipeline/workers/modal/checkpoint_downloader.py --start-date 2025-11-10 --end-date 2025-11-24 --project longcut
```

## Parallelization

The downloader uses Modal's `.map()` function to process all hour partitions in parallel:

- **Single date**: 24 parallel workers (one per hour)
- **Date range**: `days × 24` parallel workers
- **Max containers**: 100 (to avoid overwhelming Supabase)

Each worker:
1. Reads traces with checkpoints from the corresponding hour's parquet file
2. Downloads checkpoint files from Supabase
3. Uploads to GCS with the original filename plus an `initial.xlsx` copy

## Configuration

### Input/Output Paths

| Type | Path |
|------|------|
| Input | `gs://shortcut-training-data/langsmith-traces/trace_conversion/{project}/{date}/{hour}.parquet` |
| Output | `gs://shortcut-training-data/langsmith-traces/trace_init_data/{date}/{trace_id}/` |

### Worker Resources

- **Timeout**: 30 minutes per hour partition
- **Memory**: 4GB
- **Max containers**: 100 (concurrent limit to protect Supabase)
- **Retries**: 1 automatic retry on failure

## Log Output

The worker prints status for each trace:

```
[2025-11-24_14-15] Starting checkpoint download for longcut
[2025-11-24_14-15] Found 75 traces with checkpoints
  [OK] 019ab514-0345-73ef-aaa7-baa7f0a86a71
  [OK] 019ab515-9306-740d-bd79-fd021716af5e
  [SKIP] 019ab516-1234-5678-abcd-ef0123456789 - no checkpoint_path
  [FAIL] 019ab517-9876-5432-dcba-fedcba987654
[2025-11-24_14-15] Downloaded 73 checkpoints, 73 initials
```

- `[OK]` - Checkpoint downloaded and uploaded successfully
- `[SKIP]` - Trace skipped (no checkpoint_path)
- `[FAIL]` - Download failed

## Source Code

- Worker: `data-pipeline/workers/modal/checkpoint_downloader.py`
