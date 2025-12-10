# Conversation Extraction

This document describes how to extract structured conversations from exported LangSmith traces using Modal parallel processing.

## Overview

The conversation extraction module:
1. Reads exported trace Parquet files from GCS
2. Extracts conversation history from LLM runs (which contain full context)
3. Uses maximal sequence detection to find complete conversations
4. Writes structured conversation data to GCS as Parquet files

## Pipeline Position

This is Stage 2 of the trace processing pipeline:

```
┌─────────────────────────────────────────────────────────────────────────────┐
│  Stage 1: LangSmith Bulk Export                                             │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │  LangSmith API → GCS Parquet (raw traces)                           │   │
│  │  Output: langsmith-traces/production/{project}/{hour}/*.parquet     │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
│                              │                                              │
│                              ▼                                              │
│  Stage 2: Conversation Extraction (this module)                             │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │  Parquet → Conversations → GCS Parquet (structured)                 │   │
│  │  Output: conversation-history/production/{project}/conversations/{date}/{hour}.parquet   │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────────────┘
```

## Output Location

Conversations are written to:
```
gs://shortcut-training-data/conversation-history/production/{project}/conversations/{date}/{hour}.parquet
```

For example:
```
gs://shortcut-training-data/conversation-history/production/
├── longcut/
│   └── conversations/
│       └── 2025-11-24/
│           ├── 00-01.parquet
│           ├── 01-02.parquet
│           └── ...
└── longcut-web/
    └── conversations/
        └── 2025-11-24/
            └── ...
```

Success markers are written to track completed hours:
```
gs://shortcut-training-data/conversation-history/production/{project}/conversations_job/{date}/{hour}._SUCCESS
```

## Output Schema

Each parquet file contains conversation turns with the following schema:

| Column | Type | Description |
|--------|------|-------------|
| `trace_id` | string | Original trace ID |
| `conversation_id` | string | Unique conversation ID (trace_id + index) |
| `turn_index` | int | Turn position in conversation (0-indexed) |
| `type` | string | Message type (system, human, ai, tool) |
| `content` | string (JSON) | Message content (string or list of content blocks) |
| `tool_calls` | string (JSON) | Tool calls from AI messages (optional) |
| `tool_call_id` | string | Tool call ID for tool responses (optional) |
| `num_turns` | int | Total turns in this conversation |
| `metadata` | string (JSON) | Conversation metadata (tokens, cost, timestamps) |

## Cron Schedule

The extraction job runs automatically on Modal:

| Job | Schedule | Description |
|-----|----------|-------------|
| `extract_conversations_cron` | `30 */6 * * *` | 30 min after export (00:30, 06:30, 12:30, 18:30 UTC) |

The 30-minute offset ensures the export job has time to complete before extraction starts.

## Usage

### Prerequisites

1. Modal CLI installed and authenticated
2. Access to the `longdev` Modal environment
3. `data-pipeline-secret-prod-data` secret configured in Modal with:
   - `GOOGLE_ACCESS_KEY_ID`
   - `GOOGLE_ACCESS_KEY_SECRET`

### Deploy (via LangSmith Bulk Export)

The extraction cron is deployed alongside the export cron:

```bash
cd data-pipeline && modal deploy -m workers.modal.langsmith_bulk_export --env longdev
```

### Manual Extraction

```bash
# Extract conversations for a date range
cd data-pipeline && modal run -m workers.modal.conversation_extraction::run_extraction \
    --project-name longcut-web \
    --start-date 2025-11-25 \
    --end-date 2025-11-26

# Force reprocessing (ignore existing success markers)
cd data-pipeline && modal run -m workers.modal.conversation_extraction::run_extraction \
    --project-name longcut-web \
    --start-date 2025-11-25 \
    --end-date 2025-11-26 \
    --force

# Check which hours have been completed
cd data-pipeline && modal run -m workers.modal.conversation_extraction::get_completed_hours \
    --project-name longcut-web

# Dry run - see what would be processed
cd data-pipeline && modal run -m workers.modal.conversation_extraction::run_extraction \
    --project-name longcut-web \
    --start-date 2025-11-25 \
    --end-date 2025-11-26 \
    --dry-run
```

### Full Pipeline

```bash
# Run export + extraction together
cd data-pipeline && modal run -m workers.modal.langsmith_bulk_export::run_full_pipeline
```

## Parallelization

The extractor uses Modal's `.map()` function to process hour partitions in parallel:

- **Single date**: 24 parallel workers (one per hour)
- **Date range**: `days × 24` parallel workers
- **Example**: 15 days = 360 parallel workers

Each worker:
1. Reads traces from one hour partition
2. Filters to LLM runs (which contain full conversation history)
3. Extracts conversations using maximal sequence detection
4. Writes results to its own parquet file in GCS
5. Writes a `_SUCCESS` marker on completion

## Configuration

### Available Projects

| Project | Input Path |
|---------|------------|
| `longcut` | `gs://shortcut-training-data/langsmith-traces/production/longcut/` |
| `longcut-web` | `gs://shortcut-training-data/langsmith-traces/production/longcut-web/` |

### Worker Resources

| Setting | Value | Description |
|---------|-------|-------------|
| Timeout | 30 minutes | Per hour partition |
| Memory | 4GB | For DuckDB + pandas operations |
| Retries | 2 | Automatic retries on transient failures |

## How It Works

### LangChain Message Format

LLM runs in LangChain traces contain the FULL conversation history passed to the LLM:

```python
# inputs.messages is a double array [[msg1, msg2, ...]]
inputs = {
    "messages": [[
        {
            "lc": 1,
            "type": "constructor",
            "id": ["langchain", "schema", "messages", "HumanMessage"],
            "kwargs": {
                "content": "Hello, how are you?"
            }
        },
        {
            "lc": 1,
            "type": "constructor",
            "id": ["langchain", "schema", "messages", "AIMessage"],
            "kwargs": {
                "content": "I'm doing well! How can I help?",
                "tool_calls": [...]
            }
        }
    ]]
}
```

### Maximal Sequence Detection

Since each LLM call contains progressively longer conversation history, we use maximal sequence detection to find complete conversations:

1. Extract message sequences from each LLM run
2. Compare sequences to find prefixes
3. Keep only maximal (longest) sequences
4. These represent the complete conversation paths

## Reading Output

You can read the extracted conversations with DuckDB or pandas:

```python
import duckdb

# Read conversations for a specific hour
df = duckdb.query("""
    SELECT * FROM read_parquet(
        'gs://shortcut-training-data/conversation-history/production/longcut-web/conversations/2025-11-24/14-15.parquet'
    )
""").df()

# Read all conversations for a date
df = duckdb.query("""
    SELECT * FROM read_parquet(
        'gs://shortcut-training-data/conversation-history/production/longcut-web/conversations/2025-11-24/*.parquet'
    )
""").df()

# Get unique conversations with their turn counts
df = duckdb.query("""
    SELECT conversation_id, MAX(num_turns) as turns
    FROM read_parquet(
        'gs://shortcut-training-data/conversation-history/production/longcut-web/conversations/**/*.parquet'
    )
    GROUP BY conversation_id
    ORDER BY turns DESC
""").df()

# Filter to multi-turn conversations (3+ turns)
df = duckdb.query("""
    SELECT * FROM read_parquet(
        'gs://shortcut-training-data/conversation-history/production/longcut-web/conversations/**/*.parquet'
    )
    WHERE num_turns >= 3
""").df()
```

## Source Code

- Modal extraction: `data-pipeline/workers/modal/conversation_extraction.py`
- Core extraction logic: `data-pipeline/lib/conversation_extraction.py`
- Cron job integration: `data-pipeline/workers/modal/langsmith_bulk_export.py`
