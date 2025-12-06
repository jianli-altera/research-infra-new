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
│  Stage 3: Init File Extraction (Manual)                                     │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │  • Reads root trace rows from GCS parquet files                     │   │
│  │  • Extracts user_id and first_message_id                            │   │
│  │  • Checks Supabase for matching checkpoint files                    │   │
│  │  • Writes results to GCS as parquet                                 │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
│                              │                                              │
│                              ▼                                              │
│  Stage 4: Checkpoint Download (Manual)                                      │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │  • Reads trace conversion parquet files (from Stage 3)              │   │
│  │  • Filters for traces with has_checkpoint = true                    │   │
│  │  • Downloads checkpoint files from Supabase                         │   │
│  │  • Uploads to GCS organized by date/trace_id                        │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

## Quick Commands

### Stage 1: LangSmith Bulk Export (Automated)

This runs automatically via Modal cron. For manual runs:

```bash
# Deploy cron jobs
cd tools && modal deploy -m traces.modal.langsmith_bulk_export --env longdev

# Manual run (last 24 hours)
cd tools && modal run -m traces.modal.langsmith_bulk_export::export_traces_cron

# Run for specific project
cd tools && modal run -m traces.modal.langsmith_bulk_export::export_traces_cron --project-filter longcut-web
```

**Output**: `gs://shortcut-training-data/langsmith-traces/production/{project}/{hour}/*.parquet`

See [LANGSMITH_BULK_EXPORT.md](LANGSMITH_BULK_EXPORT.md) for full documentation.

### Stage 2: Conversation Extraction (Automated)

This runs automatically 30 minutes after export. For manual runs:

```bash
# Manual extraction for date range
cd tools && modal run -m traces.modal.conversation_extraction::run_extraction \
    --project-name longcut-web \
    --start-date 2025-11-25 \
    --end-date 2025-11-26

# Run full pipeline (export + extract)
cd tools && modal run -m traces.modal.langsmith_bulk_export::run_full_pipeline
```

**Output**: `gs://shortcut-training-data/conversation-history/production/{project}/conversations/{date}/{hour}.parquet`

See [CONVERSATION_EXTRACTION.md](CONVERSATION_EXTRACTION.md) for full documentation.

### Stage 3: Init File Extraction

```bash
# Process a single date (24 parallel workers)
modal run --env longdev tools/traces/modal/init_file_worker.py --date 2025-11-24

# Process a date range
modal run --env longdev tools/traces/modal/init_file_worker.py --start-date 2025-11-10 --end-date 2025-11-24
```

**Output**: `gs://shortcut-training-data/langsmith-traces/trace_conversion/{project}/{date}/{hour}.parquet`

See [INIT_FILE_EXTRACTION.md](INIT_FILE_EXTRACTION.md) for full documentation.

### Stage 4: Checkpoint Download

```bash
# Process a single date (24 parallel workers)
modal run --env longdev tools/traces/modal/checkpoint_downloader.py --date 2025-11-24

# Process a date range
modal run --env longdev tools/traces/modal/checkpoint_downloader.py --start-date 2025-11-10 --end-date 2025-11-24
```

**Output**: `gs://shortcut-training-data/langsmith-traces/init_checkpoints/{date}/{trace_id}/`

See [CHECKPOINT_DOWNLOAD.md](CHECKPOINT_DOWNLOAD.md) for full documentation.

## Running Manual Stages (Init Files + Checkpoints)

```bash
# Stage 3: Extract init files for both projects
modal run --env longdev tools/traces/modal/init_file_worker.py --start-date 2025-11-10 --end-date 2025-11-24 --project longcut-web && \
modal run --env longdev tools/traces/modal/init_file_worker.py --start-date 2025-11-10 --end-date 2025-11-24 --project longcut

# Stage 4: Download checkpoints for both projects
modal run --env longdev tools/traces/modal/checkpoint_downloader.py --start-date 2025-11-10 --end-date 2025-11-24 --project longcut-web && \
modal run --env longdev tools/traces/modal/checkpoint_downloader.py --start-date 2025-11-10 --end-date 2025-11-24 --project longcut
```

## Prerequisites

1. Modal CLI installed and authenticated
2. Access to the `longdev` Modal environment
3. Secrets configured in Modal:
   - `data-pipeline-secret-prod-data`: GCS credentials
   - `langsmith-api-key`: LangSmith API key (for Stage 1)

## Detailed Documentation

| Stage | Description | Mode | Documentation |
|-------|-------------|------|---------------|
| 1 | LangSmith Bulk Export | Automated (Cron) | [LANGSMITH_BULK_EXPORT.md](LANGSMITH_BULK_EXPORT.md) |
| 2 | Conversation Extraction | Automated (Cron) | [CONVERSATION_EXTRACTION.md](CONVERSATION_EXTRACTION.md) |
| 3 | Init File Extraction | Manual | [INIT_FILE_EXTRACTION.md](INIT_FILE_EXTRACTION.md) |
| 4 | Checkpoint Download | Manual | [CHECKPOINT_DOWNLOAD.md](CHECKPOINT_DOWNLOAD.md) |
