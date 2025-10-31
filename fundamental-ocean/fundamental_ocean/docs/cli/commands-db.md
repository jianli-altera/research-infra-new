# Database Query Commands (`ocean db`)

Query and display data from the Ocean database registry.

## Overview

The `ocean db` command group provides access to database queries with rich terminal output. It's the CLI equivalent of the Ocean SDK query interfaces, offering both domain-specific commands and raw SQL support.

**Purpose**: Interactive database queries with formatted output
**Implementation**: [commands_db.py](../../cli/commands_db.py)
**SDK Equivalent**: [Ocean.executions](../core/ocean-class.md#executionsinterface), [Ocean.tasks](../core/ocean-class.md#tasksinterface), etc.

## Commands Overview

| Command | Purpose | SDK Equivalent |
|---------|---------|----------------|
| `executions` | Query execution traces | `ocean.executions.query()` |
| `tasks` | Query benchmark tasks | `ocean.tasks.query()` |
| `analyses` | Query execution analyses | `ocean.analyses.query()` |
| `verifications` | Query verification results | `ocean.verifications.query()` |
| `raw` | Execute raw SQL | `ocean.db.execute()` |
| `count` | Count executions | `ocean.executions.count()` |
| `benchmark-runs` | List recent benchmarks | `ocean.executions.list_benchmark_runs()` |

## `executions` - Query Execution Traces

Query benchmark execution traces with filtering and aggregation.

**Implementation**: [commands_db.py:27-108](../../cli/commands_db.py#L27-L108)

### Usage

```bash
ocean db executions [OPTIONS]
```

### Options

| Option | Type | Description |
|--------|------|-------------|
| `--id` | UUID | Get specific execution by ID |
| `--benchmark-run-id`, `-r` | TEXT | Filter by benchmark run |
| `--task` | TEXT | Filter by task ID |
| `--agent` | TEXT | Filter by agent name |
| `--env` | TEXT | Filter by code execution environment |
| `--min-score` | FLOAT | Filter by minimum verification score |
| `--filter`, `-f` | TEXT | Custom SQL filter expression |
| `--limit`, `-n` | INT | Limit number of results |
| `--include-fields`, `-i` | TEXT | Comma-separated fields to include |
| `--format` | TEXT | Output format: table, json (default: table) |
| `--profile` | TEXT | Configuration profile |
| `--config` | PATH | Config file path |

### Output

**Table Format** (default):
```
┌─────────────────────────┬──────────┬────────┬───────────┬─────────┐
│ Execution ID            │ Task     │ Score  │ Agent     │ Env     │
├─────────────────────────┼──────────┼────────┼───────────┼─────────┤
│ abc123...               │ Task_1   │ 9.5    │ longcut   │ spreadjs│
│ def456...               │ Task_2   │ 9.2    │ longcut   │ spreadjs│
│ ghi789...               │ Task_3   │ 10.0   │ shortcut  │ excel   │
└─────────────────────────┴──────────┴────────┴───────────┴─────────┘

📊 Query Summary:
   Results: 3
   Filters: min_score>=9.0, agent=longcut
   Avg verification score: 9.57 (range: 9.20-10.00)
   Avg duration: 45.2s (range: 32.1s-58.3s)
```

**JSON Format:**
```json
[
  {
    "execution_id": "abc123e4-5678-90ab-cdef-1234567890ab",
    "task_id": "Task_1",
    "benchmark_run_id": "benchmark_abc123",
    "avg_verification_score": 9.5,
    "agent_trace": {
      "trace_id": "trace_abc123",
      "agent_name": "longcut",
      "model": "claude-3-5-sonnet"
    },
    "code_execution_environment": "spreadjs",
    "duration_ms": 45230
  }
]
```

**Summary Statistics**: [summary.py:16-156](../../cli/summary.py#L16-L156)

## `tasks` - Query Benchmark Tasks

Query benchmark task definitions with filtering.

**Implementation**: [commands_db.py:110-153](../../cli/commands_db.py#L110-L153)

### Usage

```bash
ocean db tasks [OPTIONS]
```

### Options

| Option | Type | Description |
|--------|------|-------------|
| `--task` | TEXT | Filter by task ID |
| `--source` | TEXT | Filter by source (e.g., spreadsheet, excel) |
| `--split` | TEXT | Filter by split (train, test, val) |
| `--filter`, `-f` | TEXT | Custom SQL filter expression |
| `--limit`, `-n` | INT | Limit number of results |
| `--download-files` | FLAG | Download initial and reference files |
| `--output-dir`, `-o` | PATH | Directory for downloaded files |
| `--format` | TEXT | Output format: table, json (default: table) |
| `--profile` | TEXT | Configuration profile |
| `--config` | PATH | Config file path |

### Output

**Table Format:**
```
┌──────────┬─────────────┬───────┬───────────────────────────┐
│ Task ID  │ Source      │ Split │ User Query                │
├──────────┼─────────────┼───────┼───────────────────────────┤
│ Task_1   │ spreadsheet │ train │ Create a pivot table...   │
│ Task_2   │ spreadsheet │ train │ Calculate sum of...       │
│ Task_3   │ excel       │ train │ Format cells as...        │
└──────────┴─────────────┴───────┴───────────────────────────┘

📊 Query Summary:
   Results: 3
   Filters: source=spreadsheet, split=train
   Sources: spreadsheet=2, excel=1
   Created: 2024-10-21
```

## `analyses` - Query Execution Analyses

Query execution analysis results (typically from Kraken Agent).

**Implementation**: [commands_db.py:155-183](../../cli/commands_db.py#L155-L183)

### Usage

```bash
ocean db analyses [OPTIONS]
```

### Options

| Option | Type | Description |
|--------|------|-------------|
| `--task` | TEXT | Filter by task ID |
| `--benchmark-run-id`, `-r` | TEXT | Filter by benchmark run |
| `--traces` | TEXT | Filter by trace IDs (repeatable) |
| `--format` | TEXT | Output format: table, json (default: table) |
| `--profile` | TEXT | Configuration profile |
| `--config` | PATH | Config file path |

## `verifications` - Query Verification Results

Query verification results for executions.

**Implementation**: [commands_db.py:185-223](../../cli/commands_db.py#L185-L223)

### Usage

```bash
ocean db verifications [OPTIONS]
```

### Options

| Option | Type | Description |
|--------|------|-------------|
| `--trace` | TEXT | Filter by trace ID |
| `--task` | TEXT | Filter by task ID |
| `--benchmark-run-id`, `-r` | TEXT | Filter by benchmark run |
| `--min-score` | FLOAT | Filter by minimum score |
| `--filter`, `-f` | TEXT | Custom SQL filter expression |
| `--limit`, `-n` | INT | Limit number of results |
| `--format` | TEXT | Output format: table, json (default: table) |
| `--profile` | TEXT | Configuration profile |
| `--config` | PATH | Config file path |

### Output

**Table Format:**
```
┌──────────────┬───────────┬────────┬──────────┬──────────┐
│ Verification │ Trace     │ Score  │ Type     │ Task     │
├──────────────┼───────────┼────────┼──────────┼──────────┤
│ ver_abc123   │ trace_1   │ 9.5    │ agent    │ Task_1   │
│ ver_def456   │ trace_2   │ 10.0   │ prog     │ Task_2   │
│ ver_ghi789   │ trace_3   │ 8.5    │ human    │ Task_3   │
└──────────────┴───────────┴────────┴──────────┴──────────┘

📊 Query Summary:
   Results: 3
   Filters: min_score>=8.0
   Avg score: 9.33 (range: 8.50-10.00)
   Types: agent=1, programmatic=1, human=1
   Score distribution: High(≥8.0)=3, Medium(5.0-7.9)=0, Low(<5.0)=0
```

## `raw` - Execute Raw SQL

Execute arbitrary SQL queries against the database.

**Implementation**: [commands_db.py:225-238](../../cli/commands_db.py#L225-L238)

### Usage

```bash
ocean db raw QUERY [OPTIONS]
```

### Arguments

| Argument | Type | Description |
|----------|------|-------------|
| `QUERY` | TEXT | SQL query to execute (required) |

### Options

| Option | Type | Description |
|--------|------|-------------|
| `--format` | TEXT | Output format: table, json (default: table) |
| `--profile` | TEXT | Configuration profile |
| `--config` | PATH | Config file path |

## `count` - Count Executions

Count executions matching filter criteria.

**Implementation**: [commands_db.py:240-261](../../cli/commands_db.py#L240-L261)

### Usage

```bash
ocean db count [OPTIONS]
```

### Options

| Option | Type | Description |
|--------|------|-------------|
| `--benchmark-run-id`, `-r` | TEXT | Filter by benchmark run |
| `--agent` | TEXT | Filter by agent name |
| `--min-score` | FLOAT | Filter by minimum score |
| `--filter`, `-f` | TEXT | Custom SQL filter expression |
| `--profile` | TEXT | Configuration profile |
| `--config` | PATH | Config file path |

### Output

```
1,234
```

## `benchmark-runs` - List Recent Benchmark Runs

List executions grouped by benchmark run with statistics.

**Implementation**: [commands_db.py:263-336](../../cli/commands_db.py#L263-L336)

### Usage

```bash
ocean db benchmark-runs [OPTIONS]
```

### Options

| Option | Type | Description |
|--------|------|-------------|
| `--hours`, `-h` | INT | Hours to look back (default: 24) |
| `--benchmark-run-id` | TEXT | Filter by specific benchmark run |
| `--task-id` | TEXT | Filter by task ID |
| `--limit` | INT | Limit number of results |
| `--format` | TEXT | Output format: table, json (default: table) |
| `--profile` | TEXT | Configuration profile |
| `--config` | PATH | Config file path |

### Output

**Table Format:**
```
🚀 Executions (Last 24 hours)
┌─────────────────────┬──────────────┬────────────┬────────────────────┐
│ Benchmark Run       │ Environment  │ Task Count │ Avg Verification   │
├─────────────────────┼──────────────┼────────────┼────────────────────┤
│ benchmark_abc123    │ spreadjs     │ 850        │ 9.35               │
│ benchmark_def456    │ excel        │ 400        │ 9.12               │
│ benchmark_ghi789    │ spreadjs     │ 920        │ 9.58               │
└─────────────────────┴──────────────┴────────────┴────────────────────┘

Total: 3 executions
```

**JSON Format:**
```json
[
  {
    "benchmark_run_id": "benchmark_abc123",
    "code_execution_environment": "spreadjs",
    "task_count": 850,
    "avg_verification_score": 9.35
  },
  {
    "benchmark_run_id": "benchmark_def456",
    "code_execution_environment": "excel",
    "task_count": 400,
    "avg_verification_score": 9.12
  }
]
```

## Common Patterns

### Explore High-Quality Executions

```bash
# 1. Count available
ocean db count --min-score 9.5

# 2. Preview results
ocean db executions --min-score 9.5 --limit 10

# 3. Get detailed JSON
ocean db executions \
  --min-score 9.5 \
  --format json > high_quality.json

# 4. Analyze with jq
cat high_quality.json | jq '.[] | .agent_traces[0].model' | sort | uniq -c
```

### Compare Agents

```bash
# Query longcut agent
ocean db executions --agent longcut --min-score 9.0 > longcut.txt

# Query shortcut agent
ocean db executions --agent shortcut --min-score 9.0 > shortcut.txt

# Compare
wc -l longcut.txt shortcut.txt
```

#
### Monitor Benchmark Progress

```bash
# Check recent runs
ocean db benchmark-runs --hours 1

# Query specific run
ocean db executions \
  --benchmark-run-id benchmark_abc123 \
  --format json \
  | jq 'group_by(.task_id) | length'

# Count completed
ocean db count --benchmark-run-id benchmark_abc123
```

## Output Format Details

### Summary Statistics

All query commands include summary statistics printed to stderr:

**Implementation**: [summary.py](../../cli/summary.py)

- **Results count**: Total number of results
- **Applied filters**: Which filters were used
- **Score statistics**: Min, max, average (if applicable)
- **Duration statistics**: Min, max, average execution time
- **Breakdowns**: By agent, environment, source, etc.
- **Timestamp**: When query was executed

### Rich Tables

Tables use the [Rich library](https://rich.readthedocs.io/) for formatting:

**Implementation**: [utils/format_utils.py](../../cli/utils/format_utils.py)

- **Colors**: Cyan headers, colored values
- **Borders**: Simple box drawing characters
- **Overflow**: Ellipsis for long values
- **Alignment**: Right-aligned numbers, left-aligned text

### JSON Output

JSON output is formatted for readability:

**Implementation**: [format.py:19-59](../../cli/format.py#L19-L59)

- **Indentation**: 2 spaces
- **Pydantic models**: Converted to dicts with `by_alias=True`
- **None values**: Included (use `exclude_none=False`)
- **Dates**: ISO format strings

### Invalid UUID

```bash
$ ocean db executions --id "not-a-uuid"
❌ Invalid execution ID format: 'not-a-uuid'
   Expected: UUID format (e.g., 'abc123e4-5678-90ab-cdef-1234567890ab')
```

### Not Found

```bash
$ ocean db executions --id abc123e4-5678-90ab-cdef-1234567890ab
❌ Execution with ID 'abc123e4-5678-90ab-cdef-1234567890ab' not found
```

### Database Error

```bash
$ ocean db raw "INVALID SQL"
❌ Error retrieving execution: syntax error at or near "INVALID"
```

## Related Commands

- **[ocean select](./commands-select.md)** - Create manifests from query results
- **[ocean list](./commands-list.md)** - List datasets and manifests
- **[ocean benchmark](./commands-benchmark.md)** - Monitor benchmark runs

## SDK Integration

All `ocean db` commands use the Ocean SDK under the hood:

**Implementation**: [commands_db.py:50](../../cli/commands_db.py#L50)

```python
with Ocean(profile=profile, config_path=config) as ocean:
    results = ocean.executions.query(...)
```

**See Also**:
- [Ocean Class](../core/ocean-class.md) - Main SDK interface
- [Database Module](../../../db/README.md) - Low-level query interfaces
- [Configuration](../core/configuration.md) - Profile management
