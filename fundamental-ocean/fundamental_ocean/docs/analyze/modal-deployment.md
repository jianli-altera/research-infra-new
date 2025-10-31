# Modal Deployment

Cloud deployment setup for the Kraken Agent on Modal.

**See Also**: [README](./README.md), [Architecture](./architecture.md), [API Reference](./api-reference.md)

## Overview

**Location**: [modal_app.py](../../analyze/modal_app.py)

Kraken Agent runs on Modal cloud as pre-deployed app `ocean-kraken` in `main` environment.

**Key Features**:
- Persistent deployment (always available)
- Volume storage (`kraken-data`)
- Secrets management
- LangSmith tracing

## Quick Setup

```bash
# 1. Install Modal
uv add modal

# 2. Authenticate
modal token new

# 3. Set environment
export MODAL_ENVIRONMENT=main

# 4. Verify
modal app list  # Should see ocean-kraken
```

## Configuration

### Secrets

Configure at https://modal.com/secrets or via CLI:

**ocean-secrets**:
```bash
modal secret create ocean-secrets \
  DATABASE_URL="postgresql://user:pass@host:5432/db" \
  ANTHROPIC_API_KEY="sk-ant-..."
```

**langsmith-secret**:
```bash
modal secret create langsmith-secret \
  LANGSMITH_API_KEY="lsv2_pt_..." \
  LANGSMITH_PROJECT="ocean-kraken"
```

### App Structure

**Code**: [modal_app.py](../../analyze/modal_app.py)

```python
app = modal.App("ocean-kraken", secrets=[...])
volume = modal.Volume.from_name("kraken-data", create_if_missing=True)

@app.function(
    image=...,
    volumes={"/data": volume},
    timeout=3600,  # 1 hour
    secrets=[...]
)
def run_analysis(request: KrakenAnalysisRequest) -> KrakenAnalysisResponse:
    agent = KrakenAgent(model_name=request.model_name)
    # Route to summary_process or task_process
    ...
```

**Features**:
- Persistent volume at `/data/`
- 1 hour timeout
- Auto-scaling

## Volume Storage

**Path**: `/data/benchmarks/<benchmark_run_id>/`

**Structure**:
```
/data/benchmarks/
├── abc123/
│   ├── data/
│   │   ├── summary/data.json
│   │   └── tasks/<task_id>/data.json
│   └── report/
│       ├── summary/report.md
│       └── tasks/<task_id>/report.md
```

**Management**:
```bash
# List volume contents
modal volume ls kraken-data /data/benchmarks

# Download files
modal volume get kraken-data /data/benchmarks/<id> ./local-dir

# Upload files
modal volume put kraken-data ./local-dir /data/benchmarks/<id>
```

## Client Usage

**Code**: [kraken_client.py](../../analyze/kraken_client.py)

```python
from fundamental_ocean.analyze.kraken_client import KrakenAgentClient

# Use context manager to ensure proper cleanup
with KrakenAgentClient() as client:
    # Summary analysis
    result = client.summary_analysis(benchmark_run_id="abc123")

    # Task analysis
    result = client.task_analysis(benchmark_run_id="abc123", task_id="task_456")

    if result.success:
        print(result.result)  # Report markdown
    else:
        print(f"Error: {result.error}")
```

## Monitoring

### Logs

```bash
# Tail logs
modal app logs ocean-kraken --follow

# Recent logs
modal app logs ocean-kraken --lines 100

# Search logs
modal app logs ocean-kraken | grep "ERROR"
```

### LangSmith Tracing

- URL: https://smith.langchain.com/
- Project: `ocean-kraken`
- View agent transitions, LLM calls, tool usage

## Performance

**Timings**:
- Cold start: 2-5 seconds
- Warm function: <1 second
- Summary analysis: 30-90 seconds
- Task analysis: 55-160 seconds

**Costs** (approximate):
- Summary: ~$0.001-0.002 per run
- Task: ~$0.002-0.004 per run
- Storage (1000 benchmarks): ~$0.50/month

## Next Steps

- 📖 [README](./README.md) - Overview
- 🏗️ [architecture.md](./architecture.md) - Component design
- 📚 [api-reference.md](./api-reference.md) - Complete API

## Related

- [Modal Docs](https://modal.com/docs) - Official documentation
- [LangSmith Docs](https://docs.smith.langchain.com/) - Tracing setup
