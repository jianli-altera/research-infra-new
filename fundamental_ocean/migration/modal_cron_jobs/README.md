# Modal Cron Jobs

This directory contains scheduled jobs that run on Modal's serverless infrastructure.

## Overview

All cron jobs in this directory share a common Modal app configuration defined in `modal_app.py`. This provides:
- Shared dependencies installed from the repository's `pyproject.toml` and `requirements.txt`
- Common volumes for persistent storage
- Shared secrets management
- Retry and timeout configurations

## Current Cron Jobs

### 1. LangSmith Trace Retrieval (`langsmith_to_cloudsql_cron.py`)
- **Schedule**: Every hour at minute 0
- **Purpose**: Retrieves LangSmith traces from the `longcut-benchmark` project
- **Behavior**: 
  - Fetches traces from the past 5 hours (overlap ensures no data loss)
  - Saves traces to PostgreSQL database
  - Retries up to 5 times on failure

### 2. GCS to CloudSQL Migration (`shortcut_gcs_to_cloudsql_cron.py`)
- **Schedule**: Every 2 hours at minute 15
- **Purpose**: Streams benchmark traces from GCS to CloudSQL
- **Behavior**:
  - Processes traces from the past 3 days
  - Streams directly from GCS without local downloads
  - Skips traces that already exist in the database
  - Retries up to 3 times on failure

### 3. Programmatic Verification Migration (`programmatic_verification_cron.py`)
- **Schedule**: Every 6 hours at minute 30
- **Purpose**: Migrates programmatic verification scores to verification_results table
- **Behavior**:
  - Reads from benchmark_programmatic_scores table
  - Maps scores to corresponding agent executions
  - Handles trial numbers and metadata preservation
  - Retries up to 3 times on failure

## Setup

### Prerequisites

1. Install Modal CLI:
```bash
pip install modal
```

2. Authenticate with Modal:
```bash
modal setup
```

### Required Secrets

Before deploying, create the following secrets in your Modal dashboard (https://modal.com/secrets):

1. **langsmith**
   - `LANGSMITH_API_KEY`: Your LangSmith API key

2. **postgres**
   - `POSTGRES_CONNECTION_STRING`: Full PostgreSQL connection string
   - Format: `postgresql://user:password@host:port/database`

3. **gcs**
   - `GCS_CREDENTIALS_JSON`: Google Cloud service account JSON as a string
   - `GCS_BUCKET`: GCS bucket name (optional, defaults to `shortcut-bg-task`)

### Deployment

#### Manual Deployment

Deploy all cron jobs:
```bash
modal deploy fundamental_ocean/migration/modal_cron_jobs/langsmith_trace_retrieval_cron.py
```

Or use the deploy script:
```bash
python fundamental_ocean/migration/modal_cron_jobs/deploy.py
```

#### Automatic Deployment (GitHub Actions)

Cron jobs are automatically deployed when you push changes to:
- Any file in `fundamental_ocean/migration/modal_cron_jobs/`
- Any Python file in `fundamental_ocean/migration/`
- `pyproject.toml` or `requirements.txt`

See `.github/workflows/deploy-modal-cron-jobs.yml` for details.

## Testing

### Test a specific cron job locally:
```bash
# Test the LangSmith trace retrieval
modal run fundamental_ocean/migration/modal_cron_jobs/langsmith_trace_retrieval_cron.py
```


## Monitoring

View logs in the Modal dashboard:
1. Go to https://modal.com
2. Navigate to your app: `fundamental-ocean-cron`
3. Click on the function to view execution history and logs

## Adding New Cron Jobs

To add a new cron job:

1. Create a new file in this directory
2. Import the shared app and utilities:
```python
from modal_app import (
    app,
    LANGSMITH_SECRET,
    POSTGRES_SECRET,
    # ... other imports
)
```

3. Define your cron function:
```python
@app.function(
    schedule="0 */2 * * *",  # Every 2 hours
    secrets=[LANGSMITH_SECRET, POSTGRES_SECRET],
    volumes={"/data": trace_volume},
)
def my_cron_job():
    # Your logic here
```

4. Deploy:
```bash
modal deploy fundamental_ocean/migration/modal_cron_jobs/my_new_cron.py
```

## Troubleshooting

### Common Issues

1. **Secret not found**: Ensure all required secrets are created in Modal dashboard
2. **Import errors**: Check that the fundamental_ocean package is properly copied in the Docker image
3. **Timeout errors**: Adjust the timeout in the function decorator if needed

### Debugging

1. Add print statements - they'll appear in Modal logs
2. Use `modal run` to test locally before deploying
3. Check Modal dashboard for detailed error messages

## Best Practices

1. **Idempotency**: Design cron jobs to be safely re-runnable
2. **Overlap**: Use time windows that overlap to handle failures gracefully
3. **Logging**: Add comprehensive logging for debugging
4. **Error Handling**: Let jobs fail loudly - Modal will retry automatically
5. **Resource Limits**: Be mindful of Modal's resource limits and costs
