# Trace Data Pipeline - Quickstart

This document provides a quick overview of the trace data pipeline for extracting and downloading checkpoint files.

## Pipeline Overview

The pipeline consists of two steps:

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                           TRACE DATA PIPELINE                               │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  Step 1: Init File Extraction                                               │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │  • Reads root trace rows from GCS parquet files                     │   │
│  │  • Extracts user_id and first_message_id                            │   │
│  │  • Checks Supabase for matching checkpoint files                    │   │
│  │  • Writes results to GCS as parquet                                 │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
│                              │                                              │
│                              ▼                                              │
│  Step 2: Checkpoint Download                                                │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │  • Reads trace conversion parquet files (from Step 1)               │   │
│  │  • Filters for traces with has_checkpoint = true                    │   │
│  │  • Downloads checkpoint files from Supabase                         │   │
│  │  • Uploads to GCS organized by date/trace_id                        │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

## Quick Commands

### Step 1: Extract Init Files

```bash
# Process a single date (24 parallel workers)
modal run --env longdev tools/traces/modal/init_file_worker.py --date 2025-11-24

# Process a date range
modal run --env longdev tools/traces/modal/init_file_worker.py --start-date 2025-11-10 --end-date 2025-11-24
```

**Output**: `gs://shortcut-training-data/langsmith-traces/trace_conversion/{project}/{date}/{hour}.parquet`

See [INIT_FILE_EXTRACTION.md](INIT_FILE_EXTRACTION.md) for full documentation.

### Step 2: Download Checkpoints

```bash
# Process a single date (24 parallel workers)
modal run --env longdev tools/traces/modal/checkpoint_downloader.py --date 2025-11-24

# Process a date range
modal run --env longdev tools/traces/modal/checkpoint_downloader.py --start-date 2025-11-10 --end-date 2025-11-24
```

**Output**: `gs://shortcut-training-data/langsmith-traces/init_checkpoints/{date}/{trace_id}/`

See [CHECKPOINT_DOWNLOAD.md](CHECKPOINT_DOWNLOAD.md) for full documentation.

## Running the Full Pipeline

```bash
# Step 1: Extract init files for both projects
modal run --env longdev tools/traces/modal/init_file_worker.py --start-date 2025-11-10 --end-date 2025-11-24 --project longcut-web && \
modal run --env longdev tools/traces/modal/init_file_worker.py --start-date 2025-11-10 --end-date 2025-11-24 --project longcut

# Step 2: Download checkpoints for both projects
modal run --env longdev tools/traces/modal/checkpoint_downloader.py --start-date 2025-11-10 --end-date 2025-11-24 --project longcut-web && \
modal run --env longdev tools/traces/modal/checkpoint_downloader.py --start-date 2025-11-10 --end-date 2025-11-24 --project longcut
```

## Prerequisites

1. Modal CLI installed and authenticated
2. Access to the `longdev` Modal environment
3. `data-pipeline-secret-prod-data` secret configured in Modal

## Detailed Documentation

| Step | Description | Documentation |
|------|-------------|---------------|
| 1 | Init File Extraction | [INIT_FILE_EXTRACTION.md](INIT_FILE_EXTRACTION.md) |
| 2 | Checkpoint Download | [CHECKPOINT_DOWNLOAD.md](CHECKPOINT_DOWNLOAD.md) |
