# Data Pipeline

Infrastructure and data processing pipeline for LangSmith traces.

## Directory Structure

```
data-pipeline/
├── cli/            # Command-line tools
│   ├── analysis/   # Trace analysis CLIs
│   ├── benchmark/  # Benchmark trace tools
│   ├── conversion/ # Data conversion scripts
│   ├── export/     # Export utilities
│   └── tokenization/
├── deploy/         # Deployment configurations
│   ├── render.yaml # Render Blueprint
│   └── windmill/   # Windmill Docker configs
├── docs/           # Documentation
├── lib/            # Shared libraries
│   ├── analysis.py
│   ├── conversation_extraction.py
│   ├── credentials.py
│   ├── gcs.py
│   ├── utils/
│   └── visualization/
├── pipelines/      # Orchestration (Windmill)
│   ├── f/traces/   # Pipeline scripts
│   └── flows/      # DAG definitions
└── workers/        # Compute jobs (Modal)
    └── modal/      # Modal serverless functions
```

## Components

### `cli/` - Command-Line Tools

Local tools for analysis, export, and data manipulation.

```bash
# Example: Analyze trace counts
cd data-pipeline && python -m cli.analysis.analyze_trace_count --prefix production/longcut-web
```

### `deploy/` - Deployment

Infrastructure-as-code for deploying services.

- **render.yaml**: Deploy Windmill to Render (~$7-14/mo)
- **windmill/**: Docker images for Windmill server and workers

```bash
# Deploy to Render
# 1. Push to GitHub
# 2. Connect repo to Render
# 3. Use render.yaml as Blueprint
```

### `docs/` - Documentation

Comprehensive guides for each pipeline stage:
- QUICKSTART.md - Getting started
- PIPELINE_FLOW.md - Data flow overview
- LANGSMITH_BULK_EXPORT.md - Stage 1 details
- CONVERSATION_EXTRACTION.md - Stage 2 details
- etc.

### `lib/` - Shared Libraries

Core Python utilities used by workers and CLI:

```python
from lib import count_unique_traces, get_gcs_credentials
from lib.gcs import GCSCoverageTracker
from lib.conversation_extraction import extract_conversations_from_dataframe
```

### `pipelines/` - Orchestration

Windmill DAGs that coordinate workers:

- Thin wrapper scripts (~20 lines each)
- Flow definitions for multi-step pipelines
- Automatic retry with exponential backoff
- GitOps deployment via `wmill sync`

### `workers/` - Compute Jobs

Modal serverless functions for heavy processing:

```bash
# Deploy workers
cd data-pipeline && modal deploy -m workers.modal.langsmith_bulk_export --env longdev

# Run manually
cd data-pipeline && modal run -m workers.modal.langsmith_bulk_export::export_traces_cron
```

## Getting Started

1. **Read the docs**: Start with `docs/QUICKSTART.md`
2. **Run locally**: Use `cli/` tools for ad-hoc analysis
3. **Deploy workers**: Modal handles compute
4. **Deploy orchestration**: Render + Windmill for scheduling
