# Researcher Guide

Quick reference for common research tasks. For detailed instructions, see [docs/researcher_guide/](./docs/researcher_guide/).

**Target Audience**: Researchers working with benchmark tasks and execution data.

---

## Quick Start

### Setup

```bash
# Navigate to research-infra directory
cd /path/to/research-infra

# Install dependencies
uv sync

# Verify API connectivity
curl -I https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/health
```

---

## Common Tasks

### Task Management

**Download tasks by tag:**
```bash
uv run -m data.scripts.api.tasks_download_by_tags TAG_NAME
```

**Upload tasks:**
```bash
# Dry run (validate only)
uv run -m data.scripts.api.tasks_upload --dir local_data/DIR

# Execute upload
uv run -m data.scripts.api.tasks_upload --dir local_data/DIR --tag TAG --execute
```

**Add tags to existing tasks:**
```python
import asyncio
from data.src.core.benchmark_api.client import BenchmarkAPIClient
from data.src.core.config import BENCHMARK_API_URL, get_benchmark_api_key

async def add_tag(task_id: str, new_tag: str):
    async with BenchmarkAPIClient(base_url=BENCHMARK_API_URL, auth_token=get_benchmark_api_key()) as client:
        task = await client.get_task(task_id)
        existing_tags = task.get("tags", [])
        if new_tag not in existing_tags:
            return await client.set_task_tags(task_id, existing_tags + [new_tag])
        return task

asyncio.run(add_tag("task_001", "new_tag"))
```

📖 **Details**: [docs/researcher_guide/task_management.md](./docs/researcher_guide/task_management.md)

---

### Benchmark Execution

**Start a benchmark run:**
```bash
# Edit data/scripts/api/runs_start.py to configure TARGET_URL, TAGS, REPEAT_COUNT
uv run -m data.scripts.api.runs_start
```

**Monitor run progress:**
```python
import asyncio
from data.src.core.benchmark_api.client import BenchmarkAPIClient
from data.src.core.utils.monitor import wait_for_run_completion
from data.src.core.config import BENCHMARK_API_URL

async def monitor(run_id: str):
    async with BenchmarkAPIClient(base_url=BENCHMARK_API_URL, auth_token="peter") as client:
        return await wait_for_run_completion(run_id=run_id, api_client=client, poll_interval=30)

result = asyncio.run(monitor("benchmark_20251125_123456_abc123"))
```

**Download run outputs:**
```bash
# Edit data/scripts/api/runs_download_outputs.py to set RUN_ID and OUTPUT_DIR
uv run -m data.scripts.api.runs_download_outputs
```

**Get scores:**
```python
import asyncio
from data.src.core.benchmark_api.client import BenchmarkAPIClient
from data.src.core.config import BENCHMARK_API_URL

async def get_scores(run_id: str):
    async with BenchmarkAPIClient(base_url=BENCHMARK_API_URL) as client:
        return await client.get_programmatic_scores(run_id)

scores = asyncio.run(get_scores("benchmark_20251116_053255_4cb2fc4b"))
```

📖 **Details**: [docs/researcher_guide/benchmark_execution.md](./docs/researcher_guide/benchmark_execution.md)

---

## Key Resources

### File Locations

| Component | Path |
|-----------|------|
| Task download | `data/scripts/api/tasks_download_by_tags.py` |
| Task upload | `data/scripts/api/tasks_upload.py` |
| Run start | `data/scripts/api/runs_start.py` |
| Run monitor | `data/src/core/utils/monitor.py` |
| Run outputs | `data/scripts/api/runs_download_outputs.py` |
| API client | `data/src/core/benchmark_api/client.py` |
| API helpers | `data/src/core/benchmark_api/helpers.py` |

### API Endpoints

**Base URL**: `https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run`

| Endpoint | Purpose |
|----------|---------|
| `GET /v1/benchmark-runs` | List benchmark runs |
| `GET /v1/benchmark-runs/{run_id}` | Get run details |
| `GET /runs/{run_id}/programmatic-scores` | Get verification scores |
| `GET /v1/tags` | List available tags |
| `POST /create-test` | Create new task |
| `GET /v1/benchmark-runs/{run_id}/{task_id}` | Get task execution detail |

---

## Troubleshooting

Common issues and solutions:

- **API auth errors**: Check token/credentials
- **Import errors**: Ensure you're in research-infra directory, use `uv run -m`
- **Missing data**: Verify benchmark run has completed
- **Timeouts**: Increase timeout in client configuration

📖 **Details**: [docs/researcher_guide/troubleshooting.md](./docs/researcher_guide/troubleshooting.md)

---

## Related Documentation

- **[AGENT_GUIDE.md](./AGENT_GUIDE.md)**: Complete codebase architecture
- **[benchmarking/docs/README.md](./benchmarking/docs/README.md)**: Benchmarking service details
- **[DEV_SETUP.md](./DEV_SETUP.md)**: Development environment setup
