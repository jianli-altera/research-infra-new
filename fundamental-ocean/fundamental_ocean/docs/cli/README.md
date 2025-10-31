# CLI Module

Command-line interface for querying and managing ML benchmark data in the Ocean data lake.

## Overview

The CLI module provides a user-friendly command-line interface built with [Typer](https://typer.tiangolo.com/) for interacting with the Ocean SDK. It offers rich terminal output using the [Rich](https://rich.readthedocs.io/) library with colored tables, progress bars, and formatted text.

**Core Purpose**: Interactive terminal interface for data scientists and ML engineers to query benchmarks, create datasets, and manage processing jobs.

**Key Features**:
- 🎯 7 command groups for different operations
- 🎨 Rich terminal output (tables, colors, progress bars)
- 📊 Multiple output formats (table, JSON, CSV, detailed)
- ⚙️ Profile/config management integration
- ☁️ Modal integration for distributed computing
- 🔍 Advanced filtering and aggregations

## Documentation Structure

- **[README.md](./README.md)** (this file) - Quick start and overview
- **[commands-db.md](./commands-db.md)** - Database query commands (`ocean db`)
- **[commands-select.md](./commands-select.md)** - Data selection and manifests (`ocean select`)
- **[commands-list.md](./commands-list.md)** - List datasets and manifests (`ocean list`)
- **[commands-process.md](./commands-process.md)** - Processing jobs (`ocean process`)
- **[commands-migrate.md](./commands-migrate.md)** - Data migration (`ocean migrate`)
- **[commands-analyze.md](./commands-analyze.md)** - Kraken analysis (`ocean analyze`)
- **[commands-benchmark.md](./commands-benchmark.md)** - Benchmark runs (`ocean benchmark`)

## Quick Start

### Installation

```bash
# Install Ocean SDK with CLI
pip install fundamental-ocean

# Verify installation
ocean --help
```

### Basic Commands

**Implementation**: [main.py:1-48](../../cli/main.py#L1-L48)

```bash
# Get help
ocean --help

# Query executions
ocean db executions --min-score 9.0 --limit 10

# List datasets
ocean list datasets

# Create manifest
ocean select executions --dataset training --min-score 9.5

# Submit processing job
ocean process submit --manifest ocean://... --script processor.py

# Monitor benchmark
ocean benchmark status abc123
```

## Command Groups

### 1. Database Queries (`ocean db`)

**Purpose**: Query and display data from the database
**Docs**: [commands-db.md](./commands-db.md)
**Implementation**: [commands_db.py](../../cli/commands_db.py)

```bash
# Query executions
ocean db executions --min-score 9.0 --agent longcut

# Query tasks
ocean db tasks --source spreadsheet --split train

# Query verifications
ocean db verifications --trace abc123 --min-score 8.0

# Raw SQL queries
ocean db raw "SELECT * FROM tasks WHERE split='train' LIMIT 10"

# Count executions
ocean db count --min-score 9.0

# List recent benchmark runs
ocean db benchmark-runs --hours 24
```

**See Also**: [Complete DB Commands Reference](./commands-db.md)

### 2. Data Selection (`ocean select`)

**Purpose**: Select data and create manifests for processing
**Docs**: [commands-select.md](./commands-select.md)
**Implementation**: [commands_select.py](../../cli/commands_select.py)

```bash
# Select executions
ocean select executions \
  --dataset training-data \
  --min-score 9.5 \
  --sample 1000 \
  --seed 42

# Select with raw SQL
ocean select raw \
  "SELECT * FROM executions WHERE model='claude-3-5-sonnet'" \
  --dataset custom-data

# Select verifications
ocean select verifications \
  --dataset verification-data \
  --min-score 9.0
```

**See Also**: [Complete Select Commands Reference](./commands-select.md)

### 3. List Resources (`ocean list`)

**Purpose**: List datasets, manifests, and inspect metadata
**Docs**: [commands-list.md](./commands-list.md)
**Implementation**: [commands_list.py](../../cli/commands_list.py)

```bash
# List all datasets
ocean list datasets

# List manifests for a dataset
ocean list manifests --dataset training-data

# Show manifest details
ocean list manifest-details run_20241021_120000 --dataset training-data
```

**See Also**: [Complete List Commands Reference](./commands-list.md)

### 4. Processing Jobs (`ocean process`)

**Purpose**: Submit and manage distributed processing jobs on Modal
**Docs**: [commands-process.md](./commands-process.md)
**Implementation**: [commands_process.py](../../cli/commands_process.py)

```bash
# Submit processing job
ocean process submit \
  --manifest ocean://staging/data/train/manifests/run.jsonl \
  --script my_processor.py \
  --package pandas \
  --package numpy

# List recent jobs
ocean process list --limit 10

# View logs
ocean process logs ap-123abc

# Retrieve outputs
ocean process retrieve proc_20241021_120000 \
  --dataset training-data \
  --output-dir ./outputs
```

**See Also**: [Complete Process Commands Reference](./commands-process.md)

### 5. Data Migration (`ocean migrate`)

**Purpose**: Run data migration jobs from various sources to CloudSQL
**Docs**: [commands-migrate.md](./commands-migrate.md)
**Implementation**: [commands_migrate.py](../../cli/commands_migrate.py)

```bash
# Migrate from LangSmith
ocean migrate langsmith --hours 24 --project my-project

# Migrate from Longcut GCS
ocean migrate longcut --hours 24 --max-workers 30

# Migrate from Shortcut GCS
ocean migrate shortcut --hours 24

# Migrate programmatic verifications
ocean migrate programmatic --hours 24
```

**See Also**: [Complete Migrate Commands Reference](./commands-migrate.md)

### 6. Analysis (`ocean analyze`)

**Purpose**: Run Kraken Agent analysis workflows
**Docs**: [commands-analyze.md](./commands-analyze.md)
**Implementation**: [commands_analyze.py](../../cli/commands_analyze.py)

```bash
# Analyze specific task
ocean analyze benchmark-task benchmark_abc123 Task_35

# Generate benchmark summary
ocean analyze summary benchmark_abc123 --model claude-sonnet-4-5
```

**See Also**: [Complete Analyze Commands Reference](./commands-analyze.md)

### 7. Benchmark Runs (`ocean benchmark`)

**Purpose**: Query and monitor benchmark run progress
**Docs**: [commands-benchmark.md](./commands-benchmark.md)
**Implementation**: [commands_benchmark.py](../../cli/commands_benchmark.py)

```bash
# Get benchmark status
ocean benchmark status benchmark_abc123

# List benchmark runs
ocean benchmark list --status running --limit 20

# Monitor progress (live updates)
ocean benchmark monitor benchmark_abc123 --interval 30
```

**See Also**: [Complete Benchmark Commands Reference](./commands-benchmark.md)

## CLI Architecture

**Entry Point**: [main.py:17-47](../../cli/main.py#L17-L47)

```
ocean CLI
├── main.py                    # Entry point, Typer app registration
├── Command Groups
│   ├── commands_db.py         # Database queries
│   ├── commands_select.py     # Data selection
│   ├── commands_list.py       # List resources
│   ├── commands_process.py    # Processing jobs
│   ├── commands_migrate.py    # Data migration
│   ├── commands_analyze.py    # Kraken analysis
│   └── commands_benchmark.py  # Benchmark runs
├── Utilities
│   ├── types.py              # Shared type definitions
│   ├── format.py             # Output formatting
│   ├── summary.py            # Summary statistics
│   ├── manifest_utils.py     # Manifest creation helpers
│   └── utils/format_utils.py # Additional formatters
```

### Component Flow

```
User Command → Typer CLI → Command Handler → Ocean SDK → Database/Storage
                ↓
         Format Output → Rich Display → Terminal
```

### Key Design Patterns

1. **Typer Integration**: Uses Typer for command parsing and validation
2. **Rich Output**: Rich library for colored tables and progress bars
3. **Ocean SDK Bridge**: All commands use Ocean SDK for backend operations
4. **Profile Support**: Respects `--profile` and `--config` for multi-environment
5. **Error Handling**: Graceful error messages with helpful suggestions

**Details**: See [Ocean Class](../core/ocean-class.md) for SDK integration

## Output Formats

### Table Format (Default)

```bash
ocean db executions --limit 3
```

Output:
```
┌──────────────┬────────┬───────┬────────────┐
│ Execution ID │ Score  │ Agent │ Task       │
├──────────────┼────────┼───────┼────────────┤
│ abc123       │ 9.5    │ longct│ Task_1     │
│ def456       │ 9.2    │ longct│ Task_2     │
│ ghi789       │ 10.0   │ shortc│ Task_3     │
└──────────────┴────────┴───────┴────────────┘
```

### JSON Format

```bash
ocean db executions --limit 3 --format json
```

Output:
```json
[
  {
    "execution_id": "abc123",
    "avg_verification_score": 9.5,
    "agent_name": "longcut",
    "task_id": "Task_1"
  },
  ...
]
```

### Detailed Format

```bash
ocean list manifest-details run_20241021_120000 --dataset training
```

Output:
```
📋 Manifest Details: run_20241021_120000

URI: ocean://staging/training/train/manifests/run_20241021_120000.jsonl
Created: 2024-10-21 12:00:00
Dataset: training (train)
Query: min_score>=9.5

📊 Statistics:
   Entries: 1,000
   Total size: 145.23 MB
   Unique tasks: 850

📁 By Source:
   spreadsheet: 600
   excel: 400
```

**Implementation**: [format.py](../../cli/format.py), [summary.py](../../cli/summary.py)

## Common Workflows

### Workflow 1: Create Training Dataset

**See Also**: [Processing Module](../processing/README.md)

```bash
# 1. Query high-quality executions
ocean db executions \
  --min-score 9.5 \
  --agent longcut \
  --limit 100 \
  --format json

# 2. Create manifest from selection
ocean select executions \
  --dataset high-quality-sft \
  --min-score 9.5 \
  --agent longcut \
  --sample 5000 \
  --seed 42

# Output: ocean://staging/high-quality-sft/train/manifests/run_20241021_120000.jsonl

# 3. Submit processing job
ocean process submit \
  --manifest ocean://staging/high-quality-sft/train/manifests/run_20241021_120000.jsonl \
  --script scripts/orchestrator_processor/process_graph_io_data_v2.py

# Output: Job ID: proc_20241021_120000

# 4. Monitor progress
modal app logs ap-123abc

# 5. Retrieve results
ocean process retrieve proc_20241021_120000 \
  --dataset high-quality-sft \
  --output-dir ./training_data
```

### Workflow 2: Analyze Benchmark Results

**See Also**: [Analyze Commands](./commands-analyze.md)

```bash
# 1. Check benchmark status
ocean benchmark status benchmark_abc123

# 2. Query executions from benchmark
ocean db executions \
  --benchmark-run-id benchmark_abc123 \
  --format table

# 3. View statistics
ocean db benchmark-runs --benchmark-run-id benchmark_abc123

# 4. Analyze with Kraken
ocean analyze summary benchmark_abc123

# 5. Analyze specific task
ocean analyze benchmark-task benchmark_abc123 Task_35
```

### Workflow 3: Explore Data

```bash
# 1. List available datasets
ocean list datasets

# 2. Explore manifests
ocean list manifests --dataset training-data

# 3. Inspect manifest details
ocean list manifest-details run_20241021_120000 --dataset training-data

# 4. Query tasks
ocean db tasks --source spreadsheet --limit 20

# 5. Analyze verification distribution
ocean db verifications --min-score 9.0 --format json | jq '.[] | .score'
```

### Workflow 4: Monitor Long-Running Benchmark

**See Also**: [Benchmark Commands](./commands-benchmark.md)

```bash
# Start monitoring (refreshes every 30 seconds)
ocean benchmark monitor benchmark_abc123 --interval 30

# In another terminal, query progress
ocean db benchmark-runs --benchmark-run-id benchmark_abc123

# View specific task results
ocean db executions \
  --benchmark-run-id benchmark_abc123 \
  --task Task_35
```

## Configuration

### Profile Support

All commands support `--profile` and `--config` options:

```bash
# Use production profile
ocean db executions --profile prod --min-score 9.0

# Use dev profile
ocean db executions --profile dev --limit 10

# Use custom config file
ocean db executions --config ./my-config.toml
```

**Configuration File**: `~/.ocean/config.toml`

Example configuration with multiple profiles:
```toml
default_profile = "prod"

[profile.prod]
[profile.prod.store]
scheme = "gcs"
bucket = "fundamental-ocean"

[profile.prod.registry]
dsn = "postgresql://user:pass@host:5432/postgres"

[profile.dev]
[profile.dev.store]
scheme = "file"
root = "/tmp/ocean-data"

[profile.dev.registry]
dsn = "postgresql://localhost:5432/ocean_dev"
```

**Complete Documentation**: See [Configuration Guide](../core/configuration.md) for full configuration options and examples

## Advanced Features

### Filtering

Most query commands support advanced filtering:

```bash
# Filter with SQL expressions
ocean db executions \
  --filter "duration_ms > 60000 AND agent_name LIKE '%longcut%'"

# Filter by date range
ocean db executions \
  --started-after 2024-10-01 \
  --started-before 2024-10-31

# Combine filters
ocean db executions \
  --min-score 9.0 \
  --agent longcut \
  --env spreadjs \
  --filter "duration_ms < 120000"
```

### Field Selection

Some commands support field selection:

```bash
# Include specific fields
ocean db executions \
  --include-fields "execution_id,task_id,avg_verification_score"
```

### Pagination

Use `--limit` for pagination:

```bash
# Get first 100 results
ocean db executions --min-score 9.0 --limit 100

# Get different page (combine with sorting in SQL)
ocean db raw "
  SELECT * FROM executions
  WHERE avg_verification_score >= 9.0
  ORDER BY created_at DESC
  OFFSET 100 LIMIT 100
"
```

### Piping and Scripting

CLI outputs are script-friendly:

```bash
# Get manifest URI for scripting
MANIFEST=$(ocean select executions \
  --dataset training \
  --min-score 9.5 \
  --sample 1000 | head -1)

# Use in processing
ocean process submit \
  --manifest "$MANIFEST" \
  --script processor.py

# Parse JSON with jq
ocean db executions --format json \
  | jq '[.[] | select(.avg_verification_score >= 9.5)]'

# Export to CSV
ocean db tasks --format csv > tasks.csv
```

## Error Handling

The CLI provides helpful error messages and suggestions:

```bash
# Invalid execution ID
$ ocean db executions --id "not-a-uuid"
❌ Invalid execution ID format: 'not-a-uuid'
   Expected: UUID format (e.g., 'abc123e4-5678-90ab-cdef-1234567890ab')

# Database connection error
$ ocean db executions
❌ Error: Database connection failed
💡 Tips:
  - Check DATABASE_URL environment variable
  - Verify profile configuration in ~/.ocean/config.toml
  - Ensure database is accessible

# Modal job failure
$ ocean process submit --manifest ocean://... --script bad.py
❌ Failed to submit job: Script not found
💡 Tips:
  - Check script path is correct
  - Ensure script has process() function
  - See example: processing/scripts/example_processor.py
```

**Implementation**: [main.py:34-44](../../cli/main.py#L34-L44)

## File Structure

```
cli/
├── __init__.py                    # Package initialization
├── main.py                        # Entry point and Typer app
├── types.py                       # Shared type definitions
├── format.py                      # Output formatting
├── summary.py                     # Summary statistics
├── manifest_utils.py              # Manifest creation utilities
├── commands_db.py                 # Database query commands
├── commands_select.py             # Data selection commands
├── commands_list.py               # List resource commands
├── commands_process.py            # Processing job commands
├── commands_migrate.py            # Migration commands
├── commands_analyze.py            # Analysis commands
├── commands_benchmark.py          # Benchmark run commands
└── utils/
    └── format_utils.py            # Additional formatters
```

## Next Steps

- 📖 **Database Queries**: Read [commands-db.md](./commands-db.md) for complete DB command reference
- 📦 **Data Selection**: Read [commands-select.md](./commands-select.md) for manifest creation
- 📊 **List Resources**: Read [commands-list.md](./commands-list.md) for dataset management
- ⚙️ **Processing**: Read [commands-process.md](./commands-process.md) for distributed jobs
- 🔄 **Migration**: Read [commands-migrate.md](./commands-migrate.md) for data import
- 🔬 **Analysis**: Read [commands-analyze.md](./commands-analyze.md) for Kraken workflows
- 📈 **Benchmarks**: Read [commands-benchmark.md](./commands-benchmark.md) for monitoring

## Related Documentation

- [Ocean SDK](../core/ocean-class.md) - Main SDK interface
- [Configuration](../core/configuration.md) - Profile and config management
- [Processing](../processing/README.md) - Data processing workflows
- [Main Documentation](../../../README.md) - Full SDK documentation
