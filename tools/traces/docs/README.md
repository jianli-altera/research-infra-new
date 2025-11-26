# LangSmith Trace Tools Documentation

Comprehensive documentation for exporting, analyzing, and processing LangSmith traces.

## Quick Start

New to the tools? Start here:

1. **[Quick Start Guide](QUICKSTART_BATCH_EXPORT.md)** - Get up and running in 5 minutes
2. **[Cheatsheet](CHEATSHEET.md)** - Quick command reference for common tasks

## Core Guides

### Export & Setup

**[How to Export to GCS](HOW_TO_EXPORT_GCS.md)**
- Complete setup guide for Google Cloud Storage
- Credential configuration (HMAC keys)
- Batch export with concurrency
- Production and benchmark exports

### Data Analysis

**[Conversation Parquet Structure](CONVERSATION_PARQUET_STRUCTURE.md)**
- Conversation data schema reference
- Field descriptions and types
- Query examples with conversation data
- Working with DuckDB and pandas

**[Trace Parquet Structure](TRACE_PARQUET_STRUCTURE.md)**
- LangSmith trace data schema reference
- Raw trace field descriptions
- Query examples with trace data

### Training Data Preparation

**[Fine-tuning Guide](FINETUNING_GUIDE.md)**
- Convert traces to training data
- OpenAI and Anthropic formats
- Filtering and validation
- Split train/val datasets

## Documentation by Use Case

### Exporting Traces

**For benchmark data:**
```bash
# Export specific benchmark
python traces/cli/export/export_benchmark_traces.py \
  --benchmark-id benchmark_20251123_xxx \
  --start-time 2025-11-23T00:00:00Z \
  --end-time 2025-11-23T23:59:59Z
```

**For production data:**
```bash
# Export production traces with concurrency
python traces/cli/export/export_production_traces_batch.py \
  --project-id e81c848e-2779-4f9d-8235-d554abc1ee57 \
  --project-name longcut-web \
  --days 7 \
  --concurrency 3
```

See [HOW_TO_EXPORT_GCS.md](HOW_TO_EXPORT_GCS.md) for detailed setup.

### Analyzing Traces

**Count unique traces:**
```bash
python traces/cli/analysis/analyze_trace_count.py \
  --bucket langsmith-traces-prod \
  --prefix production/longcut-web
```

**Read and query traces:**
```python
from traces.cli.analysis.read_exported_traces import (
    load_benchmark_traces,
    query_traces,
    get_trace_summary
)

# Load traces
df = load_benchmark_traces("benchmark_id")

# Get summary
summary = get_trace_summary(df)
print(f"Total runs: {summary['total_runs']}")

# Query for errors
errors = query_traces(df, status="error")
```

See [TRACE_PARQUET_STRUCTURE.md](TRACE_PARQUET_STRUCTURE.md) for trace data schema details or [CONVERSATION_PARQUET_STRUCTURE.md](CONVERSATION_PARQUET_STRUCTURE.md) for conversation data schema.

### Extracting Conversations

**Prerequisites:** Requires GCS credentials for accessing production traces or S3 credentials for benchmarks.
```bash
# Set credentials first
export GCS_ACCESS_KEY_ID="your-access-key"
export GCS_SECRET_ACCESS_KEY="your-secret-key"
```

**Extract benchmark conversations with scores:**
```bash
# Extract to compressed JSONL
python traces/cli/conversion/extract_benchmark_conversations.py \
  --benchmark-id benchmark_20251123_xxx \
  --output benchmark_conversations.jsonl \
  --add-scores \
  --compress

# Extract to Parquet for analysis
python traces/cli/conversion/extract_benchmark_conversations.py \
  --benchmark-id benchmark_20251123_xxx \
  --output benchmark_conversations.parquet \
  --format parquet \
  --add-scores
```

**Extract production conversations:**
```bash
# Requires GCS_ACCESS_KEY_ID and GCS_SECRET_ACCESS_KEY

# Extract last 7 days from longcut-web
python traces/cli/conversion/extract_production_conversations.py \
  --project-name longcut-web \
  --days 7 \
  --output production_conversations.jsonl \
  --compress

# Extract with filtering
python traces/cli/conversion/extract_production_conversations.py \
  --project-name longcut-web \
  --days 30 \
  --output conversations.jsonl \
  --min-turns 3 \
  --only-successful \
  --compress
```

**How conversation extraction works:**

The scripts extract conversations from LLM runs using maximal sequence detection:

1. **LLM runs contain full conversation history** - Each LLM call receives the complete conversation up to that point (system prompt, user messages, AI responses, tool results)
2. **Maximal sequence detection** - Since multiple LLM calls may have overlapping history, we find the "maximal" sequences (longest conversations) to avoid duplicates
3. **Output format** - Each conversation includes:
   - `turns`: List of messages with `type` (system/human/ai/tool) and `content`
   - `metadata`: Token counts, costs, timing from all LLM runs
   - `num_turns`: Count of human+AI message pairs
   - `num_messages`: Total messages including system and tool

See [CONVERSATION_PARQUET_STRUCTURE.md](CONVERSATION_PARQUET_STRUCTURE.md) for details on the underlying data structure.

### Preparing Training Data

**Convert to fine-tuning format:**
```bash
python traces/cli/conversion/convert_to_finetuning_data.py \
  --benchmark-id benchmark_20251123_xxx \
  --output training_data.jsonl \
  --format anthropic \
  --only-successful \
  --split 0.9
```

**Validate training data:**
```bash
python traces/cli/conversion/validate_finetuning_data.py \
  training_data.jsonl \
  --format anthropic
```

See [FINETUNING_GUIDE.md](FINETUNING_GUIDE.md) for complete workflows.

## Project Structure

```
traces/
├── cli/              # Command-line tools
│   ├── export/       # Export tools (batch, production)
│   ├── analysis/     # Analysis tools (count, read, query)
│   ├── conversion/   # Conversion tools (fine-tuning formats)
│   └── benchmark/    # Benchmark-specific tools
├── core/             # Core library (reusable functions)
│   ├── analysis.py   # Analysis functions (DuckDB queries)
│   └── credentials.py # Credential management
├── examples/         # Example scripts
├── utils/            # Utility scripts
└── docs/             # Documentation (you are here)
```

## Installation

From the `tools/` directory:

```bash
# Install in development mode
pip install -e .

# This installs the 'traces' package with all dependencies
```

Dependencies are defined in `tools/pyproject.toml` and include:
- boto3 (AWS/GCS S3 API)
- pyarrow (Parquet files)
- duckdb (SQL queries on remote data)
- requests (LangSmith API)
- pytz (timezone handling)

## Environment Variables

### For GCS Export/Analysis

```bash
export GCS_ACCESS_KEY_ID="GOOG1E..."
export GCS_SECRET_ACCESS_KEY="your-secret"
```

### For LangSmith API

```bash
export LANGSMITH_API_KEY="your-api-key"
export LANGSMITH_TENANT_ID="your-tenant-id"  # Optional
```

### For AWS S3 (if using S3 instead of GCS)

```bash
export AWS_ACCESS_KEY_ID="your-key"
export AWS_SECRET_ACCESS_KEY="your-secret"
```

## Common Workflows

### 1. Export Recent Production Traces

```bash
# Export last 7 days with 3 concurrent jobs
python traces/cli/export/export_production_traces_batch.py \
  --project-id e81c848e-2779-4f9d-8235-d554abc1ee57 \
  --project-name longcut-web \
  --days 7 \
  --concurrency 3
```

### 2. Analyze Trace Data

```bash
# Count unique traces
python traces/cli/analysis/analyze_trace_count.py \
  --prefix production/longcut-web

# Results:
# Total rows: 3,427,399
# Unique trace_ids: 157,139
# Traces per row ratio: 4.58%
```

### 3. Extract Conversations from Benchmarks

```bash
# Set S3/GCS credentials first
export GCS_ACCESS_KEY_ID="your-access-key"
export GCS_SECRET_ACCESS_KEY="your-secret-key"

# Extract conversations with programmatic scores
python traces/cli/conversion/extract_benchmark_conversations.py \
  --benchmark-id benchmark_20251123_xxx \
  --output benchmark_conversations \
  --format both \
  --add-scores \
  --compress

# Output:
# - benchmark_conversations.jsonl.gz (for training)
# - benchmark_conversations.parquet (for analysis)
```

### 4. Extract Conversations from Production

```bash
# Requires GCS credentials (set via environment variables)
export GCS_ACCESS_KEY_ID="your-access-key"
export GCS_SECRET_ACCESS_KEY="your-secret-key"

# Extract last 30 days from longcut-web
python traces/cli/conversion/extract_production_conversations.py \
  --project-name longcut-web \
  --days 30 \
  --output production_conversations \
  --format both \
  --min-turns 3 \
  --compress

# Output:
# - production_conversations.jsonl.gz (compressed)
# - production_conversations.parquet (for analysis)
```

### 5. Prepare Fine-tuning Data

```bash
# Convert traces to Anthropic format
python traces/cli/conversion/convert_to_finetuning_data.py \
  --benchmark-id benchmark_20251123_xxx \
  --output training.jsonl \
  --format anthropic \
  --only-successful \
  --min-tokens 100 \
  --split 0.9

# Validate the output
python traces/cli/conversion/validate_finetuning_data.py \
  training_train.jsonl \
  --format anthropic
```

### 6. Query Specific Data

```python
from traces.core import count_unique_traces, get_gcs_credentials, validate_credentials

# Get credentials
access_key, secret_key = get_gcs_credentials()
access_key, secret_key = validate_credentials(access_key, secret_key)

# Count traces
results = count_unique_traces(
    bucket_name="langsmith-traces-prod",
    prefix="production/longcut-web",
    access_key=access_key,
    secret_key=secret_key
)

print(f"Total rows: {results['total_rows']}")
print(f"Unique traces: {results['unique_trace_ids']}")
```

## Reference Documentation

| Document | Description |
|----------|-------------|
| [QUICKSTART_BATCH_EXPORT.md](QUICKSTART_BATCH_EXPORT.md) | Quick start guide |
| [HOW_TO_EXPORT_GCS.md](HOW_TO_EXPORT_GCS.md) | Complete GCS setup |
| [CONVERSATION_PARQUET_STRUCTURE.md](CONVERSATION_PARQUET_STRUCTURE.md) | Conversation data schema |
| [TRACE_PARQUET_STRUCTURE.md](TRACE_PARQUET_STRUCTURE.md) | Trace data schema |
| [FINETUNING_GUIDE.md](FINETUNING_GUIDE.md) | Training data preparation |
| [CHEATSHEET.md](CHEATSHEET.md) | Quick command reference |

## Getting Help

1. **Quick answers**: Check the [Cheatsheet](CHEATSHEET.md)
2. **Step-by-step**: Follow the [Quick Start Guide](QUICKSTART_BATCH_EXPORT.md)
3. **Setup issues**: See [HOW_TO_EXPORT_GCS.md](HOW_TO_EXPORT_GCS.md)
4. **Data questions**: See [CONVERSATION_PARQUET_STRUCTURE.md](CONVERSATION_PARQUET_STRUCTURE.md) or [TRACE_PARQUET_STRUCTURE.md](TRACE_PARQUET_STRUCTURE.md)

## Tips

- **Start small**: Export 1 day first, then scale up
- **Use concurrency wisely**: 8-15 concurrent jobs is optimal for rate limits
- **DuckDB is fast**: Use it to query remote Parquet files without downloading (see analyze_trace_count.py)
- **Validate training data**: Always validate before uploading to fine-tuning APIs
