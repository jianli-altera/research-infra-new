# Troubleshooting

## API Authentication Errors

**Symptom**: "401 Unauthorized" or "403 Forbidden"

**Diagnosis**:
```bash
# Test API authentication
curl -H "Authorization: Bearer YOUR_TOKEN" \
  "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/v1/benchmark-runs?limit=1"
```

**Solutions**:
1. Generate new API token (contact admin)
2. Set token in environment:
   ```bash
   export BENCHMARK_API_TOKEN="your_token_here"
   ```
3. Update scripts to use environment variable:
   ```python
   import os
   auth_token = os.getenv("BENCHMARK_API_TOKEN")
   ```

---

## Missing Data / Empty Results

**Symptom**: Queries return empty lists or "No data found"

**Solution**: Verify benchmark run has completed:
```python
from data.src.core.benchmark_api.client import BenchmarkAPIClient
from data.src.core.config import BENCHMARK_API_URL
import asyncio

async def check_status():
    async with BenchmarkAPIClient(base_url=BENCHMARK_API_URL) as client:
        status = await client.get_run_status("your_run_id")
        print(f"Status: {status['completed']}/{status['total']}")

asyncio.run(check_status())
```

---

## Import Errors

**Symptom**: "ModuleNotFoundError: No module named 'data'" or similar

**Solution**: Ensure you're in the research-infra directory and using `uv run`:

```bash
# Check current directory
pwd
# Should be: /path/to/research-infra

# Always use 'uv run -m' for scripts
uv run -m data.scripts.api.tasks_download_by_tags tag1

# NOT: python data/scripts/api/tasks_download_by_tags.py
```

---

## GCS Download Failures

**Symptom**: "Access denied" when downloading from Google Cloud Storage

**Diagnosis**:
```bash
# Test GCS credentials
gsutil ls gs://shortcut_bg_task/
```

**Solution**: Authenticate with GCS:
```bash
# Install gcloud CLI if needed
brew install google-cloud-sdk

# Authenticate
gcloud auth application-default login

# Verify credentials exist
ls ~/.config/gcloud/application_default_credentials.json
```

---

## Connection Timeouts

**Symptom**: "Connection timeout" or "Read timeout"

**Solutions**:

### For Task Downloads
Edit `data/scripts/api/tasks_download_by_tags.py` line 131:
```python
async with BenchmarkAPIClient(
    base_url=BENCHMARK_API_URL,
    max_concurrent=10,
    timeout=600,  # Increase from 300s to 10 minutes
) as client:
```

### For Run Output Downloads
Edit `data/scripts/api/runs_download_outputs.py` line 26:
```python
async with BenchmarkAPIClient(
    base_url=BENCHMARK_API_URL,
    auth_token="peter",
    timeout=1800  # Increase to 30 minutes for large runs
) as client:
```

---

## Task Upload Failures

**Problem**: "task_001: No init file found" or "Multiple init files found"

**Solution**: Ensure exactly ONE file matching `*init*.xlsx` exists:
```bash
# Check files
ls task_001/*init*.xlsx

# Fix: Rename to standard name
mv task_001/initial_state.xlsx task_001/init.xlsx
```

**Problem**: "task_001: Missing prompt.txt"

**Solution**: Create prompt file with task description:
```bash
echo "Calculate the sum of column A" > task_001/prompt.txt
```

**Problem**: "Task already exists"

**Solution**: Delete existing task first via API:
```bash
curl -X DELETE "https://shortcut-longdev--prod-benchmark-service-benchmark-api.modal.run/tests/task_001" \
  -H "Authorization: Bearer YOUR_TOKEN"
```

---

## Score Query Issues

**Problem**: "KeyError: 'programmatic_scores'"

**Solution**: Verify run has completed verification:
```python
from data.src.core.benchmark_api.client import BenchmarkAPIClient
from data.src.core.config import BENCHMARK_API_URL
import asyncio

async def check_verification():
    async with BenchmarkAPIClient(base_url=BENCHMARK_API_URL) as client:
        status = await client.get_run_status("your_run_id")
        print(f"Completed: {status['completed']}/{status['total']}")

asyncio.run(check_verification())
```

Scores are only available after verification completes.

**Problem**: "Empty scores list"

**Solution**: Check if programmatic verification is enabled:
```python
async def check_config():
    async with BenchmarkAPIClient(base_url=BENCHMARK_API_URL) as client:
        run_details = await client.get_run("your_run_id")
        print(f"Programmatic only: {run_details.get('programmatic_only', False)}")

asyncio.run(check_config())
```
