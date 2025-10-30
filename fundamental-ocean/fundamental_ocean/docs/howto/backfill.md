# How to Backfill LangSmith Traces

This guide explains how to backfill LangSmith traces and link them to executions in Ocean. You can use either:
1. **CLI**: `ocean migrate` command for interactive use
2. **SDK**: `ocean.migrate.backfill()` for programmatic/script use

## Prerequisites

- Access to production database: Set `ENV=prod` when querying production executions
- Modal CLI configured and authenticated
- Ocean SDK installed

## Method 1: CLI Usage

The `ocean migrate` command exports traces from LangSmith and links them to Ocean executions. You can backfill by:
1. **Benchmark run IDs** - Automatically calculates time window from executions
2. **Explicit time range** - Manually specify start and end times

### Option 1: Backfill by Benchmark Run ID

The CLI will automatically:
- Query Ocean to find execution times
- Add a 30-minute buffer before the earliest execution
- Add a 2-hour buffer after the latest execution
- Infer the LangSmith project from the execution's API URL

#### Single benchmark run

```bash
ENV=prod ocean migrate -r benchmark_20251030_070159_93de0a27
```

#### Multiple benchmark runs

```bash
ENV=prod ocean migrate \
  -r benchmark_20251030_070159_93de0a27 \
  -r benchmark_20251030_080159_abc123de \
  -r benchmark_20251030_090159_def456gh
```

#### From a file

Create a file with one benchmark run ID per line:

```bash
# benchmark_runs.txt
benchmark_20251030_070159_93de0a27
benchmark_20251030_080159_abc123de
benchmark_20251030_090159_def456gh
```

Then run:

```bash
ENV=prod ocean migrate -f benchmark_runs.txt
```

#### Adjust time buffer

By default, the CLI adds 30 minutes before the earliest execution. To customize:

```bash
ENV=prod ocean migrate -r benchmark_20251030_070159_93de0a27 --buffer-minutes 60
```

### Option 2: Backfill by Time Range

Specify explicit start and end times to export all traces within that window.

#### Specific time window

```bash
ocean migrate \
  --start-time "2025-10-30T06:34:00" \
  --end-time "2025-10-30T09:05:00"
```

#### Specify project explicitly

If not using benchmark run IDs, you can specify the LangSmith project:

```bash
ocean migrate \
  --start-time "2025-10-26T00:00:00" \
  --end-time "2025-10-29T00:00:00" \
  --project longcut-benchmark
```

Valid projects: `longcut-benchmark`, `longcut-staging`

## Method 2: Programmatic Usage (SDK)

Use the Ocean SDK for scripting and automation. The SDK provides the same functionality as the CLI.

### Setup

```python
import os
from datetime import datetime
from fundamental_ocean import Ocean
from fundamental_ocean.cli.utils.migrate import LangSmithProject

# Set environment for production database
os.environ["ENV"] = "prod"
```

### Backfill by Benchmark Run ID

#### Single benchmark run

```python
with Ocean() as ocean:
    result = ocean.migrate.backfill(
        benchmark_runs=["benchmark_20251030_070159_93de0a27"]
    )
    
print(f"Job ID: {result['function_id']}")
print(f"Monitor at: {result['dashboard_url']}")
```

#### Multiple benchmark runs

```python
with Ocean() as ocean:
    result = ocean.migrate.backfill(
        benchmark_runs=[
            "benchmark_20251030_070159_93de0a27",
            "benchmark_20251030_080159_abc123de",
            "benchmark_20251030_090159_def456gh",
        ]
    )
```


#### With custom buffer

```python
with Ocean() as ocean:
    result = ocean.migrate.backfill(
        benchmark_runs=["benchmark_20251030_070159_93de0a27"],
        buffer_minutes=60  # 1 hour before earliest execution
    )
```

### Backfill by Time Range

#### Specific date range

```python
with Ocean() as ocean:
    result = ocean.migrate.backfill(
        start_time=datetime(2025, 10, 26, 0, 0, 0),
        end_time=datetime(2025, 10, 29, 0, 0, 0),
    )
```

#### With explicit project

```python
with Ocean() as ocean:
    result = ocean.migrate.backfill(
        start_time=datetime(2025, 10, 26, 0, 0, 0),
        end_time=datetime(2025, 10, 29, 0, 0, 0),
        project=LangSmithProject.STAGING
    )
```

### Dry Run

Preview without executing:

```python
with Ocean() as ocean:
    result = ocean.migrate.backfill(
        benchmark_runs=["benchmark_20251030_070159_93de0a27"],
        dry_run=True
    )
```

### Batch Processing Script

Complete example for backfilling multiple days:

```python
import os
from datetime import datetime, timedelta
from fundamental_ocean import Ocean

os.environ["ENV"] = "prod"

# Define date ranges to backfill
start_date = datetime(2025, 10, 20, 0, 0, 0)
end_date = datetime(2025, 10, 30, 0, 0, 0)

# Backfill one day at a time
current = start_date
with Ocean() as ocean:
    while current < end_date:
        next_day = current + timedelta(days=1)
        
        print(f"\n{'='*60}")
        print(f"Backfilling: {current.date()}")
        print(f"{'='*60}")
        
        result = ocean.migrate.backfill(
            start_time=current,
            end_time=next_day,
        )
        
        print(f"✓ Job launched: {result['function_id']}")
        current = next_day

print("\n✅ All backfill jobs launched!")
```

### Backfill from Database Query

Backfill all runs matching certain criteria:

```python
import os
from fundamental_ocean import Ocean

os.environ["ENV"] = "prod"

# Find all failed runs from a specific date
with Ocean() as ocean:
    executions = ocean.executions.query(
        started_after=datetime(2025, 10, 27, 0, 0, 0),
        started_before=datetime(2025, 10, 28, 0, 0, 0),
        filter="at.agent_trace_id IS NULL"  # No trace linked yet
    )
    
    # Extract unique benchmark run IDs
    run_ids = list(set(e.benchmark_run_id for e in executions if e.benchmark_run_id))
    
    print(f"Found {len(run_ids)} benchmark runs without traces")
    
    # Backfill them
    result = ocean.migrate.backfill(
        benchmark_runs=run_ids
    )
    
    print(f"Backfill job: {result['function_id']}")
```

## How It Works

1. **Export**: Triggers a Modal job that exports traces from LangSmith using the Bulk Export API
2. **Process**: Processes the exported Parquet files and saves them to CloudSQL
3. **Link**: Links traces to Ocean executions based on client IDs and timestamps
4. **Clean up**: Removes temporary export files from GCS

## Project Inference

When using benchmark run IDs, the CLI automatically infers the correct LangSmith project:

- If execution URL contains `staging.tryshortcut.ai` → uses `longcut-staging`
- If execution URL contains `longcut` → uses `longcut-benchmark`
- Default: `longcut-benchmark`

## Troubleshooting

### No executions found

```
⚠️  Warning: No executions found for benchmark run: benchmark_xyz
```

**Solution**: Verify the benchmark run ID exists in the database. Make sure you're using `ENV=prod` if querying production.

### Project inference issues

If the wrong LangSmith project is being used, explicitly specify it:

```bash
ENV=prod ocean migrate -r benchmark_xyz --project longcut-staging
```

### Time zone issues

All times should be in UTC. The CLI accepts ISO format timestamps:
- `2025-10-27T00:00:00` (UTC assumed)
- `2025-10-27T00:00:00+00:00` (explicit UTC)

## Related Commands

- View CLI help: `ocean migrate --help`
- Check Modal job status: Visit the Modal dashboard link provided in output
- Query executions: `ENV=prod ocean db executions --benchmark-run-id benchmark_xyz`

