# LangSmith Trace Tools

Professional toolkit for exporting, analyzing, and processing LangSmith traces with a clean, hierarchical library structure.

## Quick Start

```bash
# Set credentials
export GCS_ACCESS_KEY_ID="your-hmac-access-key"
export GCS_SECRET_ACCESS_KEY="your-hmac-secret-key"

# Count unique traces
./cli/analysis/analyze_trace_count.py --prefix production/longcut-web

# Export production traces
./cli/export/export_production_traces_batch.py \
  --project-id PROJECT_ID \
  --project-name longcut-web \
  --start-date "2025-11-17" \
  --num-days 7
```

## Project Structure

```
tools/traces/
├── README.md              # This file
│
├── core/                  # Reusable library functions
│   ├── analysis.py        # DuckDB-based trace analysis
│   └── credentials.py     # Credential management
│
├── cli/                   # Command-line tools (main entry points)
│   ├── export/            # Export tools
│   │   ├── export_benchmark_traces.py
│   │   ├── export_production_traces.py
│   │   └── export_production_traces_batch.py
│   │
│   ├── analysis/          # Analysis tools
│   │   ├── analyze_trace_count.py
│   │   └── read_exported_traces.py
│   │
│   ├── conversion/        # Conversion tools
│   │   ├── convert_to_finetuning_data.py
│   │   └── validate_finetuning_data.py
│   │
│   └── benchmark/         # Benchmark tools
│       ├── fetch_langsmith_traces.py
│       └── fetch_programmatic_scores.py
│
├── utils/                 # Utility scripts
│   ├── analyze_trace_structure.py
│   └── debug_tool_input.py
│
├── examples/              # Example usage
│   └── example_read_traces.py
│
├── visualization/         # Data viewers
│   ├── viewer.py          # Web viewer
│   ├── cli_viewer.py      # Terminal viewer
│   └── read_parquet.py    # Parquet reader
│
└── docs/                  # Documentation
    └── README.md          # Documentation index
```

## CLI Tools by Category

### Export Tools (`cli/export/`)

| Tool | Purpose | Usage |
|------|---------|-------|
| **export_production_traces_batch.py** | Batch export with concurrency | Multi-day production exports |
| **export_production_traces.py** | Single-hour export | One-off exports, testing |
| **export_benchmark_traces.py** | Benchmark exports | Export test/benchmark runs |

```bash
# Export last 7 days with 3 concurrent workers
./cli/export/export_production_traces_batch.py \
  --project-id PROJECT_ID \
  --project-name longcut-web \
  --start-date "2025-11-17" \
  --num-days 7 \
  --concurrency 3
```

### Analysis Tools (`cli/analysis/`)

| Tool | Purpose | Usage |
|------|---------|-------|
| **analyze_trace_count.py** | Count unique traces (DuckDB) | Dataset statistics |
| **read_exported_traces.py** | Read and inspect traces | Explore trace data |

```bash
# Count traces in longcut-web
./cli/analysis/analyze_trace_count.py --prefix production/longcut-web

# Count traces in longcut
./cli/analysis/analyze_trace_count.py --prefix production/longcut
```

### Conversion Tools (`cli/conversion/`)

| Tool | Purpose | Usage |
|------|---------|-------|
| **extract_benchmark_conversations.py** | Extract benchmark conversations | Maximal sequence detection + scores |
| **extract_production_conversations.py** | Extract production conversations | Local extraction (DuckDB + GCS) |
| **extract_conversations_modal.py** | Extract at scale with Modal | Distributed processing (1TB+) |
| **parquet_to_json.py** | Convert parquet to JSON | Inspect extracted conversations |
| **convert_to_finetuning_data.py** | Convert to training format | Prepare training data |
| **validate_finetuning_data.py** | Validate training data | Check data quality |

```bash
# Set credentials first (required for conversation extraction)
export GCS_ACCESS_KEY_ID="your-access-key"
export GCS_SECRET_ACCESS_KEY="your-secret-key"

# Extract benchmark conversations with scores
./cli/conversion/extract_benchmark_conversations.py \
  --benchmark-id benchmark_20251123_xxx \
  --output conversations.jsonl \
  --add-scores \
  --compress

# Extract production conversations (local, small-scale)
./cli/conversion/extract_production_conversations.py \
  --project-name longcut-web \
  --days 7 \
  --output conversations.jsonl \
  --min-turns 3 \
  --compress

# Extract at scale with Modal (distributed, large-scale)
./cli/conversion/extract_conversations_modal.py \
  --project-name longcut-web \
  --days 30

# Convert conversation parquet to JSON for inspection
./cli/conversion/parquet_to_json.py \
  --parquet-path gs://conversation-traces-prod/production/longcut-web/conversations/2025-11-23/00-01.parquet \
  --output example.json

# Convert traces to fine-tuning format
./cli/conversion/convert_to_finetuning_data.py \
  --input-dir exports/ \
  --output-file training_data.jsonl

# Validate training data
./cli/conversion/validate_finetuning_data.py --input training_data.jsonl
```

### Benchmark Tools (`cli/benchmark/`)

| Tool | Purpose | Usage |
|------|---------|-------|
| **fetch_langsmith_traces.py** | Fetch traces via API | Direct API access |
| **fetch_programmatic_scores.py** | Fetch programmatic scores | Get benchmark scores |

```bash
# Fetch traces directly from LangSmith API
./cli/benchmark/fetch_langsmith_traces.py ...

# Fetch programmatic scores
./cli/benchmark/fetch_programmatic_scores.py ...
```

## Core Library Usage

The `core/` module provides reusable functions for programmatic access:

```python
from traces.core import count_unique_traces, get_gcs_credentials

# Get credentials from environment
access_key, secret_key = get_gcs_credentials()

# Count traces
results = count_unique_traces(
    bucket_name="langsmith-traces-prod",
    prefix="production/longcut-web",
    access_key=access_key,
    secret_key=secret_key,
)

print(f"Found {results['unique_trace_ids']:,} unique traces")
print(f"Total rows: {results['total_rows']:,}")
print(f"Average rows/trace: {results['total_rows'] / results['unique_trace_ids']:.1f}")
```

### Core API Reference

**Analysis Functions:**
- `count_unique_traces()` - Count unique trace IDs
- `query_traces()` - Custom SQL queries on trace data
- `get_trace_statistics()` - Comprehensive statistics
- `configure_duckdb_gcs()` - Configure DuckDB for GCS

**Credential Functions:**
- `get_gcs_credentials()` - Get GCS HMAC credentials
- `get_langsmith_credentials()` - Get LangSmith API credentials
- `get_aws_credentials()` - Get AWS credentials
- `validate_credentials()` - Validate credentials are provided

## Common Workflows

### 1. Export Production Traces

```bash
# Export last 30 days of longcut-web with 3 workers
./cli/export/export_production_traces_batch.py \
  --project-id e81c848e-2779-4f9d-8235-d554abc1ee57 \
  --project-name longcut-web \
  --start-date "2025-10-25" \
  --num-days 30 \
  --concurrency 3
```

Features:
- ✅ Coverage tracking (avoids re-exporting)
- ✅ Export status verification
- ✅ Rate limit handling with retry logic
- ✅ Hourly granularity (PST timezone)

### 2. Analyze Exported Data

```bash
# Get statistics on longcut-web traces
./cli/analysis/analyze_trace_count.py --prefix production/longcut-web

# Output:
# - Total unique traces
# - Average rows per trace
# - Breakdown by hour (top 20)
```

### 3. Convert for Training

```bash
# Convert to fine-tuning format
./cli/conversion/convert_to_finetuning_data.py \
  --input-dir exports/ \
  --output-file training_data.jsonl

# Validate the data
./cli/conversion/validate_finetuning_data.py --input training_data.jsonl

# Visualize
./visualization/viewer.py training_data.jsonl
```

## Configuration

### Environment Variables

```bash
# GCS credentials (HMAC)
export GCS_ACCESS_KEY_ID="GOOG1E..."
export GCS_SECRET_ACCESS_KEY="..."

# LangSmith API
export LANGSMITH_API_KEY="lsv2_pt_..."
export LANGSMITH_TENANT_ID="..."

# AWS (optional, for S3)
export AWS_ACCESS_KEY_ID="..."
export AWS_SECRET_ACCESS_KEY="..."
```

### GCS Bucket Structure

```
langsmith-traces-prod/
├── production/
│   ├── longcut-web/          # Web application traces
│   │   └── 2025-11-23_00-01/ # Hour: 00:00-01:00 PST
│   └── longcut/              # Backend traces
│       └── 2025-11-23_00-01/
└── benchmark/                # Benchmark/test traces
    └── benchmark_YYYYMMDD_HHMMSS_<hash>/
```

## Installation

```bash
# Install from parent tools directory (includes all dependencies)
cd ../..  # Go to tools/ directory
pip install -e .

# Dependencies are managed in tools/pyproject.toml:
# - boto3>=1.34.0
# - pyarrow>=14.0.0
# - duckdb>=0.9.0
# - requests>=2.31.0
# - pytz>=2024.1
```

## Documentation

Comprehensive guides in [`docs/`](docs/):

- **[Documentation Index](docs/README.md)** - All documentation organized by topic
- **[Quick Start](docs/QUICKSTART_BATCH_EXPORT.md)** - Get started in 5 minutes
- **[Export to GCS](docs/HOW_TO_EXPORT_GCS.md)** - Complete GCS setup
- **[Conversation Parquet Structure](docs/CONVERSATION_PARQUET_STRUCTURE.md)** - Conversation data schema reference
- **[Trace Parquet Structure](docs/TRACE_PARQUET_STRUCTURE.md)** - LangSmith trace data schema reference
- **[Fine-tuning Guide](docs/FINETUNING_GUIDE.md)** - Training data preparation
- **[Cheatsheet](docs/CHEATSHEET.md)** - Quick command reference

## Key Features

### Hierarchical Organization
- ✅ **cli/** - All command-line entry points
  - **cli/export/** - Export tools grouped together
  - **cli/analysis/** - Analysis tools grouped together
  - **cli/conversion/** - Conversion tools grouped together
  - **cli/benchmark/** - Benchmark tools grouped together
- ✅ **core/** - Reusable library functions
- ✅ **utils/** - Debugging and utility scripts
- ✅ **examples/** - Example usage patterns
- ✅ **visualization/** - Interactive data viewers

### DuckDB-Powered Analysis
- ✅ No downloads required - queries remote Parquet files
- ✅ Fast columnar processing
- ✅ Efficient aggregations on large datasets

### Production-Ready Exports
- ✅ Concurrent execution (3-10 workers)
- ✅ Coverage tracking prevents duplicates
- ✅ Automatic retry with rate limit handling
- ✅ Export status verification

## Advanced Usage

### Custom Analysis with Core Library

```python
from traces.core import query_traces, get_gcs_credentials

access_key, secret_key = get_gcs_credentials()

# Custom SQL query
sql = '''
SELECT run_type, COUNT(*) as count, COUNT(DISTINCT trace_id) as traces
FROM read_parquet('{s3_path}')
GROUP BY run_type
ORDER BY count DESC
'''

results = query_traces(
    bucket_name="langsmith-traces-prod",
    prefix="production/longcut-web",
    access_key=access_key,
    secret_key=secret_key,
    sql_query=sql,
)

for run_type, count, traces in results:
    print(f"{run_type}: {count:,} rows, {traces:,} traces")
```

### Comprehensive Statistics

```python
from traces.core import get_trace_statistics

stats = get_trace_statistics(
    bucket_name="langsmith-traces-prod",
    prefix="production/longcut-web",
    access_key=access_key,
    secret_key=secret_key,
)

print(f"Total traces: {stats['unique_traces']:,}")
print(f"Date range: {stats['earliest_trace']} to {stats['latest_trace']}")
print(f"Run types: {stats['run_types_count']}")
```

## Development

### Adding New CLI Tools

**Export Tool:**
1. Create script in `cli/export/` directory
2. Import from `core/` for business logic
3. Handle export-specific CLI concerns

**Analysis Tool:**
1. Create script in `cli/analysis/` directory
2. Import from `core/` for analysis logic
3. Handle output formatting

**Conversion Tool:**
1. Create script in `cli/conversion/` directory
2. Import from `core/` as needed
3. Handle data transformation

**Benchmark Tool:**
1. Create script in `cli/benchmark/` directory
2. Import from `core/` for shared functionality
3. Handle benchmark-specific operations

### Adding Core Functions

1. Add function to `core/analysis.py` or create new module in `core/`
2. Export in `core/__init__.py`
3. Update README with usage example
4. Add type hints and docstrings

## Design Principles

1. **Hierarchical Organization** - CLI tools under `cli/`, organized by function
2. **Clear Entry Points** - All user-facing tools in `cli/` directory
3. **Functional Grouping** - Tools grouped by purpose (export/analysis/conversion/benchmark)
4. **Separation of Concerns** - Core library separate from CLI tools
5. **Reusability** - Core functions can be imported anywhere
6. **Maintainability** - Easy to find and modify tools

## Support

- **Quick Reference**: [docs/CHEATSHEET.md](docs/CHEATSHEET.md)
- **Full Documentation**: [docs/README.md](docs/README.md)
- **CLI Help**: Use `--help` flag on any tool

## Notes

- All exports use **PST/America/Los_Angeles** timezone
- Coverage tracking stored in `.coverage/<project_name>.json`
- Export IDs verified before re-exporting to avoid duplicates
- Rate limits handled automatically with exponential backoff
