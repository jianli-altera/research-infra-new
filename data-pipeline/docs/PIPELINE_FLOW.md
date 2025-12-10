# Trace Data Pipeline - Flow and Dependencies

This document describes the complete data pipeline flow, dependencies between stages, and execution order.

## Pipeline Architecture

```
                              LangSmith API
                                   │
                                   ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│  STAGE 1: LangSmith Bulk Export (Automated - Cron)                           │
│  Script: langsmith_bulk_export.py                                            │
│  Schedule: Every 6 hours                                                     │
│  Output: gs://.../langsmith-traces/production/{project}/{hour}/*.parquet     │
└──────────────────────────────────────────────────────────────────────────────┘
                                   │
                                   ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│  STAGE 2: Conversation Extraction (Automated - Cron)                         │
│  Script: conversation_extraction.py                                          │
│  Schedule: 30 min after export                                               │
│  Output: gs://.../conversation-history/production/{project}/...              │
└──────────────────────────────────────────────────────────────────────────────┘
                                   │
                                   ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│  STAGE 3: Trace Init Data Extraction (Manual)                                │
│                                                                              │
│  ┌────────────────────────────────────────────────────────────────────────┐  │
│  │  PHASE 1: Metadata Extraction (Can Run in Parallel)                    │  │
│  │                                                                        │  │
│  │  ┌─────────────────────┐  ┌─────────────────────┐  ┌─────────────────┐ │  │
│  │  │  init_file_worker   │  │fetch_attachment_    │  │ first_query_    │ │  │
│  │  │                     │  │       worker        │  │     worker      │ │  │
│  │  │ Extract:            │  │ Extract:            │  │ Extract:        │ │  │
│  │  │ - user_id           │  │ - file_uploads      │  │ - First query   │ │  │
│  │  │ - first_message_id  │  │ - blob existence    │  │ - Context       │ │  │
│  │  │ - checkpoint paths  │  │ - attachment meta   │  │ - Workbook info │ │  │
│  │  └─────────┬───────────┘  └─────────┬───────────┘  └────────┬────────┘ │  │
│  │            │                        │                       │          │  │
│  └────────────┼────────────────────────┼───────────────────────┼──────────┘  │
│               │                        │                       │             │
│               ▼                        ▼                       │             │
│  ┌────────────────────────────────────────────────────────────────────────┐  │
│  │  PHASE 2: File Downloads (Depends on Phase 1)                          │  │
│  │                                                                        │  │
│  │  ┌─────────────────────┐  ┌─────────────────────┐                      │  │
│  │  │checkpoint_downloader│  │attachment_downloader│                      │  │
│  │  │                     │  │                     │                      │  │
│  │  │ Download:           │  │ Download:           │                      │  │
│  │  │ - checkpoint.xlsx   │  │ - PDF → .txt        │                      │  │
│  │  │ - initial.xlsx      │  │ - Images            │                      │  │
│  │  │                     │  │ - Other files       │                      │  │
│  │  └─────────┬───────────┘  └─────────┬───────────┘                      │  │
│  │            │                        │                       │          │  │
│  └────────────┼────────────────────────┼───────────────────────┼──────────┘  │
│               │                        │                       │             │
│               └────────────────────────┴───────────────────────┘             │
│                                        │                                     │
│                                        ▼                                     │
│  ┌────────────────────────────────────────────────────────────────────────┐  │
│  │  PHASE 3: Metadata Generation (Depends on Phase 1 & 2)                 │  │
│  │                                                                        │  │
│  │  ┌──────────────────────────────────────────────────────────────────┐  │  │
│  │  │  trace_init_metadata_worker                                      │  │  │
│  │  │                                                                  │  │  │
│  │  │  Scans trace_init_data/ directory and generates summary parquet │  │  │
│  │  │  listing what files exist for each trace.                        │  │  │
│  │  └──────────────────────────────────────────────────────────────────┘  │  │
│  └────────────────────────────────────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────────────────────────────┘
```

## Dependency Graph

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

## Stage Details

### Stage 1: LangSmith Bulk Export

| Property | Value |
|----------|-------|
| Script | `langsmith_bulk_export.py` |
| Mode | Automated (Cron) |
| Schedule | Every 6 hours |
| Input | LangSmith API |
| Output | `gs://shortcut-training-data/langsmith-traces/production/{project}/{hour}/*.parquet` |

### Stage 2: Conversation Extraction

| Property | Value |
|----------|-------|
| Script | `conversation_extraction.py` |
| Mode | Automated (Cron) |
| Schedule | 30 minutes after export |
| Input | Stage 1 output |
| Output | `gs://shortcut-training-data/conversation-history/production/{project}/conversations/{date}/{hour}.parquet` |

### Stage 3: Trace Init Data Extraction

#### Phase 1: Metadata Extraction

| Script | Input | Output | Can Parallelize |
|--------|-------|--------|-----------------|
| `init_file_worker.py` | Raw traces | `trace_conversion/{project}/{date}/{hour}.parquet` | Yes |
| `fetch_attachment_worker.py` | Raw traces | `trace_conversion/attachments/{project}/{date}/{hour}.parquet` | Yes |
| `first_query_worker.py` | Raw traces | `trace_init_data/{date}/{trace_id}/first_query.json` | Yes |

#### Phase 2: File Downloads

| Script | Depends On | Input | Output |
|--------|------------|-------|--------|
| `checkpoint_downloader.py` | `init_file_worker` | Trace conversion parquet | `trace_init_data/{date}/{trace_id}/checkpoint_*.xlsx`, `initial.xlsx` |
| `attachment_downloader.py` | `fetch_attachment_worker` | Attachment parquet | `trace_init_data/{date}/{trace_id}/attachments/{file_id}.{ext}` |

#### Phase 3: Metadata Generation

| Script | Depends On | Input | Output |
|--------|------------|-------|--------|
| `trace_init_metadata_worker.py` | All Phase 1 & 2 | `trace_init_data/` directory | `trace_init_data/metadata/{date}.parquet` |

## Execution Order

### Option 1: Sequential (Safe)

```bash
# Phase 1
modal run --env longdev data-pipeline/workers/modal/init_file_worker.py --date 2025-11-24
modal run --env longdev data-pipeline/workers/modal/fetch_attachment_worker.py --date 2025-11-24
modal run --env longdev data-pipeline/workers/modal/first_query_worker.py --date 2025-11-24

# Phase 2
modal run --env longdev data-pipeline/workers/modal/checkpoint_downloader.py --date 2025-11-24
modal run --env longdev data-pipeline/workers/modal/attachment_downloader.py --date 2025-11-24

# Phase 3
modal run --env longdev data-pipeline/workers/modal/trace_init_metadata_worker.py --date 2025-11-24
```

### Option 2: Parallel (Fast)

```bash
# Phase 1: Run all three in parallel (independent)
modal run --env longdev data-pipeline/workers/modal/init_file_worker.py --date 2025-11-24 &
modal run --env longdev data-pipeline/workers/modal/fetch_attachment_worker.py --date 2025-11-24 &
modal run --env longdev data-pipeline/workers/modal/first_query_worker.py --date 2025-11-24 &
wait

# Phase 2: Run downloaders (depends on Phase 1)
modal run --env longdev data-pipeline/workers/modal/checkpoint_downloader.py --date 2025-11-24 &
modal run --env longdev data-pipeline/workers/modal/attachment_downloader.py --date 2025-11-24 &
wait

# Phase 3: Generate metadata (depends on Phase 1 & 2)
modal run --env longdev data-pipeline/workers/modal/trace_init_metadata_worker.py --date 2025-11-24
```

### Running for Multiple Projects

```bash
# Phase 1: Both projects in parallel
for project in longcut-web longcut; do
    modal run --env longdev data-pipeline/workers/modal/init_file_worker.py --date 2025-11-24 --project $project &
    modal run --env longdev data-pipeline/workers/modal/fetch_attachment_worker.py --date 2025-11-24 --project $project &
    modal run --env longdev data-pipeline/workers/modal/first_query_worker.py --date 2025-11-24 --project $project &
done
wait

# Phase 2: Both projects
for project in longcut-web longcut; do
    modal run --env longdev data-pipeline/workers/modal/checkpoint_downloader.py --date 2025-11-24 --project $project &
    modal run --env longdev data-pipeline/workers/modal/attachment_downloader.py --date 2025-11-24 --project $project &
done
wait

# Phase 3: Metadata (project-agnostic, scans all)
modal run --env longdev data-pipeline/workers/modal/trace_init_metadata_worker.py --date 2025-11-24
```

## Data Flow Summary

```
LangSmith API
    │
    ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│ gs://shortcut-training-data/langsmith-traces/production/{project}/{hour}/   │
│ Raw trace parquet files                                                     │
└─────────────────────────────────────────────────────────────────────────────┘
    │
    ├──────────────────────────────────────────────────────────────────────────┐
    │                                                                          │
    ▼                                                                          ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│ gs://shortcut-training-data/langsmith-traces/trace_conversion/              │
│ ├── {project}/{date}/{hour}.parquet        (init_file_worker output)        │
│ └── attachments/{project}/{date}/{hour}.parquet (fetch_attachment output)  │
└─────────────────────────────────────────────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│ gs://shortcut-training-data/langsmith-traces/trace_init_data/               │
│ ├── metadata/{date}.parquet                                                 │
│ └── {date}/{trace_id}/                                                      │
│     ├── checkpoint_{message_id}.xlsx                                        │
│     ├── initial.xlsx                                                        │
│     ├── first_query.json                                                    │
│     └── attachments/                                                        │
│         ├── {file_id}.txt    (PDFs converted to text)                       │
│         └── {file_id}.png    (other files keep extension)                   │
└─────────────────────────────────────────────────────────────────────────────┘
```

## Key Dependencies

| Script | Must Run Before | Must Run After |
|--------|-----------------|----------------|
| `init_file_worker.py` | `checkpoint_downloader.py` | Stage 1 |
| `fetch_attachment_worker.py` | `attachment_downloader.py` | Stage 1 |
| `first_query_worker.py` | `trace_init_metadata_worker.py` | Stage 1 |
| `checkpoint_downloader.py` | `trace_init_metadata_worker.py` | `init_file_worker.py` |
| `attachment_downloader.py` | `trace_init_metadata_worker.py` | `fetch_attachment_worker.py` |
| `trace_init_metadata_worker.py` | - | All other scripts |

## Error Handling

Each script handles failures independently:

- **Automatic retries**: 1-2 retries per worker on transient failures
- **Partial success**: Scripts continue processing even if some traces fail
- **Error logging**: Failed traces are logged but don't block other processing
- **Idempotent**: Safe to re-run; existing files are overwritten

## Resource Configuration

| Script | Timeout | Memory | Max Containers | Retries |
|--------|---------|--------|----------------|---------|
| `init_file_worker.py` | 30 min | 4GB | - | 2 |
| `fetch_attachment_worker.py` | 30 min | 4GB | - | 2 |
| `first_query_worker.py` | 30 min | 4GB | - | 2 |
| `checkpoint_downloader.py` | 30 min | 4GB | 100 | 1 |
| `attachment_downloader.py` | 30 min | 4GB | 100 | 1 |
| `trace_init_metadata_worker.py` | 30 min | 4GB | - | 2 |

## Related Documentation

- [QUICKSTART.md](QUICKSTART.md) - Quick reference for all commands
- [LANGSMITH_BULK_EXPORT.md](LANGSMITH_BULK_EXPORT.md) - Stage 1 details
- [CONVERSATION_EXTRACTION.md](CONVERSATION_EXTRACTION.md) - Stage 2 details
- [INIT_FILE_EXTRACTION.md](INIT_FILE_EXTRACTION.md) - Init file worker
- [ATTACHMENT_EXTRACTION.md](ATTACHMENT_EXTRACTION.md) - Attachment pipeline
- [FIRST_QUERY_EXTRACTION.md](FIRST_QUERY_EXTRACTION.md) - First query extraction
- [CHECKPOINT_DOWNLOAD.md](CHECKPOINT_DOWNLOAD.md) - Checkpoint download
- [TRACE_INIT_METADATA.md](TRACE_INIT_METADATA.md) - Metadata generation
