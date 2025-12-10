# LangSmith Bulk Export

This document describes how to export production traces from LangSmith to GCS using Modal cron jobs.

## Overview

The LangSmith Bulk Export module:
1. Exports traces from LangSmith projects to GCS as Parquet files
2. Uses LangSmith's Bulk Export API for efficient data retrieval
3. Runs automatically every 6 hours via Modal cron
4. Skips already-exported hours for idempotent processing

## Output Location

Traces are exported to:
```
gs://shortcut-training-data/langsmith-traces/production/{project}/{time_range}/{export_id}/
```

For example:
```
gs://shortcut-training-data/langsmith-traces/production/
├── longcut/
│   └── 2025-11-24_14-15/
│       └── abc123.../
│           └── runs.parquet
└── longcut-web/
    └── 2025-11-24_14-15/
        └── def456.../
            └── runs.parquet
```

Time ranges are formatted as `YYYY-MM-DD_HH-HH` in PST timezone (e.g., `2025-11-24_14-15` = 2pm-3pm PST).

## Output Schema

Each parquet file contains LangSmith run data with columns including:

| Column | Type | Description |
|--------|------|-------------|
| `id` | string | Run ID |
| `trace_id` | string | Trace ID |
| `name` | string | Run name |
| `run_type` | string | Run type (llm, chain, tool, etc.) |
| `status` | string | Run status |
| `start_time` | timestamp | Run start timestamp |
| `end_time` | timestamp | Run end timestamp |
| `inputs` | string (JSON) | Run inputs |
| `outputs` | string (JSON) | Run outputs |
| `total_tokens` | int | Total tokens used |
| `total_cost` | float | Total cost |

## Cron Schedule

The export job runs automatically on Modal:

| Job | Schedule | Description |
|-----|----------|-------------|
| `export_traces_cron` | `0 */6 * * *` | Every 6 hours (00:00, 06:00, 12:00, 18:00 UTC) |

Each run processes the last 24 hours of traces, skipping hours that have already been exported.

## Usage

### Prerequisites

1. Modal CLI installed and authenticated
2. Access to the `longdev` Modal environment
3. Secrets configured in Modal:
   - `data-pipeline-secret-prod-data`: GCS credentials (`GOOGLE_ACCESS_KEY_ID`, `GOOGLE_ACCESS_KEY_SECRET`)
   - `langsmith-api-key`: LangSmith API key (`LANGSMITH_API_KEY`, `PROD_WORKSPACE_ID`)

### Deploy Cron Jobs

```bash
# Deploy to Modal (from data-pipeline/ directory)
cd data-pipeline && modal deploy -m workers.modal.langsmith_bulk_export --env longdev
```

### Manual Runs

```bash
# Run export for all projects (last 24 hours)
cd data-pipeline && modal run -m workers.modal.langsmith_bulk_export::export_traces_cron

# Run export for a specific project
cd data-pipeline && modal run -m workers.modal.langsmith_bulk_export::export_traces_cron --project-filter longcut-web

# Run with custom lookback period
cd data-pipeline && modal run -m workers.modal.langsmith_bulk_export::export_traces_cron --lookback-hours 48
```

### Full Pipeline (Export + Conversation Extraction)

```bash
# Run both export and conversation extraction
cd data-pipeline && modal run -m workers.modal.langsmith_bulk_export::run_full_pipeline
```

## Configuration

### Available Projects

| Project | Project ID | Description |
|---------|------------|-------------|
| `longcut-web` | `e81c848e-2779-4f9d-8235-d554abc1ee57` | Production web app traces |
| `longcut` | `7c512d2b-9ffe-408e-873d-efbd560bac92` | Production extension traces |

To add a new project, update the `PROJECTS` list in `traces/modal/langsmith_bulk_export.py`.

### Worker Resources

| Setting | Value | Description |
|---------|-------|-------------|
| Timeout | 2 hours | Maximum runtime per cron job |
| Memory | Default | Standard Modal memory allocation |

## How It Works

1. **Calculate Time Window**: Determines the time range to export (last N hours)
2. **Generate Hourly Ranges**: Splits the window into 1-hour chunks
3. **Check Existing Exports**: Uses DuckDB to check if each hour already has files in GCS
4. **Check for Runs**: Uses LangSmith API to verify runs exist in each time range
5. **Create Export**: Uses LangSmith Bulk Export API to create an export job
6. **Wait for Completion**: Polls the export status until complete
7. **Verify Output**: Confirms files were written to GCS

## Reading Output

You can read the exported traces with DuckDB:

```python
import duckdb

# Read traces for a specific hour
df = duckdb.query("""
    SELECT * FROM read_parquet(
        'gs://shortcut-training-data/langsmith-traces/production/longcut-web/2025-11-24_14-15/**/*.parquet'
    )
""").df()

# Read all traces for a project
df = duckdb.query("""
    SELECT * FROM read_parquet(
        'gs://shortcut-training-data/langsmith-traces/production/longcut-web/**/*.parquet'
    )
""").df()

# Filter to LLM runs only
df = duckdb.query("""
    SELECT * FROM read_parquet(
        'gs://shortcut-training-data/langsmith-traces/production/longcut-web/**/*.parquet'
    )
    WHERE run_type = 'llm'
""").df()
```

## CLI Alternative

For ad-hoc exports or backfills, you can use the CLI tool:

```bash
# Export a specific date range
uv run python -m traces.cli.export.export_production_traces_batch \
    --project-name longcut-web \
    --start-date 2025-11-10 \
    --end-date 2025-11-24

# Export with verification
uv run python -m traces.cli.export.export_production_traces_batch \
    --project-name longcut-web \
    --start-date 2025-11-10 \
    --end-date 2025-11-24 \
    --verify
```

## Source Code

- Modal cron jobs: `data-pipeline/workers/modal/langsmith_bulk_export.py`
- CLI batch export: `data-pipeline/cli/export/export_production_traces_batch.py`
- GCS utilities: `data-pipeline/lib/gcs.py`
