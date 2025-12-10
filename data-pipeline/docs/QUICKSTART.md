# Trace Data Pipeline - Quickstart

This document provides a quick overview of the trace data pipeline for processing LangSmith traces.

## Pipeline Overview

The pipeline consists of multiple stages:

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                           TRACE DATA PIPELINE                               │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  Stage 1: LangSmith Bulk Export (Automated - Cron)                          │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │  • Exports traces from LangSmith API to GCS                         │   │
│  │  • Runs every 6 hours, processes last 24 hours                      │   │
│  │  • Outputs raw trace data as Parquet files                          │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
│                              │                                              │
│                              ▼                                              │
│  Stage 2: Conversation Extraction (Automated - Cron)                        │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │  • Reads exported traces from GCS                                   │   │
│  │  • Extracts structured conversations from LLM runs                  │   │
│  │  • Outputs conversation data as Parquet files                       │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
│                              │                                              │
│                              ▼                                              │
│  Stage 3: Trace Init Data Extraction (Manual)                               │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │  Phase 1 (Parallel):                                                │   │
│  │    • init_file_worker: Extract user_id, first_message_id, check    │   │
│  │      for checkpoint files in Supabase                               │   │
│  │    • fetch_attachment_worker: Extract file_uploads, check blobs    │   │
│  │    • first_query_worker: Extract first user query to JSON          │   │
│  │                                                                     │   │
│  │  Phase 2 (After Phase 1):                                           │   │
│  │    • checkpoint_downloader: Download checkpoint xlsx files          │   │
│  │    • attachment_downloader: Download attachment files               │   │
│  │                                                                     │   │
│  │  Phase 3 (After Phase 2):                                           │   │
│  │    • trace_init_metadata_worker: Generate daily metadata parquet   │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

## Quick Commands

### Stage 1: LangSmith Bulk Export (Automated)

This runs automatically via Modal cron. For manual runs:

```bash
# Deploy cron jobs
cd data-pipeline && modal deploy -m workers.modal.langsmith_bulk_export --env longdev

# Manual run (last 24 hours)
cd data-pipeline && modal run -m workers.modal.langsmith_bulk_export::export_traces_cron

# Run for specific project
cd data-pipeline && modal run -m workers.modal.langsmith_bulk_export::export_traces_cron --project-filter longcut-web
```

**Output**: `gs://shortcut-training-data/langsmith-traces/production/{project}/{hour}/*.parquet`

See [LANGSMITH_BULK_EXPORT.md](LANGSMITH_BULK_EXPORT.md) for full documentation.

### Stage 2: Conversation Extraction (Automated)

This runs automatically 30 minutes after export. For manual runs:

```bash
# Manual extraction for date range
cd data-pipeline && modal run -m workers.modal.conversation_extraction::run_extraction \
    --project-name longcut-web \
    --start-date 2025-11-25 \
    --end-date 2025-11-26

# Run full pipeline (export + extract)
cd data-pipeline && modal run -m workers.modal.langsmith_bulk_export::run_full_pipeline
```

**Output**: `gs://shortcut-training-data/conversation-history/production/{project}/conversations/{date}/{hour}.parquet`

See [CONVERSATION_EXTRACTION.md](CONVERSATION_EXTRACTION.md) for full documentation.

### Stage 3: Trace Init Data Extraction

This stage extracts and organizes all initial state data for each trace.

#### Phase 1: Extract Metadata (Can Run in Parallel)

```bash
# These 3 scripts read from raw traces and can run in parallel
modal run --env longdev data-pipeline/workers/modal/init_file_worker.py --date 2025-11-24 &
modal run --env longdev data-pipeline/workers/modal/fetch_attachment_worker.py --date 2025-11-24 &
modal run --env longdev data-pipeline/workers/modal/first_query_worker.py --date 2025-11-24 &
wait
```

**Outputs**:
- `gs://shortcut-training-data/langsmith-traces/trace_conversion/{project}/{date}/{hour}.parquet`
- `gs://shortcut-training-data/langsmith-traces/trace_conversion/attachments/{project}/{date}/{hour}.parquet`
- `gs://shortcut-training-data/langsmith-traces/trace_init_data/{date}/{trace_id}/first_query.json`

#### Phase 2: Download Files (Depends on Phase 1)

```bash
# checkpoint_downloader depends on init_file_worker
modal run --env longdev data-pipeline/workers/modal/checkpoint_downloader.py --date 2025-11-24

# attachment_downloader depends on fetch_attachment_worker
modal run --env longdev data-pipeline/workers/modal/attachment_downloader.py --date 2025-11-24
```

**Output**: `gs://shortcut-training-data/langsmith-traces/trace_init_data/{date}/{trace_id}/`

#### Phase 3: Generate Metadata (Depends on Phase 1 & 2)

```bash
# Must run after all other extraction scripts
modal run --env longdev data-pipeline/workers/modal/trace_init_metadata_worker.py --date 2025-11-24
```

**Output**: `gs://shortcut-training-data/langsmith-traces/trace_init_data/metadata/{date}.parquet`

## Full Pipeline Command (Single Date)

```bash
# Phase 1: Extract metadata (parallel)
modal run --env longdev data-pipeline/workers/modal/init_file_worker.py --date 2025-11-24 &
modal run --env longdev data-pipeline/workers/modal/fetch_attachment_worker.py --date 2025-11-24 &
modal run --env longdev data-pipeline/workers/modal/first_query_worker.py --date 2025-11-24 &
wait

# Phase 2: Download files
modal run --env longdev data-pipeline/workers/modal/checkpoint_downloader.py --date 2025-11-24
modal run --env longdev data-pipeline/workers/modal/attachment_downloader.py --date 2025-11-24

# Phase 3: Generate metadata
modal run --env longdev data-pipeline/workers/modal/trace_init_metadata_worker.py --date 2025-11-24
```

## Trace Init Data Output Structure

After running all scripts, the output structure is:

```
gs://shortcut-training-data/langsmith-traces/trace_init_data/
├── metadata/
│   ├── 2025-11-24.parquet          # Daily summary of what data exists
│   └── ...
├── 2025-11-24/
│   ├── 019ab514-0345-73ef-aaa7-baa7f0a86a71/
│   │   ├── checkpoint_xxx.xlsx      # Original checkpoint file
│   │   ├── initial.xlsx             # Copy of checkpoint
│   │   ├── first_query.json         # First user query + context
│   │   └── attachments/
│   │       ├── file-id-1.txt        # PDF converted to text
│   │       └── file-id-2.png        # Image attachment
│   └── ...
└── ...
```

## Running for Both Projects

```bash
# For date range, run each project sequentially
# Phase 1
for project in longcut-web longcut; do
    modal run --env longdev data-pipeline/workers/modal/init_file_worker.py --start-date 2025-11-10 --end-date 2025-11-24 --project $project &
    modal run --env longdev data-pipeline/workers/modal/fetch_attachment_worker.py --start-date 2025-11-10 --end-date 2025-11-24 --project $project &
    modal run --env longdev data-pipeline/workers/modal/first_query_worker.py --start-date 2025-11-10 --end-date 2025-11-24 --project $project &
done
wait

# Phase 2
for project in longcut-web longcut; do
    modal run --env longdev data-pipeline/workers/modal/checkpoint_downloader.py --start-date 2025-11-10 --end-date 2025-11-24 --project $project
    modal run --env longdev data-pipeline/workers/modal/attachment_downloader.py --start-date 2025-11-10 --end-date 2025-11-24 --project $project
done

# Phase 3
modal run --env longdev data-pipeline/workers/modal/trace_init_metadata_worker.py --start-date 2025-11-10 --end-date 2025-11-24
```

## Prerequisites

1. Modal CLI installed and authenticated
2. Access to the `longdev` Modal environment
3. Secrets configured in Modal:
   - `data-pipeline-secret-prod-data`: GCS and Supabase credentials
   - `langsmith-api-key`: LangSmith API key (for Stage 1)

## Detailed Documentation

| Stage | Script | Description | Mode | Documentation |
|-------|--------|-------------|------|---------------|
| 1 | langsmith_bulk_export | LangSmith Bulk Export | Automated (Cron) | [LANGSMITH_BULK_EXPORT.md](LANGSMITH_BULK_EXPORT.md) |
| 2 | conversation_extraction | Conversation Extraction | Automated (Cron) | [CONVERSATION_EXTRACTION.md](CONVERSATION_EXTRACTION.md) |
| 3.1a | init_file_worker | Init File Extraction | Manual | [INIT_FILE_EXTRACTION.md](INIT_FILE_EXTRACTION.md) |
| 3.1b | fetch_attachment_worker | Attachment Metadata | Manual | [ATTACHMENT_EXTRACTION.md](ATTACHMENT_EXTRACTION.md) |
| 3.1c | first_query_worker | First Query Extraction | Manual | [FIRST_QUERY_EXTRACTION.md](FIRST_QUERY_EXTRACTION.md) |
| 3.2a | checkpoint_downloader | Checkpoint Download | Manual | [CHECKPOINT_DOWNLOAD.md](CHECKPOINT_DOWNLOAD.md) |
| 3.2b | attachment_downloader | Attachment Download | Manual | [ATTACHMENT_EXTRACTION.md](ATTACHMENT_EXTRACTION.md) |
| 3.3 | trace_init_metadata_worker | Metadata Generation | Manual | [TRACE_INIT_METADATA.md](TRACE_INIT_METADATA.md) |

## Dependency Diagram

```
                    Raw Traces (GCS)
                          │
          ┌───────────────┼───────────────┐
          ▼               ▼               ▼
   init_file_worker  fetch_attachment  first_query_worker
          │           _worker                 │
          │               │                   │
          ▼               ▼                   │
   checkpoint_      attachment_               │
   downloader       downloader                │
          │               │                   │
          └───────────────┴───────────────────┘
                          │
                          ▼
              trace_init_metadata_worker
                          │
                          ▼
                 metadata/{date}.parquet
```
