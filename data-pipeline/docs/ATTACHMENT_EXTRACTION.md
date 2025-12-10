# Attachment Extraction and Download

This document describes how to extract and download file attachments from traces using Modal parallel processing.

## Overview

The attachment pipeline consists of two scripts:

1. **fetch_attachment_worker.py** - Extracts attachment metadata from traces and checks blob existence
2. **attachment_downloader.py** - Downloads actual attachment files from Supabase to GCS

## File Upload Structure

File uploads are found in the trace's `inputs.file_uploads` field:

```json
[
  {
    "name": "document.pdf",
    "type": "text",
    "status": "completed",
    "file_id": "f9d881a5-84ad-474a-afe6-bf29a11f2619",
    "mime_type": "text/plain"
  }
]
```

### Blob Naming Convention

Files are stored in Supabase `longcut.blobs` bucket using just the `file_id` (UUID) without any extension:

```
{user_id}/{file_id}
```

For example:
```
Z9EpgQ19DfIq6SHshkIH57Fuuer2ky3p/e5d0052a-4ccf-42e7-ab64-dd7d488ff180
```

## Output Locations

### Stage 1: Attachment Metadata (fetch_attachment_worker)

```
gs://shortcut-training-data/langsmith-traces/trace_conversion/attachments/{project}/{date}/{hour}.parquet
```

**Schema:**

| Column | Type | Description |
|--------|------|-------------|
| `run_id` | string | Run ID |
| `trace_id` | string | Trace ID |
| `user_id` | string | User ID |
| `file_id` | string | File ID (UUID) |
| `original_name` | string | Original filename |
| `blob_filename` | string | Filename in Supabase blob storage |
| `file_type` | string | File type (e.g., "text") |
| `mime_type` | string | MIME type |
| `upload_status` | string | Upload status |
| `start_time` | string | Trace start time |
| `run_name` | string | Run name |
| `blob_exists` | boolean | Whether blob exists in Supabase |
| `blob_path` | string | Full path in Supabase |
| `blob_size` | int | File size in bytes |
| `blob_created_at` | string | Blob creation timestamp |

### Stage 2: Downloaded Attachments (attachment_downloader)

```
gs://shortcut-training-data/langsmith-traces/trace_init_data/{date}/{trace_id}/attachments/
```

For example:
```
gs://shortcut-training-data/langsmith-traces/trace_init_data/
└── 2025-11-24/
    └── 019ab514-0345-73ef-aaa7-baa7f0a86a71/
        ├── checkpoint_xxx.xlsx
        ├── initial.xlsx
        ├── first_query.json
        └── attachments/
            ├── f9d881a5-84ad-474a-afe6-bf29a11f2619.txt  (PDF converted to text)
            └── abc12345-1234-5678-abcd-ef0123456789.png  (original extension)
```

### GCS Filename Convention

Files are stored in Supabase without extension (`{user_id}/{file_id}`), but when downloaded to GCS, an extension is added:

- **PDF files** → `{file_id}.txt` (PDFs are converted to text in Supabase)
- **Other files** → `{file_id}.{original_ext}` (keeps original extension from `original_name`)

## Usage

### Prerequisites

1. Modal CLI installed and authenticated
2. Access to the `longdev` Modal environment
3. `data-pipeline-secret-prod-data` secret configured in Modal

### Stage 1: Extract Attachment Metadata

```bash
# Single date (24 parallel workers)
modal run --env longdev data-pipeline/workers/modal/fetch_attachment_worker.py --date 2025-11-24

# Date range
modal run --env longdev data-pipeline/workers/modal/fetch_attachment_worker.py --start-date 2025-11-20 --end-date 2025-11-24

# Skip blob existence check (faster, just extract metadata)
modal run --env longdev data-pipeline/workers/modal/fetch_attachment_worker.py --date 2025-11-24 --skip-blob-lookup

# Dry run
modal run --env longdev data-pipeline/workers/modal/fetch_attachment_worker.py --date 2025-11-24 --dry-run
```

### Stage 2: Download Attachments

**Note:** Must run fetch_attachment_worker first!

```bash
# Single date (24 parallel workers)
modal run --env longdev data-pipeline/workers/modal/attachment_downloader.py --date 2025-11-24

# Date range
modal run --env longdev data-pipeline/workers/modal/attachment_downloader.py --start-date 2025-11-20 --end-date 2025-11-24

# Different project
modal run --env longdev data-pipeline/workers/modal/attachment_downloader.py --date 2025-11-24 --project longcut

# Dry run
modal run --env longdev data-pipeline/workers/modal/attachment_downloader.py --date 2025-11-24 --dry-run
```

### Running Both Projects

```bash
# Stage 1: Extract metadata for both projects
modal run --env longdev data-pipeline/workers/modal/fetch_attachment_worker.py --start-date 2025-11-10 --end-date 2025-11-24 --project longcut-web && \
modal run --env longdev data-pipeline/workers/modal/fetch_attachment_worker.py --start-date 2025-11-10 --end-date 2025-11-24 --project longcut

# Stage 2: Download attachments for both projects
modal run --env longdev data-pipeline/workers/modal/attachment_downloader.py --start-date 2025-11-10 --end-date 2025-11-24 --project longcut-web && \
modal run --env longdev data-pipeline/workers/modal/attachment_downloader.py --start-date 2025-11-10 --end-date 2025-11-24 --project longcut
```

## Parallelization

Both scripts use Modal's `.map()` function:

- **Single date**: 24 parallel workers (one per hour)
- **Date range**: `days × 24` parallel workers

### Worker Resources

- **Timeout**: 30 minutes per hour partition
- **Memory**: 4GB
- **Retries**: 2 automatic retries on failure (fetch_attachment_worker), 1 retry (attachment_downloader)
- **Max containers**: 100 (attachment_downloader, to avoid overwhelming Supabase)

## Source Code

- Metadata extraction: `data-pipeline/workers/modal/fetch_attachment_worker.py`
- File download: `data-pipeline/workers/modal/attachment_downloader.py`
