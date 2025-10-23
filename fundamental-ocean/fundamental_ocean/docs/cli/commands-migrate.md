# Migration Commands (`ocean migrate`)

Run data migration jobs from various sources to CloudSQL on Modal.

## Overview

The `ocean migrate` command group triggers data migration jobs that import execution traces, verifications, and task data from external sources into the Ocean CloudSQL registry. Migrations run as scheduled or on-demand jobs on [Modal](https://modal.com).

**Purpose**: Import data from external sources (LangSmith, GCS buckets) into CloudSQL
**Implementation**: [commands_migrate.py](../../cli/commands_migrate.py)
**Platform**: Modal (deployed as `fundamental-ocean-cron` app)
**Target**: CloudSQL PostgreSQL database

## Commands Overview

| Command | Source | Data Type |
|---------|--------|-----------|
| `langsmith` | LangSmith project | Agent execution traces |
| `longcut` | GCS bucket | Longcut agent traces |
| `shortcut` | GCS bucket | Shortcut agent traces |
| `programmatic` | GCS bucket | Programmatic verifications |

## Migration Architecture

```
External Source → Modal Job → CloudSQL Registry
   (API/GCS)       (4h timeout)    (PostgreSQL)
```

**Modal App**: `fundamental-ocean-cron`
**Dashboard**: https://modal.com/apps/fundamental-ocean-cron

**Implementation**: Each command spawns a Modal function that:
1. Fetches data from source
2. Transforms to Ocean schema
3. Writes to CloudSQL
4. Reports completion status

## `langsmith` - Migrate from LangSmith

Import execution traces from a LangSmith project.

**Implementation**: [commands_migrate.py:22-49](../../cli/commands_migrate.py#L22-L49)

### Usage

```bash
ocean migrate langsmith [OPTIONS]
```

### Options

| Option | Type | Description | Default |
|--------|------|-------------|---------|
| `--hours` | INT | Hours of data to process | 5 |
| `--project` | TEXT | LangSmith project name | longcut-benchmark |
| `--dry-run` | FLAG | Preview without changes | false |
| `--profile` | TEXT | Configuration profile | - |
| `--config` | PATH | Config file path | - |

### Output

```
🚀 Launching LangSmith migration job...
   Project: longcut-benchmark
   Hours: 24
   Dry run: false

✅ LangSmith migration job launched!
   Function ID: fu-abc123def456
   Monitor progress at: https://modal.com/apps/fundamental-ocean-cron
```

### What Gets Migrated

- Agent execution traces from LangSmith
- Message history and tool calls
- Metadata (model, duration, timestamps)
- Associated task information

### Modal Function

**Function Name**: `langsmith_to_cloudsql`
**Implementation**: Deployed in `fundamental-ocean-cron` Modal app

---

## `longcut` - Migrate Longcut Traces

Import Longcut agent traces from GCS bucket.

**Implementation**: [commands_migrate.py:51-87](../../cli/commands_migrate.py#L51-L87)

### Usage

```bash
ocean migrate longcut [OPTIONS]
```

### Options

| Option | Type | Description | Default |
|--------|------|-------------|---------|
| `--hours` | INT | Hours of data to process | 5 |
| `--bucket` | TEXT | GCS bucket name | default |
| `--max-workers` | INT | Max parallel workers | 30 |
| `--dry-run` | FLAG | Preview without changes | false |
| `--profile` | TEXT | Configuration profile | - |
| `--config` | PATH | Config file path | - |

### Output

```
🚀 Launching Longcut migration job...
   Hours: 24
   Bucket: default
   Max workers: 30
   Dry run: false

✅ Longcut migration job launched!
   Function ID: fu-abc123def456
   Monitor progress at: https://modal.com/apps/fundamental-ocean-cron
```

### What Gets Migrated

- Longcut agent execution traces
- Graph node/edge executions
- State transitions
- Verification results
- Task associations

### Modal Function

**Function Name**: `longcut_gcs_to_cloudsql`
**Parallelism**: Configurable with `--max-workers`

---

## `shortcut` - Migrate Shortcut Traces

Import Shortcut agent traces from GCS bucket.

**Implementation**: [commands_migrate.py:89-124](../../cli/commands_migrate.py#L89-L124)

### Usage

```bash
ocean migrate shortcut [OPTIONS]
```

### Options

| Option | Type | Description | Default |
|--------|------|-------------|---------|
| `--hours` | INT | Hours of data to process | 5 |
| `--bucket` | TEXT | GCS bucket name | default |
| `--max-workers` | INT | Max parallel workers | 30 |
| `--dry-run` | FLAG | Preview without changes | false |
| `--profile` | TEXT | Configuration profile | - |
| `--config` | PATH | Config file path | - |

### Output

```
🚀 Launching Shortcut migration job...
   Hours: 24
   Bucket: default
   Max workers: 30
   Dry run: false

✅ Shortcut migration job launched!
   Function ID: fu-abc123def456
   Monitor progress at: https://modal.com/apps/fundamental-ocean-cron
```

### What Gets Migrated

- Shortcut agent execution traces
- Single-pass execution data
- Verification results
- Task associations

### Modal Function

**Function Name**: `shortcut_gcs_to_cloudsql`

---

## `programmatic` - Migrate Programmatic Verifications

Import programmatic verification results from GCS.

**Implementation**: [commands_migrate.py:126-156](../../cli/commands_migrate.py#L126-L156)

### Usage

```bash
ocean migrate programmatic [OPTIONS]
```

### Options

| Option | Type | Description | Default |
|--------|------|-------------|---------|
| `--hours` | INT | Hours of data to process | 5 |
| `--max-workers` | INT | Max parallel workers | 30 |
| `--dry-run` | FLAG | Preview without changes | false |
| `--profile` | TEXT | Configuration profile | - |
| `--config` | PATH | Config file path | - |

### Output

```
🚀 Launching programmatic verification migration job...
   Hours: 24
   Max workers: 30
   Dry run: false

✅ Programmatic verification migration job launched!
   Function ID: fu-abc123def456
   Monitor progress at: https://modal.com/apps/fundamental-ocean-cron
```

### What Gets Migrated

- Programmatic verification results
- Test execution outcomes
- Scores and metrics
- Associations to executions and tasks

### Modal Function

**Function Name**: `programmatic_verification_to_cloudsql`

---

## Common Workflows

### Daily Data Import

```bash
# Import all data sources for last 24 hours
ocean migrate langsmith --hours 24
ocean migrate longcut --hours 24
ocean migrate shortcut --hours 24
ocean migrate programmatic --hours 24
```

### Backfill Historical Data

```bash
# Import last 7 days of data
HOURS=$((7 * 24))  # 168 hours

ocean migrate langsmith --hours $HOURS --max-workers 50
ocean migrate longcut --hours $HOURS --max-workers 50
ocean migrate shortcut --hours $HOURS --max-workers 50
ocean migrate programmatic --hours $HOURS --max-workers 50
```

### Test Migration (Dry Run)

```bash
# Preview what would be migrated
ocean migrate langsmith --hours 1 --dry-run
ocean migrate longcut --hours 1 --dry-run
ocean migrate shortcut --hours 1 --dry-run
ocean migrate programmatic --hours 1 --dry-run
```

### Incremental Updates

```bash
# Run every hour via cron
0 * * * * ocean migrate langsmith --hours 2
0 * * * * ocean migrate longcut --hours 2
0 * * * * ocean migrate shortcut --hours 2
0 * * * * ocean migrate programmatic --hours 2
```

## Monitoring Migration Jobs

### View in Modal Dashboard

1. Visit https://modal.com/apps/fundamental-ocean-cron
2. Find the spawned function by Function ID
3. View logs and status

### Check Database

After migration completes, verify data:

```bash
# Count new executions
ocean db count --hours 24

# Query recent executions
ocean db executions --limit 100

# Check specific source
ocean db executions --agent longcut --limit 10
```

## Migration Time Windows

Use the `--hours` parameter to control the time window:

```bash
# Last hour (incremental)
ocean migrate longcut --hours 1

# Last day (daily batch)
ocean migrate longcut --hours 24

# Last week (backfill)
ocean migrate longcut --hours 168

# Last month (large backfill)
ocean migrate longcut --hours 720
```

**Note**: Larger time windows take longer and may approach the 4-hour Modal timeout.

## Parallelism and Performance

Control concurrency with `--max-workers`:

```bash
# Low parallelism (safer, slower)
ocean migrate longcut --max-workers 10

# Default parallelism
ocean migrate longcut --max-workers 30

# High parallelism (faster, more resource-intensive)
ocean migrate longcut --max-workers 100
```

**Guidelines**:
- Start with default (30 workers)
- Increase for large backfills
- Decrease if hitting rate limits or errors

## Dry Run Mode

Use `--dry-run` to preview migrations without writing to database:

```bash
ocean migrate langsmith --hours 24 --dry-run
```

**What happens**:
- Fetches data from source
- Transforms data
- Logs what would be written
- Does NOT write to CloudSQL
- Useful for testing and validation

### Migration Failed

```bash
$ ocean migrate langsmith --hours 24
❌ Failed to launch job: Modal function not found

💡 Tips:
  - Check Modal deployment status
  - Verify function exists in fundamental-ocean-cron app
  - Check Modal authentication
```

### Source Not Accessible

If migration job fails to access source:
- LangSmith: Check API key and project name
- GCS: Verify bucket permissions and existence
- Check job logs in Modal dashboard

### Database Connection Error

If migration job can't write to CloudSQL:
- Check DATABASE_URL configuration
- Verify database is accessible from Modal
- Check connection string format

### 1. Regular Incremental Updates

```bash
# Better: Import last 2 hours every hour
ocean migrate longcut --hours 2
```

```bash
# Avoid: Large infrequent imports
ocean migrate longcut --hours 720  # once per month
```

### 2. Monitor Job Status

```bash
# Launch job
ocean migrate longcut --hours 24

# Get function ID from output
# fu-abc123def456

# Check logs
modal app logs fundamental-ocean-cron --function fu-abc123def456
```

### 3. Use Dry Run First

```bash
# Test before large migration
ocean migrate longcut --hours 168 --dry-run

# If looks good, run for real
ocean migrate longcut --hours 168
```

### 4. Coordinate Multiple Sources

```bash
# Run all migrations together
ocean migrate langsmith --hours 24 &
ocean migrate longcut --hours 24 &
ocean migrate shortcut --hours 24 &
ocean migrate programmatic --hours 24 &
wait

echo "All migrations launched"
```

### 5. Verify After Migration

```bash
# Check data was imported
ocean db benchmark-runs --hours 24

# Verify counts
ocean db count --hours 24

# Inspect sample
ocean db executions --limit 10
```

## Cron Scheduling

Set up automated migrations:

**Hourly incremental:**
```cron
# /etc/cron.d/ocean-migrate
0 * * * * ocean migrate langsmith --hours 2
5 * * * * ocean migrate longcut --hours 2
10 * * * * ocean migrate shortcut --hours 2
15 * * * * ocean migrate programmatic --hours 2
```

**Daily batch:**
```cron
# Run at 2 AM daily
0 2 * * * ocean migrate langsmith --hours 24
0 3 * * * ocean migrate longcut --hours 24
0 4 * * * ocean migrate shortcut --hours 24
0 5 * * * ocean migrate programmatic --hours 24
```

**Weekly backfill:**
```cron
# Run Sundays at 1 AM
0 1 * * 0 ocean migrate longcut --hours 168
```

## Related Commands

- **[ocean db](./commands-db.md)** - Query migrated data
- **[ocean benchmark](./commands-benchmark.md)** - Monitor benchmark runs

## Modal Integration

All migrate commands spawn Modal functions:

**Implementation**: [commands_migrate.py:41-45](../../cli/commands_migrate.py#L41-L45)

```python
import modal

migrate_fn = modal.Function.from_name(
    "fundamental-ocean-cron",
    "langsmith_to_cloudsql"
)
call = migrate_fn.spawn(hours=hours, project=project, dry_run=dry_run)
```

**Requirements**:
- Modal account with access to `fundamental-ocean-cron` app
- Functions must be deployed in Modal app
- Modal CLI authentication

**See Also**:
- [Modal Documentation](https://modal.com/docs)
- [fundamental-ocean-cron deployment](../../migration/)
