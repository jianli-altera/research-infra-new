# Modal Cron Jobs

This directory contains Modal cron jobs for automated data migration and synchronization tasks.

## Available Cron Jobs

### 1. LangSmith to CloudSQL (`langsmith_to_cloudsql_cron.py`)
- **Schedule**: Every hour at minute 0
- **Purpose**: Retrieves LangSmith traces from the longcut-benchmark project
- **Time Window**: Processes traces from the past 5 hours (overlap for reliability)
- **Timeout**: 1 hour

### 2. Longcut GCS to CloudSQL (`longcut_gcs_to_cloudsql_cron.py`)
- **Schedule**: Every hour at minute 0
- **Purpose**: Links GCS benchmark runs to existing PostgreSQL traces
- **Time Window**: Processes benchmarks from the past 5 hours (overlap for reliability)
- **Timeout**: 1 hour
- **Actions**:
  - Scans GCS for benchmark runs with run_id
  - Matches run_id to traces in PostgreSQL
  - Updates traces to source=benchmark
  - Imports verification results

### 3. Programmatic Verification Migration (`programmatic_verification_cron.py`)
- **Schedule**: Every hour at minute 0
- **Purpose**: Migrates programmatic verification scores to verification_results table
- **Time Window**: Processes scores from the past 5 hours (overlap for reliability)
- **Timeout**: 1 hour
- **Actions**:
  - Reads from benchmark_programmatic_scores table
  - Matches scores to benchmark traces by benchmark_run_id and task_id
  - Creates verification_results entries with type='programmatic'
  - Handles multiple trials per trace 

## Setup

### 1. Install Modal
```bash
pip install modal
modal token new
```

### 2. Create Required Secrets in Modal Dashboard

Create these secrets at https://modal.com/secrets:

#### `langsmith` secret
```json
{
  "LANGSMITH_API_KEY": "your-langsmith-api-key"
}
```

#### `postgres` secret
```json
{
  "DATABASE_URL": "postgresql://user:pass@host:port/dbname"
}
```

#### `gcs` secret
```json
{
  "GCS_BUCKET": "your-bucket-name",
  "GCS_CREDENTIALS_JSON": "{\"type\": \"service_account\", ...}"
}
```

### 3. Deploy the Cron Jobs

Deploy all cron jobs:
```bash
modal deploy fundamental_ocean/migration/modal_cron_jobs/langsmith_to_cloudsql_cron.py
modal deploy fundamental_ocean/migration/modal_cron_jobs/longcut_gcs_to_cloudsql_cron.py
modal deploy fundamental_ocean/migration/modal_cron_jobs/programmatic_verification_cron.py
```

## Usage

### Running Jobs Manually

There are two ways to manually trigger migration jobs:

#### Method 1: Using Ocean CLI (Recommended)

The Ocean CLI provides a convenient way to manually trigger migration jobs with custom parameters:

```bash
# Run LangSmith migration for past 24 hours
ocean migrate langsmith --hours 24

# Run Longcut migration for past 48 hours with dry-run
ocean migrate longcut --hours 48 --dry-run

# Run Shortcut migration with custom bucket
ocean migrate shortcut --hours 24 --bucket my-custom-bucket

# Run programmatic verification with custom batch size
ocean migrate verification --hours 24 --batch-size 500

# Run all migrations in sequence for past 72 hours
ocean migrate all --hours 72

# See available options
ocean migrate --help
ocean migrate langsmith --help
```

#### Method 2: Using Modal CLI Directly

You can also run jobs directly using the Modal CLI:

##### LangSmith to CloudSQL
```bash
# Run with default settings (past 5 hours)
modal run fundamental_ocean/migration/modal_cron_jobs/langsmith_to_cloudsql_cron.py

# Note: Custom parameters are not supported via modal run
```

##### Longcut GCS to CloudSQL
```bash
# Run with default settings (past 5 hours)
modal run fundamental_ocean/migration/modal_cron_jobs/longcut_gcs_to_cloudsql_cron.py
```

##### Programmatic Verification Migration
```bash
# Run with default settings (past 5 hours)
modal run fundamental_ocean/migration/modal_cron_jobs/programmatic_verification_cron.py
```

### Monitoring

View cron job status and logs:
```bash
# View all cron jobs
modal cron list

# View specific job logs
modal app logs fundamental-ocean-cron

# View job runs
modal app list fundamental-ocean-cron
```

## Architecture

### Shared Configuration (`modal_app.py`)
- Base Docker image with all dependencies
- Shared volumes for persistent storage
- Common secrets configuration

### Volumes
- `langsmith-traces`: Stores LangSmith trace data
- `benchmark-data`: Stores benchmark run data and summaries
- `export-data`: Stores exported data files

### Error Handling
- Automatic retries with exponential backoff
- Detailed logging for debugging
- Summary files to track successful runs

## Best Practices

1. **Time Windows**: Jobs use overlapping time windows to ensure no data is missed
2. **Idempotency**: Jobs can be run multiple times safely - existing data is skipped
3. **Monitoring**: Check logs regularly for errors or warnings
4. **Manual Runs**: Use manual runs with `--dry-run` to test changes
5. **Job Dependencies**: 
   - Programmatic verification depends on longcut_gcs_to_cloudsql running first
   - Longcut GCS to CloudSQL depends on langsmith_to_cloudsql running first
   - Run order: LangSmith → Longcut GCS → Programmatic Verification

## Troubleshooting

### Common Issues

1. **Missing Secrets**
   - Error: "Missing required environment variables"
   - Solution: Create the required secrets in Modal dashboard

2. **Database Connection**
   - Error: "Failed to connect to CloudSQL"
   - Solution: Verify DATABASE_URL in postgres secret

3. **GCS Access**
   - Error: "Failed to list GCS blobs"
   - Solution: Verify GCS_CREDENTIALS_JSON has correct permissions

### Debug Commands

```bash
# Check if secrets are properly configured
modal secret list

# Run a job with verbose logging
modal run --verbose fundamental_ocean/migration/modal_cron_jobs/longcut_gcs_to_cloudsql_cron.py

# Check volume contents
modal volume ls benchmark-data
```

## Development

### Adding a New Cron Job

1. Create a new file in this directory
2. Import the shared app from `modal_app.py`
3. Use the `@app.function` decorator with schedule
4. Add error handling and logging
5. Create manual run function for testing
6. Update this README

### Testing Changes

1. Test locally first with dry-run mode
2. Deploy to Modal staging (if available)
3. Run manual test with small time window
4. Deploy to production

## Related Documentation

- [Modal Documentation](https://modal.com/docs)
- [Modal Cron Jobs Guide](https://modal.com/docs/guide/cron)
- [GCS to CloudSQL Migration](../longcut_gcs_to_cloudsql.py)
- [LangSmith Export](../langsmith_export/)