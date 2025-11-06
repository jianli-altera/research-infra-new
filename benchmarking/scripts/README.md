# Benchmarking Scripts

This directory contains maintenance and utility scripts for the benchmarking system.

## backfill_ocean_status.py

Backfills missing `status` values in the `executions` table from `ocean_benchmark_runs.status_by_execution_id`.

### Problem Context

During the migration to the unified StatusManager:
- **Old system**: `ocean_benchmark_runs.status_by_execution_id` was the source of truth
- **New system**: `executions.status` column is the source of truth (managed by StatusManager)

Pre-migration executions have NULL values in the `executions.status` column. This script reads
from the old source (`status_by_execution_id`) and populates the new column.

### Usage

**Backfill a specific benchmark run:**
```bash
python backfill_ocean_status.py --run-id benchmark_20251031_233648_b2587853
```

**Backfill all runs from the last 7 days:**
```bash
python backfill_ocean_status.py --days 7
```

**Dry run (preview changes without writing):**
```bash
python backfill_ocean_status.py --days 7 --dry-run
```

**Backfill all runs with verbose logging:**
```bash
python backfill_ocean_status.py --verbose
```

### How It Works

1. Reads `status_by_execution_id` from `ocean_benchmark_runs` (old source of truth)
2. Queries `executions` table to find rows with NULL `status` values
3. Updates `executions.status` with values from `status_by_execution_id`
4. Logs success/failure for each benchmark run

### Safety

- Uses atomic PostgreSQL JSONB operations (no race conditions)
- Read-only queries for execution data
- Only updates `status_by_execution_id` field
- Supports `--dry-run` for safe preview

### When to Use

- After deploying the unified StatusManager to production
- For migrating pre-existing benchmark runs to the new status system
- When `executions.status` shows NULL but `status_by_execution_id` has data
- One-time migration script (not needed for ongoing operations once deployed)

### Example Output

```
2025-11-06 10:30:00 - INFO - Finding benchmark runs to backfill...
2025-11-06 10:30:05 - INFO - Found 3 benchmark runs needing backfill out of 150 total runs
2025-11-06 10:30:05 - INFO - Processing 3 benchmark runs...
2025-11-06 10:30:05 - INFO - [1/3] Processing benchmark_20251031_233648_b2587853...
2025-11-06 10:30:06 - INFO - Found 390 executions for benchmark run benchmark_20251031_233648_b2587853
2025-11-06 10:30:07 - INFO - ✓ Backfilled benchmark_20251031_233648_b2587853: 0 -> 390 executions
2025-11-06 10:30:07 - INFO - ================================================================================
2025-11-06 10:30:07 - INFO - Backfill complete: 3 succeeded, 0 failed
```
