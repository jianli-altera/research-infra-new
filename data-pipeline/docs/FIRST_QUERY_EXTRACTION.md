# First Query Extraction

This document describes how to extract the first user query from traces using Modal parallel processing.

## Overview

The first query extractor:
1. Reads root trace rows from parquet files in GCS
2. Extracts the first user query from `inputs.messages[0].additional_kwargs.query`
3. Saves as JSON files to GCS organized by date and trace_id

## Data Structure

The first user query is found at:
```
inputs.messages[0].additional_kwargs.query
```

Additional context is also available in `additional_kwargs`:
- `workbook_summary` - Summary of the current workbook state
- `range_restrictions` - Any range restrictions in effect
- `file_uploads` - List of uploaded files

## Output Location

Output is written to:
```
gs://shortcut-training-data/langsmith-traces/trace_init_data/{date}/{trace_id}/first_query.json
```

For example:
```
gs://shortcut-training-data/langsmith-traces/trace_init_data/
└── 2025-11-24/
    ├── 019ab514-0345-73ef-aaa7-baa7f0a86a71/
    │   ├── checkpoint_xxx.xlsx
    │   ├── initial.xlsx
    │   ├── first_query.json  ← Output from this script
    │   └── attachments/
    │       └── ...
    └── ...
```

## Output Schema

Each `first_query.json` contains:

```json
{
  "run_id": "019ab514-0345-73ef-aaa7-baa7f0a86a71",
  "trace_id": "019ab514-0345-73ef-aaa7-baa7f0a86a71",
  "user_id": "abc123xyz",
  "message_id": "5198e06f-f89a-4f62-8d2a-c723070d1cde",
  "message_type": "human",
  "query": "Fix the formula in column P so that it divides by total building square footage...",
  "content": "",
  "workbook_summary": "Sheet1: Budget inputs with columns A-Z...",
  "range_restrictions": "",
  "file_uploads": [
    {
      "name": "document.pdf",
      "file_id": "f9d881a5-84ad-474a-afe6-bf29a11f2619",
      "type": "text",
      "mime_type": "text/plain",
      "status": "completed"
    }
  ],
  "start_time": "2025-11-24 14:30:00",
  "run_name": "agent"
}
```

| Field | Type | Description |
|-------|------|-------------|
| `run_id` | string | Run ID |
| `trace_id` | string | Trace ID |
| `user_id` | string | User ID |
| `message_id` | string | First message ID |
| `message_type` | string | Message type (usually "human") |
| `query` | string | The user's query text |
| `content` | string | Message content field |
| `workbook_summary` | string | Workbook state summary |
| `range_restrictions` | string | Any range restrictions |
| `file_uploads` | array | List of uploaded files |
| `start_time` | string | Trace start timestamp |
| `run_name` | string | Run name |

## Usage

### Prerequisites

1. Modal CLI installed and authenticated
2. Access to the `longdev` Modal environment
3. `data-pipeline-secret-prod-data` secret configured in Modal

### Basic Commands

```bash
# Single date (24 parallel workers)
modal run --env longdev data-pipeline/workers/modal/first_query_worker.py --date 2025-11-24

# Single date, specific hour range
modal run --env longdev data-pipeline/workers/modal/first_query_worker.py --date 2025-11-24 --start-hour 9 --end-hour 17

# Date range
modal run --env longdev data-pipeline/workers/modal/first_query_worker.py --start-date 2025-11-10 --end-date 2025-11-24

# Different project (default is longcut-web)
modal run --env longdev data-pipeline/workers/modal/first_query_worker.py --date 2025-11-24 --project longcut

# Dry run
modal run --env longdev data-pipeline/workers/modal/first_query_worker.py --date 2025-11-24 --dry-run
```

### Running Both Projects

```bash
modal run --env longdev data-pipeline/workers/modal/first_query_worker.py --start-date 2025-11-10 --end-date 2025-11-24 --project longcut-web && \
modal run --env longdev data-pipeline/workers/modal/first_query_worker.py --start-date 2025-11-10 --end-date 2025-11-24 --project longcut
```

## Parallelization

The extractor uses Modal's `.map()` function:

- **Single date**: 24 parallel workers (one per hour)
- **Date range**: `days × 24` parallel workers

### Worker Resources

- **Timeout**: 30 minutes per hour partition
- **Memory**: 4GB
- **Retries**: 2 automatic retries on failure

## Error Handling

The script handles edge cases gracefully:

- **Missing `messages[0]`**: Skipped
- **Malformed JSON**: Skipped
- **Missing `additional_kwargs`**: Skipped
- **Empty query**: Skipped

Traces without a valid first query are simply not included in the output.

## Source Code

- Worker: `data-pipeline/workers/modal/first_query_worker.py`
